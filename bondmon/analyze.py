"""Interval statistics for valuation curves, credit spreads, and public/platform trade overlay."""
from __future__ import annotations

from typing import Any


def summarize(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        sid = str(r.get("security_id") or "")
        if sid:
            grouped.setdefault(sid, []).append(r)

    summaries: list[dict[str, Any]] = []
    for sid, grp in grouped.items():
        grp_sorted = sorted(grp, key=lambda x: str(x.get("trade_date") or ""))
        cb_vals = [r["cb_yield"] for r in grp_sorted if r.get("cb_yield") is not None]
        devs = [r["dev_cb_bp"] for r in grp_sorted if r.get("dev_cb_bp") is not None]
        vols = [r["trade_volume"] for r in grp_sorted if r.get("trade_volume") is not None]
        sp_gov = [r["spread_gov_bp"] for r in grp_sorted if r.get("spread_gov_bp") is not None]
        sp_exc = [r["excess_spread_bp"] for r in grp_sorted if r.get("excess_spread_bp") is not None]
        outlier_count = sum(1 for r in grp_sorted if r.get("is_outlier"))
        trade_days = len(
            {
                r.get("trade_date")
                for r in grp_sorted
                if r.get("trade_source") or r.get("trade_volume") is not None or r.get("trade_net_price") is not None
            }
        )
        first_y = cb_vals[0] if cb_vals else None
        last_y = cb_vals[-1] if cb_vals else None
        change_bp = round((last_y - first_y) * 100, 2) if (first_y is not None and last_y is not None) else None
        first_sp = sp_gov[0] if sp_gov else None
        last_sp = sp_gov[-1] if sp_gov else None
        sp_change = round(last_sp - first_sp, 2) if (first_sp is not None and last_sp is not None) else None
        summaries.append(
            {
                "security_id": sid,
                "sec_short_name": grp_sorted[-1].get("sec_short_name"),
                "first_cb_yield": first_y,
                "last_cb_yield": last_y,
                "change_bp": change_bp,
                "min_cb_yield": min(cb_vals) if cb_vals else None,
                "max_cb_yield": max(cb_vals) if cb_vals else None,
                "total_volume": round(sum(vols), 4) if vols else 0.0,
                "trade_days": trade_days,
                "avg_dev_cb_bp": round(sum(devs) / len(devs), 2) if devs else None,
                "first_spread_gov_bp": first_sp,
                "last_spread_gov_bp": last_sp,
                "spread_gov_change_bp": sp_change,
                "avg_spread_gov_bp": round(sum(sp_gov) / len(sp_gov), 2) if sp_gov else None,
                "last_excess_spread_bp": sp_exc[-1] if sp_exc else None,
                "outlier_count": outlier_count,
            }
        )
    return summaries
