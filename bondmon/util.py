"""General utilities: batching, closed date windows, record cleaning, float parsing."""
from __future__ import annotations

from datetime import date, timedelta
import math
from typing import Any, Iterable, TypeVar

import pandas as pd

T = TypeVar("T")


def chunks(seq: Iterable[T], n: int) -> list[list[T]]:
    if n <= 0:
        raise ValueError("chunk size must be positive")
    items = list(seq)
    return [items[i : i + n] for i in range(0, len(items), n)]


def date_windows(start: date, end: date, max_days: int) -> list[tuple[date, date]]:
    """Split [start, end] into closed, non-overlapping windows of at most max_days days."""
    if max_days <= 0:
        raise ValueError("max_days must be positive")
    if start > end:
        raise ValueError("start must be <= end")
    windows: list[tuple[date, date]] = []
    cur = start
    step = timedelta(days=max_days - 1)
    while cur <= end:
        win_end = min(cur + step, end)
        windows.append((cur, win_end))
        cur = win_end + timedelta(days=1)
    return windows


def _sanitize_value(v: Any) -> Any:
    if v is None:
        return None
    if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
        return None
    try:
        if pd.isna(v):
            return None
    except (TypeError, ValueError):
        pass
    return v


def clean_records(obj: Any) -> list[dict[str, Any]]:
    """Normalize DataFrame / list / dict into list of dicts with NaN converted to None."""
    if obj is None:
        return []
    if isinstance(obj, pd.DataFrame):
        if obj.empty:
            return []
        rows = obj.to_dict(orient="records")
    elif isinstance(obj, dict):
        rows = [obj]
    elif isinstance(obj, list):
        rows = [r for r in obj if isinstance(r, dict)]
    else:
        return []
    return [{str(k): _sanitize_value(v) for k, v in row.items()} for row in rows]


def to_float(v: Any) -> float | None:
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        f = float(v)
        return f if math.isfinite(f) else None
    text = str(v).strip().replace(",", "")
    if not text or text in ("--", "-", "N/A", "NA", "null", "None"):
        return None
    try:
        f = float(text)
        return f if math.isfinite(f) else None
    except ValueError:
        return None
