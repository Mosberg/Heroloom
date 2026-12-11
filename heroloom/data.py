# Heroloom · © 2026 Mosberg (https://github.com/Mosberg) · MIT License
"""Loads data/catalog.json and the compiled content, applies the content to heroloom.vocab and builds the index."""
from __future__ import annotations

import json
from pathlib import Path

from . import vocab as V
from .model import Index, build_index

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


def read_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def load_all(build: bool = True) -> tuple[dict, dict, Index]:
    """(catalog, content, index). Builds data/ first when it is missing or older than its sources (build=True)."""
    if build:
        from .build import ensure_built
        ensure_built()
    cat = read_json(DATA / "catalog.json")
    content = read_json(DATA / "content.json")
    V.apply_content(content)
    return cat, content, build_index(cat)
