"""Platform MCP ingest JSON loader, multi-source trade normalization, and outlier flagging."""
from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path
from typing import Any

from bondmon.util import to_float

TRADE_SOURCE_NAMES: dict[int | str, str] = {
    1: "broker",
    2: "cfets",
    3: "sse",
    4: "sse_fi",
    7: "szse",
    "1": "broker",
    "2": "cfets",
    "3": "sse",
    "4": "sse_fi",
    "7": "szse",
}


@dataclass
class IngestBundle:
    bonds: list[dict[str, Any]] = field(default_factory=list)
    valuations: list[dict[str, Any]] = field(default_factory=list)
    trades: list[dict[str, Any]] = field(default_factory=list)
    realtime_quotes: list[dict[str, Any]] = field(default_factory=list)
    spreads: list[dict[str, Any]] = field(default_factory=list)
    bars: list[dict[str, Any]] = field(default_factory=list)


def load_ingest(path: Path) -> IngestBundle:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        return IngestBundle()
    return IngestBundle(
        bonds=list(raw.get("bonds") or []),
        valuations=list(raw.get("valuations") or []),
        trades=list(raw.get("trades") or []),
        realtime_quotes=list(raw.get("realtime_quotes") or []),
        spreads=list(raw.get("spreads") or []),
        bars=list(raw.get("bars") or []),
    )


def _pick_trade_yield(row: dict[str, Any], basis: str) -> float | None:
    if basis == "ytm":
        val = to_float(row.get("closing_ytm"))
        return val if val is not None else to_float(row.get("yield"))
    val = to_float(row.get("closing_yte"))
    return val if val is not None else to_float(row.get("yield"))


def normalize_platform_trades(
    trades: list[dict[str, Any]], basis: str = "recommend"
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for r in trades:
        sid = str(r.get("security_id") or r.get("bond_code") or "").strip()
        dt = str(r.get("trade_date") or "")[:10]
        raw_src = r.get("source") if r.get("source") is not None else r.get("data_source")
        src_name = TRADE_SOURCE_NAMES.get(raw_src, str(raw_src or "unknown"))
        net_p = to_float(r.get("net_price"))
        if net_p is None:
            net_p = to_float(r.get("closing_net_price"))
        is_broker = src_name == "broker"
        out.append({
            "security_id": sid,
            "sec_short_name": str(r.get("sec_short_name") or r.get("bond_short_name") or "").strip(),
            "trade_date": dt,
            "trade_source": src_name,
            "trade_net_price": net_p,
            "trade_yield": _pick_trade_yield(r, basis),
            "closing_yte": to_float(r.get("closing_yte")),
            "closing_ytm": to_float(r.get("closing_ytm")),
            "trading_num": to_float(r.get("trading_num")),
            "tkn_trade_num": to_float(r.get("tkn_trade_num")) if is_broker else None,
            "gvn_trade_num": to_float(r.get("gvn_trade_num")) if is_broker else None,
            "trd_trade_num": to_float(r.get("trd_trade_num")) if is_broker else None,
            "bid_yield": to_float(r.get("bid_yield") if r.get("bid_yield") is not None else r.get("best_bid_yield")),
            "ofr_yield": to_float(r.get("ofr_yield") if r.get("ofr_yield") is not None else r.get("best_ofr_yield")),
            "bid_net_price": to_float(r.get("bid_net_price") if r.get("bid_net_price") is not None else r.get("best_bid_net_price")),
            "ofr_net_price": to_float(r.get("ofr_net_price") if r.get("ofr_net_price") is not None else r.get("best_ofr_net_price")),
            "bid_quote_num": to_float(r.get("bid_quote_num") if r.get("bid_quote_num") is not None else r.get("bid_num")),
            "ofr_quote_num": to_float(r.get("ofr_quote_num") if r.get("ofr_quote_num") is not None else r.get("ofr_num")),
            "trade_volume": to_float(r.get("trading_vol") or r.get("volume") or r.get("trading_num")),
        })
    return out


def normalize_realtime_quotes(quotes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for r in quotes:
        sid = str(r.get("security_id") or r.get("bond_code") or "").strip()
        if not sid:
            continue
        raw_src = r.get("source") if r.get("source") is not None else r.get("data_source")
        src_name = TRADE_SOURCE_NAMES.get(raw_src, str(raw_src or "broker"))
        out.append({
            "security_id": sid,
            "sec_short_name": str(r.get("sec_short_name") or r.get("bond_short_name") or "").strip(),
            "trade_source": src_name,
            "quote_time": str(r.get("quote_time") or r.get("update_time") or r.get("trade_date") or "").strip(),
            "best_bid_yield": to_float(r.get("best_bid_yield") if r.get("best_bid_yield") is not None else (r.get("bid_yield") if r.get("bid_yield") is not None else r.get("broker_bid_yield"))),
            "best_ofr_yield": to_float(r.get("best_ofr_yield") if r.get("best_ofr_yield") is not None else (r.get("ofr_yield") if r.get("ofr_yield") is not None else r.get("broker_ofr_yield"))),
            "best_bid_net_price": to_float(r.get("best_bid_net_price") if r.get("best_bid_net_price") is not None else (r.get("bid_net_price") if r.get("bid_net_price") is not None else r.get("broker_bid_net_price"))),
            "best_ofr_net_price": to_float(r.get("best_ofr_net_price") if r.get("best_ofr_net_price") is not None else (r.get("ofr_net_price") if r.get("ofr_net_price") is not None else r.get("broker_ofr_net_price"))),
            "best_bid_vol": to_float(r.get("best_bid_vol") if r.get("best_bid_vol") is not None else (r.get("bid_vol") if r.get("bid_vol") is not None else r.get("bid_volume"))),
            "best_ofr_vol": to_float(r.get("best_ofr_vol") if r.get("best_ofr_vol") is not None else (r.get("ofr_vol") if r.get("ofr_vol") is not None else r.get("ofr_volume"))),
            "broker_trade_yield": to_float(r.get("broker_trade_yield")),
            "broker_trade_net_price": to_float(r.get("broker_trade_net_price")),
            "tkn_trade_num": to_float(r.get("tkn_trade_num")),
            "gvn_trade_num": to_float(r.get("gvn_trade_num")),
            "trd_trade_num": to_float(r.get("trd_trade_num")),
        })
    return out


def normalize_bars(bars: list[dict[str, Any]], basis: str = "recommend") -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for r in bars:
        sid = str(r.get("security_id") or r.get("bond_code") or "").strip()
        dt = str(r.get("trade_date") or r.get("bar_time") or r.get("date") or "")[:10]
        if not sid or not dt:
            continue
        raw_src = r.get("source") if r.get("source") is not None else r.get("data_source")
        src_name = TRADE_SOURCE_NAMES.get(raw_src, str(raw_src or "broker"))
        is_broker = src_name == "broker"
        out.append({
            "security_id": sid,
            "sec_short_name": str(r.get("sec_short_name") or r.get("bond_short_name") or "").strip(),
            "trade_date": dt,
            "trade_source": src_name,
            "open_yield": to_float(r.get("open_yield")),
            "close_yield": to_float(r.get("close_yield")),
            "high_yield": to_float(r.get("high_yield")),
            "low_yield": to_float(r.get("low_yield")),
            "open_net_price": to_float(r.get("open_net_price")),
            "close_net_price": to_float(r.get("close_net_price")),
            "high_net_price": to_float(r.get("high_net_price")),
            "low_net_price": to_float(r.get("low_net_price")),
            "trading_num": to_float(r.get("trading_num")),
            "tkn_trade_num": to_float(r.get("tkn_trade_num")) if is_broker else None,
            "gvn_trade_num": to_float(r.get("gvn_trade_num")) if is_broker else None,
            "trd_trade_num": to_float(r.get("trd_trade_num")) if is_broker else None,
        })
    return out


def mark_outliers(
    rows: list[dict[str, Any]],
    yield_bp_threshold: float = 300.0,
    price_threshold: float = 5.0,
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for r in rows:
        ty = to_float(r.get("trade_yield") if r.get("trade_yield") is not None else r.get("yield"))
        cby = to_float(r.get("cb_yield"))
        tp = to_float(r.get("trade_net_price") if r.get("trade_net_price") is not None else r.get("net_price"))
        cbp = to_float(r.get("cb_net_price"))

        dev_bp = (ty - cby) * 100.0 if (ty is not None and cby is not None) else None
        dev_p = (tp - cbp) if (tp is not None and cbp is not None) else None

        is_out = False
        note = ""
        if dev_bp is not None and abs(dev_bp) > yield_bp_threshold:
            is_out = True
            note = f"疑似离群成交（偏离中债估值 {round(dev_bp, 1)} bp），建议逐笔核实"
        elif dev_p is not None and abs(dev_p) > price_threshold:
            is_out = True
            note = f"疑似离群成交（净价偏离中债估值 {round(dev_p, 2)} 元），建议逐笔核实"

        out.append({**r, "is_outlier": is_out, "outlier_note": note})
    return out
