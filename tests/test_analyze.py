from __future__ import annotations

from bondmon.analyze import summarize


def test_summarize_computes_valuation_change_and_trade_totals():
    rows = [
        {"security_id": "258315.SH", "sec_short_name": "25枣庄01", "trade_date": "2026-12-01", "cb_yield": 2.20, "trade_volume": 1000, "dev_cb_bp": 2.0},
        {"security_id": "258315.SH", "sec_short_name": "25枣庄01", "trade_date": "2026-12-02", "cb_yield": 2.35, "trade_volume": 3000, "dev_cb_bp": 6.0},
    ]
    out = summarize(rows)
    assert len(out) == 1
    s = out[0]
    assert s["first_cb_yield"] == 2.20 and s["last_cb_yield"] == 2.35
    assert s["change_bp"] == 15.0
    assert s["min_cb_yield"] == 2.20 and s["max_cb_yield"] == 2.35
    assert s["total_volume"] == 4000.0 and s["trade_days"] == 2
    assert s["avg_dev_cb_bp"] == 4.0
