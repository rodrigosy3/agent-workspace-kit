"""Sincronización y caché Git local sin ventanas de consola en Windows."""

from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path
from typing import Any

from config_store import (
    canonical_repo_url,
    get_app_data_dir,
    normalize_repo_url,
    validate_repo_url,
)

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) if sys.platform == "win32" else 0
GIT_TIMEOUT_SECONDS = 90


def get_cache_root(app_data_dir: Path | None = None) -> Path:
    """Devuelve la carpeta raíz de caché (%LOCALAPPDATA%\\agent-kit-launcher\\cache)."""
    root = app_data_dir if app_data_dir is not None else get_app_data_dir()
    return root / "cache"


def _handle_remove_readonly(func: Any, path: str, _exc: Any) -> None:
    """Permite eliminar archivos de solo lectura creados por Git en Windows."""
    try:
        os.chmod(path, stat.S_IWRITE)
        func(path)
    except OSError:
        pass


def _safe_rmtree(path: Path) -> None:
    """Elimina un directorio recursivamente manejando atributos read-only en Windows."""
    if not path.exists():
        return
    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=_handle_remove_readonly)
    else:
        shutil.rmtree(path, onerror=_handle_remove_readonly)


def run_git_command(
    args: list[str],
    cwd: Path | None = None,
    timeout: int = GIT_TIMEOUT_SECONDS,
) -> subprocess.CompletedProcess[str]:
    """Ejecuta Git en segundo plano sin ventana negra ni prompts interactivos."""
    env = os.environ.copy()
    env["GIT_TERMINAL_PROMPT"] = "0"
    env.setdefault("LC_ALL", "C")

    kwargs: dict[str, Any] = {
        "capture_output": True,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "timeout": timeout,
        "env": env,
    }
    if cwd is not None:
        kwargs["cwd"] = str(cwd)
    if sys.platform == "win32":
        kwargs["creationflags"] = CREATE_NO_WINDOW

    return subprocess.run(["git", *args], **kwargs)


def _clean_git_error(stderr: str, stdout: str = "") -> str:
    """Traduce la salida de error de Git a un mensaje claro para el usuario."""
    raw = (stderr or stdout or "").strip()
    lower = raw.lower()

    if "could not resolve host" in lower or "unable to access" in lower:
        return "No se pudo conectar con el servidor Git. Revisa tu conexión a internet o la URL."
    if "repository not found" in lower or "not found" in lower:
        return "Repositorio no encontrado. Verifica la URL y los permisos de acceso."
    if "authentication failed" in lower or "permission denied" in lower or "could not read username" in lower:
        return "Sin permisos para acceder al repositorio. Configura tus credenciales de Git o clave SSH."
    if "not possible to fast-forward" in lower:
        return "La caché local divergió del remoto; intenta sincronizar nuevamente."

    lines = [line.strip() for line in raw.splitlines() if line.strip()]
    if not lines:
        return "No se pudo completar la operación con Git."
    message = lines[-1]
    return message[:220] + ("…" if len(message) > 220 else "")


def has_valid_kit_cache(repo_dir: Path) -> bool:
    """Comprueba que la caché contenga un repositorio Git y la estructura mínima de kit/."""
    return (repo_dir / ".git").exists() and (repo_dir / "kit").is_dir()


def _read_commit_metadata(repo_dir: Path) -> tuple[str, str]:
    """Obtiene el hash corto y la fecha ISO-8601 del último commit local."""
    if not (repo_dir / ".git").exists():
        return "", ""
    try:
        hash_proc = run_git_command(["-C", str(repo_dir), "rev-parse", "--short", "HEAD"], timeout=10)
        date_proc = run_git_command(["-C", str(repo_dir), "log", "-1", "--format=%cI"], timeout=10)
    except (OSError, subprocess.SubprocessError):
        return "", ""

    commit_hash = hash_proc.stdout.strip() if hash_proc.returncode == 0 else ""
    commit_date = date_proc.stdout.strip() if date_proc.returncode == 0 else ""
    return commit_hash, commit_date


def _get_cached_remote_url(repo_dir: Path, meta_path: Path) -> str:
    """Obtiene la URL asociada a la caché actual desde Git o meta.json."""
    if (repo_dir / ".git").exists():
        try:
            proc = run_git_command(["-C", str(repo_dir), "remote", "get-url", "origin"], timeout=10)
            if proc.returncode == 0 and proc.stdout.strip():
                return normalize_repo_url(proc.stdout.strip())
        except (OSError, subprocess.SubprocessError):
            pass

    if meta_path.exists():
        try:
            data = json.loads(meta_path.read_text(encoding="utf-8"))
            return normalize_repo_url(str(data.get("repo_url", "")))
        except (OSError, json.JSONDecodeError):
            pass
    return ""


def _write_cache_meta(meta_path: Path, repo_url: str) -> None:
    meta_path.parent.mkdir(parents=True, exist_ok=True)
    meta_path.write_text(
        json.dumps({"repo_url": repo_url}, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


class GitSyncService:
    """Administra el clonado y actualización de la caché local del kit."""

    def __init__(self, cache_root: Path | None = None) -> None:
        self.cache_root = cache_root if cache_root is not None else get_cache_root()
        self.repo_dir = self.cache_root / "repo"
        self.meta_path = self.cache_root / "meta.json"

    def get_cache_status(self, repo_url: str) -> dict[str, Any]:
        """Inspecciona el estado actual de la caché sin hacer llamadas de red."""
        cleaned = normalize_repo_url(repo_url)
        if not cleaned:
            return {
                "status": "unconfigured",
                "repo_url": "",
                "cache_path": str(self.repo_dir),
                "has_cache": False,
                "offline_available": False,
                "commit_hash": "",
                "commit_date": "",
                "message": "No hay ningún repositorio de agentes enlazado.",
            }

        valid_cache = has_valid_kit_cache(self.repo_dir)
        cached_url = _get_cached_remote_url(self.repo_dir, self.meta_path)
        same_repo = valid_cache and canonical_repo_url(cached_url) == canonical_repo_url(cleaned)
        commit_hash, commit_date = _read_commit_metadata(self.repo_dir) if same_repo else ("", "")

        return {
            "status": "offline" if same_repo else "unconfigured",
            "repo_url": cleaned,
            "cache_path": str(self.repo_dir),
            "has_cache": same_repo,
            "offline_available": same_repo,
            "commit_hash": commit_hash,
            "commit_date": commit_date,
            "message": "",
        }

    def sync(self, repo_url: str) -> dict[str, Any]:
        """Sincroniza el repositorio en la caché local y devuelve estado detallado."""
        cleaned_url = normalize_repo_url(repo_url)
        if not cleaned_url:
            return {
                "status": "unconfigured",
                "repo_url": "",
                "cache_path": str(self.repo_dir),
                "has_cache": False,
                "offline_available": False,
                "commit_hash": "",
                "commit_date": "",
                "message": "No hay ningún repositorio de agentes enlazado.",
            }

        is_valid_url, url_error = validate_repo_url(cleaned_url)
        if not is_valid_url:
            return self._error_payload(cleaned_url, url_error)

        if shutil.which("git") is None:
            return self._error_payload(
                cleaned_url,
                "Git no está instalado o no se encuentra en el PATH del sistema.",
            )

        self.cache_root.mkdir(parents=True, exist_ok=True)
        existing_valid = has_valid_kit_cache(self.repo_dir)
        cached_url = _get_cached_remote_url(self.repo_dir, self.meta_path) if existing_valid else ""
        same_repo = existing_valid and canonical_repo_url(cached_url) == canonical_repo_url(cleaned_url)

        if same_repo:
            return self._pull_existing(cleaned_url)

        return self._clone_fresh(cleaned_url)

    def _pull_existing(self, repo_url: str) -> dict[str, Any]:
        """Actualiza la caché existente mediante fast-forward pull."""
        try:
            proc = run_git_command(["-C", str(self.repo_dir), "pull", "--ff-only"])
        except subprocess.TimeoutExpired:
            return self._error_payload(
                repo_url,
                "Tiempo de espera agotado al sincronizar con GitHub. Usando caché local si está disponible.",
            )
        except OSError as exc:
            return self._error_payload(repo_url, f"No se pudo ejecutar Git: {exc}")

        if proc.returncode != 0:
            # Si el pull falla por historial reescrito, reintentar clonado limpio
            stderr_lower = (proc.stderr or "").lower()
            if "not possible to fast-forward" in stderr_lower:
                return self._clone_fresh(repo_url)
            return self._error_payload(repo_url, _clean_git_error(proc.stderr, proc.stdout))

        if not has_valid_kit_cache(self.repo_dir):
            return self._error_payload(
                repo_url,
                "El repositorio sincronizado no contiene una carpeta kit/ válida.",
            )

        _write_cache_meta(self.meta_path, repo_url)
        commit_hash, commit_date = _read_commit_metadata(self.repo_dir)
        return {
            "status": "synced",
            "repo_url": repo_url,
            "cache_path": str(self.repo_dir),
            "has_cache": True,
            "offline_available": True,
            "commit_hash": commit_hash,
            "commit_date": commit_date,
            "message": "Repositorio sincronizado correctamente.",
        }

    def _clone_fresh(self, repo_url: str) -> dict[str, Any]:
        """Clona solo kit/ vía sparse-checkout con fallback automático a clonado estándar."""
        staging_dir = self.cache_root / "repo_staging"
        _safe_rmtree(staging_dir)

        try:
            proc = run_git_command(
                [
                    "clone",
                    "--depth=1",
                    "--filter=blob:none",
                    "--sparse",
                    "--",
                    repo_url,
                    str(staging_dir),
                ]
            )
            sparse_ok = False
            if proc.returncode == 0:
                sparse_proc = run_git_command(
                    ["-C", str(staging_dir), "sparse-checkout", "set", "kit"]
                )
                sparse_ok = sparse_proc.returncode == 0
                if not sparse_ok:
                    proc = sparse_proc

            if not sparse_ok:
                _safe_rmtree(staging_dir)
                proc = run_git_command(
                    ["clone", "--depth=1", "--", repo_url, str(staging_dir)]
                )
        except subprocess.TimeoutExpired:
            _safe_rmtree(staging_dir)
            return self._error_payload(
                repo_url,
                "Tiempo de espera agotado al clonar el repositorio. Verifica tu red.",
            )
        except OSError as exc:
            _safe_rmtree(staging_dir)
            return self._error_payload(repo_url, f"No se pudo ejecutar Git: {exc}")

        if proc.returncode != 0:
            _safe_rmtree(staging_dir)
            return self._error_payload(repo_url, _clean_git_error(proc.stderr, proc.stdout))

        if not has_valid_kit_cache(staging_dir):
            _safe_rmtree(staging_dir)
            return self._error_payload(
                repo_url,
                "El repositorio se clonó, pero no contiene la carpeta kit/ esperada.",
            )

        _safe_rmtree(self.repo_dir)
        staging_dir.rename(self.repo_dir)
        _write_cache_meta(self.meta_path, repo_url)

        commit_hash, commit_date = _read_commit_metadata(self.repo_dir)
        return {
            "status": "synced",
            "repo_url": repo_url,
            "cache_path": str(self.repo_dir),
            "has_cache": True,
            "offline_available": True,
            "commit_hash": commit_hash,
            "commit_date": commit_date,
            "message": "Repositorio conectado y sincronizado.",
        }

    def _error_payload(self, repo_url: str, message: str) -> dict[str, Any]:
        """Construye una respuesta de error conservando información de caché offline si existe."""
        valid_cache = has_valid_kit_cache(self.repo_dir)
        cached_url = _get_cached_remote_url(self.repo_dir, self.meta_path) if valid_cache else ""
        # Permitimos modo offline si la caché existente es válida (especialmente del mismo repo)
        offline_ready = valid_cache and (
            not cached_url or canonical_repo_url(cached_url) == canonical_repo_url(repo_url)
        )
        commit_hash, commit_date = _read_commit_metadata(self.repo_dir) if offline_ready else ("", "")

        return {
            "status": "error",
            "repo_url": repo_url,
            "cache_path": str(self.repo_dir),
            "has_cache": offline_ready,
            "offline_available": offline_ready,
            "commit_hash": commit_hash,
            "commit_date": commit_date,
            "message": message,
        }
