"""Unified data fetching: DM valuation (API->MCP) + akshare public trade overlay."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from bondmon.coverage import trade_coverage
from bondmon.models import BondRef, MissingItem, Snapshot
from bondmon.sources.api import ApiError
from bondmon.sources.mcp import McpError
from bondmon.sources.public import PublicSourceError, SpotDealArchive
from bondmon.util import to_float

VALUATION_SOURCE_CODES = {"cb": 1, "cs": 2, "spider": 3, "cfets": 4}
VALUATION_BASIS_KEYWORDS = {"ytm": "到期", "yte": "行权", "recommend": "推荐"}


def _pick_val_row(rows: list[dict[str, Any]], basis: str) -> dict[str, Any] | None:
    if not rows:
        return None
    if basis == "recommend":
        for r in rows:
            if "推荐" in str(r.get("reliability") or "") or "推荐" in str(r.get("valuation_type") or ""):
                return r
        return rows[0]
    want = VALUATION_BASIS_KEYWORDS.get(basis, "推荐")
    for r in rows:
        if want in str(r.get("valuation_type") or ""):
            return r
    return rows[0]


def _fetch_valuations(
    api: Any, mcp: Any, codes: list[str], valuations: list[str], start: date, end: date
) -> tuple[dict[tuple[str, str, str], list[dict[str, Any]]], list[MissingItem]]:
    out: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
    missing: list[MissingItem] = []
    for v_name in valuations:
        v_code = VALUATION_SOURCE_CODES.get(v_name)
        if v_code is None:
            continue
        raw: list[dict[str, Any]] = []
        used = "api"
        if v_name == "cfets":
            used = "mcp"
            if mcp is not None:
                try:
                    raw = mcp.valuation(codes, v_code, start, end)
                except McpError as exc:
                    missing.extend(MissingItem(c, v_name, str(exc)) for c in codes)
        else:
            try:
                raw = api.valuation(codes, v_code, start, end)
            except ApiError:
                raw = []
            if not raw and mcp is not None:
                used = "mcp"
                try:
                    raw = mcp.valuation(codes, v_code, start, end)
                except McpError as exc:
                    missing.extend(MissingItem(c, v_name, str(exc)) for c in codes)
        for r in raw:
            sid = str(r.get("security_id") or "")
            dt = str(r.get("valuation_date") or "")[:10]
            if sid and dt:
                out.setdefault((sid, dt, v_name), []).append({**r, "_src": used})
    return out, missing


def fetch_history(
    api: Any,
    mcp: Any,
    public: Any,
    archive: SpotDealArchive,
    bonds: list[BondRef],
    start: date,
    end: date,
    valuations: list[str],
    basis: str = "recommend",
    trade_overlay: bool = True,
) -> tuple[list[dict[str, Any]], list[MissingItem]]:
    codes = [b.security_id for b in bonds]
    val_grouped, missing = _fetch_valuations(api, mcp, codes, valuations, start, end)

    trade_map: dict[tuple[str, str], dict[str, Any]] = {}
    if trade_overlay and public is not None:
        cov_cache: dict[str, str] = {}
        has_ib = False
        for b in bonds:
            cov = trade_coverage(b, public, cov_cache)
            if cov == "exchange_daily":
                try:
                    for tr in public.exchange_daily(b.security_id):
                        dt = tr["trade_date"][:10]
                        if start.isoformat() <= dt <= end.isoformat():
                            trade_map[(b.security_id, dt)] = {
                                "trade_net_price": tr.get("close"),
                                "trade_yield": None,
                                "trade_volume": tr.get("volume"),
                                "trade_source": "exchange_daily",
                            }
                except PublicSourceError as exc:
                    missing.append(MissingItem(b.security_id, "trade", str(exc)))
            elif cov == "interbank_spot":
                has_ib = True

        if has_ib:
            try:
                spot_rows = public.interbank_spot_deal()
                archive.save(date.today(), spot_rows)
            except PublicSourceError as exc:
                missing.append(MissingItem("INTERBANK", "spot_deal", str(exc)))
            by_name = {b.sec_short_name: b.security_id for b in bonds if b.sec_short_name}
            for ar in archive.load_range(start, end):
                sid = by_name.get(str(ar.get("sec_short_name") or ""))
                if sid:
                    trade_map[(sid, ar["trade_date"])] = {
                        "trade_net_price": ar.get("net_price"),
                        "trade_yield": ar.get("latest_yield"),
                        "trade_volume": ar.get("volume"),
                        "trade_source": "interbank_spot",
                    }

    all_keys = {(sid, dt) for (sid, dt, _) in val_grouped.keys()} | set(trade_map.keys())
    name_map = {b.security_id: b.sec_short_name for b in bonds}
    rows: list[dict[str, Any]] = []
    for sid, dt in sorted(all_keys):
        row: dict[str, Any] = {
            "security_id": sid,
            "sec_short_name": name_map.get(sid, ""),
            "trade_date": dt,
            "cb_yield": None,
            "cb_net_price": None,
            "cs_yield": None,
            "cs_net_price": None,
            "spider_yield": None,
            "spider_net_price": None,
            "trade_net_price": None,
            "trade_yield": None,
            "trade_volume": None,
            "trade_source": None,
            "dev_cb_bp": None,
            "source": "api",
            "data_time": dt,
        }
        srcs: set[str] = set()
        for v_name in ("cb", "cs", "spider"):
            cand = val_grouped.get((sid, dt, v_name))
            if cand:
                picked = _pick_val_row(cand, basis)
                if picked:
                    row[f"{v_name}_yield"] = to_float(picked.get("valuation_yield"))
                    row[f"{v_name}_net_price"] = to_float(picked.get("valuation_net_price"))
                    srcs.add(str(picked.get("_src") or "api"))
        tr = trade_map.get((sid, dt))
        if tr:
            row.update(tr)
            srcs.add("akshare")
        if row["trade_yield"] is not None and row["cb_yield"] is not None:
            row["dev_cb_bp"] = round((row["trade_yield"] - row["cb_yield"]) * 100, 4)
        row["source"] = ",".join(sorted(srcs)) or "api"
        rows.append(row)
    return rows, missing


def fetch_snapshots(
    api: Any,
    mcp: Any,
    public: Any,
    archive: SpotDealArchive,
    bonds: list[BondRef],
    valuations: list[str],
    basis: str = "recommend",
) -> tuple[dict[str, Snapshot], list[MissingItem]]:
    snaps: dict[str, Snapshot] = {
        b.security_id: Snapshot(b.security_id, b.sec_short_name, {}, {}, None) for b in bonds
    }
    codes = [b.security_id for b in bonds]
    end_d = date.today()
    start_d = end_d - timedelta(days=7)
    val_grouped, missing = _fetch_valuations(api, mcp, codes, valuations, start_d, end_d)

    latest_by_sid_v: dict[tuple[str, str], tuple[str, dict[str, Any]]] = {}
    for (sid, dt, v_name), cand in val_grouped.items():
        prev = latest_by_sid_v.get((sid, v_name))
        if prev is None or dt > prev[0]:
            picked = _pick_val_row(cand, basis)
            if picked:
                latest_by_sid_v[(sid, v_name)] = (dt, picked)

    for (sid, v_name), (dt, picked) in latest_by_sid_v.items():
        if sid in snaps:
            s = snaps[sid]
            s.values[f"{v_name}_yield"] = to_float(picked.get("valuation_yield"))
            s.values[f"{v_name}_net_price"] = to_float(picked.get("valuation_net_price"))
            s.source[v_name] = str(picked.get("_src") or "api")
            s.data_time = s.data_time or dt

    if public is not None:
        cov_cache: dict[str, str] = {}
        spot_by_name: dict[str, dict[str, Any]] | None = None
        for b in bonds:
            cov = trade_coverage(b, public, cov_cache)
            s = snaps[b.security_id]
            if cov == "interbank_spot":
                if spot_by_name is None:
                    try:
                        spot_rows = public.interbank_spot_deal()
                        archive.save(end_d, spot_rows)
                        spot_by_name = {r["sec_short_name"]: r for r in spot_rows}
                    except PublicSourceError as exc:
                        spot_by_name = {}
                        missing.append(MissingItem(b.security_id, "trade", str(exc)))
                hit = spot_by_name.get(b.sec_short_name)
                if hit:
                    s.values["trade_yield"] = hit.get("latest_yield")
                    s.values["trade_net_price"] = hit.get("net_price")
                    s.source["trade"] = "akshare"
                    s.data_time = s.data_time or end_d.isoformat()
            elif cov == "exchange_daily":
                try:
                    ex_rows = public.exchange_daily(b.security_id)
                    ex_rows.sort(key=lambda x: x["trade_date"])
                    last = ex_rows[-1]
                    s.values["trade_net_price"] = last.get("close")
                    s.source["trade"] = "akshare"
                    s.data_time = s.data_time or last["trade_date"]
                except PublicSourceError as exc:
                    missing.append(MissingItem(b.security_id, "trade", str(exc)))

    for s in snaps.values():
        ty = s.values.get("trade_yield")
        cby = s.values.get("cb_yield")
        s.values["dev_cb_bp"] = round((ty - cby) * 100, 4) if (ty is not None and cby is not None) else None

    return snaps, missing
