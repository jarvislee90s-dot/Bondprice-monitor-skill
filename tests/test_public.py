from __future__ import annotations

from datetime import date
import pandas as pd
import pytest

from bondmon.sources.public import PublicSource, PublicSourceError, SpotDealArchive


class FakeAk:
    def bond_zh_hs_daily_sina(self, symbol: str):
        if symbol == "sh258315":
            raise KeyError("date")
        return pd.DataFrame([
            {"date": "2026-12-17", "open": 100.1, "high": 100.2, "low": 100.0, "close": 100.15, "volume": 5000}
        ])

    def bond_spot_deal(self):
        return pd.DataFrame([
            {"债券简称": "24格力MTN001", "成交净价": 99.85, "最新收益率": 4.12, "涨跌": 1.5, "加权收益率": 4.10, "交易量": 12000.0}
        ])


def test_exchange_daily_success_and_private_bond_not_covered():
    pub = PublicSource(ak_module=FakeAk())
    rows = pub.exchange_daily("188000.SH")
    assert rows[0]["trade_date"] == "2026-12-17" and rows[0]["close"] == 100.15

    with pytest.raises(PublicSourceError) as exc:
        pub.exchange_daily("258315.SH")
    assert exc.value.kind == "not_covered"


def test_interbank_spot_deal_and_archive_roundtrip(tmp_path):
    pub = PublicSource(ak_module=FakeAk())
    rows = pub.interbank_spot_deal()
    assert rows[0]["sec_short_name"] == "24格力MTN001" and rows[0]["latest_yield"] == 4.12

    arch = SpotDealArchive(tmp_path)
    arch.save(date(2026, 12, 18), rows)
    loaded = arch.load_range(date(2026, 12, 1), date(2026, 12, 18))
    assert len(loaded) == 1 and loaded[0]["trade_date"] == "2026-12-18"
