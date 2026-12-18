"""Determine public trade data coverage level per bond."""
from __future__ import annotations

from typing import Any

from bondmon.models import BondRef
from bondmon.sources.public import PublicSourceError


def trade_coverage(bond: BondRef, public: Any, cache: dict[str, str] | None = None) -> str:
    """Return 'interbank_spot', 'exchange_daily', or 'none'."""
    if cache is not None and bond.security_id in cache:
        return cache[bond.security_id]

    sid = bond.security_id.strip().upper()
    if sid.endswith(".IB"):
        level = "interbank_spot"
    elif sid.endswith((".SH", ".SZ")):
        try:
            rows = public.exchange_daily(sid)
            level = "exchange_daily" if rows else "none"
        except PublicSourceError:
            level = "none"
    else:
        level = "none"

    if cache is not None:
        cache[bond.security_id] = level
    return level
