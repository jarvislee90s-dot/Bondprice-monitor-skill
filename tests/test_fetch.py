from __future__ import annotations

from datetime import date

from bondmon.fetch import fetch_history, fetch_history_bundle, fetch_snapshots
from bondmon.ingest import IngestBundle
from bondmon.models import BondRef
from bondmon.sources.api import ApiError
from bondmon.sources.mcp import McpError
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


class FakeMcpSpreads(FakeMcp):
    def __init__(self, fail_spread=False):
        self.fail_spread = fail_spread

    def valuation(self, codes, source, start, end):
        if source == 4:
            return [{"security_id": c, "valuation_date": "2026-12-17", "valuation_type": "推荐", "valuation_yield": 2.30, "valuation_net_price": 101.8} for c in codes]
        return super().valuation(codes, source, start, end)

    def yield_spread(self, codes, start, end):
        if self.fail_spread:
            raise McpError("spread timeout")
        return [{"bond_code": c, "spread_date": "2026-12-17", "bond_credit_spread_gov": 120.5, "bond_credit_spread_cdb": 110.2, "bond_excess_spread": 85.0} for c in codes]


def test_fetch_history_with_cfets_and_spreads(tmp_path):
    arch = SpotDealArchive(tmp_path)
    bonds = [BondRef("102480384.IB", "24格力MTN001")]
    rows, missing = fetch_history(
        FakeApi(), FakeMcpSpreads(), None, arch, bonds, date(2026, 12, 1), date(2026, 12, 17), ["cb", "cfets"], "recommend", False
    )
    assert missing == []
    assert rows[0]["cfets_yield"] == 2.30
    assert rows[0]["cfets_net_price"] == 101.8
    assert rows[0]["spread_gov_bp"] == 120.5
    assert rows[0]["spread_cdb_bp"] == 110.2
    assert rows[0]["excess_spread_bp"] == 85.0

    rows2, missing2 = fetch_history(
        FakeApi(), FakeMcpSpreads(fail_spread=True), None, arch, bonds, date(2026, 12, 1), date(2026, 12, 17), ["cb"], "recommend", False
    )
    assert len(rows2) == 1
    assert any(m.item == "spread" for m in missing2)


def test_fetch_history_with_ingest_bundle_preserves_details_and_marks_outliers(tmp_path):
    arch = SpotDealArchive(tmp_path)
    bonds = [BondRef("258315.SH", "25枣庄01")]
    bundle = IngestBundle(
        valuations=[{"security_id": "258315.SH", "valuation_date": "2026-12-17", "valuation_source": 1, "valuation_type": "推荐", "valuation_yield": 2.30, "valuation_net_price": 102.0}],
        trades=[
            {"security_id": "258315.SH", "sec_short_name": "25枣庄01", "trade_date": "2026-12-17", "source": 1, "net_price": 102.1, "closing_yte": 2.35, "closing_ytm": 4.90, "trading_num": 3, "tkn_trade_num": 2, "gvn_trade_num": 1, "trd_trade_num": 0},
            {"security_id": "258315.SH", "sec_short_name": "25枣庄01", "trade_date": "2026-12-17", "source": 4, "net_price": 95.0, "yield": 6.00, "trading_num": 1},
        ],
        spreads=[{"bond_code": "258315.SH", "spread_date": "2026-12-17", "bond_credit_spread_gov": 90.0, "bond_credit_spread_cdb": 80.0, "bond_excess_spread": 50.0}],
    )
    rows, details, missing = fetch_history_bundle(
        None, None, None, arch, bonds, date(2026, 12, 1), date(2026, 12, 17), ["cb"], "ytm", True, ingest=bundle
    )
    assert missing == []
    assert len(rows) == 1
    assert rows[0]["trade_source"] == "broker"
    assert rows[0]["trade_yield"] == 4.90  # ytm selects closing_ytm
    assert rows[0]["tkn_trade_num"] == 2
    assert rows[0]["spread_gov_bp"] == 90.0
    assert len(details) == 2
    assert details[1]["trade_source"] == "sse_fi" and details[1]["is_outlier"] is True


def test_fetch_snapshots_with_ingest_bundle(tmp_path):
    arch = SpotDealArchive(tmp_path)
    bonds = [BondRef("258315.SH", "25枣庄01")]
    bundle = IngestBundle(
        valuations=[{"security_id": "258315.SH", "valuation_date": "2026-12-17", "valuation_source": 1, "valuation_type": "推荐", "valuation_yield": 2.30, "valuation_net_price": 102.0}],
        realtime_quotes=[{"security_id": "258315.SH", "broker_trade_net_price": 95.0, "broker_trade_yield": 6.00, "tkn_trade_num": 1, "gvn_trade_num": 0}],
        spreads=[{"bond_code": "258315.SH", "spread_date": "2026-12-17", "bond_credit_spread_gov": 90.0, "bond_credit_spread_cdb": 80.0, "bond_excess_spread": 50.0}],
    )
    snaps, missing = fetch_snapshots(None, None, None, arch, bonds, ["cb"], "recommend", ingest=bundle)
    assert missing == []
    s = snaps["258315.SH"]
    assert s.values["cb_yield"] == 2.30
    assert s.values["trade_yield"] == 6.00
    assert s.values["spread_gov_bp"] == 90.0
    assert s.values["_is_outlier"] is True


def test_fetch_history_and_snapshots_with_quotes_and_bars(tmp_path):
    arch = SpotDealArchive(tmp_path)
    bonds = [BondRef("102585385.IB", "25大横琴MTN002")]
    bundle = IngestBundle(
        valuations=[{"security_id": "102585385.IB", "valuation_date": "2026-12-17", "valuation_source": 1, "valuation_type": "推荐", "valuation_yield": 5.27, "valuation_net_price": 96.97}],
        trades=[{"security_id": "102585385.IB", "trade_date": "2026-12-17", "source": 1, "net_price": 96.95, "closing_yte": 5.28, "bid_yield": 5.30, "ofr_yield": 5.22, "bid_quote_num": 6, "ofr_quote_num": 4}],
        realtime_quotes=[{"security_id": "102585385.IB", "source": 1, "best_bid_yield": 5.35, "best_ofr_yield": 5.20, "best_bid_net_price": 96.80, "best_ofr_net_price": 97.10, "best_bid_vol": 3000, "best_ofr_vol": 2000}],
        bars=[{"security_id": "102585385.IB", "trade_date": "2026-12-17", "source": 1, "open_yield": 5.20, "close_yield": 5.28, "high_yield": 5.32, "low_yield": 5.18}],
    )
    rows, _, missing = fetch_history_bundle(
        None, None, None, arch, bonds, date(2026, 12, 1), date(2026, 12, 18), ["cb"], "recommend", True, ingest=bundle
    )
    assert missing == []
    assert rows[0]["bid_yield"] == 5.30 and rows[0]["ofr_yield"] == 5.22
    assert rows[0]["open_yield"] == 5.20 and rows[0]["high_yield"] == 5.32

    snaps, _ = fetch_snapshots(None, None, None, arch, bonds, ["cb"], "recommend", ingest=bundle)
    s = snaps["102585385.IB"]
    assert s.values["best_bid_yield"] == 5.35 and s.values["best_ofr_yield"] == 5.20
    assert s.values["best_bid_net_price"] == 96.80 and s.values["best_ofr_net_price"] == 97.10
