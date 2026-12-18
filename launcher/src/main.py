"""Entrypoint de Agent Workspace Launcher (Python 3.12 + pywebview / Edge WebView2)."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

import webview

from catalog_loader import load_kit_catalog
from config_store import (
    VALID_THEMES,
    ConfigStore,
    clamp_opacity,
    normalize_repo_url,
    validate_repo_url,
)
from git_sync import GitSyncService, has_valid_kit_cache
from project_builder import (
    ProjectBuildError,
    build_project,
    open_folder_in_explorer,
    validate_project_target,
)
from win32_window import apply_window_opacity

APP_TITLE = "Agent Workspace Launcher"
WINDOW_WIDTH = 920
WINDOW_HEIGHT = 620
WINDOW_MIN_SIZE = (720, 520)


def get_ui_dir() -> Path:
    """Resuelve la carpeta ui/ tanto en modo desarrollo como empaquetado con PyInstaller."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / "ui"  # type: ignore[attr-defined]
    return Path(__file__).resolve().parent / "ui"


class LauncherAPI:
    """API expuesta al frontend mediante window.pywebview.api."""

    def __init__(self) -> None:
        self.config_store = ConfigStore()
        self.git_sync = GitSyncService()
        self._window: webview.Window | None = None
        self._on_top = False
        self._translucent = False

    def attach_window(self, window: webview.Window) -> None:
        self._window = window

    def _empty_catalog(self) -> dict[str, Any]:
        return {
            "has_agents_md": False,
            "roles": [],
            "roles_count": 0,
            "base_skills": [],
            "base_skills_count": 0,
            "vault_skills_count": 0,
            "categories": [],
            "skills": [],
        }

    def _build_catalog_or_empty(self, has_cache: bool = True) -> dict[str, Any]:
        if has_cache and has_valid_kit_cache(self.git_sync.repo_dir):
            return load_kit_catalog(self.git_sync.repo_dir)
        return self._empty_catalog()

    def get_initial_state(self) -> dict[str, Any]:
        """Carga configuración, sincroniza el repositorio si existe y retorna estado inicial."""
        config = self.config_store.load()
        if config.repo_url:
            sync_state = self.git_sync.sync(config.repo_url)
        else:
            sync_state = self.git_sync.get_cache_status("")

        catalog = self._build_catalog_or_empty(bool(sync_state.get("has_cache")))
        return {
            "config": config.to_dict(),
            "sync": sync_state,
            "catalog": catalog,
            "window": {
                "on_top": self._on_top,
                "translucent": self._translucent,
            },
        }

    def sync_repository(self, repo_url: str | None = None) -> dict[str, Any]:
        """Sincroniza el repositorio configurado (o uno nuevo si se pasa repo_url)."""
        config = self.config_store.load()
        target_url = config.repo_url

        if repo_url is not None:
            cleaned = normalize_repo_url(repo_url)
            is_valid, error_msg = validate_repo_url(cleaned)
            if not is_valid:
                return {
                    "ok": False,
                    "config": config.to_dict(),
                    "sync": {
                        "status": "error",
                        "repo_url": cleaned,
                        "has_cache": has_valid_kit_cache(self.git_sync.repo_dir),
                        "offline_available": has_valid_kit_cache(self.git_sync.repo_dir),
                        "commit_hash": "",
                        "commit_date": "",
                        "message": error_msg,
                    },
                    "catalog": self._build_catalog_or_empty(has_valid_kit_cache(self.git_sync.repo_dir)),
                }
            target_url = cleaned
            config.repo_url = cleaned
            config = self.config_store.save(config)

        sync_state = self.git_sync.sync(target_url)
        catalog = self._build_catalog_or_empty(bool(sync_state.get("has_cache")))
        return {
            "ok": sync_state.get("status") == "synced",
            "config": config.to_dict(),
            "sync": sync_state,
            "catalog": catalog,
        }

    def save_settings(
        self,
        repo_url: str,
        theme: str | None = None,
        opacity_level: float | None = None,
    ) -> dict[str, Any]:
        """Guarda preferencias y prueba/sincroniza la URL del repositorio."""
        cleaned = normalize_repo_url(repo_url)
        is_valid, error_msg = validate_repo_url(cleaned)
        if not is_valid:
            return {"ok": False, "message": error_msg}

        config = self.config_store.load()
        config.repo_url = cleaned
        if theme is not None and theme in VALID_THEMES:
            config.theme = theme
        if opacity_level is not None:
            config.opacity_level = clamp_opacity(opacity_level)
        config = self.config_store.save(config)

        if self._translucent and self._window is not None:
            apply_window_opacity(
                self._window,
                True,
                opacity_level=config.opacity_level,
                window_title=APP_TITLE,
            )

        sync_state = self.git_sync.sync(config.repo_url) if config.repo_url else self.git_sync.get_cache_status("")
        catalog = self._build_catalog_or_empty(bool(sync_state.get("has_cache")))
        return {
            "ok": sync_state.get("status") in {"synced", "unconfigured"},
            "message": sync_state.get("message", ""),
            "config": config.to_dict(),
            "sync": sync_state,
            "catalog": catalog,
        }

    def set_theme(self, theme: str) -> dict[str, Any]:
        """Guarda la preferencia de tema (system | dark | light)."""
        normalized = str(theme or "system").strip().lower()
        if normalized not in VALID_THEMES:
            normalized = "system"
        config = self.config_store.load()
        config.theme = normalized
        config = self.config_store.save(config)
        return {"ok": True, "theme": config.theme}

    def set_on_top(self, enabled: bool) -> dict[str, Any]:
        """Activa o desactiva el modo 'Siempre arriba' en la ventana nativa."""
        flag = bool(enabled)
        self._on_top = flag
        if self._window is not None:
            try:
                self._window.on_top = flag
            except Exception:
                return {"ok": False, "on_top": self._on_top}
        return {"ok": True, "on_top": self._on_top}

    def set_translucent(self, enabled: bool) -> dict[str, Any]:
        """Activa o desactiva la opacidad real de ventana vía Win32."""
        flag = bool(enabled)
        config = self.config_store.load()
        applied = apply_window_opacity(
            self._window,
            flag,
            opacity_level=config.opacity_level,
            window_title=APP_TITLE,
        )
        self._translucent = flag if applied else False
        return {
            "ok": applied,
            "translucent": self._translucent,
            "opacity_level": config.opacity_level,
        }

    def browse_parent_dir(self) -> dict[str, Any]:
        """Abre el diálogo nativo de carpetas de Windows y recuerda la última ubicación."""
        if self._window is None:
            return {"ok": False, "path": ""}

        config = self.config_store.load()
        start_dir = config.last_parent_dir if config.last_parent_dir and Path(config.last_parent_dir).is_dir() else str(Path.home())

        dialog_type = getattr(getattr(webview, "FileDialog", None), "FOLDER", None)
        if dialog_type is None:
            dialog_type = getattr(webview, "FOLDER_DIALOG", 20)

        try:
            selection = self._window.create_file_dialog(dialog_type, directory=start_dir)
        except Exception:
            selection = None

        if not selection:
            return {"ok": False, "cancelled": True, "path": config.last_parent_dir}

        chosen = selection[0] if isinstance(selection, (list, tuple)) else str(selection)
        chosen = str(chosen).strip()
        if chosen and Path(chosen).is_dir():
            config.last_parent_dir = chosen
            self.config_store.save(config)
            return {"ok": True, "cancelled": False, "path": chosen}

        return {"ok": False, "cancelled": False, "path": ""}

    def validate_project(self, project_name: str, parent_dir: str) -> dict[str, Any]:
        """Valida en vivo el nombre y la carpeta destino del proyecto."""
        return validate_project_target(project_name, parent_dir)

    def create_project(
        self,
        project_name: str,
        parent_dir: str,
        selected_skills: list[str] | None = None,
        run_git_init: bool = False,
    ) -> dict[str, Any]:
        """Crea el nuevo proyecto y persiste la carpeta padre usada."""
        try:
            result = build_project(
                repo_or_kit_dir=self.git_sync.repo_dir,
                parent_dir=parent_dir,
                project_name=project_name,
                selected_vault_skills=selected_skills or [],
                run_git_init=bool(run_git_init),
            )
        except ProjectBuildError as exc:
            return {"ok": False, "message": str(exc)}

        config = self.config_store.load()
        cleaned_parent = str(parent_dir or "").strip()
        if cleaned_parent and Path(cleaned_parent).is_dir():
            config.last_parent_dir = cleaned_parent
            self.config_store.save(config)

        return result

    def open_folder(self, path: str) -> dict[str, Any]:
        """Abre la carpeta generada en el Explorador de Windows."""
        ok, message = open_folder_in_explorer(path)
        return {"ok": ok, "message": message}


def main() -> None:
    """Inicia la ventana principal de pywebview."""
    ui_dir = get_ui_dir()
    index_html = ui_dir / "index.html"
    if not index_html.is_file():
        raise FileNotFoundError(f"No se encontró la interfaz en: {index_html}")

    api = LauncherAPI()
    window = webview.create_window(
        title=APP_TITLE,
        url=index_html.as_uri(),
        js_api=api,
        width=WINDOW_WIDTH,
        height=WINDOW_HEIGHT,
        min_size=WINDOW_MIN_SIZE,
        resizable=True,
        frameless=False,
        background_color="#F5F5F7",
    )
    api.attach_window(window)

    debug_mode = os.environ.get("AGENT_LAUNCHER_DEBUG", "").strip() == "1"
    if sys.platform == "win32":
        webview.start(gui="edgechromium", debug=debug_mode)
    else:
        webview.start(debug=debug_mode)


if __name__ == "__main__":
    main()
