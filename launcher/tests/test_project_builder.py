"""Pruebas unitarias para project_builder.py."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from project_builder import ProjectBuildError, build_project, validate_project_target


def _create_sample_kit(root: Path) -> Path:
    kit = root / "kit"
    (kit / "roles").mkdir(parents=True)
    (kit / "skills" / "always-on-skill").mkdir(parents=True)
    (kit / "vault" / "fastapi").mkdir(parents=True)
    (kit / "vault" / "docker-deploy").mkdir(parents=True)

    (kit / "AGENTS.md").write_text("# AGENTS INMUTABLE\nRegla 1\n", encoding="utf-8")
    (kit / "catalog.json").write_text(
        json.dumps({"fastapi": {"category": "Backend", "description_es": "API FastAPI."}}),
        encoding="utf-8",
    )
    (kit / "roles" / "architect.md").write_text("# Architect\n", encoding="utf-8")
    (kit / "roles" / "backend.md").write_text("# Backend\n", encoding="utf-8")
    (kit / "skills" / "always-on-skill" / "SKILL.md").write_text("# Always On\n", encoding="utf-8")
    (kit / "vault" / "fastapi" / "SKILL.md").write_text("# FastAPI\n", encoding="utf-8")
    (kit / "vault" / "docker-deploy" / "SKILL.md").write_text("# Docker\n", encoding="utf-8")
    return root


def test_build_project_copies_only_expected_files_without_git(tmp_path: Path) -> None:
    repo_root = _create_sample_kit(tmp_path / "cache_repo")
    parent_dir = tmp_path / "projects"
    parent_dir.mkdir()

    result = build_project(
        repo_or_kit_dir=repo_root,
        parent_dir=parent_dir,
        project_name="mi-nuevo-proyecto",
        selected_vault_skills=["fastapi"],
        run_git_init=False,
    )

    target = parent_dir / "mi-nuevo-proyecto"
    assert result["ok"] is True
    assert Path(result["target_path"]) == target
    assert result["copied_roles"] == 2
    assert result["copied_skills"] == ["always-on-skill", "fastapi"]
    assert result["git_initialized"] is False

    # Verifica copia íntegra de AGENTS.md
    assert (target / "AGENTS.md").read_text(encoding="utf-8") == (
        repo_root / "kit" / "AGENTS.md"
    ).read_text(encoding="utf-8")

    # Verifica roles y skills seleccionadas + base
    assert (target / ".agents" / "roles" / "architect.md").is_file()
    assert (target / ".agents" / "roles" / "backend.md").is_file()
    assert (target / ".agents" / "skills" / "always-on-skill" / "SKILL.md").is_file()
    assert (target / ".agents" / "skills" / "fastapi" / "SKILL.md").is_file()

    # Verifica que NO se copiaron vault completo, skills no seleccionadas, catalog.json ni docs/
    assert not (target / ".agents" / "skills" / "docker-deploy").exists()
    assert not (target / ".agents" / "vault").exists()
    assert not (target / "vault").exists()
    assert not (target / "catalog.json").exists()
    assert not (target / ".agents" / "catalog.json").exists()
    assert not (target / "docs").exists()
    assert not (target / ".git").exists()


def test_build_project_runs_git_init_when_enabled(tmp_path: Path) -> None:
    repo_root = _create_sample_kit(tmp_path / "cache_repo")
    parent_dir = tmp_path / "projects"
    parent_dir.mkdir()

    result = build_project(
        repo_or_kit_dir=repo_root,
        parent_dir=parent_dir,
        project_name="proyecto-con-git",
        selected_vault_skills=[],
        run_git_init=True,
    )

    target = parent_dir / "proyecto-con-git"
    assert result["ok"] is True
    assert result["git_initialized"] is True
    assert (target / ".git").is_dir()


def test_build_project_rejects_non_empty_target_directory(tmp_path: Path) -> None:
    repo_root = _create_sample_kit(tmp_path / "cache_repo")
    parent_dir = tmp_path / "projects"
    existing_project = parent_dir / "existente"
    existing_project.mkdir(parents=True)
    sentinel = existing_project / "README.md"
    sentinel.write_text("Proyecto previo", encoding="utf-8")

    validation = validate_project_target("existente", parent_dir)
    assert validation["valid"] is False
    assert "contiene archivos" in validation["target_error"]

    with pytest.raises(ProjectBuildError, match="contiene archivos"):
        build_project(
            repo_or_kit_dir=repo_root,
            parent_dir=parent_dir,
            project_name="existente",
            selected_vault_skills=["fastapi"],
            run_git_init=False,
        )

    # El archivo previo debe permanecer intacto y no debe inyectarse AGENTS.md
    assert sentinel.read_text(encoding="utf-8") == "Proyecto previo"
    assert not (existing_project / "AGENTS.md").exists()
    assert not (existing_project / ".agents").exists()


def test_build_project_allows_empty_existing_target_directory(tmp_path: Path) -> None:
    repo_root = _create_sample_kit(tmp_path / "cache_repo")
    parent_dir = tmp_path / "projects"
    empty_target = parent_dir / "carpeta-vacia"
    empty_target.mkdir(parents=True)

    result = build_project(
        repo_or_kit_dir=repo_root,
        parent_dir=parent_dir,
        project_name="carpeta-vacia",
        selected_vault_skills=["fastapi"],
        run_git_init=False,
    )
    assert result["ok"] is True
    assert (empty_target / "AGENTS.md").is_file()


@pytest.mark.parametrize("bad_name", ["", "   ", "mi:app", "app*test", "a/b", "CON", "nombre."])
def test_validate_project_rejects_invalid_windows_names(tmp_path: Path, bad_name: str) -> None:
    validation = validate_project_target(bad_name, tmp_path)
    assert validation["valid"] is False
    assert validation["name_error"] != ""
