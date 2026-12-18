from __future__ import annotations

import json

from bondmon.ingest import (
    TRADE_SOURCE_NAMES,
    load_ingest,
    mark_outliers,
    normalize_platform_trades,
)


def test_load_and_normalize_multi_source_trades_and_basis(tmp_path):
    payload = {
        "bonds": [{"security_id": "258315.SH", "sec_short_name": "25枣庄01"}],
        "trades": [
            {
                "security_id": "258315.SH",
                "sec_short_name": "25枣庄01",
                "trade_date": "2026-12-17",
                "source": 1,
                "net_price": 102.2,
                "yield": 2.34,
                "closing_yte": 2.34,
                "closing_ytm": 4.98,
                "trading_num": 3,
                "tkn_trade_num": 2,
                "gvn_trade_num": 1,
                "trd_trade_num": 0,
            },
            {
                "security_id": "258315.SH",
                "sec_short_name": "25枣庄01",
                "trade_date": "2026-12-17",
                "source": 2,
                "net_price": 102.1,
                "yield": 2.36,
                "closing_yte": 2.36,
                "closing_ytm": 5.01,
                "trading_num": 1,
                "tkn_trade_num": 99,
                "gvn_trade_num": 99,
                "trd_trade_num": 99,
            },
            {
                "security_id": "258315.SH",
                "sec_short_name": "25枣庄01",
                "trade_date": "2026-12-17",
                "source": 4,
                "net_price": 102.0,
                "yield": 2.40,
                "trading_num": 2,
            },
        ],
    }
    p = tmp_path / "ingest.json"
    p.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    bundle = load_ingest(p)
    assert len(bundle.bonds) == 1
    assert bundle.valuations == [] and bundle.spreads == []

    assert TRADE_SOURCE_NAMES[1] == "broker"
    assert TRADE_SOURCE_NAMES[2] == "cfets"
    assert TRADE_SOURCE_NAMES[3] == "sse"
    assert TRADE_SOURCE_NAMES[4] == "sse_fi"
    assert TRADE_SOURCE_NAMES[7] == "szse"

    ytm_rows = normalize_platform_trades(bundle.trades, basis="ytm")
    assert len(ytm_rows) == 3
    assert [r["trade_source"] for r in ytm_rows] == ["broker", "cfets", "sse_fi"]
    assert ytm_rows[0]["trade_yield"] == 4.98
    assert ytm_rows[0]["tkn_trade_num"] == 2
    assert ytm_rows[0]["gvn_trade_num"] == 1
    assert ytm_rows[0]["trd_trade_num"] == 0
    assert ytm_rows[1]["tkn_trade_num"] is None
    assert ytm_rows[1]["gvn_trade_num"] is None
    assert ytm_rows[1]["trd_trade_num"] is None
    assert ytm_rows[2]["tkn_trade_num"] is None

    yte_rows = normalize_platform_trades(bundle.trades, basis="yte")
    assert yte_rows[0]["trade_yield"] == 2.34
    rec_rows = normalize_platform_trades(bundle.trades, basis="recommend")
    assert rec_rows[0]["trade_yield"] == 2.34


def test_mark_outliers_flags_without_dropping():
    rows = [
        {"security_id": "258315.SH", "trade_yield": 2.35, "cb_yield": 2.30, "trade_net_price": 102.0, "cb_net_price": 102.1},
        {"security_id": "258315.SH", "trade_yield": 5.80, "cb_yield": 2.30, "trade_net_price": 102.0, "cb_net_price": 102.1},
        {"security_id": "258315.SH", "trade_yield": None, "cb_yield": None, "trade_net_price": 95.0, "cb_net_price": 102.1},
    ]
    out = mark_outliers(rows)
    assert len(out) == 3
    assert out[0]["is_outlier"] is False and out[0]["outlier_note"] == ""
    assert out[1]["is_outlier"] is True and "350.0 bp" in out[1]["outlier_note"]
    assert out[2]["is_outlier"] is True and "净价" in out[2]["outlier_note"]
