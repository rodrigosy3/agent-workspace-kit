"""Carga dinámica del catálogo de skills y fallback determinista desde SKILL.md."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

MAX_DESCRIPTION_LEN = 110
FALLBACK_CATEGORY = "Otras"
DEFAULT_DESCRIPTION_ES = "Skill opcional lista para integrar en el proyecto."

PREFERRED_CATEGORY_ORDER = (
    "Frontend / UI",
    "Backend",
    "Testing / QA",
    "DevOps",
    "Generales",
)

# Palabras clave deterministas para categorizar skills sin entrada en catalog.json
CATEGORY_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "Frontend / UI",
        (
            "frontend",
            "react",
            "nextjs",
            "next.js",
            "vue",
            "svelte",
            "angular",
            "tailwind",
            "css",
            "html",
            "ui",
            "ux",
            "design",
            "diseño",
            "interfaz",
            "accessibility",
            "accesibilidad",
            "a11y",
            "figma",
            "shadcn",
            "glassmorphism",
            "animation",
            "animación",
            "responsive",
            "typography",
        ),
    ),
    (
        "Backend",
        (
            "backend",
            "fastapi",
            "django",
            "flask",
            "api",
            "rest",
            "graphql",
            "sql",
            "postgres",
            "postgresql",
            "sqlite",
            "database",
            "base de datos",
            "orm",
            "pydantic",
            "express",
            "nestjs",
            "redis",
            "auth",
            "microservice",
            "server",
            "python",
            "golang",
            "rust",
        ),
    ),
    (
        "Testing / QA",
        (
            "pytest",
            "testing",
            "test",
            "pruebas",
            "jest",
            "vitest",
            "playwright",
            "cypress",
            "e2e",
            "qa",
            "audit",
            "auditoría",
            "coverage",
            "cobertura",
            "lint",
            "security",
            "seguridad",
            "mock",
            "regression",
        ),
    ),
    (
        "DevOps",
        (
            "docker",
            "kubernetes",
            "k8s",
            "ci/cd",
            "cicd",
            "pipeline",
            "deploy",
            "despliegue",
            "terraform",
            "aws",
            "azure",
            "gcp",
            "github actions",
            "pyinstaller",
            "installer",
            "instalador",
            "packaging",
            "empaquetado",
            "nginx",
            "infra",
            "container",
        ),
    ),
    (
        "Generales",
        (
            "git",
            "workflow",
            "flujo",
            "architecture",
            "arquitectura",
            "clean",
            "refactor",
            "docs",
            "documentation",
            "documentación",
            "markdown",
            "review",
            "revisión",
            "productivity",
            "general",
            "hygiene",
            "planning",
        ),
    ),
)

_FRONTMATTER_RE = re.compile(r"\A---\s*\r?\n(.*?)\r?\n---(?:\s*\r?\n|\Z)", re.DOTALL)


@dataclass(frozen=True)
class SkillEntry:
    """Representación serializable de una skill opcional de vault/."""

    id: str
    name: str
    category: str
    description: str
    from_catalog: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def parse_skill_frontmatter(skill_md_path: Path) -> dict[str, str]:
    """Extrae pares clave-valor simples (name, description) del frontmatter YAML de SKILL.md."""
    try:
        content = skill_md_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return {}

    match = _FRONTMATTER_RE.match(content)
    if not match:
        return {}

    block = match.group(1)
    result: dict[str, str] = {}
    lines = block.splitlines()
    index = 0

    while index < len(lines):
        raw_line = lines[index]
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            index += 1
            continue

        # Solo claves de primer nivel (sin sangría)
        if raw_line[0].isspace() or ":" not in raw_line:
            index += 1
            continue

        key_part, val_part = raw_line.split(":", 1)
        key = key_part.strip().lower()
        value = val_part.strip()

        if value in {">", "|", ">-", "|-"}:
            collected: list[str] = []
            index += 1
            while index < len(lines):
                next_line = lines[index]
                if next_line.strip() == "":
                    collected.append("")
                    index += 1
                    continue
                if next_line[0].isspace():
                    collected.append(next_line.strip())
                    index += 1
                else:
                    break
            result[key] = " ".join(part for part in collected if part).strip()
            continue

        if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
            value = value[1:-1]

        result[key] = value.strip()
        index += 1

    return result


def truncate_description(text: str, max_len: int = MAX_DESCRIPTION_LEN) -> str:
    """Recorta una descripción limpia a un máximo de max_len caracteres."""
    compact = re.sub(r"\s+", " ", (text or "").strip())
    if not compact:
        return DEFAULT_DESCRIPTION_ES
    if len(compact) <= max_len:
        return compact

    cutoff = max_len - 1
    candidate = compact[:cutoff]
    if " " in candidate:
        trimmed = candidate.rsplit(" ", 1)[0].rstrip(" ,;:-.")
        if len(trimmed) >= max_len // 2:
            candidate = trimmed
    return candidate.rstrip(" ,;:-.") + "…"


def infer_category(skill_id: str, name: str = "", description: str = "") -> str:
    """Asigna una categoría determinista por coincidencia de palabras clave."""
    haystack = f"{skill_id} {name} {description}".lower()
    haystack_tokens = re.sub(r"[_\-/]+", " ", haystack)

    for category, keywords in CATEGORY_KEYWORDS:
        for keyword in keywords:
            if " " in keyword or "/" in keyword or "." in keyword:
                if keyword in haystack or keyword in haystack_tokens:
                    return category
            else:
                pattern = rf"(?<![a-z0-9]){re.escape(keyword)}(?![a-z0-9])"
                if re.search(pattern, haystack_tokens):
                    return category

    return FALLBACK_CATEGORY


def _find_skill_md(skill_dir: Path) -> Path | None:
    """Busca SKILL.md (sin sensibilidad a mayúsculas) dentro de una carpeta."""
    direct = skill_dir / "SKILL.md"
    if direct.is_file():
        return direct
    for item in skill_dir.iterdir():
        if item.is_file() and item.name.lower() == "skill.md":
            return item
    return None


def _load_catalog_json(kit_dir: Path) -> dict[str, dict[str, Any]]:
    """Lee kit/catalog.json devolviendo un diccionario seguro."""
    catalog_path = kit_dir / "catalog.json"
    if not catalog_path.is_file():
        return {}
    try:
        raw = json.loads(catalog_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(raw, dict):
        return {}
    return {
        str(k): v for k, v in raw.items() if isinstance(v, dict)
    }


def _category_sort_key(category: str) -> tuple[int, str]:
    """Orden estable de categorías dejando 'Otras' siempre al final."""
    if category == FALLBACK_CATEGORY:
        return (2, "")
    if category in PREFERRED_CATEGORY_ORDER:
        return (0, f"{PREFERRED_CATEGORY_ORDER.index(category):02d}")
    return (1, category.lower())


def load_kit_catalog(repo_or_kit_dir: Path) -> dict[str, Any]:
    """Escanea kit/ y retorna metadatos de roles, skills base y skills de vault agrupadas."""
    kit_dir = repo_or_kit_dir / "kit" if (repo_or_kit_dir / "kit").is_dir() else repo_or_kit_dir

    roles_dir = kit_dir / "roles"
    base_skills_dir = kit_dir / "skills"
    vault_dir = kit_dir / "vault"

    roles = sorted(
        item.name
        for item in roles_dir.iterdir()
        if item.is_file() and not item.name.startswith(".")
    ) if roles_dir.is_dir() else []

    base_skills = sorted(
        item.name
        for item in base_skills_dir.iterdir()
        if item.is_dir() and not item.name.startswith(".")
    ) if base_skills_dir.is_dir() else []

    catalog_meta = _load_catalog_json(kit_dir)
    vault_entries: list[SkillEntry] = []

    if vault_dir.is_dir():
        for folder in sorted(vault_dir.iterdir(), key=lambda p: p.name.lower()):
            if not folder.is_dir() or folder.name.startswith("."):
                continue

            skill_md = _find_skill_md(folder)
            meta = catalog_meta.get(folder.name)

            # Si no tiene SKILL.md y tampoco está en catalog.json, ignorar carpeta vacía/ajena
            if skill_md is None and meta is None:
                continue

            frontmatter = parse_skill_frontmatter(skill_md) if skill_md else {}
            display_name = frontmatter.get("name") or folder.name

            if meta is not None:
                category = str(meta.get("category", "")).strip() or infer_category(
                    folder.name,
                    display_name,
                    frontmatter.get("description", ""),
                )
                desc_source = (
                    str(meta.get("description_es", "")).strip()
                    or str(meta.get("description", "")).strip()
                    or frontmatter.get("description", "")
                )
                description = truncate_description(desc_source)
                from_catalog = True
            else:
                fm_desc = frontmatter.get("description", "")
                category = infer_category(folder.name, display_name, fm_desc)
                description = truncate_description(fm_desc)
                from_catalog = False

            vault_entries.append(
                SkillEntry(
                    id=folder.name,
                    name=display_name,
                    category=category,
                    description=description,
                    from_catalog=from_catalog,
                )
            )

    grouped: dict[str, list[dict[str, Any]]] = {}
    for entry in vault_entries:
        grouped.setdefault(entry.category, []).append(entry.to_dict())

    sorted_categories = sorted(grouped.keys(), key=_category_sort_key)
    categories_payload = [
        {
            "name": cat_name,
            "skills": sorted(grouped[cat_name], key=lambda s: s["name"].lower()),
        }
        for cat_name in sorted_categories
    ]

    return {
        "has_agents_md": (kit_dir / "AGENTS.md").is_file(),
        "roles": roles,
        "roles_count": len(roles),
        "base_skills": base_skills,
        "base_skills_count": len(base_skills),
        "vault_skills_count": len(vault_entries),
        "categories": categories_payload,
        "skills": [entry.to_dict() for entry in vault_entries],
    }
