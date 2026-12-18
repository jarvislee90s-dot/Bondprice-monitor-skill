"""Determine trade data coverage level per bond."""
from __future__ import annotations

from typing import Any

from bondmon.models import BondRef
from bondmon.sources.public import PublicSourceError


def trade_coverage(
    bond: BondRef,
    public: Any = None,
    cache: dict[str, str] | None = None,
    source_mode: str = "auto",
) -> str:
    """Return 'platform_mcp', 'interbank_spot', 'exchange_daily', or 'none'."""
    if source_mode == "platform_mcp":
        if cache is not None:
            cache[bond.security_id] = "platform_mcp"
        return "platform_mcp"

    if cache is not None and bond.security_id in cache:
        return cache[bond.security_id]

    sid = bond.security_id.strip().upper()
    if sid.endswith(".IB"):
        level = "interbank_spot"
    elif sid.endswith((".SH", ".SZ")) and public is not None:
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
