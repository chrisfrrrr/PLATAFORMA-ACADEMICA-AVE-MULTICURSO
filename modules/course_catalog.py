from __future__ import annotations

from typing import Dict, List, Any
import re

DEFAULT_COURSE_CATALOG: List[Dict[str, Any]] = [
    {
        "nombre_curso": "Matemática",
        "nombre_corto": "MAT",
        "patrones_busqueda": "Matemáticas; Matemática; Matematica",
        "periodo_default": "2026-1",
        "estado": "Activo",
    },
    {
        "nombre_curso": "Fundamentos de la Comunicación",
        "nombre_corto": "COM",
        "patrones_busqueda": "Fundamentos de la Comunicación; Fundamentos de Comunicacion; Comunicación; Comunicacion",
        "periodo_default": "2026-1",
        "estado": "Activo",
    },
    {
        "nombre_curso": "Iniciando tu Experiencia Virtual",
        "nombre_corto": "IEV",
        "patrones_busqueda": "Iniciando tu Experiencia Virtual; Experiencia Virtual; IEV",
        "periodo_default": "2026-1",
        "estado": "Activo",
    },
]


def split_patterns(patterns: str) -> List[str]:
    if not patterns:
        return []
    return [p.strip() for p in re.split(r"[;,|]", patterns) if p.strip()]


def match_courses_by_patterns(courses: List[Dict[str, Any]], patterns: str) -> List[Dict[str, Any]]:
    pats = [p.lower() for p in split_patterns(patterns)]
    if not pats:
        return []
    matched = []
    for c in courses or []:
        name = str(c.get("name") or c.get("nombre") or "")
        code = str(c.get("course_code") or c.get("codigo") or "")
        text = f"{name} {code}".lower()
        if any(p in text for p in pats):
            matched.append(c)
    return matched


def parse_section_from_canvas_name(name: str) -> str:
    if not name:
        return ""
    m = re.search(r"SECCI[ÓO]N\s*-\s*([A-Za-z0-9]+)", name, flags=re.IGNORECASE)
    if m:
        return m.group(1)
    m = re.search(r"SEC\.?\s*([A-Za-z0-9]+)", name, flags=re.IGNORECASE)
    if m:
        return m.group(1)
    return ""


def infer_period_from_canvas_name(name: str, default: str = "") -> str:
    if not name:
        return default
    m = re.search(r"(20\d{2})\s*-\s*([12])", name)
    if m:
        return f"{m.group(1)}-{m.group(2)}"
    return default
