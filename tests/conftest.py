"""Shared pytest configuration and fixture helpers."""
from __future__ import annotations

import json
from pathlib import Path

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


def load_fixture(name: str) -> list[dict] | dict:
    path = FIXTURES_DIR / name
    return json.loads(path.read_text(encoding="utf-8"))
