"""Pruebas unitarias para catalog_loader.py."""

from __future__ import annotations

import json
from pathlib import Path

from catalog_loader import (
    FALLBACK_CATEGORY,
    MAX_DESCRIPTION_LEN,
    infer_category,
    load_kit_catalog,
    parse_skill_frontmatter,
    truncate_description,
)


def _create_skill(parent: Path, folder_name: str, frontmatter: str, body: str = "# Skill\n") -> Path:
    skill_dir = parent / folder_name
    skill_dir.mkdir(parents=True, exist_ok=True)
    (skill_dir / "SKILL.md").write_text(f"---\n{frontmatter.strip()}\n---\n\n{body}", encoding="utf-8")
    return skill_dir


def test_loads_metadata_from_catalog_json(tmp_path: Path) -> None:
    kit_dir = tmp_path / "kit"
    (kit_dir / "roles").mkdir(parents=True)
    (kit_dir / "skills" / "base-hygiene").mkdir(parents=True)
    (kit_dir / "AGENTS.md").write_text("# Agents\n", encoding="utf-8")
    (kit_dir / "roles" / "architect.md").write_text("# Architect\n", encoding="utf-8")
    (kit_dir / "roles" / "backend.md").write_text("# Backend\n", encoding="utf-8")
    (kit_dir / "skills" / "base-hygiene" / "SKILL.md").write_text("---\nname: base-hygiene\n---\n", encoding="utf-8")

    vault_dir = kit_dir / "vault"
    _create_skill(
        vault_dir,
        "fastapi",
        'name: fastapi\ndescription: "English description that catalog.json overrides"',
    )
    _create_skill(
        vault_dir,
        "tailwind-ui",
        'name: tailwind-ui\ndescription: "Tailwind design tokens"',
    )

    catalog_data = {
        "fastapi": {
            "category": "Backend",
            "description_es": "Buenas prácticas para APIs, dependencias y pruebas en FastAPI.",
        },
        "tailwind-ui": {
            "category": "Frontend / UI",
            "description_es": "Sistema de diseño y utilidades para Tailwind CSS.",
        },
    }
    (kit_dir / "catalog.json").write_text(json.dumps(catalog_data, ensure_ascii=False), encoding="utf-8")

    result = load_kit_catalog(tmp_path)

    assert result["has_agents_md"] is True
    assert result["roles_count"] == 2
    assert result["base_skills_count"] == 1
    assert result["vault_skills_count"] == 2

    category_names = [cat["name"] for cat in result["categories"]]
    assert category_names == ["Frontend / UI", "Backend"]

    by_id = {skill["id"]: skill for skill in result["skills"]}
    assert by_id["fastapi"]["category"] == "Backend"
    assert by_id["fastapi"]["description"] == "Buenas prácticas para APIs, dependencias y pruebas en FastAPI."
    assert by_id["fastapi"]["from_catalog"] is True


def test_heuristic_fallback_from_skill_md_and_truncation(tmp_path: Path) -> None:
    kit_dir = tmp_path / "kit"
    vault_dir = kit_dir / "vault"
    long_desc = (
        "Comprehensive Playwright end-to-end testing suite with strict assertions, trace viewer "
        "integration, network mocking, and automated regression verification across browsers."
    )
    _create_skill(
        vault_dir,
        "playwright-e2e",
        f"name: playwright-e2e\ndescription: >\n  {long_desc}",
    )
    _create_skill(
        vault_dir,
        "docker-compose-pro",
        "name: docker-compose-pro\ndescription: Multi-stage Docker containers and CI/CD deployment pipeline.",
    )

    result = load_kit_catalog(kit_dir)
    by_id = {skill["id"]: skill for skill in result["skills"]}

    pw = by_id["playwright-e2e"]
    assert pw["from_catalog"] is False
    assert pw["category"] == "Testing / QA"
    assert len(pw["description"]) <= MAX_DESCRIPTION_LEN
    assert pw["description"].endswith("…")

    dk = by_id["docker-compose-pro"]
    assert dk["from_catalog"] is False
    assert dk["category"] == "DevOps"


def test_unmatched_skill_falls_back_to_otras_at_the_end(tmp_path: Path) -> None:
    kit_dir = tmp_path / "kit"
    vault_dir = kit_dir / "vault"

    _create_skill(
        vault_dir,
        "astrology-chart",
        "name: astrology-chart\ndescription: Calculates planetary ephemerides and natal houses.",
    )
    _create_skill(
        vault_dir,
        "react-patterns",
        "name: react-patterns\ndescription: Component composition for React interfaces.",
    )
    _create_skill(
        vault_dir,
        "custom-cat-skill",
        "name: custom-cat-skill\ndescription: Custom domain helper.",
    )

    catalog_data = {
        "custom-cat-skill": {
            "category": "Datos e IA",
            "description_es": "Herramienta especializada en flujos de datos.",
        }
    }
    (kit_dir / "catalog.json").write_text(json.dumps(catalog_data, ensure_ascii=False), encoding="utf-8")

    result = load_kit_catalog(kit_dir)
    by_id = {skill["id"]: skill for skill in result["skills"]}

    assert by_id["astrology-chart"]["category"] == FALLBACK_CATEGORY
    assert by_id["react-patterns"]["category"] == "Frontend / UI"

    category_names = [cat["name"] for cat in result["categories"]]
    assert category_names[-1] == FALLBACK_CATEGORY
    assert category_names == ["Frontend / UI", "Datos e IA", "Otras"]


def test_parse_frontmatter_and_helpers(tmp_path: Path) -> None:
    md_path = tmp_path / "SKILL.md"
    md_path.write_text(
        '---\nname: "sql-tuning"\ndescription: \'PostgreSQL query optimization guide\'\n---\n\n# Body\n',
        encoding="utf-8",
    )
    parsed = parse_skill_frontmatter(md_path)
    assert parsed["name"] == "sql-tuning"
    assert parsed["description"] == "PostgreSQL query optimization guide"
    assert infer_category("sql-tuning", parsed["name"], parsed["description"]) == "Backend"
    assert len(truncate_description("A" * 160)) == MAX_DESCRIPTION_LEN
