from __future__ import annotations

from datetime import date
import json
import pytest

from bondmon.config import Credentials
from bondmon.sources.mcp import McpClient, McpRateLimited


class FakeResponse:
    def __init__(self, status_code: int, text: str):
        self.status_code = status_code
        self.text = text
        self.encoding = "utf-8"


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def post(self, url, json=None, headers=None, timeout=None):
        self.calls.append(json)
        return self.responses.pop(0)


def test_mcp_flat_arguments_and_multiline_sse_nested_list():
    inner = {"data": [{"list": [{"security_id": "258315.SH", "society_code": "91370400MA3QPALU9G"}]}], "output_mapping": {}}
    payload = {"jsonrpc": "2.0", "id": 1, "result": {"isError": False, "structuredContent": {"result": json.dumps(inner, ensure_ascii=False)}}}
    raw = json.dumps(payload, ensure_ascii=False)
    half = len(raw) // 2
    sse = f"event: message\r\ndata: {raw[:half]}\r\ndata: {raw[half:]}\r\n\r\n"

    sess = FakeSession([FakeResponse(200, sse)])
    client = McpClient(Credentials("k", "s", "env"), session=sess)
    rows = client.outstanding_bonds("鲁南发展投资控股(枣庄)集团有限公司")
    assert rows == [{"security_id": "258315.SH", "society_code": "91370400MA3QPALU9G"}]
    sent_args = sess.calls[0]["params"]["arguments"]
    assert "params" not in sent_args and "user_message" in sent_args


def test_mcp_429_circuit_breaker():
    sess = FakeSession([FakeResponse(429, "GW-000-4005 额度已耗尽"), FakeResponse(200, "{}")])
    client = McpClient(Credentials("k", "s", "env"), session=sess)
    with pytest.raises(McpRateLimited):
        client.valuation(["258315.SH"], 1, date(2026, 12, 1), date(2026, 12, 7))
    with pytest.raises(McpRateLimited):
        client.basic_info(["258315.SH"])
    assert len(sess.calls) == 1


def test_mcp_yield_spread_windows_and_mapping():
    def _resp(gov_val: float):
        inner = {
            "data": [{
                "bond_code": "102480384.IB",
                "bond_short_name": "24格力MTN001",
                "spread_date": "2026-12-10",
                "bond_credit_spread_gov": gov_val,
                "bond_credit_spread_cdb": 110.2,
                "bond_excess_spread": 85.0,
            }]
        }
        payload = {"jsonrpc": "2.0", "id": 1, "result": {"isError": False, "structuredContent": {"result": json.dumps(inner, ensure_ascii=False)}}}
        return FakeResponse(200, json.dumps(payload, ensure_ascii=False))

    sess = FakeSession([_resp(120.5), _resp(121.0), _resp(122.0)])
    client = McpClient(Credentials("k", "s", "env"), session=sess)
    rows = client.yield_spread(["102480384.IB"], date(2026, 12, 1), date(2026, 12, 17))
    assert len(sess.calls) == 3  # 17 days -> 3 windows (7+7+3)
    assert sess.calls[0]["params"]["name"] == "bond_yield_spread_data"
    args0 = sess.calls[0]["params"]["arguments"]
    assert args0["bond_code_list"] == ["102480384.IB"]
    assert args0["start_date"] == "2026-12-01" and args0["end_date"] == "2026-12-07"
    assert "user_message" in args0
    assert len(rows) == 3
    assert rows[0]["bond_credit_spread_gov"] == 120.5
    assert rows[0]["bond_credit_spread_cdb"] == 110.2
    assert rows[0]["bond_excess_spread"] == 85.0
