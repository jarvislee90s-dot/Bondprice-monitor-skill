from __future__ import annotations

from datetime import date

from bondmon.fetch import fetch_history, fetch_snapshots
from bondmon.models import BondRef
from bondmon.sources.api import ApiError
from bondmon.sources.public import PublicSourceError, SpotDealArchive


class FakeApi:
    def __init__(self, fail_val=False):
        self.fail_val = fail_val

    def valuation(self, codes, source, start, end):
        if self.fail_val:
            raise ApiError("403", kind="permission")
        return [
            {"security_id": c, "valuation_date": "2026-12-17", "valuation_type": "推荐", "valuation_yield": 2.20, "valuation_net_price": 102.40}
            for c in codes
        ]


class FakeMcp:
    def valuation(self, codes, source, start, end):
        return [
            {"security_id": c, "valuation_date": "2026-12-17", "valuation_type": "推荐", "valuation_yield": 2.21, "valuation_net_price": 102.39}
            for c in codes
        ]


class FakePublic:
    def exchange_daily(self, sid):
        if sid == "188000.SH":
            return [{"trade_date": "2026-12-17", "close": 100.5, "volume": 2000}]
        raise PublicSourceError("not covered", kind="not_covered")

    def interbank_spot_deal(self):
        return [{"sec_short_name": "24格力MTN001", "net_price": 100.1, "latest_yield": 3.50, "wavg_yield": 3.48, "volume": 5000}]


def test_fetch_history_merges_valuation_and_exchange_overlay(tmp_path):
    arch = SpotDealArchive(tmp_path)
    bonds = [BondRef("188000.SH", "测试公募")]
    rows, missing = fetch_history(
        FakeApi(), FakeMcp(), FakePublic(), arch, bonds, date(2026, 12, 1), date(2026, 12, 17), ["cb"], "recommend", True
    )
    assert missing == []
    r = rows[0]
    assert r["cb_yield"] == 2.20
    assert r["trade_net_price"] == 100.5 and r["trade_source"] == "exchange_daily"
    assert r["source"] == "api,akshare" or "api" in r["source"]


def test_fetch_snapshots_falls_back_to_mcp_and_archives_spot_deal(tmp_path):
    arch = SpotDealArchive(tmp_path)
    bonds = [BondRef("102480384.IB", "24格力MTN001")]
    snaps, missing = fetch_snapshots(
        FakeApi(fail_val=True), FakeMcp(), FakePublic(), arch, bonds, ["cb"], "recommend"
    )
    assert missing == []
    s = snaps["102480384.IB"]
    assert s.values["cb_yield"] == 2.21 and s.source["cb"] == "mcp"
    assert s.values["trade_yield"] == 3.50 and round(s.values["dev_cb_bp"], 2) == 129.0
    assert len(list(tmp_path.glob("*.json"))) == 1
