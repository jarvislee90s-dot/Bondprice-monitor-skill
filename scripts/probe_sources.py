"""Step 0 permission gate v2: probe DM API, DM MCP (flat args + SSE), and akshare."""
from __future__ import annotations

from datetime import date, timedelta
import json
from pathlib import Path

import akshare as ak
from dm_quant_api_client import DMQuantApiClient
import requests

from bondmon.config import load_credentials
from bondmon.util import clean_records

FIXTURES_DIR = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
MCP_BASE = "https://gapi-ext.innodealing.com/dm-mcp-service/publicapi/mcp/v1"


def _save_fixture(name: str, rows: list[dict]) -> None:
    FIXTURES_DIR.mkdir(parents=True, exist_ok=True)
    (FIXTURES_DIR / f"{name}.json").write_text(
        json.dumps(rows[:5], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _probe_mcp(creds, service: str, tool: str, args: dict) -> list[dict]:
    resp = requests.post(
        f"{MCP_BASE}/{service}/",
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": tool, "arguments": {**args, "user_message": f"probe {tool}"}},
        },
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "x-app-key": creds.app_key,
            "x-app-secret": creds.app_secret,
        },
        timeout=90,
    )
    resp.raise_for_status()
    resp.encoding = "utf-8"
    data_str = "".join(
        line[5:].lstrip() for line in resp.text.splitlines() if line.startswith("data:")
    )
    rpc = json.loads(data_str) if data_str else resp.json()
    res = rpc.get("result") or {}
    if res.get("isError"):
        raise RuntimeError(str(res.get("content")))
    raw = (res.get("structuredContent") or {}).get("result")
    if isinstance(raw, str):
        raw = json.loads(raw)
    rows = raw.get("data", []) if isinstance(raw, dict) else (raw or [])
    expanded: list[dict] = []
    for item in rows:
        if isinstance(item, dict) and isinstance(item.get("list"), list):
            expanded.extend(item["list"])
        elif isinstance(item, dict):
            expanded.append(item)
    return expanded


def main() -> int:
    creds = load_credentials()
    client = DMQuantApiClient(app_key=creds.app_key, app_secret=creds.app_secret, pythonic=True)
    today = date.today()
    start_7d = (today - timedelta(days=7)).isoformat()
    end_s = today.isoformat()

    dm_failed = False
    print(f"{'数据源':<24} | {'状态':<6} | {'行数':<5} | 字段")
    print("-" * 88)

    api_probes = [
        ("valuation", "/dm-quant-func-service/api/v1/bond/valuation/data",
         {"security_id_list": ["258315.SH", "102480384.IB"], "valuation_source": 1, "start_date": start_7d, "end_date": end_s}),
        ("outstanding_bonds", "/dm-quant-func-service/api/v1/bond/basic-info/outstanding-bonds",
         {"issuer_full_name": "鲁南发展投资控股(枣庄)集团有限公司"}),
        ("basic_info", "/dm-quant-func-service/api/v1/bond/basic-info/info",
         {"security_id_list": ["258315.SH", "102480384.IB"]}),
    ]
    for name, path, body in api_probes:
        try:
            rows = clean_records(client.post_data(body, api_path=path))
            _save_fixture(name, rows)
            cols = ", ".join(list(rows[0].keys())[:8]) if rows else ""
            print(f"{name:<24} | OK     | {len(rows):<5} | {cols}")
        except Exception as exc:
            dm_failed = True
            print(f"{name:<24} | FAIL   | 0     | {type(exc).__name__}: {exc}")

    for name, svc, tool, args in [
        ("mcp_valuation", "bond-market", "bond_valuation",
         {"security_id_list": ["258315.SH", "102480384.IB"], "valuation_source": 1, "start_date": start_7d, "end_date": end_s}),
        ("mcp_outstanding", "bond-analysis", "bond_outstanding_bonds",
         {"issuer_full_name": "鲁南发展投资控股(枣庄)集团有限公司"}),
        ("mcp_basic_info", "bond-analysis", "bond_basic_info",
         {"security_id_list": ["258315.SH", "102480384.IB"]}),
    ]:
        try:
            rows = _probe_mcp(creds, svc, tool, args)
            _save_fixture(name, rows)
            cols = ", ".join(list(rows[0].keys())[:8]) if rows else ""
            print(f"{name:<24} | OK     | {len(rows):<5} | {cols}")
        except Exception as exc:
            dm_failed = True
            print(f"{name:<24} | FAIL   | 0     | {type(exc).__name__}: {exc}")

    for name, fn in [
        ("ak_exchange_sh188000", lambda: clean_records(ak.bond_zh_hs_daily_sina(symbol="sh188000"))),
        ("ak_spot_deal", lambda: clean_records(ak.bond_spot_deal())),
    ]:
        try:
            rows = fn()
            _save_fixture(name, rows)
            cols = ", ".join(list(rows[0].keys())[:8]) if rows else ""
            print(f"{name:<24} | OK     | {len(rows):<5} | {cols}")
        except Exception as exc:
            print(f"{name:<24} | WARN   | 0     | {type(exc).__name__}: {exc}")

    return 1 if dm_failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
