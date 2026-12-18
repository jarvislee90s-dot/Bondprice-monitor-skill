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
