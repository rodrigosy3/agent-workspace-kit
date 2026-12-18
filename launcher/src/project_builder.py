"""Generación atómica de proyectos nuevos a partir de la caché de kit/."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from git_sync import run_git_command

INVALID_WIN_CHARS_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
RESERVED_WIN_NAMES = frozenset(
    {
        "CON",
        "PRN",
        "AUX",
        "NUL",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
    }
)


class ProjectBuildError(ValueError):
    """Error controlado de validación o generación de proyecto."""


def validate_project_name(project_name: str) -> tuple[bool, str]:
    """Valida el nombre de carpeta para compatibilidad estricta con Windows."""
    cleaned = (project_name or "").strip()
    if not cleaned:
        return False, "Ingresa un nombre para el proyecto."

    if cleaned in {".", ".."}:
        return False, "El nombre del proyecto no puede ser '.' ni '..'."

    if INVALID_WIN_CHARS_RE.search(cleaned):
        return False, 'El nombre contiene caracteres inválidos en Windows (< > : " / \\ | ? *).'

    if cleaned.endswith(".") or cleaned.endswith(" "):
        return False, "El nombre no puede terminar en punto ni en espacio."

    stem = cleaned.split(".")[0].upper()
    if stem in RESERVED_WIN_NAMES:
        return False, f"'{cleaned}' es un nombre reservado por Windows. Elige otro."

    return True, ""


def validate_project_target(project_name: str, parent_dir: str | Path) -> dict[str, Any]:
    """Valida nombre, carpeta padre y que la ruta destino no contenga archivos previos."""
    name_ok, name_error = validate_project_name(project_name)
    cleaned_name = (project_name or "").strip()

    parent_str = str(parent_dir or "").strip()
    if not parent_str:
        return {
            "valid": False,
            "name_error": name_error,
            "parent_error": "Selecciona una carpeta de destino.",
            "target_error": "",
            "target_path": "",
        }

    parent_path = Path(parent_str)
    if not parent_path.exists() or not parent_path.is_dir():
        return {
            "valid": False,
            "name_error": name_error,
            "parent_error": "La carpeta de ubicación seleccionada no existe.",
            "target_error": "",
            "target_path": "",
        }

    if not name_ok:
        return {
            "valid": False,
            "name_error": name_error,
            "parent_error": "",
            "target_error": "",
            "target_path": str(parent_path / cleaned_name) if cleaned_name else str(parent_path),
        }

    target_path = parent_path / cleaned_name
    if target_path.exists():
        if not target_path.is_dir():
            return {
                "valid": False,
                "name_error": "",
                "parent_error": "",
                "target_error": "Ya existe un archivo con ese nombre en la ubicación seleccionada.",
                "target_path": str(target_path),
            }
        try:
            has_contents = any(target_path.iterdir())
        except OSError:
            has_contents = True

        if has_contents:
            return {
                "valid": False,
                "name_error": "",
                "parent_error": "",
                "target_error": "La carpeta destino ya existe y contiene archivos. Solo se permite crear proyectos nuevos.",
                "target_path": str(target_path),
            }

    return {
        "valid": True,
        "name_error": "",
        "parent_error": "",
        "target_error": "",
        "target_path": str(target_path),
    }


def _copy_directory_contents(src_dir: Path, dst_dir: Path) -> list[str]:
    """Copia archivos y subcarpetas de src_dir dentro de dst_dir sin incluir archivos ocultos."""
    copied: list[str] = []
    if not src_dir.is_dir():
        return copied

    for item in sorted(src_dir.iterdir(), key=lambda p: p.name.lower()):
        if item.name.startswith("."):
            continue
        destination = dst_dir / item.name
        if item.is_dir():
            shutil.copytree(item, destination)
        else:
            shutil.copy2(item, destination)
        copied.append(item.name)

    return copied


def build_project(
    repo_or_kit_dir: Path,
    parent_dir: str | Path,
    project_name: str,
    selected_vault_skills: list[str] | None = None,
    run_git_init: bool = False,
) -> dict[str, Any]:
    """Genera un proyecto nuevo copiando AGENTS.md, roles/, skills/ base y skills seleccionadas de vault/."""
    validation = validate_project_target(project_name, parent_dir)
    if not validation["valid"]:
        error_msg = (
            validation["name_error"]
            or validation["parent_error"]
            or validation["target_error"]
            or "Los datos del proyecto no son válidos."
        )
        raise ProjectBuildError(error_msg)

    kit_dir = repo_or_kit_dir / "kit" if (repo_or_kit_dir / "kit").is_dir() else repo_or_kit_dir
    agents_md_src = kit_dir / "AGENTS.md"
    if not agents_md_src.is_file():
        raise ProjectBuildError("La caché del kit no contiene AGENTS.md. Sincroniza el repositorio primero.")

    vault_dir = kit_dir / "vault"
    requested_skills = list(dict.fromkeys(selected_vault_skills or []))
    for skill_id in requested_skills:
        if not skill_id or "/" in skill_id or "\\" in skill_id or skill_id in {".", ".."}:
            raise ProjectBuildError(f"Identificador de skill inválido: '{skill_id}'.")
        skill_src = vault_dir / skill_id
        if not skill_src.is_dir():
            raise ProjectBuildError(f"La skill seleccionada '{skill_id}' no existe en kit/vault/.")

    target_path = Path(validation["target_path"])
    existed_before = target_path.exists()

    # Evitar dejar basura si ocurre un error durante la copia
    created_paths: list[Path] = []
    try:
        if not existed_before:
            target_path.mkdir(parents=True, exist_ok=False)

        agents_dir = target_path / ".agents"
        roles_dst = agents_dir / "roles"
        skills_dst = agents_dir / "skills"
        roles_dst.mkdir(parents=True, exist_ok=True)
        skills_dst.mkdir(parents=True, exist_ok=True)
        created_paths.append(agents_dir)

        agents_md_dst = target_path / "AGENTS.md"
        shutil.copy2(agents_md_src, agents_md_dst)
        created_paths.append(agents_md_dst)

        copied_roles = _copy_directory_contents(kit_dir / "roles", roles_dst)
        copied_base_skills = _copy_directory_contents(kit_dir / "skills", skills_dst)

        copied_vault_skills: list[str] = []
        for skill_id in requested_skills:
            src_skill_dir = vault_dir / skill_id
            dst_skill_dir = skills_dst / skill_id
            if dst_skill_dir.exists():
                shutil.rmtree(dst_skill_dir)
            shutil.copytree(src_skill_dir, dst_skill_dir)
            copied_vault_skills.append(skill_id)

        git_initialized = False
        git_warning = ""
        if run_git_init:
            if shutil.which("git") is None:
                git_warning = "El proyecto se creó, pero Git no está disponible para ejecutar 'git init'."
            else:
                try:
                    proc = run_git_command(["init"], cwd=target_path, timeout=20)
                    if proc.returncode == 0:
                        git_initialized = True
                    else:
                        git_warning = (proc.stderr or proc.stdout or "No se pudo ejecutar git init.").strip()
                except (OSError, subprocess.SubprocessError) as exc:
                    git_warning = f"No se pudo inicializar Git: {exc}"

    except Exception as exc:
        if not existed_before and target_path.exists():
            shutil.rmtree(target_path, ignore_errors=True)
        else:
            for item in created_paths:
                if item.is_dir():
                    shutil.rmtree(item, ignore_errors=True)
                elif item.exists():
                    item.unlink(missing_ok=True)
        if isinstance(exc, ProjectBuildError):
            raise
        raise ProjectBuildError(f"Error al crear el proyecto: {exc}") from exc

    all_skills = list(dict.fromkeys([*copied_base_skills, *copied_vault_skills]))
    return {
        "ok": True,
        "target_path": str(target_path),
        "copied_roles": len(copied_roles),
        "copied_base_skills": copied_base_skills,
        "copied_vault_skills": copied_vault_skills,
        "copied_skills": all_skills,
        "git_initialized": git_initialized,
        "git_warning": git_warning,
    }


def open_folder_in_explorer(target_path: str | Path) -> tuple[bool, str]:
    """Abre la carpeta en el Explorador de Windows."""
    path = Path(str(target_path or ""))
    if not path.is_dir():
        return False, "La carpeta no existe."
    try:
        os.startfile(str(path))  # type: ignore[attr-defined]
        return True, ""
    except (AttributeError, OSError) as exc:
        return False, f"No se pudo abrir el explorador: {exc}"
