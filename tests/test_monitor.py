from __future__ import annotations

import pytest

from bondmon.models import Snapshot
from bondmon.monitor import (
    RuleError,
    StateStore,
    TRADE_METRICS,
    apply_dedup,
    evaluate,
    parse_rule,
    required_coverage,
    threshold_suspicious,
)


def test_parse_rule_coverage_and_suspicious():
    r1 = parse_rule("bond:102480384.IB trade_yield > 3.50")
    assert r1.metric in TRADE_METRICS
    assert required_coverage(r1.metric) == {"interbank_spot", "platform_mcp"}
    assert required_coverage("trade_net_price") == {"interbank_spot", "exchange_daily", "platform_mcp"}
    assert required_coverage("cb_yield") == {"interbank_spot", "exchange_daily", "none", "platform_mcp"}
    assert required_coverage("spread_gov_bp") == {"interbank_spot", "exchange_daily", "none", "platform_mcp"}

    r2 = parse_rule("bond:258315.SH cb_yield >= 240")
    assert threshold_suspicious(r2) is not None

    with pytest.raises(RuleError):
        parse_rule("bond:258315.SH bid_yield > 2.5")


def test_evaluate_missing_and_dedup_state_machine(tmp_path):
    r = parse_rule("bond:258315.SH cb_net_price < 100")
    snap_hit = {"258315.SH": Snapshot("258315.SH", "25枣庄01", {"cb_net_price": 99.5}, {"cb": "api"}, "2026-12-18")}
    snap_ok = {"258315.SH": Snapshot("258315.SH", "25枣庄01", {"cb_net_price": 100.5}, {"cb": "api"}, "2026-12-18")}
    snap_miss = {"258315.SH": Snapshot("258315.SH", "25枣庄01", {"cb_net_price": None}, {"cb": "api"}, "2026-12-18")}

    ev1 = evaluate([r], snap_hit, {})
    n1, st1 = apply_dedup(ev1, {}, dedup=True, now="14:20")
    assert n1[0]["notify_status"] == "first_trigger"

    n2, st2 = apply_dedup(ev1, st1, dedup=True, now="14:22")
    assert n2 == []

    ev_ok = evaluate([r], snap_ok, {})
    n3, st3 = apply_dedup(ev_ok, st2, dedup=True, now="14:25")
    assert n3[0]["notify_status"] == "recovered"

    ev_miss = evaluate([r], snap_miss, {})
    assert ev_miss[0]["status"] == "missing"
    n4, _ = apply_dedup(ev_miss, st3, dedup=True, now="14:30")
    assert n4[0]["notify_status"] == "missing"

    store = StateStore(tmp_path)
    store.save("鲁南净价监控", st3)
    assert store.load("鲁南净价监控") == st3


def test_spread_metrics_and_outlier_passthrough():
    for m in ("spread_gov_bp", "spread_cdb_bp", "excess_spread_bp"):
        r = parse_rule(f"bond:102480384.IB {m} > 200")
        assert threshold_suspicious(r) is None
    bad_spread = parse_rule("bond:102480384.IB spread_gov_bp > 6000")
    assert threshold_suspicious(bad_spread) is not None

    r_trade = parse_rule("bond:258315.SH trade_yield > 3.0")
    snap_out = {
        "258315.SH": Snapshot(
            "258315.SH",
            "25枣庄01",
            {"trade_yield": 6.5, "_is_outlier": True, "_outlier_note": "疑似离群成交（偏离中债估值 350.0 bp），建议逐笔核实"},  # type: ignore[dict-item]
            {"trade": "platform_mcp"},
            "2026-12-18",
        )
    }
    ev = evaluate([r_trade], snap_out, {})
    assert ev[0]["status"] == "triggered"
    assert ev[0]["is_outlier"] is True
    assert "350.0 bp" in ev[0]["outlier_note"]

    from bondmon.monitor import required_coverage
    for qm, val in (("best_bid_yield", 4.0), ("best_ofr_yield", 4.0), ("best_bid_net_price", 98.0), ("best_ofr_net_price", 98.0)):
        assert required_coverage(qm) == {"platform_mcp"}
        qr = parse_rule(f"bond:102585385.IB {qm} > {val}")
        assert threshold_suspicious(qr) is None
