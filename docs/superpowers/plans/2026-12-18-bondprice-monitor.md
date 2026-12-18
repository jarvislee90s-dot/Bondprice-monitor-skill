# Bondprice-monitor Implementation Plan (v2)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 从 `bond-observatory` 提炼“债券取数 + 价格成交量看板 + 阈值监控”为一个运行在 DM 云端的 Skill（`SKILL.md` + `bondmon` Python CLI），以 DM PythonAPI 估值为核心、DM 远程 MCP 为兜底、`akshare` 公开成交数据为补充，支持一次性分析与先消歧再布置的定时监控。

**Architecture:** 对话层（`SKILL.md`）负责自然语言意图识别、批量选项引导（`ask_question`）与参数映射；计算层（`bondmon` Python CLI）承担凭据加载、分批切窗、MCP 兜底、公开成交覆盖判定与快照归档、指标计算、规则判定、去重状态与多格式渲染。所有 CLI 输出为 UTF-8 JSON 至 `stdout`，退出码约定：`0` 成功、`2` 需用户确认（歧义或缺失）、`3` 凭据错误、`1` 其他错误；任何日志与异常信息严禁包含密钥。

**Tech Stack:** Python >= 3.10、`dm_quant_api_client`（whl）、`akshare>=1.20`、`pandas`、`requests`、`gmssl`、`python-dotenv`、`openpyxl`、`pytest`、ECharts 5（vendor 至 `bondmon/render/assets/echarts.min.js` 内联单文件 HTML，支持 `chart.getDataURL` 导出 PNG）。所有测试命令在仓库根目录 `E:\LLMproject\Github\Bondprice-monitor` 下通过 Windows PowerShell 执行。

---

### Task 1: 项目脚手架与依赖安装（已完成，需补装 `akshare`）

**Files:**
- Modify: `pyproject.toml`
- Modify: `requirements.txt`
- Existing: `bondmon/__init__.py`, `bondmon/__main__.py`, `tests/conftest.py`

- [x] **Step 1: 创建 `pyproject.toml` 与 `requirements.txt`**
- [x] **Step 2: 创建包入口与 pytest 基础配置**
- [x] **Step 3: 创建虚拟环境并安装基础依赖**
- [x] **Step 4: 提交脚手架**

- [ ] **Step 5: 在 `pyproject.toml` 与 `requirements.txt` 补充 `akshare>=1.20` 并安装**

在 `pyproject.toml` 的 `dependencies` 列表增加 `"akshare>=1.20.0",`，在 `requirements.txt` 增加一行 `akshare>=1.20.0`，然后运行：
```powershell
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -c "import akshare, dm_quant_api_client; print('deps_ok')"
```
Expected: 输出 `deps_ok`，退出码 0。

```powershell
git add pyproject.toml requirements.txt
git commit -m "chore: 补充 akshare 公开成交依赖"
```

---

### Task 2: 通用工具模块 (`bondmon/util.py`)（已完成）

**Files:**
- Existing: `bondmon/util.py`
- Test: `tests/test_util.py`

- [x] **Step 1: 写失败测试 `tests/test_util.py`**
- [x] **Step 2: 运行测试确认失败**
- [x] **Step 3: 实现 `bondmon/util.py`**
- [x] **Step 4: 运行测试确认通过并提交**

---

### Task 3: 凭据配置模块 (`bondmon/config.py`)（已完成）

**Files:**
- Existing: `bondmon/config.py`
- Test: `tests/test_config.py`

- [x] **Step 1: 写失败测试 `tests/test_config.py`**
- [x] **Step 2: 运行测试确认失败**
- [x] **Step 3: 实现 `bondmon/config.py`**
- [x] **Step 4: 运行测试确认通过并提交**

---

### Task 4: 闸门探测 v2 与夹具录制 (`scripts/probe_sources.py`)

> **闸门说明**：本 Task 不走 TDD，属于实测。**若任一 DM 核心接口或 MCP 工具失败，立即停止并汇报；`akshare` 失败仅记录警告，不阻塞。** 后续 Task 的字段映射以本 Task 录制的 `tests/fixtures/*.json` 为准。

**Files:**
- Create: `scripts/probe_sources.py`
- Create: `tests/fixtures/*.json`

- [ ] **Step 1: 创建 `scripts/probe_sources.py`**

```python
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
```

- [ ] **Step 2: 运行实测探测并检查夹具**

Run: `python scripts/probe_sources.py`
Expected: DM API 与 DM MCP 共 6 项全部 `OK`（退出码 0），`tests/fixtures/*.json` 写入成功；`ak_*` 为 `OK`（或记录 `WARN`）。

- [ ] **Step 3: 提交探测脚本与夹具**

```powershell
git add scripts/probe_sources.py tests/fixtures
git commit -m "chore: 闸门探测 v2 通过并录制夹具"
```

---

### Task 5: DM PythonAPI 封装 (`bondmon/sources/api.py`)

**Files:**
- Create: `bondmon/sources/__init__.py`
- Create: `bondmon/sources/api.py`
- Test: `tests/test_api.py`

- [ ] **Step 1: 写失败测试 `tests/test_api.py`**

```python
from __future__ import annotations

from datetime import date
import pytest

from bondmon.config import Credentials
from bondmon.sources.api import ApiError, BASIC_PATH, DmApi, OUTSTANDING_PATH, VALUATION_PATH


class FakeQuantClient:
    def __init__(self, responder=None):
        self.calls = []
        self.responder = responder or (lambda data, path: [])

    def post_data(self, data, api_path):
        self.calls.append((api_path, data))
        return self.responder(data, api_path)


def test_valuation_batches_by_200_and_windows_by_7_days():
    fake = FakeQuantClient(lambda d, p: [{"security_id": d["security_id_list"][0]}])
    api = DmApi(Credentials("k", "s", "env"), client=fake)
    codes = [f"B{i}.IB" for i in range(205)]
    rows = api.valuation(codes, 1, date(2026, 12, 1), date(2026, 12, 10))
    assert len(fake.calls) == 4  # 2 batches * 2 windows
    assert fake.calls[0][0] == VALUATION_PATH
    assert len(rows) == 4


def test_outstanding_bonds_expands_nested_list_and_pages():
    def responder(data, path):
        assert path == OUTSTANDING_PATH
        offset = data.get("offset", 0)
        if offset == 0:
            return [{"list": [{"security_id": f"B{i}.IB"} for i in range(200)], "max_offset": 200}]
        return [{"list": [{"security_id": "B200.IB"}], "max_offset": 201}]

    api = DmApi(Credentials("k", "s", "env"), client=FakeQuantClient(responder))
    rows = api.outstanding_bonds(issuer_full_name="测试主体")
    assert len(rows) == 201 and rows[-1]["security_id"] == "B200.IB"


def test_error_classification_no_subscription_and_permission():
    fake_sub = FakeQuantClient(lambda d, p: (_ for _ in ()).throw(RuntimeError("HTTP 429 GW-000-4006 无订阅套餐")))
    api = DmApi(Credentials("k", "s", "env"), client=fake_sub)
    with pytest.raises(ApiError) as exc:
        api.basic_info(codes=["258315.SH"])
    assert exc.value.kind == "no_subscription"
    assert BASIC_PATH in str(exc.value)

    fake_perm = FakeQuantClient(lambda d, p: (_ for _ in ()).throw(RuntimeError("HTTP 403 无权限")))
    api2 = DmApi(Credentials("k", "s", "env"), client=fake_perm)
    with pytest.raises(ApiError) as exc2:
        api2.basic_info(codes=["258315.SH"])
    assert exc2.value.kind == "permission"
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_api.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'bondmon.sources'`)

- [ ] **Step 3: 实现 `bondmon/sources/__init__.py` 与 `bondmon/sources/api.py`**

`bondmon/sources/__init__.py`：
```python
"""Data source clients (DM PythonAPI, DM MCP, akshare public)."""
```

`bondmon/sources/api.py`：
```python
"""DM PythonAPI wrapper: valuation (7d windows), outstanding_bonds (paged), basic_info."""
from __future__ import annotations

from datetime import date
import time
from typing import Any

import requests

from bondmon.config import Credentials
from bondmon.util import chunks, clean_records, date_windows

PREFIX = "/dm-quant-func-service/api/v1"
VALUATION_PATH = f"{PREFIX}/bond/valuation/data"
OUTSTANDING_PATH = f"{PREFIX}/bond/basic-info/outstanding-bonds"
BASIC_PATH = f"{PREFIX}/bond/basic-info/info"


class ApiError(Exception):
    def __init__(self, message: str, kind: str = "other") -> None:
        super().__init__(message)
        self.kind = kind


def _classify_error(exc: Exception) -> str:
    msg = str(exc)
    if "GW-000-4006" in msg or "无订阅套餐" in msg:
        return "no_subscription"
    if "403" in msg or "权限" in msg:
        return "permission"
    if "429" in msg or "限流" in msg:
        return "rate_limit"
    if isinstance(exc, (requests.ConnectionError, requests.Timeout, ConnectionError, TimeoutError)):
        return "network"
    return "other"


class DmApi:
    def __init__(self, creds: Credentials, client: Any = None) -> None:
        self._creds = creds
        if client is None:
            from dm_quant_api_client import DMQuantApiClient

            self._client = DMQuantApiClient(
                app_key=creds.app_key,
                app_secret=creds.app_secret,
                pythonic=True,
            )
        else:
            self._client = client

    def _post(self, data: dict[str, Any], path: str) -> list[dict[str, Any]]:
        last_exc: Exception | None = None
        for attempt in range(3):
            try:
                raw = self._client.post_data(data, api_path=path)
                return clean_records(raw)
            except Exception as exc:  # noqa: BLE001
                kind = _classify_error(exc)
                if kind in ("no_subscription", "permission", "rate_limit"):
                    raise ApiError(f"{path} 调用失败 ({kind})", kind=kind) from exc
                last_exc = exc
                if attempt < 2 and kind == "network":
                    time.sleep(0.2 * (attempt + 1))
                    continue
                raise ApiError(f"{path} 调用失败: {type(exc).__name__}", kind=kind) from exc
        raise ApiError(f"{path} 调用失败: {type(last_exc).__name__}", kind="other")

    def valuation(
        self, codes: list[str], source: int, start: date, end: date
    ) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for batch in chunks(codes, 200):
            for ws, we in date_windows(start, end, 7):
                out.extend(
                    self._post(
                        {
                            "security_id_list": batch,
                            "valuation_source": source,
                            "start_date": ws.isoformat(),
                            "end_date": we.isoformat(),
                        },
                        VALUATION_PATH,
                    )
                )
        return out

    def outstanding_bonds(
        self, issuer_full_name: str | None = None, society_code: str | None = None
    ) -> list[dict[str, Any]]:
        base: dict[str, Any] = {"limit": 200}
        if society_code:
            base["society_code"] = society_code
        elif issuer_full_name:
            base["issuer_full_name"] = issuer_full_name

        out: list[dict[str, Any]] = []
        offset = 0
        while True:
            rows = self._post({**base, "offset": offset}, OUTSTANDING_PATH)
            if not rows:
                break
            page_items: list[dict[str, Any]] = []
            for r in rows:
                nested = r.get("list")
                if isinstance(nested, list):
                    page_items.extend(x for x in nested if isinstance(x, dict))
                else:
                    page_items.append(r)
            out.extend(page_items)
            if len(page_items) < 200:
                break
            offset += len(page_items)
        return out

    def basic_info(
        self, codes: list[str] | None = None, short_names: list[str] | None = None
    ) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        if codes:
            for batch in chunks(codes, 200):
                out.extend(self._post({"security_id_list": batch}, BASIC_PATH))
        elif short_names:
            for batch in chunks(short_names, 200):
                out.extend(self._post({"sec_short_name_list": batch}, BASIC_PATH))
        return out
```

- [ ] **Step 4: 运行测试确认通过并提交**

Run: `python -m pytest tests/test_api.py -v`
Expected: 3 passed

```powershell
git add bondmon/sources/__init__.py bondmon/sources/api.py tests/test_api.py
git commit -m "feat: 实现 DM PythonAPI 估值与分页查询封装"
```

---

### Task 6: DM MCP 兜底客户端 (`bondmon/sources/mcp.py`)

**Files:**
- Create: `bondmon/sources/mcp.py`
- Test: `tests/test_mcp.py`

- [ ] **Step 1: 写失败测试 `tests/test_mcp.py`**

```python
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
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_mcp.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'bondmon.sources.mcp'`)

- [ ] **Step 3: 实现 `bondmon/sources/mcp.py`**

```python
"""Stateless Streamable-HTTP MCP fallback client (flat arguments, multiline SSE, 429 breaker)."""
from __future__ import annotations

from datetime import date
import json
from typing import Any

import requests

from bondmon.config import Credentials
from bondmon.util import clean_records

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
```

- [ ] **Step 4: 运行测试确认通过并提交**

Run: `python -m pytest tests/test_mcp.py -v`
Expected: 2 passed

```powershell
git add bondmon/sources/mcp.py tests/test_mcp.py
git commit -m "feat: 实现 DM MCP 平铺入参、SSE 拼接与熔断客户端"
```

---

### Task 7: 公开成交数据源与快照归档 (`bondmon/sources/public.py`)

**Files:**
- Create: `bondmon/sources/public.py`
- Test: `tests/test_public.py`

- [ ] **Step 1: 写失败测试 `tests/test_public.py`**

```python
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
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_public.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'bondmon.sources.public'`)

- [ ] **Step 3: 实现 `bondmon/sources/public.py`**

```python
"""Best-effort public trade data via akshare + local spot_deal daily archive."""
from __future__ import annotations

from datetime import date
import json
from pathlib import Path
from typing import Any

from bondmon.util import clean_records, to_float


class PublicSourceError(Exception):
    def __init__(self, message: str, kind: str = "upstream_error") -> None:
        super().__init__(message)
        self.kind = kind  # not_covered | upstream_error


def _to_sina_symbol(security_id: str) -> str | None:
    sid = security_id.strip().upper()
    if sid.endswith(".SH"):
        return "sh" + sid[:-3]
    if sid.endswith(".SZ"):
        return "sz" + sid[:-3]
    return None


class PublicSource:
    def __init__(self, ak_module: Any = None) -> None:
        self._ak = ak_module

    def _akshare(self) -> Any:
        if self._ak is None:
            import akshare as ak

            self._ak = ak
        return self._ak

    def exchange_daily(self, security_id: str) -> list[dict[str, Any]]:
        sym = _to_sina_symbol(security_id)
        if not sym:
            raise PublicSourceError(f"{security_id} 非沪深交易所债券", kind="not_covered")
        try:
            df = self._akshare().bond_zh_hs_daily_sina(symbol=sym)
        except KeyError as exc:
            raise PublicSourceError(f"{security_id} 在公开交易所日线无覆盖", kind="not_covered") from exc
        except Exception as exc:  # noqa: BLE001
            raise PublicSourceError(f"交易所日线拉取失败: {type(exc).__name__}", kind="upstream_error") from exc

        rows = clean_records(df)
        if not rows:
            raise PublicSourceError(f"{security_id} 交易所日线返回为空", kind="not_covered")
        return [
            {
                "trade_date": str(r.get("date") or ""),
                "open": to_float(r.get("open")),
                "high": to_float(r.get("high")),
                "low": to_float(r.get("low")),
                "close": to_float(r.get("close")),
                "volume": to_float(r.get("volume")),
            }
            for r in rows
        ]

    def interbank_spot_deal(self) -> list[dict[str, Any]]:
        try:
            df = self._akshare().bond_spot_deal()
        except Exception as exc:  # noqa: BLE001
            raise PublicSourceError(f"银行间现券快照拉取失败: {type(exc).__name__}", kind="upstream_error") from exc

        rows = clean_records(df)
        return [
            {
                "sec_short_name": str(r.get("债券简称") or "").strip(),
                "net_price": to_float(r.get("成交净价")),
                "latest_yield": to_float(r.get("最新收益率")),
                "change_bp": to_float(r.get("涨跌")),
                "wavg_yield": to_float(r.get("加权收益率")),
                "volume": to_float(r.get("交易量")),
            }
            for r in rows
            if str(r.get("债券简称") or "").strip()
        ]


class SpotDealArchive:
    def __init__(self, archive_dir: Path) -> None:
        self.dir = archive_dir

    def save(self, day: date, rows: list[dict[str, Any]]) -> Path:
        self.dir.mkdir(parents=True, exist_ok=True)
        path = self.dir / f"{day.isoformat()}.json"
        path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    def load_range(self, start: date, end: date) -> list[dict[str, Any]]:
        if not self.dir.is_dir():
            return []
        out: list[dict[str, Any]] = []
        for path in sorted(self.dir.glob("*.json")):
            try:
                d = date.fromisoformat(path.stem)
            except ValueError:
                continue
            if start <= d <= end:
                items = json.loads(path.read_text(encoding="utf-8"))
                for it in items:
                    out.append({**it, "trade_date": d.isoformat()})
        return out
```

- [ ] **Step 4: 运行测试确认通过并提交**

Run: `python -m pytest tests/test_public.py -v`
Expected: 2 passed

```powershell
git add bondmon/sources/public.py tests/test_public.py
git commit -m "feat: 实现 akshare 公开成交补充与 spot_deal 归档"
```

---

### Task 8: 数据模型与标的解析 (`bondmon/models.py`, `bondmon/resolve.py`)

**Files:**
- Create: `bondmon/models.py`
- Create: `bondmon/resolve.py`
- Test: `tests/test_resolve.py`

- [ ] **Step 1: 写失败测试 `tests/test_resolve.py`**

```python
from __future__ import annotations

from bondmon.resolve import resolve_targets
from bondmon.sources.api import ApiError


class FakeApi:
    def __init__(self, basic_rows=None, out_rows=None, fail_out=False):
        self.basic_rows = basic_rows or []
        self.out_rows = out_rows or []
        self.fail_out = fail_out

    def basic_info(self, codes=None, short_names=None):
        return self.basic_rows

    def outstanding_bonds(self, issuer_full_name=None, society_code=None):
        if self.fail_out:
            raise ApiError("forbidden", kind="permission")
        return self.out_rows


class FakeMcp:
    def __init__(self, out_rows=None, basic_rows=None):
        self.out_rows = out_rows or []
        self.basic_rows = basic_rows or []

    def outstanding_bonds(self, issuer_full_name):
        return self.out_rows

    def basic_info(self, codes):
        return self.basic_rows


def test_resolve_exact_code_and_short_name_ambiguity():
    api = FakeApi(basic_rows=[{"security_id": "258315.SH", "sec_short_name": "25枣庄01", "issuer_name": "鲁南发展"}])
    res = resolve_targets(api, FakeMcp(), bonds=["258315.SH"], issuers=[])
    assert len(res.bonds) == 1
    assert res.bonds[0].security_id == "258315.SH" and res.bonds[0].sec_short_name == "25枣庄01"

    api_multi = FakeApi(basic_rows=[
        {"security_id": "258315.SH", "sec_short_name": "25枣庄01"},
        {"security_id": "258316.SH", "sec_short_name": "25枣庄01"},
    ])
    res2 = resolve_targets(api_multi, FakeMcp(), bonds=["25枣庄01"], issuers=[])
    assert res2.ambiguities[0].kind == "multiple"


def test_resolve_issuer_mcp_fallback_and_not_found():
    api = FakeApi(fail_out=True)
    mcp = FakeMcp(out_rows=[
        {"security_id": "258315.SH", "sec_short_name": "25枣庄01", "issuer_name": "鲁南发展", "society_code": "91370400MA3QPALU9G"}
    ])
    res = resolve_targets(api, mcp, bonds=[], issuers=["鲁南发展"])
    assert len(res.issuers) == 1 and res.issuers[0].society_code == "91370400MA3QPALU9G"

    res_none = resolve_targets(FakeApi(), FakeMcp(), bonds=["999999.IB"], issuers=[])
    assert res_none.ambiguities[0].kind == "not_found"
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_resolve.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'bondmon.resolve'`)

- [ ] **Step 3: 实现 `bondmon/models.py` 与 `bondmon/resolve.py`**

`bondmon/models.py`：
```python
"""Core domain dataclasses."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class BondRef:
    security_id: str
    sec_short_name: str
    issuer_name: str | None = None


@dataclass(frozen=True)
class IssuerRef:
    name: str
    society_code: str
    bonds: list[BondRef] = field(default_factory=list)


@dataclass(frozen=True)
class Ambiguity:
    kind: str  # multiple | not_found | no_permission | no_data | suspicious_threshold
    input: str
    candidates: list[dict]
    message: str


@dataclass(frozen=True)
class MissingItem:
    security_id: str
    item: str
    reason: str


@dataclass
class Snapshot:
    security_id: str
    sec_short_name: str
    values: dict[str, float | None]
    source: dict[str, str]
    data_time: str | None = None
```

`bondmon/resolve.py`：
```python
"""Target resolution: bond codes/short names and issuers -> canonical references + ambiguities."""
from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Any

from bondmon.models import Ambiguity, BondRef, IssuerRef
from bondmon.sources.api import ApiError
from bondmon.sources.mcp import McpError

CODE_RE = re.compile(r"^[0-9A-Z]+\.(IB|SH|SZ|BJ)$", re.IGNORECASE)


@dataclass
class Resolution:
    bonds: list[BondRef] = field(default_factory=list)
    issuers: list[IssuerRef] = field(default_factory=list)
    ambiguities: list[Ambiguity] = field(default_factory=list)


def _to_bond_ref(row: dict[str, Any]) -> BondRef:
    return BondRef(
        security_id=str(row.get("security_id") or row.get("bond_code") or "").strip(),
        sec_short_name=str(row.get("sec_short_name") or row.get("bond_short_name") or "").strip(),
        issuer_name=(row.get("issuer_name") or row.get("issuer_full_name") or None),
    )


def resolve_targets(
    api: Any, mcp: Any, bonds: list[str], issuers: list[str]
) -> Resolution:
    res = Resolution()
    for raw in bonds:
        token = raw.strip()
        if not token:
            continue
        is_code = bool(CODE_RE.match(token))
        rows: list[dict[str, Any]] = []
        try:
            rows = api.basic_info(codes=[token.upper()]) if is_code else api.basic_info(short_names=[token])
        except ApiError:
            if is_code and mcp is not None:
                try:
                    rows = mcp.basic_info([token.upper()])
                except McpError:
                    rows = []
        refs = [_to_bond_ref(r) for r in rows if (r.get("security_id") or r.get("bond_code"))]
        unique = list({b.security_id: b for b in refs}.values())
        if not unique:
            res.ambiguities.append(Ambiguity("not_found", token, [], f"未找到债券标的：{token}"))
        elif len(unique) > 1:
            res.ambiguities.append(
                Ambiguity(
                    "multiple",
                    token,
                    [{"security_id": b.security_id, "sec_short_name": b.sec_short_name} for b in unique],
                    f"债券标的 {token} 匹配到 {len(unique)} 个候选",
                )
            )
        else:
            res.bonds.append(unique[0])

    for raw in issuers:
        token = raw.strip()
        if not token:
            continue
        rows = []
        try:
            rows = api.outstanding_bonds(issuer_full_name=token)
        except ApiError:
            rows = []
        if not rows and mcp is not None:
            try:
                rows = mcp.outstanding_bonds(token)
            except McpError:
                rows = []
        if not rows:
            res.ambiguities.append(Ambiguity("not_found", token, [], f"未找到发行人存续债：{token}"))
            continue
        by_soc: dict[str, list[dict[str, Any]]] = {}
        for r in rows:
            soc = str(r.get("society_code") or "").strip() or str(r.get("issuer_name") or token)
            by_soc.setdefault(soc, []).append(r)
        if len(by_soc) > 1:
            cands = [
                {"society_code": soc, "name": grp[0].get("issuer_name") or token}
                for soc, grp in by_soc.items()
            ]
            res.ambiguities.append(
                Ambiguity("multiple", token, cands, f"发行人 {token} 匹配到 {len(cands)} 个主体")
            )
        else:
            soc, grp = next(iter(by_soc.items()))
            name = str(grp[0].get("issuer_name") or token)
            bond_refs = [_to_bond_ref(r) for r in grp if (r.get("security_id") or r.get("bond_code"))]
            res.issuers.append(IssuerRef(name=name, society_code=soc, bonds=bond_refs))
    return res
```

- [ ] **Step 4: 运行测试确认通过并提交**

Run: `python -m pytest tests/test_resolve.py -v`
Expected: 2 passed

```powershell
git add bondmon/models.py bondmon/resolve.py tests/test_resolve.py
git commit -m "feat: 实现标的模型与解析（含 MCP 兜底）"
```

---

### Task 9: 成交覆盖等级判定 (`bondmon/coverage.py`)

**Files:**
- Create: `bondmon/coverage.py`
- Test: `tests/test_coverage.py`

- [ ] **Step 1: 写失败测试 `tests/test_coverage.py`**

```python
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
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_coverage.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'bondmon.coverage'`)

- [ ] **Step 3: 实现 `bondmon/coverage.py`**

```python
"""Determine public trade data coverage level per bond."""
from __future__ import annotations

from typing import Any

from bondmon.models import BondRef
from bondmon.sources.public import PublicSourceError


def trade_coverage(bond: BondRef, public: Any, cache: dict[str, str] | None = None) -> str:
    """Return 'interbank_spot', 'exchange_daily', or 'none'."""
    if cache is not None and bond.security_id in cache:
        return cache[bond.security_id]

    sid = bond.security_id.strip().upper()
    if sid.endswith(".IB"):
        level = "interbank_spot"
    elif sid.endswith((".SH", ".SZ")):
        try:
            rows = public.exchange_daily(sid)
            level = "exchange_daily" if rows else "none"
        except PublicSourceError:
            level = "none"
    else:
        level = "none"

    if cache is not None:
        cache[bond.security_id] = level
    return level
```

- [ ] **Step 4: 运行测试确认通过并提交**

Run: `python -m pytest tests/test_coverage.py -v`
Expected: 1 passed

```powershell
git add bondmon/coverage.py tests/test_coverage.py
git commit -m "feat: 实现公开成交覆盖等级判定"
```

---

### Task 10: 数据拉取与统一 Schema (`bondmon/fetch.py`)

**Files:**
- Create: `bondmon/fetch.py`
- Test: `tests/test_fetch.py`

- [ ] **Step 1: 写失败测试 `tests/test_fetch.py`**

```python
from __future__ import annotations

from datetime import date

from bondmon.fetch import fetch_history, fetch_snapshots
from bondmon.models import BondRef
from bondmon.sources.api import ApiError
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
    assert r["source"] == "api"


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
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_fetch.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'bondmon.fetch'`)

- [ ] **Step 3: 实现 `bondmon/fetch.py`**

> 注：若 Task 4 夹具中的 `valuation_type` 文案与 `VALUATION_BASIS_KEYWORDS` 不同，仅调整下方 `VALUATION_BASIS_KEYWORDS` 映射即可。

```python
"""Unified data fetching: DM valuation (API->MCP) + akshare public trade overlay."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from bondmon.coverage import trade_coverage
from bondmon.models import BondRef, MissingItem, Snapshot
from bondmon.sources.api import ApiError
from bondmon.sources.mcp import McpError
from bondmon.sources.public import PublicSourceError, SpotDealArchive
from bondmon.util import to_float

VALUATION_SOURCE_CODES = {"cb": 1, "cs": 2, "spider": 3, "cfets": 4}
VALUATION_BASIS_KEYWORDS = {"ytm": "到期", "yte": "行权", "recommend": "推荐"}


def _pick_val_row(rows: list[dict[str, Any]], basis: str) -> dict[str, Any] | None:
    if not rows:
        return None
    want = VALUATION_BASIS_KEYWORDS.get(basis, "推荐")
    for r in rows:
        if want in str(r.get("valuation_type") or ""):
            return r
    return rows[0]


def _fetch_valuations(
    api: Any, mcp: Any, codes: list[str], valuations: list[str], start: date, end: date
) -> tuple[dict[tuple[str, str, str], dict[str, Any]], list[MissingItem]]:
    out: dict[tuple[str, str, str], dict[str, Any]] = {}
    missing: list[MissingItem] = []
    for v_name in valuations:
        v_code = VALUATION_SOURCE_CODES.get(v_name)
        if v_code is None:
            continue
        raw: list[dict[str, Any]] = []
        used = "api"
        if v_name == "cfets":
            used = "mcp"
            if mcp is not None:
                try:
                    raw = mcp.valuation(codes, v_code, start, end)
                except McpError as exc:
                    missing.extend(MissingItem(c, v_name, str(exc)) for c in codes)
        else:
            try:
                raw = api.valuation(codes, v_code, start, end)
            except ApiError:
                raw = []
            if not raw and mcp is not None:
                used = "mcp"
                try:
                    raw = mcp.valuation(codes, v_code, start, end)
                except McpError as exc:
                    missing.extend(MissingItem(c, v_name, str(exc)) for c in codes)
        for r in raw:
            sid = str(r.get("security_id") or "")
            dt = str(r.get("valuation_date") or "")[:10]
            if sid and dt:
                out.setdefault((sid, dt, v_name), []).append({**r, "_src": used})  # type: ignore[arg-type]
    return out, missing


def fetch_history(
    api: Any,
    mcp: Any,
    public: Any,
    archive: SpotDealArchive,
    bonds: list[BondRef],
    start: date,
    end: date,
    valuations: list[str],
    basis: str = "recommend",
    trade_overlay: bool = True,
) -> tuple[list[dict[str, Any]], list[MissingItem]]:
    codes = [b.security_id for b in bonds]
    val_grouped, missing = _fetch_valuations(api, mcp, codes, valuations, start, end)

    trade_map: dict[tuple[str, str], dict[str, Any]] = {}
    if trade_overlay and public is not None:
        cov_cache: dict[str, str] = {}
        has_ib = False
        for b in bonds:
            cov = trade_coverage(b, public, cov_cache)
            if cov == "exchange_daily":
                try:
                    for tr in public.exchange_daily(b.security_id):
                        dt = tr["trade_date"][:10]
                        if start.isoformat() <= dt <= end.isoformat():
                            trade_map[(b.security_id, dt)] = {
                                "trade_net_price": tr.get("close"),
                                "trade_yield": None,
                                "trade_volume": tr.get("volume"),
                                "trade_source": "exchange_daily",
                            }
                except PublicSourceError as exc:
                    missing.append(MissingItem(b.security_id, "trade", str(exc)))
            elif cov == "interbank_spot":
                has_ib = True

        if has_ib:
            try:
                spot_rows = public.interbank_spot_deal()
                archive.save(date.today(), spot_rows)
            except PublicSourceError as exc:
                missing.append(MissingItem("INTERBANK", "spot_deal", str(exc)))
            by_name = {b.sec_short_name: b.security_id for b in bonds if b.sec_short_name}
            for ar in archive.load_range(start, end):
                sid = by_name.get(str(ar.get("sec_short_name") or ""))
                if sid:
                    trade_map[(sid, ar["trade_date"])] = {
                        "trade_net_price": ar.get("net_price"),
                        "trade_yield": ar.get("latest_yield"),
                        "trade_volume": ar.get("volume"),
                        "trade_source": "interbank_spot",
                    }

    all_keys = {(sid, dt) for (sid, dt, _) in val_grouped.keys()} | set(trade_map.keys())
    name_map = {b.security_id: b.sec_short_name for b in bonds}
    rows: list[dict[str, Any]] = []
    for sid, dt in sorted(all_keys):
        row: dict[str, Any] = {
            "security_id": sid,
            "sec_short_name": name_map.get(sid, ""),
            "trade_date": dt,
            "cb_yield": None,
            "cb_net_price": None,
            "cs_yield": None,
            "cs_net_price": None,
            "spider_yield": None,
            "spider_net_price": None,
            "trade_net_price": None,
            "trade_yield": None,
            "trade_volume": None,
            "trade_source": None,
            "dev_cb_bp": None,
            "source": "api",
            "data_time": dt,
        }
        srcs: set[str] = set()
        for v_name in ("cb", "cs", "spider"):
            cand = val_grouped.get((sid, dt, v_name))
            if cand:
                picked = _pick_val_row(cand, basis)
                if picked:
                    row[f"{v_name}_yield"] = to_float(picked.get("valuation_yield"))
                    row[f"{v_name}_net_price"] = to_float(picked.get("valuation_net_price"))
                    srcs.add(str(picked.get("_src") or "api"))
        tr = trade_map.get((sid, dt))
        if tr:
            row.update(tr)
            srcs.add("akshare")
        if row["trade_yield"] is not None and row["cb_yield"] is not None:
            row["dev_cb_bp"] = round((row["trade_yield"] - row["cb_yield"]) * 100, 4)
        row["source"] = ",".join(sorted(srcs)) or "api"
        rows.append(row)
    return rows, missing


def fetch_snapshots(
    api: Any,
    mcp: Any,
    public: Any,
    archive: SpotDealArchive,
    bonds: list[BondRef],
    valuations: list[str],
    basis: str = "recommend",
) -> tuple[dict[str, Snapshot], list[MissingItem]]:
    snaps: dict[str, Snapshot] = {
        b.security_id: Snapshot(b.security_id, b.sec_short_name, {}, {}, None) for b in bonds
    }
    codes = [b.security_id for b in bonds]
    end_d = date.today()
    start_d = end_d - timedelta(days=7)
    val_grouped, missing = _fetch_valuations(api, mcp, codes, valuations, start_d, end_d)

    latest_by_sid_v: dict[tuple[str, str], tuple[str, dict[str, Any]]] = {}
    for (sid, dt, v_name), cand in val_grouped.items():
        prev = latest_by_sid_v.get((sid, v_name))
        if prev is None or dt > prev[0]:
            picked = _pick_val_row(cand, basis)
            if picked:
                latest_by_sid_v[(sid, v_name)] = (dt, picked)

    for (sid, v_name), (dt, picked) in latest_by_sid_v.items():
        if sid in snaps:
            s = snaps[sid]
            s.values[f"{v_name}_yield"] = to_float(picked.get("valuation_yield"))
            s.values[f"{v_name}_net_price"] = to_float(picked.get("valuation_net_price"))
            s.source[v_name] = str(picked.get("_src") or "api")
            s.data_time = s.data_time or dt

    if public is not None:
        cov_cache: dict[str, str] = {}
        spot_by_name: dict[str, dict[str, Any]] | None = None
        for b in bonds:
            cov = trade_coverage(b, public, cov_cache)
            s = snaps[b.security_id]
            if cov == "interbank_spot":
                if spot_by_name is None:
                    try:
                        spot_rows = public.interbank_spot_deal()
                        archive.save(end_d, spot_rows)
                        spot_by_name = {r["sec_short_name"]: r for r in spot_rows}
                    except PublicSourceError as exc:
                        spot_by_name = {}
                        missing.append(MissingItem(b.security_id, "trade", str(exc)))
                hit = spot_by_name.get(b.sec_short_name)
                if hit:
                    s.values["trade_yield"] = hit.get("latest_yield")
                    s.values["trade_net_price"] = hit.get("net_price")
                    s.source["trade"] = "akshare"
                    s.data_time = s.data_time or end_d.isoformat()
            elif cov == "exchange_daily":
                try:
                    ex_rows = public.exchange_daily(b.security_id)
                    ex_rows.sort(key=lambda x: x["trade_date"])
                    last = ex_rows[-1]
                    s.values["trade_net_price"] = last.get("close")
                    s.source["trade"] = "akshare"
                    s.data_time = s.data_time or last["trade_date"]
                except PublicSourceError as exc:
                    missing.append(MissingItem(b.security_id, "trade", str(exc)))

    for s in snaps.values():
        ty = s.values.get("trade_yield")
        cby = s.values.get("cb_yield")
        s.values["dev_cb_bp"] = round((ty - cby) * 100, 4) if (ty is not None and cby is not None) else None

    return snaps, missing
```

- [ ] **Step 4: 运行测试确认通过并提交**

Run: `python -m pytest tests/test_fetch.py -v`
Expected: 2 passed

```powershell
git add bondmon/fetch.py tests/test_fetch.py
git commit -m "feat: 实现估值主线与公开成交补充统一取数层"
```

---

### Task 11: 区间分析模块 (`bondmon/analyze.py`)

**Files:**
- Create: `bondmon/analyze.py`
- Test: `tests/test_analyze.py`

- [ ] **Step 1: 写失败测试 `tests/test_analyze.py`**

```python
from __future__ import annotations

from bondmon.analyze import summarize


def test_summarize_computes_valuation_change_and_trade_totals():
    rows = [
        {"security_id": "258315.SH", "sec_short_name": "25枣庄01", "trade_date": "2026-12-01", "cb_yield": 2.20, "trade_volume": 1000, "dev_cb_bp": 2.0},
        {"security_id": "258315.SH", "sec_short_name": "25枣庄01", "trade_date": "2026-12-02", "cb_yield": 2.35, "trade_volume": 3000, "dev_cb_bp": 6.0},
    ]
    out = summarize(rows)
    assert len(out) == 1
    s = out[0]
    assert s["first_cb_yield"] == 2.20 and s["last_cb_yield"] == 2.35
    assert s["change_bp"] == 15.0
    assert s["min_cb_yield"] == 2.20 and s["max_cb_yield"] == 2.35
    assert s["total_volume"] == 4000.0 and s["trade_days"] == 2
    assert s["avg_dev_cb_bp"] == 4.0
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_analyze.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'bondmon.analyze'`)

- [ ] **Step 3: 实现 `bondmon/analyze.py`**

```python
"""Interval statistics for valuation curves and public trade overlay."""
from __future__ import annotations

from typing import Any


def summarize(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        sid = str(r.get("security_id") or "")
        if sid:
            grouped.setdefault(sid, []).append(r)

    summaries: list[dict[str, Any]] = []
    for sid, grp in grouped.items():
        grp_sorted = sorted(grp, key=lambda x: str(x.get("trade_date") or ""))
        cb_vals = [r["cb_yield"] for r in grp_sorted if r.get("cb_yield") is not None]
        devs = [r["dev_cb_bp"] for r in grp_sorted if r.get("dev_cb_bp") is not None]
        vols = [r["trade_volume"] for r in grp_sorted if r.get("trade_volume") is not None]
        trade_days = len({r.get("trade_date") for r in grp_sorted if r.get("trade_source")})
        first_y = cb_vals[0] if cb_vals else None
        last_y = cb_vals[-1] if cb_vals else None
        change_bp = round((last_y - first_y) * 100, 2) if (first_y is not None and last_y is not None) else None
        summaries.append(
            {
                "security_id": sid,
                "sec_short_name": grp_sorted[-1].get("sec_short_name"),
                "first_cb_yield": first_y,
                "last_cb_yield": last_y,
                "change_bp": change_bp,
                "min_cb_yield": min(cb_vals) if cb_vals else None,
                "max_cb_yield": max(cb_vals) if cb_vals else None,
                "total_volume": round(sum(vols), 4) if vols else 0.0,
                "trade_days": trade_days,
                "avg_dev_cb_bp": round(sum(devs) / len(devs), 2) if devs else None,
            }
        )
    return summaries
```

- [ ] **Step 4: 运行测试确认通过并提交**

Run: `python -m pytest tests/test_analyze.py -v`
Expected: 1 passed

```powershell
git add bondmon/analyze.py tests/test_analyze.py
git commit -m "feat: 实现估值与成交区间统计模块"
```

---

### Task 12: 监控规则引擎与去重状态机 (`bondmon/monitor.py`)

**Files:**
- Create: `bondmon/monitor.py`
- Test: `tests/test_monitor.py`

- [ ] **Step 1: 写失败测试 `tests/test_monitor.py`**

```python
from __future__ import annotations

import pytest

from bondmon.models import Snapshot
from bondmon.monitor import (
    RuleError,
    StateStore,
    TRADE_METRICS,
    apply_dedup,
    evaluate,
    parse_rule,
    required_coverage,
    threshold_suspicious,
)


def test_parse_rule_coverage_and_suspicious():
    r1 = parse_rule("bond:102480384.IB trade_yield > 3.50")
    assert r1.metric in TRADE_METRICS
    assert required_coverage(r1.metric) == {"interbank_spot"}
    assert required_coverage("trade_net_price") == {"interbank_spot", "exchange_daily"}
    assert required_coverage("cb_yield") == {"interbank_spot", "exchange_daily", "none"}

    r2 = parse_rule("bond:258315.SH cb_yield >= 240")
    assert threshold_suspicious(r2) is not None

    with pytest.raises(RuleError):
        parse_rule("bond:258315.SH bid_yield > 2.5")


def test_evaluate_missing_and_dedup_state_machine(tmp_path):
    r = parse_rule("bond:258315.SH cb_net_price < 100")
    snap_hit = {"258315.SH": Snapshot("258315.SH", "25枣庄01", {"cb_net_price": 99.5}, {"cb": "api"}, "2026-12-18")}
    snap_ok = {"258315.SH": Snapshot("258315.SH", "25枣庄01", {"cb_net_price": 100.5}, {"cb": "api"}, "2026-12-18")}
    snap_miss = {"258315.SH": Snapshot("258315.SH", "25枣庄01", {"cb_net_price": None}, {"cb": "api"}, "2026-12-18")}

    ev1 = evaluate([r], snap_hit, {})
    n1, st1 = apply_dedup(ev1, {}, dedup=True, now="14:20")
    assert n1[0]["notify_status"] == "first_trigger"

    n2, st2 = apply_dedup(ev1, st1, dedup=True, now="14:22")
    assert n2 == []

    ev_ok = evaluate([r], snap_ok, {})
    n3, st3 = apply_dedup(ev_ok, st2, dedup=True, now="14:25")
    assert n3[0]["notify_status"] == "recovered"

    ev_miss = evaluate([r], snap_miss, {})
    assert ev_miss[0]["status"] == "missing"
    n4, _ = apply_dedup(ev_miss, st3, dedup=True, now="14:30")
    assert n4[0]["notify_status"] == "missing"

    store = StateStore(tmp_path)
    store.save("鲁南净价监控", st3)
    assert store.load("鲁南净价监控") == st3
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_monitor.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'bondmon.monitor'`)

- [ ] **Step 3: 实现 `bondmon/monitor.py`**

```python
"""Monitoring rule parser, coverage requirement, evaluator, and dedup state machine."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
from typing import Any

from bondmon.models import Snapshot

YIELD_METRICS = {"cb_yield", "cs_yield", "spider_yield", "trade_yield"}
PRICE_METRICS = {"cb_net_price", "cs_net_price", "spider_net_price", "trade_net_price"}
TRADE_METRICS = {"trade_yield", "trade_net_price", "dev_cb_bp"}
METRICS = YIELD_METRICS | PRICE_METRICS | {"dev_cb_bp"}
OPS = {
    ">": lambda a, b: a > b,
    ">=": lambda a, b: a >= b,
    "<": lambda a, b: a < b,
    "<=": lambda a, b: a <= b,
}
RULE_RE = re.compile(r"^(bond|issuer):(.+?)\s+([a-z_]+)\s*(>=|<=|>|<)\s*(-?\d+(?:\.\d+)?)$")


class RuleError(ValueError):
    """Raised when a monitoring rule cannot be parsed."""


@dataclass(frozen=True)
class Rule:
    rule_id: str
    target_kind: str
    target: str
    metric: str
    op: str
    threshold: float


def required_coverage(metric: str) -> set[str]:
    if metric in ("trade_yield", "dev_cb_bp"):
        return {"interbank_spot"}
    if metric == "trade_net_price":
        return {"interbank_spot", "exchange_daily"}
    return {"interbank_spot", "exchange_daily", "none"}


def parse_rule(text: str) -> Rule:
    m = RULE_RE.match((text or "").strip())
    if not m:
        raise RuleError(f"规则格式无效：{text}")
    kind, target, metric, op, val = m.groups()
    if metric not in METRICS:
        raise RuleError(f"不支持的监控指标：{metric}")
    canon = f"{kind}:{target.strip()} {metric} {op} {float(val)}"
    rid = hashlib.sha1(canon.encode("utf-8")).hexdigest()[:10]
    return Rule(rid, kind, target.strip(), metric, op, float(val))


def threshold_suspicious(rule: Rule) -> str | None:
    if rule.metric in YIELD_METRICS and (rule.threshold <= 0 or rule.threshold > 30):
        return f"收益率阈值 {rule.threshold}% 超出常规区间 (0, 30]"
    if rule.metric in PRICE_METRICS and (rule.threshold < 30 or rule.threshold > 200):
        return f"净价阈值 {rule.threshold} 元超出常规区间 [30, 200]"
    return None


def evaluate(
    rules: list[Rule],
    snapshots: dict[str, Snapshot],
    issuer_bonds: dict[str, list[str]],
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for r in rules:
        sids = [r.target] if r.target_kind == "bond" else issuer_bonds.get(r.target, [])
        if not sids:
            out.append({
                "rule_id": r.rule_id, "security_id": r.target, "metric": r.metric,
                "value": None, "threshold": r.threshold, "op": r.op,
                "status": "missing", "reason": "未展开到存续债", "source": "none", "data_time": None,
            })
            continue
        for sid in sids:
            snap = snapshots.get(sid)
            if snap is None:
                out.append({
                    "rule_id": r.rule_id, "security_id": sid, "metric": r.metric,
                    "value": None, "threshold": r.threshold, "op": r.op,
                    "status": "missing", "reason": "未获取到快照数据", "source": "none", "data_time": None,
                })
                continue
            val = snap.values.get(r.metric)
            src = ",".join(f"{k}:{v}" for k, v in sorted(snap.source.items())) or "none"
            if val is None:
                reason = "当日无成交" if r.metric in TRADE_METRICS else f"指标 {r.metric} 为空"
                out.append({
                    "rule_id": r.rule_id, "security_id": sid, "metric": r.metric,
                    "value": None, "threshold": r.threshold, "op": r.op,
                    "status": "missing", "reason": reason, "source": src, "data_time": snap.data_time,
                })
                continue
            hit = OPS[r.op](val, r.threshold)
            out.append({
                "rule_id": r.rule_id, "security_id": sid, "metric": r.metric,
                "value": val, "threshold": r.threshold, "op": r.op,
                "status": "triggered" if hit else "normal",
                "reason": "", "source": src, "data_time": snap.data_time,
            })
    return out


def apply_dedup(
    evals: list[dict[str, Any]], prev_state: dict[str, Any], dedup: bool, now: str
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    new_state = dict(prev_state)
    notify: list[dict[str, Any]] = []
    for ev in evals:
        key = f"{ev['rule_id']}|{ev['security_id']}"
        prev = (prev_state.get(key) or {}).get("status", "normal")
        cur = ev["status"]
        if cur == "missing":
            notify.append({**ev, "notify_status": "missing"})
            continue
        if cur == "triggered":
            n_status = "first_trigger" if prev != "triggered" else "still_triggered"
            new_state[key] = {"status": "triggered", "updated_at": now}
            if not dedup or n_status == "first_trigger":
                notify.append({**ev, "notify_status": n_status})
        else:
            new_state[key] = {"status": "normal", "updated_at": now}
            if prev == "triggered":
                notify.append({**ev, "notify_status": "recovered"})
    return notify, new_state


def _slug(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|\s]+', "_", name.strip())


class StateStore:
    def __init__(self, state_dir: Path) -> None:
        self.dir = state_dir

    def load(self, profile: str) -> dict[str, Any]:
        p = self.dir / f"{_slug(profile)}.json"
        if not p.is_file():
            return {}
        return json.loads(p.read_text(encoding="utf-8"))

    def save(self, profile: str, state: dict[str, Any]) -> Path:
        self.dir.mkdir(parents=True, exist_ok=True)
        p = self.dir / f"{_slug(profile)}.json"
        p.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        return p
```

- [ ] **Step 4: 运行测试确认通过并提交**

Run: `python -m pytest tests/test_monitor.py -v`
Expected: 2 passed

```powershell
git add bondmon/monitor.py tests/test_monitor.py
git commit -m "feat: 实现监控规则引擎、覆盖校验与去重状态机"
```

---

### Task 13: 模板管理 (`bondmon/profiles.py`)

**Files:**
- Create: `bondmon/profiles.py`
- Test: `tests/test_profiles.py`

- [ ] **Step 1: 写失败测试 `tests/test_profiles.py`**

```python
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
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_profiles.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'bondmon.profiles'`)

- [ ] **Step 3: 实现 `bondmon/profiles.py`**

```python
"""Profile template persistence, validation, listing, and partial updates."""
from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Any

PROFILE_FIELDS = (
    "name",
    "mode",
    "created_at",
    "last_used_at",
    "targets",
    "window",
    "valuations",
    "basis",
    "trade_overlay",
    "outputs",
    "rules",
    "dedup",
    "quiet_mode",
    "alert_chart",
)


def _slug(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|\s]+', "_", name.strip())


def validate_profile(p: dict[str, Any]) -> None:
    missing = [k for k in PROFILE_FIELDS if k not in p]
    if missing:
        raise ValueError(f"模板缺少必填字段：{', '.join(missing)}")
    if p["mode"] not in ("once", "schedule"):
        raise ValueError(f"非法 mode：{p['mode']}")


def save_profile(profile_dir: Path, profile: dict[str, Any]) -> Path:
    validate_profile(profile)
    profile_dir.mkdir(parents=True, exist_ok=True)
    path = profile_dir / f"{_slug(profile['name'])}.json"
    path.write_text(json.dumps(profile, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load_profile(profile_dir: Path, name: str) -> dict[str, Any]:
    path = profile_dir / f"{_slug(name)}.json"
    if not path.is_file():
        raise FileNotFoundError(f"未找到模板：{name}")
    data = json.loads(path.read_text(encoding="utf-8"))
    validate_profile(data)
    return data


def list_profiles(profile_dir: Path) -> list[dict[str, Any]]:
    if not profile_dir.is_dir():
        return []
    items = [json.loads(p.read_text(encoding="utf-8")) for p in profile_dir.glob("*.json")]
    items.sort(key=lambda x: str(x.get("last_used_at") or ""), reverse=True)
    return items


def update_profile(profile_dir: Path, name: str, changes: dict[str, Any]) -> dict[str, Any]:
    data = load_profile(profile_dir, name)
    data.update(changes)
    save_profile(profile_dir, data)
    return data
```

- [ ] **Step 4: 运行测试确认通过并提交**

Run: `python -m pytest tests/test_profiles.py -v`
Expected: 2 passed

```powershell
git add bondmon/profiles.py tests/test_profiles.py
git commit -m "feat: 实现 v2 模板读写与校验"
```

---

### Task 14: 多格式渲染层 (`bondmon/render/`)

**Files:**
- Create: `bondmon/render/__init__.py`
- Create: `bondmon/render/tabular.py`
- Create: `bondmon/render/markdown.py`
- Create: `bondmon/render/excel.py`
- Create: `bondmon/render/html.py`
- Create: `bondmon/render/assets/echarts.min.js`
- Test: `tests/test_render.py`

- [ ] **Step 1: 下载并 vendor ECharts 5 脚本**

Run (PowerShell):
```powershell
New-Item -ItemType Directory -Force -Path bondmon/render/assets | Out-Null
Invoke-WebRequest https://cdn.jsdelivr.net/npm/echarts@5.5.1/dist/echarts.min.js -OutFile bondmon/render/assets/echarts.min.js
```
Expected: `bondmon/render/assets/echarts.min.js` 存在且文件大小 > 500 KB。

- [ ] **Step 2: 写失败测试 `tests/test_render.py`**

```python
from __future__ import annotations

import json
import openpyxl

from bondmon.models import MissingItem
from bondmon.render.excel import write_workbook
from bondmon.render.html import render_dashboard
from bondmon.render.markdown import render_alerts, render_summary
from bondmon.render.tabular import write_csv, write_json


def test_tabular_and_excel_outputs(tmp_path):
    rows = [{"security_id": "258315.SH", "sec_short_name": "25枣庄01", "trade_date": "2026-12-10", "cb_yield": 2.20, "cb_net_price": 102.4, "cs_yield": 2.21, "trade_net_price": None, "trade_yield": None, "trade_volume": None, "trade_source": None, "dev_cb_bp": None, "source": "api", "data_time": "2026-12-10"}]
    sums = [{"security_id": "258315.SH", "sec_short_name": "25枣庄01", "first_cb_yield": 2.20, "last_cb_yield": 2.20, "change_bp": 0.0, "total_volume": 0.0}]

    csv_p = tmp_path / "data.csv"
    json_p = tmp_path / "data.json"
    xlsx_p = tmp_path / "workbook.xlsx"
    write_csv(rows, csv_p)
    write_json(rows, json_p)
    write_workbook(rows, sums, xlsx_p)

    assert "258315.SH" in csv_p.read_text(encoding="utf-8-sig")
    assert json.loads(json_p.read_text(encoding="utf-8"))[0]["security_id"] == "258315.SH"
    wb = openpyxl.load_workbook(xlsx_p)
    assert wb.sheetnames == ["明细", "区间统计"]


def test_markdown_and_html_outputs():
    md_sum = render_summary([{"security_id": "258315.SH", "sec_short_name": "25枣庄01", "first_cb_yield": 2.2, "last_cb_yield": 2.3, "change_bp": 10.0, "total_volume": 0.0, "avg_dev_cb_bp": None}], [MissingItem("258315.SH", "trade", "无公开成交")])
    assert "258315.SH" in md_sum and "无公开成交" in md_sum

    quiet = render_alerts([], "鲁南净价监控", 12, "14:30")
    assert "14:30 检查 12 只券，无触发" in quiet

    html = render_dashboard(
        [{"security_id": "258315.SH", "sec_short_name": "25枣庄01", "trade_date": "2026-12-10", "cb_yield": 2.20, "cb_net_price": 102.4, "cs_yield": 2.21, "spider_yield": None, "trade_net_price": None, "trade_yield": None, "trade_volume": 0}],
        [{"security_id": "258315.SH", "sec_short_name": "25枣庄01"}],
        "测试看板",
        coverage_map={"258315.SH": "none"},
    )
    assert "echarts" in html and "导出 PNG" in html and "chart_258315_SH" in html and "none" in html
```

- [ ] **Step 3: 运行测试确认失败**

Run: `python -m pytest tests/test_render.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'bondmon.render'`)

- [ ] **Step 4: 实现 `bondmon/render/` 各模块**

`bondmon/render/__init__.py`：
```python
"""Output renderers: CSV/JSON, Markdown, Excel, and offline ECharts HTML."""
```

`bondmon/render/tabular.py`：
```python
"""CSV and JSON exporters."""
from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any


def write_csv(rows: list[dict[str, Any]], path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8-sig")
        return path
    fieldnames = list(rows[0].keys())
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    return path


def write_json(obj: Any, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    return path
```

`bondmon/render/markdown.py`：
```python
"""Markdown summary and monitoring alert formatters."""
from __future__ import annotations

from typing import Any

from bondmon.models import MissingItem


def render_summary(summaries: list[dict[str, Any]], missing: list[MissingItem]) -> str:
    lines = ["# 债券估值与成交分析摘要", "", "| 债券代码 | 简称 | 期初估值(%) | 期末估值(%) | 变动(BP) | 成交量 | 均偏离中债(BP) |", "|---|---|---:|---:|---:|---:|---:|"]
    for s in summaries:
        lines.append(
            f"| {s.get('security_id')} | {s.get('sec_short_name') or ''} | "
            f"{s.get('first_cb_yield')} | {s.get('last_cb_yield')} | {s.get('change_bp')} | "
            f"{s.get('total_volume')} | {s.get('avg_dev_cb_bp')} |"
        )
    if missing:
        lines.extend(["", "## 数据缺失说明"])
        for m in missing:
            lines.append(f"- `{m.security_id}` ({m.item}): {m.reason}")
    return "\n".join(lines) + "\n"


def render_alerts(notify: list[dict[str, Any]], profile_name: str, checked: int, now: str) -> str:
    if not notify:
        return f"{now} 检查 {checked} 只券，无触发 [模板: {profile_name}]"
    lines = [
        f"# 监控提醒：{profile_name} ({now})",
        "",
        "| 债券代码 | 指标 | 当前值 | 条件 | 状态 | 数据时间 | 来源 |",
        "|---|---|---:|---|---|---|---|",
    ]
    for n in notify:
        lines.append(
            f"| {n['security_id']} | {n['metric']} | {n.get('value')} | "
            f"{n['op']} {n['threshold']} | {n['notify_status']} | {n.get('data_time') or '-'} | {n.get('source')} |"
        )
    return "\n".join(lines) + "\n"
```

`bondmon/render/excel.py`：
```python
"""Excel multi-sheet workbook exporter."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import openpyxl


def write_workbook(rows: list[dict[str, Any]], summaries: list[dict[str, Any]], path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.Workbook()
    ws1 = wb.active
    ws1.title = "明细"
    if rows:
        cols1 = list(rows[0].keys())
        ws1.append(cols1)
        for r in rows:
            ws1.append([r.get(c) for c in cols1])

    ws2 = wb.create_sheet("区间统计")
    if summaries:
        cols2 = list(summaries[0].keys())
        ws2.append(cols2)
        for s in summaries:
            ws2.append([s.get(c) for c in cols2])
    wb.save(path)
    return path
```

`bondmon/render/html.py`：
```python
"""Single-file offline ECharts dashboard (valuation lines + public trade overlay + PNG export)."""
from __future__ import annotations

from html import escape
import json
from pathlib import Path
import re
from typing import Any

ECHARTS_JS_PATH = Path(__file__).resolve().parent / "assets" / "echarts.min.js"


def _dom_id(sid: str) -> str:
    return "chart_" + re.sub(r"[^0-9A-Za-z_]", "_", sid)


def render_dashboard(
    rows: list[dict[str, Any]],
    summaries: list[dict[str, Any]],
    title: str,
    coverage_map: dict[str, str] | None = None,
) -> str:
    echarts_js = ECHARTS_JS_PATH.read_text(encoding="utf-8")
    cov = coverage_map or {}
    grouped: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        sid = str(r.get("security_id") or "")
        if sid:
            grouped.setdefault(sid, []).append(r)

    cov_badges = " | ".join(f"{escape(k)}: {escape(v)}" for k, v in sorted(cov.items()))
    cards_html: list[str] = []
    scripts: list[str] = []
    for sid, grp in grouped.items():
        grp.sort(key=lambda x: str(x.get("trade_date") or ""))
        cid = _dom_id(sid)
        name = grp[-1].get("sec_short_name") or sid
        dates = [g.get("trade_date") for g in grp]
        cb_y = [g.get("cb_yield") for g in grp]
        cs_y = [g.get("cs_yield") for g in grp]
        sp_y = [g.get("spider_yield") for g in grp]
        cb_p = [g.get("cb_net_price") for g in grp]
        tr_p = [g.get("trade_net_price") for g in grp]
        tr_y = [g.get("trade_yield") for g in grp]
        vols = [g.get("trade_volume") or 0 for g in grp]
        cov_tag = escape(cov.get(sid, "none"))
        cards_html.append(
            f'<div class="card"><div class="card-head"><h3>{escape(sid)} {escape(str(name))} <small>[成交覆盖: {cov_tag}]</small></h3>'
            f'<button onclick="exportPng(\'{cid}\', \'{escape(sid)}\')">导出 PNG</button></div>'
            f'<div id="{cid}" class="chart"></div></div>'
        )
        option = {
            "tooltip": {"trigger": "axis", "axisPointer": {"type": "cross"}},
            "legend": {"data": ["中债估值", "中证估值", "上清所估值", "成交收益率", "中债净价", "成交净价", "成交量"]},
            "axisPointer": {"link": [{"xAxisIndex": "all"}]},
            "grid": [{"left": 60, "right": 60, "top": 40, "height": "48%"}, {"left": 60, "right": 60, "top": "66%", "height": "22%"}],
            "xAxis": [{"type": "category", "data": dates, "gridIndex": 0}, {"type": "category", "data": dates, "gridIndex": 1}],
            "yAxis": [
                {"type": "value", "name": "收益率(%)", "scale": True, "gridIndex": 0},
                {"type": "value", "name": "净价(元)", "scale": True, "gridIndex": 0},
                {"type": "value", "name": "成交量", "gridIndex": 1},
            ],
            "series": [
                {"name": "中债估值", "type": "line", "data": cb_y, "xAxisIndex": 0, "yAxisIndex": 0},
                {"name": "中证估值", "type": "line", "data": cs_y, "xAxisIndex": 0, "yAxisIndex": 0},
                {"name": "上清所估值", "type": "line", "data": sp_y, "xAxisIndex": 0, "yAxisIndex": 0},
                {"name": "成交收益率", "type": "scatter", "data": tr_y, "xAxisIndex": 0, "yAxisIndex": 0},
                {"name": "中债净价", "type": "line", "data": cb_p, "xAxisIndex": 0, "yAxisIndex": 1},
                {"name": "成交净价", "type": "line", "data": tr_p, "xAxisIndex": 0, "yAxisIndex": 1},
                {"name": "成交量", "type": "bar", "data": vols, "xAxisIndex": 1, "yAxisIndex": 2},
            ],
        }
        scripts.append(f"charts['{cid}'] = echarts.init(document.getElementById('{cid}')); charts['{cid}'].setOption({json.dumps(option, ensure_ascii=False)});")

    del summaries
    return (
        f"<!DOCTYPE html><html lang='zh-CN'><head><meta charset='utf-8'><title>{escape(title)}</title>"
        "<style>body{font-family:system-ui,sans-serif;background:#f5f6f8;margin:20px;}"
        ".meta{color:#555;font-size:13px;margin-bottom:14px;}"
        ".card{background:#fff;border-radius:8px;padding:16px;margin-bottom:20px;box-shadow:0 1px 4px rgba(0,0,0,.08);}"
        ".card-head{display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;}"
        ".chart{width:100%;height:460px;}button{padding:6px 12px;cursor:pointer;}</style></head><body>"
        f"<h2>{escape(title)}</h2>"
        f"<div class='meta'>成交覆盖说明：{cov_badges or '估值主线'}</div>"
        + "\n".join(cards_html)
        + f"<script>{echarts_js}</script>"
        + "<script>const charts={}; function exportPng(id,name){const url=charts[id].getDataURL({type:'png',pixelRatio:2,backgroundColor:'#fff'});const a=document.createElement('a');a.href=url;a.download=name+'.png';a.click();}"
        + "\n".join(scripts)
        + "</script></body></html>"
    )
```

- [ ] **Step 5: 运行测试确认通过并提交**

Run: `python -m pytest tests/test_render.py -v`
Expected: 2 passed

```powershell
git add bondmon/render tests/test_render.py
git commit -m "feat: 实现 CSV/JSON、Markdown、Excel 与离线 HTML 估值看板"
```

---

### Task 15: CLI 主入口 (`bondmon/cli.py`)

**Files:**
- Create: `bondmon/cli.py`
- Test: `tests/test_cli.py`

- [ ] **Step 1: 写失败测试 `tests/test_cli.py`**

```python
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
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_cli.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'bondmon.cli'`)

- [ ] **Step 3: 实现 `bondmon/cli.py`**

```python
"""CLI entry point for bondmon: resolve, fetch, precheck, monitor, profile."""
from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta
import json
from pathlib import Path
from typing import Any

from bondmon.analyze import summarize
from bondmon.config import CredentialError, load_credentials
from bondmon.coverage import trade_coverage
from bondmon.fetch import fetch_history, fetch_snapshots
from bondmon.models import Ambiguity, BondRef
from bondmon.monitor import (
    RuleError,
    StateStore,
    TRADE_METRICS,
    apply_dedup,
    evaluate,
    parse_rule,
    required_coverage,
    threshold_suspicious,
)
from bondmon.profiles import list_profiles, load_profile, save_profile, update_profile
from bondmon.render.excel import write_workbook
from bondmon.render.html import render_dashboard
from bondmon.render.markdown import render_alerts, render_summary
from bondmon.render.tabular import write_csv, write_json
from bondmon.resolve import resolve_targets
from bondmon.sources.api import DmApi
from bondmon.sources.mcp import McpClient
from bondmon.sources.public import PublicSource, SpotDealArchive

BASE_DIR = Path(__file__).resolve().parents[1]
LOOKBACK_DAYS = {"1m": 30, "3m": 90, "6m": 180, "1y": 365}


def _split_csv(val: str | None) -> list[str]:
    return [x.strip() for x in (val or "").split(",") if x.strip()]


def _parse_window(start_s: str | None, end_s: str | None, lookback: str | None) -> tuple[date, date]:
    end_d = date.fromisoformat(end_s) if end_s else date.today()
    if start_s:
        return date.fromisoformat(start_s), end_d
    days = LOOKBACK_DAYS.get(lookback or "3m", 90)
    return end_d - timedelta(days=days), end_d


def _emit(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, ensure_ascii=False))


def _build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--app-key", default=None)
    common.add_argument("--app-secret", default=None)

    parser = argparse.ArgumentParser(prog="bondmon")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_res = sub.add_parser("resolve", parents=[common])
    p_res.add_argument("--bonds", default="")
    p_res.add_argument("--issuers", default="")

    p_fetch = sub.add_parser("fetch", parents=[common])
    p_fetch.add_argument("--bonds", default="")
    p_fetch.add_argument("--issuers", default="")
    p_fetch.add_argument("--start", default=None)
    p_fetch.add_argument("--end", default=None)
    p_fetch.add_argument("--lookback", default="3m")
    p_fetch.add_argument("--valuations", default="cb,cs")
    p_fetch.add_argument("--basis", default="recommend")
    p_fetch.add_argument("--trade-overlay", choices=("on", "off"), default="on")
    p_fetch.add_argument("--outputs", default="csv,html")

    p_pre = sub.add_parser("precheck", parents=[common])
    p_pre.add_argument("--bonds", default="")
    p_pre.add_argument("--issuers", default="")
    p_pre.add_argument("--rules", action="append", default=[])
    p_pre.add_argument("--valuations", default="cb,cs")
    p_pre.add_argument("--basis", default="recommend")

    p_mon = sub.add_parser("monitor", parents=[common])
    p_mon.add_argument("--profile", required=True)

    p_prof = sub.add_parser("profile", parents=[common])
    psub = p_prof.add_subparsers(dest="paction", required=True)
    psub.add_parser("list")
    ps_show = psub.add_parser("show")
    ps_show.add_argument("--name", required=True)
    ps_save = psub.add_parser("save")
    ps_save.add_argument("--json", required=True)
    ps_upd = psub.add_parser("update")
    ps_upd.add_argument("--name", required=True)
    ps_upd.add_argument("--json", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    if args.cmd == "profile":
        pdir = BASE_DIR / "profiles"
        if args.paction == "list":
            _emit({"ok": True, "profiles": list_profiles(pdir)})
            return 0
        if args.paction == "show":
            _emit({"ok": True, "profile": load_profile(pdir, args.name)})
            return 0
        if args.paction == "save":
            path = save_profile(pdir, json.loads(args.json))
            _emit({"ok": True, "path": str(path)})
            return 0
        if args.paction == "update":
            p = update_profile(pdir, args.name, json.loads(args.json))
            _emit({"ok": True, "profile": p})
            return 0

    try:
        creds = load_credentials(args.app_key, args.app_secret, dotenv_path=BASE_DIR / ".env")
    except CredentialError as exc:
        _emit({"ok": False, "error": str(exc)})
        return 3

    api = DmApi(creds)
    mcp = McpClient(creds)
    public = PublicSource()
    archive = SpotDealArchive(BASE_DIR / "state" / "spot_deal")

    if args.cmd == "resolve":
        res = resolve_targets(api, mcp, _split_csv(args.bonds), _split_csv(args.issuers))
        _emit({
            "ok": not res.ambiguities,
            "bonds": [b.__dict__ for b in res.bonds],
            "issuers": [{"name": i.name, "society_code": i.society_code, "bond_count": len(i.bonds)} for i in res.issuers],
            "ambiguities": [a.__dict__ for a in res.ambiguities],
        })
        return 2 if res.ambiguities else 0

    if args.cmd == "precheck":
        parsed_rules = []
        ambs: list[Ambiguity] = []
        for raw in args.rules:
            try:
                r = parse_rule(raw)
                parsed_rules.append(r)
                warn = threshold_suspicious(r)
                if warn:
                    ambs.append(Ambiguity("suspicious_threshold", raw, [], warn))
            except RuleError as exc:
                ambs.append(Ambiguity("not_found", raw, [], str(exc)))

        res = resolve_targets(api, mcp, _split_csv(args.bonds), _split_csv(args.issuers))
        ambs.extend(res.ambiguities)
        all_bonds = list({b.security_id: b for b in (res.bonds + [b for i in res.issuers for b in i.bonds])}.values())

        cov_cache: dict[str, str] = {}
        for r in parsed_rules:
            if r.metric in TRADE_METRICS:
                need = required_coverage(r.metric)
                target_bonds = [b for b in all_bonds if b.security_id == r.target] if r.target_kind == "bond" else [
                    b for i in res.issuers if i.name == r.target for b in i.bonds
                ]
                for tb in target_bonds:
                    cov = trade_coverage(tb, public, cov_cache)
                    if cov not in need:
                        ambs.append(
                            Ambiguity(
                                "no_permission",
                                tb.security_id,
                                [],
                                f"当前数据源无该券成交数据（覆盖等级 {cov}），不能监控指标 {r.metric}",
                            )
                        )

        if all_bonds and not ambs:
            _, missing = fetch_snapshots(api, mcp, public, archive, all_bonds, _split_csv(args.valuations), args.basis)
            for m in missing:
                if m.item != "trade":
                    ambs.append(Ambiguity("no_permission", m.security_id, [], f"{m.item}: {m.reason}"))

        _emit({
            "ok": not ambs,
            "resolved": {
                "bonds": [b.__dict__ for b in res.bonds],
                "issuers": [{"name": i.name, "society_code": i.society_code} for i in res.issuers],
            },
            "ambiguities": [a.__dict__ for a in ambs],
        })
        return 2 if ambs else 0

    if args.cmd == "fetch":
        res = resolve_targets(api, mcp, _split_csv(args.bonds), _split_csv(args.issuers))
        if res.ambiguities:
            _emit({"ok": False, "ambiguities": [a.__dict__ for a in res.ambiguities]})
            return 2
        all_bonds = list({b.security_id: b for b in (res.bonds + [b for i in res.issuers for b in i.bonds])}.values())
        start_d, end_d = _parse_window(args.start, args.end, args.lookback)
        rows, missing = fetch_history(
            api, mcp, public, archive, all_bonds, start_d, end_d,
            _split_csv(args.valuations), args.basis, args.trade_overlay == "on",
        )
        sums = summarize(rows)
        cov_map = {b.security_id: trade_coverage(b, public, {}) for b in all_bonds} if args.trade_overlay == "on" else {}
        run_id = datetime.now().strftime("%Y%m%d-%H%M%S")
        out_dir = BASE_DIR / "output" / run_id
        files: list[str] = []
        outs = set(_split_csv(args.outputs))
        if "csv" in outs:
            files.append(str(write_csv(rows, out_dir / "data.csv")))
        if "json" in outs:
            files.append(str(write_json(rows, out_dir / "data.json")))
        if "md" in outs:
            md_p = out_dir / "summary.md"
            md_p.parent.mkdir(parents=True, exist_ok=True)
            md_p.write_text(render_summary(sums, missing), encoding="utf-8")
            files.append(str(md_p))
        if "xlsx" in outs:
            files.append(str(write_workbook(rows, sums, out_dir / "workbook.xlsx")))
        if "html" in outs:
            html_p = out_dir / "dashboard.html"
            html_p.parent.mkdir(parents=True, exist_ok=True)
            html_p.write_text(render_dashboard(rows, sums, f"债券估值与成交看板 ({run_id})", cov_map), encoding="utf-8")
            files.append(str(html_p))
        _emit({"ok": True, "run_id": run_id, "files": files, "summaries": sums, "missing": [m.__dict__ for m in missing]})
        return 0

    if args.cmd == "monitor":
        prof = load_profile(BASE_DIR / "profiles", args.profile)
        bonds = [BondRef(b["security_id"], b.get("sec_short_name", "")) for b in prof["targets"].get("bonds", [])]
        issuer_map: dict[str, list[str]] = {}
        for iss in prof["targets"].get("issuers", []):
            res = resolve_targets(api, mcp, [], [iss["name"]])
            if res.issuers:
                issuer_map[iss["name"]] = [b.security_id for b in res.issuers[0].bonds]
                bonds.extend(res.issuers[0].bonds)
            else:
                issuer_map[iss["name"]] = []
        unique_bonds = list({b.security_id: b for b in bonds}.values())
        snaps, _ = fetch_snapshots(api, mcp, public, archive, unique_bonds, prof.get("valuations", ["cb"]), prof.get("basis", "recommend"))
        rules = [parse_rule(r) for r in prof.get("rules", [])]
        evals = evaluate(rules, snaps, issuer_map)
        now_s = datetime.now().strftime("%H:%M")
        store = StateStore(BASE_DIR / "state")
        prev = store.load(prof["name"])
        notify, new_state = apply_dedup(evals, prev, prof.get("dedup") == "on", now_s)
        store.save(prof["name"], new_state)
        md = render_alerts(notify, prof["name"], len(unique_bonds), now_s)
        _emit({"ok": True, "notify": notify, "markdown": md})
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 4: 运行测试确认通过并提交**

Run: `python -m pytest tests/test_cli.py -v`
Expected: 3 passed

```powershell
git add bondmon/cli.py tests/test_cli.py
git commit -m "feat: 实现 v2 CLI 主入口与 precheck 覆盖校验"
```

---

### Task 16: 编写对话协议 `SKILL.md`

**Files:**
- Create: `SKILL.md`

- [ ] **Step 1: 创建 `SKILL.md`**

```markdown
---
name: bondprice-monitor
description: 债券估值取数、价格成交量看板与定时阈值监控技能。当用户提到查询债券/发行人估值走势、公开成交叠加看板，或设置/执行债券收益率与净价定时监控提醒时触发。
---

# Bondprice-monitor 对话协议

所有取数、覆盖判定、计算、规则判断与渲染均由 `python -m bondmon` 完成；本技能只负责自然语言意图识别、批量提问引导与参数映射。

## 1. 意图识别

- 提示词包含“每天 / 定时 / 监控 / 提醒 / 预警 / 越线”→ **定时模式（schedule）**。
- 否则 → **一次性模式（once）**。

## 2. 凭据缺失兜底（仅在环境变量与 `.env` 均缺失时触发）

若 CLI 返回退出码 `3`：
1. 调用提问工具明示风险并让用户选择：
   - **我去配置环境变量或 `.env`（推荐）**
   - **本次在对话中提供（已知风险：密钥会出现在对话记录、命令行、进程列表及云端平台日志中；仅用于当次运行不落盘；泄露后需找 DM 重置 AppSecret）**
2. 仅在用户选第 2 项时，通过 `--app-key`、`--app-secret` 传入当次命令，严禁写入 `profiles/`、`state/`、`output/` 或 `.env`。

## 3. 模板优先引导

先运行 `python -m bondmon profile list`。若已有模板，先发起一次提问：
- **直接复用最近模板**（展示名称与摘要）
- **基于模板修改部分项**（多选：标的 / 时间区间 / 估值源与口径 / 是否叠加成交 / 产物 / 监控规则）
- **新建配置**

## 4. 一次性模式（once）批量提问

若新建配置，使用提问工具一次性批量询问以下 4 项（时间区间每次必问）：
1. **时间区间**：`1m`（近1个月）/ `3m`（近3个月）/ `6m`（近6个月）/ `1y`（近1年）/ 自定义起止日期
2. **估值源与口径**：`cb`（中债）/ `cs`（中证）/ `spider`（上清所）/ `cfets`（CFETS）+ `recommend`（推荐）/ `ytm`（到期）/ `yte`（行权）
3. **是否叠加公开成交**：`on`（叠加，尽力而为）/ `off`（仅估值）
4. **产物形态**（多选）：`csv`、`json`、`html`（交互看板，可导出PNG）、`md`（分析摘要）、`xlsx`（Excel）

执行：`python -m bondmon fetch --bonds ... --issuers ... --lookback ... --valuations ... --basis ... --trade-overlay ... --outputs ...`

## 5. 定时监控模式（schedule）先消歧再布置

1. **预检**：先调用 `python -m bondmon precheck --bonds ... --issuers ... --rules "..."`。
2. **消歧**：若退出码为 `2`（含标的多候选、未找到、阈值可疑、或成交类指标 `no_permission`），把 `ambiguities` 合并为**一次**提问工具批量选择消除，并重新运行 `precheck`，直到返回 `ok: true`。若目标券无成交数据覆盖，提示用户改用估值指标或更换标的，**禁止保存模板**。
3. **确认监控选项**（一次批量提问）：
   - 去重：`on`（仅首次触发和恢复正常时提醒）/ `off`（每次触发都提醒）
   - 无触发输出：`line`（单行心跳）/ `summary`（全量快照）
   - 告警附图：`on` / `off`
   - 附加产物：`md` / `html` / `csv` / `json` / `xlsx`
4. **固化**：`python -m bondmon profile save --json "..."`（存解析后的唯一 `security_id` 与 `society_code`），并输出固定提示词：`运行 bondprice-monitor 模板 <模板名>`。

## 6. 定时触发运行

直接运行 `python -m bondmon monitor --profile <模板名>`。**全程不提问**；若出现异常或当日无成交，直接输出“需人工确认（原因）”或“当日无成交”，标为数据缺失。

## 7. 自然语言 → CLI 参数对照

| 自然语言 | CLI 参数 |
|---|---|
| “25枣庄01” / “258315.SH” | `--bonds` |
| “鲁南发展名下的债” | `--issuers` |
| “近三个月” / “今年以来” | `--lookback 3m` / `--start YYYY-01-01` |
| “看中债和中证估值、行权口径” | `--valuations cb,cs --basis yte` |
| “叠加公开成交” / “只看估值” | `--trade-overlay on` / `--trade-overlay off` |
| “中债估值净价低于100提醒” | `--rules "bond:... cb_net_price < 100"` |
```

- [ ] **Step 2: 提交 `SKILL.md`**

```powershell
git add SKILL.md
git commit -m "docs: 添加 v2 SKILL.md 对话协议"
```

---

### Task 17: 编写用户手册 `README.md`

**Files:**
- Create: `README.md`

- [ ] **Step 1: 创建 `README.md`**

```markdown
# Bondprice-monitor

基于 DM PythonAPI（估值主力）、DM 远程 MCP（兜底）与 `akshare`（公开成交补充）的债券估值看板与阈值监控 Skill。

## 环境准备

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

凭据读取优先级：`INNO_APP_KEY` / `INNO_APP_SECRET` 环境变量 > 项目根 `.env`（参考 `.env.example`）> 命令行 `--app-key` / `--app-secret`（兜底，仅当次运行有效，不落盘）。

## 数据覆盖说明

| 债券类型 | 估值（中债/中证/上清所/CFETS） | 公开成交覆盖等级 | 说明 |
|---|---|---|---|
| 银行间债（`.IB`） | ✅ 全支持 | `interbank_spot` | `bond_spot_deal` 当日快照（最新收益率、净价），历史需逐日运行归档 |
| 交易所公募债（`.SH`/`.SZ`） | ✅ 全支持 | `exchange_daily` | 新浪日线收盘净价与成交量（无成交收益率） |
| 交易所私募 / 上固收等 | ✅ 全支持 | `none` | 公开渠道无成交数据，禁止设置成交类监控规则 |

## CLI 参数与自然语言对照表

| CLI 参数 | 取值 | 自然语言说法示例 |
|---|---|---|
| `--bonds` | 代码或简称，逗号分隔 | “25枣庄01”“258315.SH,102480384.IB” |
| `--issuers` | 发行人全称或简称 | “鲁南发展名下的债” |
| `--lookback` / `--start` `--end` | `1m`/`3m`/`6m`/`1y` 或日期 | “近三个月”“2026-10-01 到今天” |
| `--valuations` | `cb`,`cs`,`spider`,`cfets` | “看中债和中证估值” |
| `--basis` | `recommend`,`ytm`,`yte` | “按行权口径” |
| `--trade-overlay` | `on`,`off` | “叠加公开成交”“只看估值” |
| `--outputs` | `csv`,`json`,`html`,`md`,`xlsx` | “出交互看板和 Excel” |
| `--rules` | `<bond\|issuer>:标的 指标 比较符 阈值` | “中债估值净价低于 100 提醒” |
| `--dedup` | `on`,`off` | “只在首次触发和恢复正常时提醒” |
| `--quiet-mode` | `line`,`summary` | “没触发就回一行” |
| `--alert-chart` | `on`,`off` | “告警附走势图” |

## 自然语言提示词案例与产物效果

1. **一次性单券估值看板**：`用 bondprice-monitor 查 25枣庄01 近三个月估值走势，出看板和摘要`  
   产物：`output/<run_id>/dashboard.html`（中债/中证估值收益率+净价双轴，顶部显示覆盖说明，支持导出 PNG）、`summary.md`。
2. **一次性主体全量导出**：`用 bondprice-monitor 看鲁南发展名下所有债，近三个月，叠加公开成交，导出 Excel 和 CSV`  
   产物：`workbook.xlsx`（明细 + 区间统计双 Sheet）、`data.csv`。
3. **定时银行间券成交收益率监控**：`每天用 bondprice-monitor 监控 102480384.IB 成交收益率高于 3.50% 时提醒`  
   效果：预检校验 `interbank_spot` 覆盖通过后固化模板；运行时匹配当日银行间快照，无触发回单行心跳。
4. **定时主体估值净价 + 去重监控**：`定时用 bondprice-monitor 监控鲁南发展名下所有债中债净价低于 100 元，只在首次触发和恢复时提醒`  
   效果：展开存续债并记录 `state/<模板>.json`，连续越线不重复打扰，恢复正常时再通知一次。

## 看板效果图

![看板样例](docs/assets/dashboard.png)
```

- [ ] **Step 2: 提交 `README.md`**

```powershell
git add README.md
git commit -m "docs: 添加 v2 README 参数表、覆盖说明与使用案例"
```

---

### Task 18: 端到端实测冒烟、看板截图与收尾

**Files:**
- Create: `docs/assets/dashboard.png`

- [ ] **Step 1: 运行全量单元测试**

Run: `python -m pytest -v`
Expected: 全部测试通过。

- [ ] **Step 2: 实测一次性全产物流程与 precheck 覆盖对照**

Run (PowerShell):
```powershell
python -m bondmon fetch --issuers "鲁南发展投资控股(枣庄)集团有限公司" --lookback 3m --outputs csv,json,html,md,xlsx
python -m bondmon precheck --bonds 102480384.IB --rules "bond:102480384.IB trade_yield > 3.5"
python -m bondmon precheck --bonds 258315.SH --rules "bond:258315.SH trade_yield > 2.4"
```
Expected:
- `fetch` 返回 `"ok": true`，生成 5 个产物文件；
- `102480384.IB` 的 `precheck` 返回 `"ok": true`（退出码 0）；
- `258315.SH` 的 `precheck` 返回 `"ok": false` 且包含 `"kind": "no_permission"`（退出码 2）。

- [ ] **Step 3: 实测定时去重冒烟**

Run (PowerShell):
```powershell
python -m bondmon profile save --json '{"name":"冒烟净价监控","mode":"schedule","created_at":"2026-12-18T14:00:00+08:00","last_used_at":"2026-12-18T14:00:00+08:00","targets":{"bonds":[{"security_id":"258315.SH","sec_short_name":"25枣庄01"}],"issuers":[]},"window":{"lookback":"3m","start":null,"end":null},"valuations":["cb"],"basis":"recommend","trade_overlay":"off","outputs":["md"],"rules":["bond:258315.SH cb_net_price < 200"],"dedup":"on","quiet_mode":"line","alert_chart":"off"}'
python -m bondmon monitor --profile 冒烟净价监控
python -m bondmon monitor --profile 冒烟净价监控
```
Expected: 第一次 `notify` 包含 `first_trigger`；第二次 `notify` 为空（去重抑制），`state/冒烟净价监控.json` 已落盘。

- [ ] **Step 4: 用 Chrome headless 截取看板样例图并提交**

Run (PowerShell，将 `<run_id>` 替换为 Step 2 实际生成的目录名):
```powershell
New-Item -ItemType Directory -Force -Path docs/assets | Out-Null
& "C:\Program Files\Google\Chrome\Application\chrome.exe" --headless --screenshot=docs/assets/dashboard.png --window-size=1400,900 "file:///E:/LLMproject/Github/Bondprice-monitor/output/<run_id>/dashboard.html"
git add docs/assets/dashboard.png
git commit -m "docs: 添加看板实测样例截图"
```
Expected: `docs/assets/dashboard.png` 生成成功并提交。
