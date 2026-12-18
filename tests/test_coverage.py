from __future__ import annotations

from bondmon.coverage import trade_coverage
from bondmon.models import BondRef
from bondmon.sources.public import PublicSourceError


class FakePublic:
    def exchange_daily(self, sid: str):
        if sid == "188000.SH":
            return [{"trade_date": "2026-12-17", "close": 100.1}]
        raise PublicSourceError("not covered", kind="not_covered")


def test_trade_coverage_levels_and_cache():
    cache: dict[str, str] = {}
    pub = FakePublic()
    assert trade_coverage(BondRef("102480384.IB", "24格力MTN001"), pub, cache) == "interbank_spot"
    assert trade_coverage(BondRef("188000.SH", "测试公募"), pub, cache) == "exchange_daily"
    assert trade_coverage(BondRef("258315.SH", "25枣庄01"), pub, cache) == "none"
    assert cache["258315.SH"] == "none"
    assert trade_coverage(BondRef("258315.SH", "25枣庄01"), None, source_mode="platform_mcp") == "platform_mcp"
