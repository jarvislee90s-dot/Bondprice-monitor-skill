"""Unified data fetching: DM valuation (API->MCP) + credit spreads + akshare/platform_mcp trade overlay."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from bondmon.coverage import trade_coverage
from bondmon.ingest import (
    IngestBundle,
    mark_outliers,
    normalize_bars,
    normalize_platform_trades,
    normalize_realtime_quotes,
)
from bondmon.models import BondRef, MissingItem, Snapshot
from bondmon.sources.api import ApiError
from bondmon.sources.mcp import McpError
from bondmon.sources.public import PublicSourceError, SpotDealArchive
from bondmon.util import to_float

VALUATION_SOURCE_CODES = {"cb": 1, "cs": 2, "spider": 3, "cfets": 4}
VALUATION_NAME_MAP = {
    1: "cb", "1": "cb", "中债": "cb",
    2: "cs", "2": "cs", "中证": "cs",
    3: "spider", "3": "spider", "上清所": "spider",
    4: "cfets", "4": "cfets", "CFETS": "cfets",
}
VALUATION_BASIS_KEYWORDS = {"ytm": "到期", "yte": "行权", "recommend": "推荐"}
TRADE_SOURCE_PRIORITY = {"broker": 5, "cfets": 4, "sse_fi": 3, "sse": 2, "szse": 1}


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
    api: Any,
    mcp: Any,
    codes: list[str],
    valuations: list[str],
    start: date,
    end: date,
    ingest: IngestBundle | None = None,
) -> tuple[dict[tuple[str, str, str], list[dict[str, Any]]], list[MissingItem]]:
    out: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
    missing: list[MissingItem] = []

    if ingest is not None and ingest.valuations:
        code_set = set(codes)
        want_v = set(valuations)
        for r in ingest.valuations:
            sid = str(r.get("security_id") or "")
            dt = str(r.get("valuation_date") or "")[:10]
            v_name = VALUATION_NAME_MAP.get(r.get("valuation_source"), "")
            if sid in code_set and dt and start.isoformat() <= dt <= end.isoformat() and (not want_v or v_name in want_v):
                out.setdefault((sid, dt, v_name), []).append({**r, "_src": "platform_mcp"})
        return out, missing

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
            if api is not None:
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


def _fetch_spreads(
    mcp: Any,
    codes: list[str],
    start: date,
    end: date,
    ingest: IngestBundle | None = None,
) -> tuple[dict[tuple[str, str], dict[str, Any]], list[MissingItem]]:
    out: dict[tuple[str, str], dict[str, Any]] = {}
    missing: list[MissingItem] = []
    raw: list[dict[str, Any]] = []
    src = "mcp"

    if ingest is not None and ingest.spreads:
        raw = ingest.spreads
        src = "platform_mcp"
    elif mcp is not None and hasattr(mcp, "yield_spread") and codes:
        try:
            raw = mcp.yield_spread(codes, start, end)
        except McpError as exc:
            missing.extend(MissingItem(c, "spread", str(exc)) for c in codes)
            return out, missing

    code_set = set(codes)
    for r in raw:
        sid = str(r.get("bond_code") or r.get("security_id") or "").strip()
        dt = str(r.get("spread_date") or r.get("date") or "")[:10]
        if sid in code_set and dt and start.isoformat() <= dt <= end.isoformat():
            out[(sid, dt)] = {
                "spread_gov_bp": to_float(r.get("bond_credit_spread_gov")),
                "spread_cdb_bp": to_float(r.get("bond_credit_spread_cdb")),
                "excess_spread_bp": to_float(r.get("bond_excess_spread")),
                "_src": src,
            }
    return out, missing


def fetch_history_bundle(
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
    ingest: IngestBundle | None = None,
    include_spreads: bool = True,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[MissingItem]]:
    codes = [b.security_id for b in bonds]
    val_grouped, missing = _fetch_valuations(api, mcp, codes, valuations, start, end, ingest=ingest)

    spread_map: dict[tuple[str, str], dict[str, Any]] = {}
    if include_spreads:
        spread_map, sp_missing = _fetch_spreads(mcp, codes, start, end, ingest=ingest)
        missing.extend(sp_missing)

    trade_map: dict[tuple[str, str], dict[str, Any]] = {}
    trade_details: list[dict[str, Any]] = []

    if trade_overlay and ingest is not None and ingest.trades:
        norm = normalize_platform_trades(ingest.trades, basis=basis)
        code_set = set(codes)
        filtered = [
            t for t in norm
            if t["security_id"] in code_set and start.isoformat() <= t["trade_date"] <= end.isoformat()
        ]
        # Attach cb_yield / cb_net_price so mark_outliers can evaluate deviation
        enriched_details: list[dict[str, Any]] = []
        for t in filtered:
            cb_cand = val_grouped.get((t["security_id"], t["trade_date"], "cb"))
            cb_p = _pick_val_row(cb_cand or [], basis)
            enriched_details.append({
                **t,
                "cb_yield": to_float(cb_p.get("valuation_yield")) if cb_p else None,
                "cb_net_price": to_float(cb_p.get("valuation_net_price")) if cb_p else None,
            })
        trade_details = mark_outliers(enriched_details)

        best_prio: dict[tuple[str, str], int] = {}
        for t in trade_details:
            key = (t["security_id"], t["trade_date"])
            prio = TRADE_SOURCE_PRIORITY.get(t["trade_source"], 0)
            if prio >= best_prio.get(key, -1):
                best_prio[key] = prio
                trade_map[key] = {
                    "trade_net_price": t.get("trade_net_price"),
                    "trade_yield": t.get("trade_yield"),
                    "trade_volume": t.get("trade_volume"),
                    "trade_source": t.get("trade_source"),
                    "trading_num": t.get("trading_num"),
                    "tkn_trade_num": t.get("tkn_trade_num"),
                    "gvn_trade_num": t.get("gvn_trade_num"),
                    "trd_trade_num": t.get("trd_trade_num"),
                    "bid_yield": t.get("bid_yield"),
                    "ofr_yield": t.get("ofr_yield"),
                    "bid_net_price": t.get("bid_net_price"),
                    "ofr_net_price": t.get("ofr_net_price"),
                    "bid_quote_num": t.get("bid_quote_num"),
                    "ofr_quote_num": t.get("ofr_quote_num"),
                    "_src": "platform_mcp",
                }
    if trade_overlay and ingest is not None and ingest.bars:
        bar_prio: dict[tuple[str, str], int] = {}
        for b in normalize_bars(ingest.bars, basis=basis):
            if b["security_id"] not in set(codes) or not (start.isoformat() <= b["trade_date"] <= end.isoformat()):
                continue
            key = (b["security_id"], b["trade_date"])
            prio = TRADE_SOURCE_PRIORITY.get(b["trade_source"], 0)
            if prio >= bar_prio.get(key, -1):
                bar_prio[key] = prio
                cur = trade_map.setdefault(key, {"_src": "platform_mcp"})
                for k in ("open_yield", "close_yield", "high_yield", "low_yield", "open_net_price", "close_net_price", "high_net_price", "low_net_price"):
                    cur[k] = b.get(k)
                if cur.get("trade_yield") is None and b.get("close_yield") is not None:
                    cur["trade_yield"] = b.get("close_yield")
                if cur.get("trade_net_price") is None and b.get("close_net_price") is not None:
                    cur["trade_net_price"] = b.get("close_net_price")
                if cur.get("trade_source") is None:
                    cur["trade_source"] = b.get("trade_source")
                for k in ("trading_num", "tkn_trade_num", "gvn_trade_num", "trd_trade_num"):
                    if cur.get(k) is None and b.get(k) is not None:
                        cur[k] = b.get(k)
    elif trade_overlay and public is not None:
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
                                "_src": "akshare",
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
                        "_src": "akshare",
                    }

    all_keys = {(sid, dt) for (sid, dt, _) in val_grouped.keys()} | set(trade_map.keys()) | set(spread_map.keys())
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
            "cfets_yield": None,
            "cfets_net_price": None,
            "spread_gov_bp": None,
            "spread_cdb_bp": None,
            "excess_spread_bp": None,
            "trade_net_price": None,
            "trade_yield": None,
            "trade_volume": None,
            "trade_source": None,
            "trading_num": None,
            "tkn_trade_num": None,
            "gvn_trade_num": None,
            "trd_trade_num": None,
            "bid_yield": None,
            "ofr_yield": None,
            "bid_net_price": None,
            "ofr_net_price": None,
            "bid_quote_num": None,
            "ofr_quote_num": None,
            "open_yield": None,
            "close_yield": None,
            "high_yield": None,
            "low_yield": None,
            "open_net_price": None,
            "close_net_price": None,
            "high_net_price": None,
            "low_net_price": None,
            "dev_cb_bp": None,
            "source": "api",
            "data_time": dt,
        }
        srcs: set[str] = set()
        for v_name in ("cb", "cs", "spider", "cfets"):
            cand = val_grouped.get((sid, dt, v_name))
            if cand:
                picked = _pick_val_row(cand, basis)
                if picked:
                    row[f"{v_name}_yield"] = to_float(picked.get("valuation_yield"))
                    row[f"{v_name}_net_price"] = to_float(picked.get("valuation_net_price"))
                    srcs.add(str(picked.get("_src") or "api"))
        sp = spread_map.get((sid, dt))
        if sp:
            row["spread_gov_bp"] = sp.get("spread_gov_bp")
            row["spread_cdb_bp"] = sp.get("spread_cdb_bp")
            row["excess_spread_bp"] = sp.get("excess_spread_bp")
            srcs.add(str(sp.get("_src") or "mcp"))
        tr = trade_map.get((sid, dt))
        if tr:
            tr_copy = dict(tr)
            tr_src = str(tr_copy.pop("_src", "akshare"))
            row.update(tr_copy)
            srcs.add(tr_src)
        if row["trade_yield"] is not None and row["cb_yield"] is not None:
            row["dev_cb_bp"] = round((row["trade_yield"] - row["cb_yield"]) * 100, 4)
        row["source"] = ",".join(sorted(srcs)) or "api"
        rows.append(row)

    rows = mark_outliers(rows)
    return rows, trade_details, missing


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
    ingest: IngestBundle | None = None,
    include_spreads: bool = True,
) -> tuple[list[dict[str, Any]], list[MissingItem]]:
    rows, _, missing = fetch_history_bundle(
        api, mcp, public, archive, bonds, start, end, valuations, basis, trade_overlay,
        ingest=ingest, include_spreads=include_spreads,
    )
    return rows, missing


def fetch_snapshots(
    api: Any,
    mcp: Any,
    public: Any,
    archive: SpotDealArchive,
    bonds: list[BondRef],
    valuations: list[str],
    basis: str = "recommend",
    ingest: IngestBundle | None = None,
    include_spreads: bool = True,
) -> tuple[dict[str, Snapshot], list[MissingItem]]:
    snaps: dict[str, Snapshot] = {
        b.security_id: Snapshot(b.security_id, b.sec_short_name, {}, {}, None) for b in bonds
    }
    codes = [b.security_id for b in bonds]
    end_d = date.today()
    start_d = end_d - timedelta(days=7)
    val_grouped, missing = _fetch_valuations(api, mcp, codes, valuations, start_d, end_d, ingest=ingest)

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

    if include_spreads:
        spread_map, sp_missing = _fetch_spreads(mcp, codes, start_d, end_d, ingest=ingest)
        missing.extend(sp_missing)
        latest_sp: dict[str, tuple[str, dict[str, Any]]] = {}
        for (sid, dt), sp in spread_map.items():
            prev = latest_sp.get(sid)
            if prev is None or dt > prev[0]:
                latest_sp[sid] = (dt, sp)
        for sid, (dt, sp) in latest_sp.items():
            if sid in snaps:
                s = snaps[sid]
                s.values["spread_gov_bp"] = sp.get("spread_gov_bp")
                s.values["spread_cdb_bp"] = sp.get("spread_cdb_bp")
                s.values["excess_spread_bp"] = sp.get("excess_spread_bp")
                s.source["spread"] = str(sp.get("_src") or "mcp")
                s.data_time = s.data_time or dt

    if ingest is not None and (ingest.realtime_quotes or ingest.trades):
        rt_by_sid = {q["security_id"]: q for q in normalize_realtime_quotes(ingest.realtime_quotes)}
        norm_tr = normalize_platform_trades(ingest.trades, basis=basis) if ingest.trades else []
        latest_tr: dict[str, dict[str, Any]] = {}
        for t in sorted(norm_tr, key=lambda x: (x["trade_date"], TRADE_SOURCE_PRIORITY.get(x["trade_source"], 0))):
            latest_tr[t["security_id"]] = t
        for sid, s in snaps.items():
            q = rt_by_sid.get(sid)
            if q:
                for qk in ("best_bid_yield", "best_ofr_yield", "best_bid_net_price", "best_ofr_net_price"):
                    if q.get(qk) is not None:
                        s.values[qk] = q[qk]
                if q.get("broker_trade_yield") is not None:
                    s.values["trade_yield"] = q["broker_trade_yield"]
                if q.get("broker_trade_net_price") is not None:
                    s.values["trade_net_price"] = q["broker_trade_net_price"]
                s.source["trade"] = "platform_mcp"
                s.data_time = s.data_time or q.get("quote_time") or end_d.isoformat()
            if sid in latest_tr:
                t = latest_tr[sid]
                if s.values.get("trade_yield") is None:
                    s.values["trade_yield"] = t.get("trade_yield")
                if s.values.get("trade_net_price") is None:
                    s.values["trade_net_price"] = t.get("trade_net_price")
                if s.values.get("best_bid_yield") is None and t.get("bid_yield") is not None:
                    s.values["best_bid_yield"] = t.get("bid_yield")
                if s.values.get("best_ofr_yield") is None and t.get("ofr_yield") is not None:
                    s.values["best_ofr_yield"] = t.get("ofr_yield")
                s.source["trade"] = "platform_mcp"
                s.data_time = s.data_time or t["trade_date"]
    elif public is not None:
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
        flagged = mark_outliers([{
            "trade_yield": ty,
            "cb_yield": cby,
            "trade_net_price": s.values.get("trade_net_price"),
            "cb_net_price": s.values.get("cb_net_price"),
        }])[0]
        s.values["_is_outlier"] = flagged["is_outlier"]  # type: ignore[assignment]
        s.values["_outlier_note"] = flagged["outlier_note"]  # type: ignore[assignment]

    return snaps, missing
