from __future__ import annotations

import pytest

from bondmon.profiles import list_profiles, load_profile, save_profile, update_profile, validate_profile


def _sample_profile(name="鲁南净价监控", last="2026-12-18T14:10:00+08:00"):
    return {
        "name": name,
        "mode": "schedule",
        "created_at": "2026-12-18T14:00:00+08:00",
        "last_used_at": last,
        "targets": {"bonds": [{"security_id": "258315.SH", "sec_short_name": "25枣庄01"}], "issuers": []},
        "window": {"lookback": "3m", "start": None, "end": None},
        "valuations": ["cb", "cs"],
        "basis": "recommend",
        "trade_overlay": "on",
        "outputs": ["md"],
        "rules": ["bond:258315.SH cb_net_price < 100"],
        "dedup": "on",
        "quiet_mode": "line",
        "alert_chart": "on",
    }


def test_profile_save_load_list_and_update(tmp_path):
    save_profile(tmp_path, _sample_profile("模板A", "2026-12-18T10:00:00+08:00"))
    save_profile(tmp_path, _sample_profile("模板 B/1", "2026-12-18T15:00:00+08:00"))
    listed = list_profiles(tmp_path)
    assert [p["name"] for p in listed] == ["模板 B/1", "模板A"]

    loaded = load_profile(tmp_path, "模板 B/1")
    assert loaded["trade_overlay"] == "on"

    updated = update_profile(tmp_path, "模板A", {"dedup": "off"})
    assert updated["dedup"] == "off"


def test_validate_profile_missing_field_raises():
    bad = _sample_profile()
    del bad["trade_overlay"]
    with pytest.raises(ValueError):
        validate_profile(bad)
