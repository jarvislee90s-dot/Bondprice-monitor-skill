"""Profile template persistence, validation, listing, and partial updates."""
from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Any

PROFILE_FIELDS = (
    "name",
    "mode",
    "created_at",
    "last_used_at",
    "targets",
    "window",
    "valuations",
    "basis",
    "trade_overlay",
    "outputs",
    "rules",
    "dedup",
    "quiet_mode",
    "alert_chart",
)


def _slug(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|\s]+', "_", name.strip())


def validate_profile(p: dict[str, Any]) -> None:
    missing = [k for k in PROFILE_FIELDS if k not in p]
    if missing:
        raise ValueError(f"模板缺少必填字段：{', '.join(missing)}")
    if p["mode"] not in ("once", "schedule"):
        raise ValueError(f"非法 mode：{p['mode']}")


def save_profile(profile_dir: Path, profile: dict[str, Any]) -> Path:
    validate_profile(profile)
    profile_dir.mkdir(parents=True, exist_ok=True)
    path = profile_dir / f"{_slug(profile['name'])}.json"
    path.write_text(json.dumps(profile, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load_profile(profile_dir: Path, name: str) -> dict[str, Any]:
    path = profile_dir / f"{_slug(name)}.json"
    if not path.is_file():
        raise FileNotFoundError(f"未找到模板：{name}")
    data = json.loads(path.read_text(encoding="utf-8"))
    validate_profile(data)
    return data


def list_profiles(profile_dir: Path) -> list[dict[str, Any]]:
    if not profile_dir.is_dir():
        return []
    items = [json.loads(p.read_text(encoding="utf-8")) for p in profile_dir.glob("*.json")]
    items.sort(key=lambda x: str(x.get("last_used_at") or ""), reverse=True)
    return items


def update_profile(profile_dir: Path, name: str, changes: dict[str, Any]) -> dict[str, Any]:
    data = load_profile(profile_dir, name)
    data.update(changes)
    save_profile(profile_dir, data)
    return data
