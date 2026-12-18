"""Stateless Streamable-HTTP MCP fallback client (flat arguments, multiline SSE, 429 breaker)."""
from __future__ import annotations

from datetime import date
import json
from typing import Any

import requests

from bondmon.config import Credentials
from bondmon.util import chunks, clean_records, date_windows

RATE_LIMIT_MARKERS = ("GW-000-4005", "额度已耗尽")


class McpError(Exception):
    """Base MCP fallback error."""


class McpRateLimited(McpError):
    """Raised on HTTP 429 or GW-000-4005; trips circuit breaker immediately."""


def _parse_mcp_body(body: str) -> Any:
    text = (body or "").strip()
    if not text:
        return None
    if "data:" in text:
        data_parts = [
            line[5:].lstrip()
            for line in text.splitlines()
            if line.startswith("data:")
        ]
        joined = "".join(data_parts).strip()
        if joined:
            try:
                return json.loads(joined)
            except ValueError:
                return json.loads(data_parts[-1])
    try:
        return json.loads(text)
    except ValueError:
        return None


def _expand_nested_rows(payload: Any) -> list[dict[str, Any]]:
    if payload is None:
        return []
    if isinstance(payload, dict):
        if "data" in payload and isinstance(payload["data"], (list, dict)):
            return _expand_nested_rows(payload["data"])
        if "list" in payload and isinstance(payload["list"], list):
            return _expand_nested_rows(payload["list"])
        return clean_records([payload])
    if isinstance(payload, list):
        out: list[dict[str, Any]] = []
        for item in payload:
            if isinstance(item, dict) and isinstance(item.get("list"), list):
                out.extend(x for x in item["list"] if isinstance(x, dict))
            elif isinstance(item, dict):
                out.append(item)
        return clean_records(out)
    return []


class McpClient:
    def __init__(
        self,
        creds: Credentials,
        session: Any = None,
        base_url: str = "https://gapi-ext.innodealing.com/dm-mcp-service/publicapi/mcp/v1",
        timeout: int = 90,
    ) -> None:
        self._creds = creds
        self._session = session or requests.Session()
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout
        self._req_id = 0
        self._tripped = False

    def call(
        self, service: str, tool: str, args: dict[str, Any], user_message: str
    ) -> list[dict[str, Any]]:
        if self._tripped:
            raise McpRateLimited("DM MCP 已触发限流熔断，禁止继续调用")
        self._req_id += 1
        url = f"{self._base_url}/{service.strip('/')}/"
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "x-app-key": self._creds.app_key,
            "x-app-secret": self._creds.app_secret,
        }
        payload = {
            "jsonrpc": "2.0",
            "id": self._req_id,
            "method": "tools/call",
            "params": {
                "name": tool,
                "arguments": {**args, "user_message": user_message},
            },
        }
        try:
            resp = self._session.post(url, json=payload, headers=headers, timeout=self._timeout)
        except requests.RequestException as exc:
            raise McpError(f"DM MCP {service}.{tool} 网络异常: {type(exc).__name__}") from exc

        resp.encoding = "utf-8"
        body_text = getattr(resp, "text", "") or ""
        status = getattr(resp, "status_code", 200)
        if status == 429 or any(m in body_text for m in RATE_LIMIT_MARKERS):
            self._tripped = True
            raise McpRateLimited(f"DM MCP {service}.{tool} 触发限流/额度熔断 (HTTP {status})")
        if status >= 400:
            raise McpError(f"DM MCP {service}.{tool} 返回 HTTP {status}")

        rpc = _parse_mcp_body(body_text)
        if not isinstance(rpc, dict):
            raise McpError(f"DM MCP {service}.{tool} 响应解析失败")
        if rpc.get("error"):
            err_s = json.dumps(rpc["error"], ensure_ascii=False)
            if any(m in err_s for m in RATE_LIMIT_MARKERS):
                self._tripped = True
                raise McpRateLimited("DM MCP 返回限流错误")
            raise McpError(f"DM MCP {service}.{tool} 错误: {err_s[:200]}")

        res = rpc.get("result") or {}
        if res.get("isError"):
            raise McpError(f"DM MCP {service}.{tool} 工具执行失败")

        structured = res.get("structuredContent")
        if isinstance(structured, dict) and "result" in structured:
            raw = structured["result"]
            if isinstance(raw, str):
                raw = json.loads(raw)
            return _expand_nested_rows(raw)

        content = res.get("content") or []
        if content and isinstance(content[0], dict):
            txt = content[0].get("text")
            if isinstance(txt, str):
                txt = json.loads(txt)
            return _expand_nested_rows(txt)
        return []

    def valuation(
        self, codes: list[str], source: int, start: date, end: date
    ) -> list[dict[str, Any]]:
        return self.call(
            "bond-market",
            "bond_valuation",
            {
                "security_id_list": codes,
                "valuation_source": source,
                "start_date": start.isoformat(),
                "end_date": end.isoformat(),
            },
            f"查询债券估值 {','.join(codes[:3])}",
        )

    def outstanding_bonds(self, issuer_full_name: str) -> list[dict[str, Any]]:
        return self.call(
            "bond-analysis",
            "bond_outstanding_bonds",
            {"issuer_full_name": issuer_full_name},
            f"查询发行人存续债 {issuer_full_name}",
        )

    def basic_info(self, codes: list[str]) -> list[dict[str, Any]]:
        return self.call(
            "bond-analysis",
            "bond_basic_info",
            {"security_id_list": codes},
            f"查询债券基础信息 {','.join(codes[:3])}",
        )

    def yield_spread(self, codes: list[str], start: date, end: date) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for batch in chunks(codes, 50):
            for ws, we in date_windows(start, end, 7):
                out.extend(
                    self.call(
                        "bond-market",
                        "bond_yield_spread_data",
                        {
                            "bond_code_list": batch,
                            "start_date": ws.isoformat(),
                            "end_date": we.isoformat(),
                        },
                        f"查询信用利差 {ws.isoformat()} 至 {we.isoformat()}",
                    )
                )
        return out
