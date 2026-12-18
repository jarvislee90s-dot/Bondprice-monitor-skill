from __future__ import annotations

import json

from bondmon.cli import main
from bondmon.config import CredentialError
from bondmon.models import BondRef, Snapshot
from bondmon.resolve import Resolution


def test_cli_credential_error_returns_exit_3(monkeypatch, capsys):
    def boom(*args, **kwargs):
        raise CredentialError("missing creds")
    monkeypatch.setattr("bondmon.cli.load_credentials", boom)
    rc = main(["resolve", "--bonds", "258315.SH"])
    assert rc == 3
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is False


def test_cli_precheck_blocks_uncovered_trade_metric(monkeypatch, capsys):
    monkeypatch.setattr("bondmon.cli.load_credentials", lambda *a, **k: type("C", (), {"app_key": "k", "app_secret": "s", "origin": "env"})())
    monkeypatch.setattr("bondmon.cli.DmApi", lambda creds: object())
    monkeypatch.setattr("bondmon.cli.McpClient", lambda creds: object())
    monkeypatch.setattr("bondmon.cli.PublicSource", lambda: object())
    monkeypatch.setattr("bondmon.cli.resolve_targets", lambda *a, **k: Resolution([BondRef("258315.SH", "25枣庄01")], [], []))
    monkeypatch.setattr("bondmon.cli.trade_coverage", lambda b, p, c: "none")
    monkeypatch.setattr("bondmon.cli.fetch_snapshots", lambda *a, **k: ({"258315.SH": Snapshot("258315.SH", "25枣庄01", {"cb_yield": 2.2}, {"cb": "api"}, "2026-12-18")}, []))

    rc = main(["precheck", "--bonds", "258315.SH", "--rules", "bond:258315.SH trade_yield > 2.4"])
    assert rc == 2
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is False
    assert out["ambiguities"][0]["kind"] == "no_permission"
    assert out["data_availability"][0]["coverage"] == "none"


def test_cli_monitor_and_fetch_outputs(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr("bondmon.cli.BASE_DIR", tmp_path)
    monkeypatch.setattr("bondmon.cli.load_credentials", lambda *a, **k: type("C", (), {"app_key": "k", "app_secret": "s", "origin": "env"})())
    monkeypatch.setattr("bondmon.cli.DmApi", lambda creds: object())
    monkeypatch.setattr("bondmon.cli.McpClient", lambda creds: object())
    monkeypatch.setattr("bondmon.cli.PublicSource", lambda: object())

    from bondmon.profiles import save_profile
    save_profile(tmp_path / "profiles", {
        "name": "测试模板", "mode": "schedule", "created_at": "t", "last_used_at": "t",
        "targets": {"bonds": [{"security_id": "258315.SH", "sec_short_name": "25枣庄01"}], "issuers": []},
        "window": {"lookback": "3m", "start": None, "end": None}, "valuations": ["cb"],
        "basis": "recommend", "trade_overlay": "off", "outputs": ["md"],
        "rules": ["bond:258315.SH cb_yield > 3.0"], "dedup": "on", "quiet_mode": "line", "alert_chart": "off",
    })
    monkeypatch.setattr("bondmon.cli.fetch_snapshots", lambda *a, **k: ({"258315.SH": Snapshot("258315.SH", "25枣庄01", {"cb_yield": 2.2}, {"cb": "api"}, "2026-12-18")}, []))

    rc = main(["monitor", "--profile", "测试模板"])
    assert rc == 0
    assert "无触发" in json.loads(capsys.readouterr().out)["markdown"]

    monkeypatch.setattr("bondmon.cli.resolve_targets", lambda *a, **k: Resolution([BondRef("258315.SH", "25枣庄01")], [], []))
    monkeypatch.setattr("bondmon.cli.trade_coverage", lambda b, p, c: "none")
    monkeypatch.setattr("bondmon.cli.fetch_history", lambda *a, **k: ([{"security_id": "258315.SH", "sec_short_name": "25枣庄01", "trade_date": "2026-12-10", "cb_yield": 2.25, "cb_net_price": 102.3, "cs_yield": None, "spider_yield": None, "trade_net_price": None, "trade_yield": None, "trade_volume": None, "trade_source": None, "dev_cb_bp": None, "source": "api", "data_time": "2026-12-10"}], []))
    rc2 = main(["fetch", "--bonds", "258315.SH", "--lookback", "3m", "--outputs", "csv,json,md"])
    assert rc2 == 0
    assert len(json.loads(capsys.readouterr().out)["files"]) == 3
