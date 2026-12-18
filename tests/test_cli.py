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


def test_cli_ingest_runs_without_local_credentials(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr("bondmon.cli.BASE_DIR", tmp_path)
    monkeypatch.delenv("INNO_APP_KEY", raising=False)
    monkeypatch.delenv("INNO_APP_SECRET", raising=False)

    ingest_data = {
        "bonds": [{"security_id": "258315.SH", "sec_short_name": "25枣庄01", "issuer_name": "鲁南发展"}],
        "valuations": [{"security_id": "258315.SH", "valuation_date": "2026-12-18", "valuation_source": 1, "valuation_type": "推荐", "valuation_yield": 2.30, "valuation_net_price": 102.0}],
        "trades": [{"security_id": "258315.SH", "sec_short_name": "25枣庄01", "trade_date": "2026-12-18", "source": 1, "net_price": 102.1, "closing_yte": 3.50, "trading_num": 2, "tkn_trade_num": 1, "gvn_trade_num": 1, "trd_trade_num": 0}],
        "spreads": [{"bond_code": "258315.SH", "spread_date": "2026-12-18", "bond_credit_spread_gov": 90.0, "bond_credit_spread_cdb": 80.0, "bond_excess_spread": 50.0}],
    }
    ingest_p = tmp_path / "ingest.json"
    ingest_p.write_text(json.dumps(ingest_data, ensure_ascii=False), encoding="utf-8")

    rc_pre = main(["precheck", "--bonds", "258315.SH", "--rules", "bond:258315.SH trade_yield > 3.0", "--ingest", str(ingest_p)])
    assert rc_pre == 0
    out_pre = json.loads(capsys.readouterr().out)
    assert out_pre["ok"] is True and out_pre["data_availability"][0]["coverage"] == "platform_mcp"

    rc_fetch = main(["fetch", "--bonds", "258315.SH", "--lookback", "1m", "--outputs", "csv,json,md,xlsx,html", "--ingest", str(ingest_p)])
    assert rc_fetch == 0
    out_fetch = json.loads(capsys.readouterr().out)
    assert len(out_fetch["files"]) == 5

    from bondmon.profiles import save_profile
    save_profile(tmp_path / "profiles", {
        "name": "云端模板", "mode": "schedule", "created_at": "t", "last_used_at": "t",
        "targets": {"bonds": [{"security_id": "258315.SH", "sec_short_name": "25枣庄01"}], "issuers": []},
        "window": {"lookback": "1m", "start": None, "end": None}, "valuations": ["cb"],
        "basis": "recommend", "trade_overlay": "on", "outputs": ["md"],
        "rules": ["bond:258315.SH trade_yield > 3.0"], "dedup": "on", "quiet_mode": "line", "alert_chart": "off",
    })
    rc_mon = main(["monitor", "--profile", "云端模板", "--ingest", str(ingest_p)])
    assert rc_mon == 0
    out_mon = json.loads(capsys.readouterr().out)
    assert out_mon["notify"][0]["notify_status"] == "first_trigger"


def test_cli_monitor_society_code_quiet_summary_and_alert_chart(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr("bondmon.cli.BASE_DIR", tmp_path)
    monkeypatch.setattr("bondmon.cli.load_credentials", lambda *a, **k: type("C", (), {"app_key": "k", "app_secret": "s", "origin": "env"})())
    monkeypatch.setattr("bondmon.cli.McpClient", lambda creds: object())
    monkeypatch.setattr("bondmon.cli.PublicSource", lambda: object())

    soc_calls = []

    class FakeApiSoc:
        def __init__(self, creds):
            pass

        def outstanding_bonds(self, issuer_full_name=None, society_code=None):
            soc_calls.append((issuer_full_name, society_code))
            return [{"security_id": "258315.SH", "sec_short_name": "25枣庄01", "issuer_name": "鲁南发展"}]

    monkeypatch.setattr("bondmon.cli.DmApi", FakeApiSoc)
    monkeypatch.setattr("bondmon.cli.fetch_snapshots", lambda *a, **k: ({"258315.SH": Snapshot("258315.SH", "25枣庄01", {"cb_yield": 2.2}, {"cb": "api"}, "2026-12-18")}, []))
    monkeypatch.setattr("bondmon.cli.fetch_history_bundle", lambda *a, **k: ([{"security_id": "258315.SH", "sec_short_name": "25枣庄01", "trade_date": "2026-12-18", "cb_yield": 2.2, "cb_net_price": 102.0}], [], []))

    from bondmon.profiles import save_profile
    save_profile(tmp_path / "profiles", {
        "name": "主体监控", "mode": "schedule", "created_at": "t", "last_used_at": "t",
        "targets": {"bonds": [], "issuers": [{"name": "鲁南发展", "society_code": "91370400MA3QPALU9G"}]},
        "window": {"lookback": "1m", "start": None, "end": None}, "valuations": ["cb"],
        "basis": "recommend", "trade_overlay": "off", "outputs": ["md"],
        "rules": ["issuer:鲁南发展 cb_yield > 3.0"], "dedup": "on", "quiet_mode": "line", "alert_chart": "off",
    })

    # Quiet summary mode when no trigger
    rc = main(["monitor", "--profile", "主体监控", "--quiet-mode", "summary"])
    assert rc == 0
    assert soc_calls[0] == (None, "91370400MA3QPALU9G")
    out1 = json.loads(capsys.readouterr().out)
    assert "258315.SH" in out1["markdown"] and "监控快照" in out1["markdown"]

    # Triggered + alert_chart=on + dedup=off override
    save_profile(tmp_path / "profiles", {
        "name": "主体触发", "mode": "schedule", "created_at": "t", "last_used_at": "t",
        "targets": {"bonds": [], "issuers": [{"name": "鲁南发展", "society_code": "91370400MA3QPALU9G"}]},
        "window": {"lookback": "1m", "start": None, "end": None}, "valuations": ["cb"],
        "basis": "recommend", "trade_overlay": "off", "outputs": ["md"],
        "rules": ["issuer:鲁南发展 cb_yield > 1.0"], "dedup": "on", "quiet_mode": "line", "alert_chart": "off",
    })
    rc2 = main(["monitor", "--profile", "主体触发", "--alert-chart", "on"])
    assert rc2 == 0
    out2 = json.loads(capsys.readouterr().out)
    assert out2.get("chart_path") and out2["chart_path"].endswith("alert_dashboard.html")

    # Second run with --dedup off still notifies
    rc3 = main(["monitor", "--profile", "主体触发", "--dedup", "off"])
    assert rc3 == 0
    out3 = json.loads(capsys.readouterr().out)
    assert len(out3["notify"]) == 1 and out3["notify"][0]["notify_status"] == "still_triggered"


def test_cli_monitor_writes_excel_and_files_from_profile_and_override(monkeypatch, tmp_path, capsys):
    import openpyxl
    from bondmon.profiles import save_profile

    monkeypatch.setattr("bondmon.cli.BASE_DIR", tmp_path)
    monkeypatch.delenv("INNO_APP_KEY", raising=False)
    monkeypatch.delenv("INNO_APP_SECRET", raising=False)

    ingest_data = {
        "bonds": [{"security_id": "258315.SH", "sec_short_name": "25枣庄01", "issuer_name": "鲁南发展"}],
        "valuations": [{"security_id": "258315.SH", "valuation_date": "2026-12-18", "valuation_source": 1, "valuation_type": "推荐", "valuation_yield": 2.30, "valuation_net_price": 102.0}],
        "trades": [
            {"security_id": "258315.SH", "sec_short_name": "25枣庄01", "trade_date": "2026-12-18", "source": 1, "net_price": 102.1, "closing_yte": 2.35, "trading_num": 2, "tkn_trade_num": 1, "gvn_trade_num": 1, "trd_trade_num": 0},
            {"security_id": "258315.SH", "sec_short_name": "25枣庄01", "trade_date": "2026-12-18", "source": 4, "net_price": 102.0, "closing_yte": 2.32, "trading_num": 1},
        ],
        "spreads": [{"bond_code": "258315.SH", "spread_date": "2026-12-18", "bond_credit_spread_gov": 90.0, "bond_credit_spread_cdb": 80.0, "bond_excess_spread": 50.0}],
    }
    ingest_p = tmp_path / "ingest.json"
    ingest_p.write_text(json.dumps(ingest_data, ensure_ascii=False), encoding="utf-8")

    save_profile(tmp_path / "profiles", {
        "name": "落盘模板", "mode": "schedule", "created_at": "t", "last_used_at": "t",
        "targets": {"bonds": [{"security_id": "258315.SH", "sec_short_name": "25枣庄01"}], "issuers": []},
        "window": {"lookback": "1m", "start": None, "end": None}, "valuations": ["cb"],
        "basis": "recommend", "trade_overlay": "on", "outputs": ["xlsx", "csv"],
        "rules": ["bond:258315.SH cb_yield > 3.0"], "dedup": "on", "quiet_mode": "line", "alert_chart": "off",
    })

    rc = main(["monitor", "--profile", "落盘模板", "--ingest", str(ingest_p)])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert len(out["files"]) == 2
    xlsx_path = next(p for p in out["files"] if p.endswith("workbook.xlsx"))
    wb = openpyxl.load_workbook(xlsx_path)
    assert wb.sheetnames == ["明细", "区间统计", "成交明细(分来源)"]
    assert "workbook.xlsx" in out["markdown"]

    rc2 = main(["monitor", "--profile", "落盘模板", "--ingest", str(ingest_p), "--outputs", "xlsx"])
    assert rc2 == 0
    out2 = json.loads(capsys.readouterr().out)
    assert len(out2["files"]) == 1 and out2["files"][0].endswith("workbook.xlsx")
