"""Persistencia de configuración local para Agent Workspace Launcher."""

from __future__ import annotations

import json
import os
import re
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

APP_DIR_NAME = "agent-kit-launcher"
CONFIG_FILENAME = "config.json"
VALID_THEMES = frozenset({"system", "dark", "light"})
DEFAULT_OPACITY_LEVEL = 0.84
MIN_OPACITY_LEVEL = 0.45
MAX_OPACITY_LEVEL = 1.0

_HTTPS_GIT_RE = re.compile(
    r"^https?://[A-Za-z0-9._-]+(?::\d+)?/[^\s/]+/[^\s/]+(?:/[^\s]+)?$"
)
_SSH_SCP_GIT_RE = re.compile(
    r"^[A-Za-z0-9._-]+@[A-Za-z0-9._-]+:[^\s/]+/[^\s]+$"
)
_SSH_URL_GIT_RE = re.compile(
    r"^ssh://(?:[A-Za-z0-9._-]+@)?[A-Za-z0-9._-]+(?::\d+)?/[^\s/]+/[^\s]+$"
)


def get_app_data_dir() -> Path:
    """Devuelve el directorio base de datos en %LOCALAPPDATA% con fallback seguro."""
    local_app_data = os.environ.get("LOCALAPPDATA", "").strip()
    base = Path(local_app_data) if local_app_data else Path.home()
    return base / APP_DIR_NAME


def get_config_path(app_data_dir: Path | None = None) -> Path:
    """Devuelve la ruta completa al archivo config.json."""
    root = app_data_dir if app_data_dir is not None else get_app_data_dir()
    return root / CONFIG_FILENAME


def normalize_repo_url(url: str) -> str:
    """Normaliza espacios y barra final de una URL de repositorio Git."""
    cleaned = url.strip()
    if not cleaned:
        return ""
    return cleaned.rstrip("/")


def canonical_repo_url(url: str) -> str:
    """Forma canónica usada para comparar si cambió el repositorio configurado."""
    cleaned = normalize_repo_url(url).lower()
    if cleaned.endswith(".git"):
        cleaned = cleaned[:-4]
    return cleaned


def validate_repo_url(url: str) -> tuple[bool, str]:
    """Valida que la URL de Git sea segura y tenga un formato HTTPS o SSH válido."""
    cleaned = normalize_repo_url(url)
    if not cleaned:
        return True, ""

    if cleaned.startswith("-"):
        return False, "La URL no puede comenzar con un guion."

    if any(ch.isspace() for ch in cleaned):
        return False, "La URL del repositorio no puede contener espacios."

    if (
        _HTTPS_GIT_RE.match(cleaned)
        or _SSH_SCP_GIT_RE.match(cleaned)
        or _SSH_URL_GIT_RE.match(cleaned)
    ):
        return True, ""

    return (
        False,
        "Ingresa una URL válida de GitHub por HTTPS (https://github.com/usuario/repo.git) o SSH (git@github.com:usuario/repo.git).",
    )


def clamp_opacity(value: Any) -> float:
    """Asegura que opacity_level esté dentro de un rango usable."""
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return DEFAULT_OPACITY_LEVEL
    if numeric < MIN_OPACITY_LEVEL:
        return MIN_OPACITY_LEVEL
    if numeric > MAX_OPACITY_LEVEL:
        return MAX_OPACITY_LEVEL
    return round(numeric, 2)


@dataclass
class AppConfig:
    """Configuración persistida de la aplicación."""

    repo_url: str = ""
    last_parent_dir: str = ""
    theme: str = "system"
    opacity_level: float = DEFAULT_OPACITY_LEVEL

    def __post_init__(self) -> None:
        self.repo_url = normalize_repo_url(str(self.repo_url or ""))
        self.last_parent_dir = str(self.last_parent_dir or "").strip()
        theme_value = str(self.theme or "system").strip().lower()
        self.theme = theme_value if theme_value in VALID_THEMES else "system"
        self.opacity_level = clamp_opacity(self.opacity_level)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AppConfig:
        if not isinstance(data, dict):
            return cls()
        return cls(
            repo_url=data.get("repo_url", ""),
            last_parent_dir=data.get("last_parent_dir", ""),
            theme=data.get("theme", "system"),
            opacity_level=data.get("opacity_level", DEFAULT_OPACITY_LEVEL),
        )


class ConfigStore:
    """Lee y guarda config.json de forma atómica."""

    def __init__(self, config_path: Path | None = None) -> None:
        self.path = config_path if config_path is not None else get_config_path()

    def load(self) -> AppConfig:
        """Carga la configuración desde disco o devuelve valores por defecto."""
        if not self.path.exists():
            return AppConfig()
        try:
            raw = self.path.read_text(encoding="utf-8")
            parsed = json.loads(raw)
        except (OSError, json.JSONDecodeError):
            return AppConfig()
        return AppConfig.from_dict(parsed)

    def save(self, config: AppConfig) -> AppConfig:
        """Persiste la configuración en disco mediante reemplazo atómico."""
        normalized = AppConfig.from_dict(config.to_dict())
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(normalized.to_dict(), indent=2, ensure_ascii=False) + "\n"

        fd, tmp_name = tempfile.mkstemp(
            dir=str(self.path.parent),
            prefix=".config-",
            suffix=".tmp",
        )
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(payload)
            os.replace(tmp_path, self.path)
        except OSError:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
            raise

        return normalized
