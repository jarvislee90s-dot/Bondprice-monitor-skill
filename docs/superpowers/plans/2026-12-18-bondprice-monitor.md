# Bondprice-monitor Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 从 `bond-observatory` 提炼“债券取数 + 价格成交量看板 + 阈值监控”为一个运行在 DM 云端的 Skill（`SKILL.md` + `bondmon` Python CLI），以 DM PythonAPI 为主力、DM 远程 MCP 为兜底，支持一次性分析与先消歧再布置的定时监控。

**Architecture:** 对话层（`SKILL.md`）负责自然语言意图识别、批量选项引导（`ask_question`）与参数映射；计算层（`bondmon` Python CLI）承担全部凭据加载、分批切窗、MCP 兜底、指标计算、规则判定、去重状态与多格式渲染。所有 CLI 输出为 UTF-8 JSON 至 `stdout`，退出码约定：`0` 成功、`2` 需用户确认（歧义或缺失）、`3` 凭据错误、`1` 其他错误；任何日志与异常信息严禁包含密钥。

**Tech Stack:** Python >= 3.10、`dm_quant_api_client`（whl）、`pandas`、`requests`、`gmssl`、`python-dotenv`、`openpyxl`、`pytest`、ECharts 5（vendor 至 `bondmon/render/assets/echarts.min.js` 内联单文件 HTML，支持 `chart.getDataURL` 导出 PNG）。所有测试命令在仓库根目录 `E:\LLMproject\Github\Bondprice-monitor` 下通过 Windows PowerShell 执行。

---

### Task 1: 项目脚手架与依赖安装

**Files:**
- Create: `pyproject.toml`
- Create: `requirements.txt`
- Create: `bondmon/__init__.py`
- Create: `bondmon/__main__.py`
- Create: `tests/conftest.py`

- [ ] **Step 1: 创建 `pyproject.toml` 与 `requirements.txt`**

`pyproject.toml`：
```toml
[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"

[project]
name = "bondprice-monitor"
version = "0.1.0"
description = "DM PythonAPI + MCP bond price monitor skill and CLI"
requires-python = ">=3.10"
dependencies = [
    "pandas>=1.5.0",
    "requests>=2.28.0",
    "gmssl>=3.2.0",
    "python-dotenv>=1.0.0",
    "openpyxl>=3.1.0",
]

[tool.pytest.ini_options]
testpaths = ["tests"]
pythonpath = ["."]
```

`requirements.txt`：
```text
http://dm-download.oss-cn-shanghai.aliyuncs.com/dm_api_client/python/0.2.3/dm_quant_api_client-0.2.3-py3-none-any.whl
pandas>=1.5.0
requests>=2.28.0
gmssl>=3.2.0
python-dotenv>=1.0.0
openpyxl>=3.1.0
pytest>=8.0.0
```

- [ ] **Step 2: 创建包入口与 pytest 基础配置**

`bondmon/__init__.py`：
```python
"""Bondprice-monitor CLI package."""

__version__ = "0.1.0"
```

`bondmon/__main__.py`：
```python
"""Module entry point for `python -m bondmon`."""
from __future__ import annotations

import sys


def main() -> int:
    from bondmon.cli import main as cli_main

    return cli_main()


if __name__ == "__main__":
    raise SystemExit(main())
```

`tests/conftest.py`：
```python
"""Shared pytest configuration and fixture helpers."""
from __future__ import annotations

import json
from pathlib import Path

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


def load_fixture(name: str) -> list[dict] | dict:
    path = FIXTURES_DIR / name
    return json.loads(path.read_text(encoding="utf-8"))
```

- [ ] **Step 3: 创建虚拟环境并安装依赖**

Run (PowerShell):
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -c "import dm_quant_api_client; print('sdk_ok')"
```
Expected: 输出 `sdk_ok`，退出码 0。

- [ ] **Step 4: 提交脚手架**

```powershell
git add pyproject.toml requirements.txt bondmon/__init__.py bondmon/__main__.py tests/conftest.py
git commit -m "chore: 初始化 bondprice-monitor 项目脚手架"
```

---

### Task 2: 通用工具模块 (`bondmon/util.py`)

**Files:**
- Create: `bondmon/util.py`
- Test: `tests/test_util.py`

- [ ] **Step 1: 写失败测试 `tests/test_util.py`**

```python
from __future__ import annotations

from datetime import date
import math
import pandas as pd

from bondmon.util import chunks, clean_records, date_windows, to_float


def test_chunks_splits_evenly_and_tail():
    assert chunks([1, 2, 3, 4, 5], 2) == [[1, 2], [3, 4], [5]]
    assert chunks([], 5) == []


def test_date_windows_boundaries():
    d = date(2026, 12, 1)
    assert date_windows(d, d, 7) == [(d, d)]
    assert date_windows(date(2026, 12, 1), date(2026, 12, 7), 7) == [
        (date(2026, 12, 1), date(2026, 12, 7))
    ]
    wins = date_windows(date(2026, 12, 28), date(2027, 1, 5), 5)
    assert wins == [
        (date(2026, 12, 28), date(2027, 1, 1)),
        (date(2027, 1, 2), date(2027, 1, 5)),
    ]


def test_clean_records_handles_dataframe_nan_and_dict():
    df = pd.DataFrame([{"a": 1.5, "b": float("nan")}, {"a": None, "b": "ok"}])
    assert clean_records(df) == [{"a": 1.5, "b": None}, {"a": None, "b": "ok"}]
    assert clean_records({"x": math.nan, "y": 2}) == [{"x": None, "y": 2}]
    assert clean_records(None) == []


def test_to_float_variants():
    assert to_float("2.345") == 2.345
    assert to_float("--") is None
    assert to_float(float("nan")) is None
    assert to_float(True) is None
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_util.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'bondmon.util'`)

- [ ] **Step 3: 实现 `bondmon/util.py`**

```python
"""General utilities: batching, closed date windows, record cleaning, float parsing."""
from __future__ import annotations

from datetime import date, timedelta
import math
from typing import Any, Iterable, TypeVar

import pandas as pd

T = TypeVar("T")


def chunks(seq: Iterable[T], n: int) -> list[list[T]]:
    if n <= 0:
        raise ValueError("chunk size must be positive")
    items = list(seq)
    return [items[i : i + n] for i in range(0, len(items), n)]


def date_windows(start: date, end: date, max_days: int) -> list[tuple[date, date]]:
    """Split [start, end] into closed, non-overlapping windows of at most max_days days."""
    if max_days <= 0:
        raise ValueError("max_days must be positive")
    if start > end:
        raise ValueError("start must be <= end")
    windows: list[tuple[date, date]] = []
    cur = start
    step = timedelta(days=max_days - 1)
    while cur <= end:
        win_end = min(cur + step, end)
        windows.append((cur, win_end))
        cur = win_end + timedelta(days=1)
    return windows


def _sanitize_value(v: Any) -> Any:
    if v is None:
        return None
    if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
        return None
    try:
        if pd.isna(v):
            return None
    except (TypeError, ValueError):
        pass
    return v


def clean_records(obj: Any) -> list[dict[str, Any]]:
    """Normalize DataFrame / list / dict into list of dicts with NaN converted to None."""
    if obj is None:
        return []
    if isinstance(obj, pd.DataFrame):
        if obj.empty:
            return []
        rows = obj.to_dict(orient="records")
    elif isinstance(obj, dict):
        rows = [obj]
    elif isinstance(obj, list):
        rows = [r for r in obj if isinstance(r, dict)]
    else:
        return []
    return [{str(k): _sanitize_value(v) for k, v in row.items()} for row in rows]


def to_float(v: Any) -> float | None:
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        f = float(v)
        return f if math.isfinite(f) else None
    text = str(v).strip().replace(",", "")
    if not text or text in ("--", "-", "N/A", "NA", "null", "None"):
        return None
    try:
        f = float(text)
        return f if math.isfinite(f) else None
    except ValueError:
        return None
```

- [ ] **Step 4: 运行测试确认通过并提交**

Run: `python -m pytest tests/test_util.py -v`
Expected: 4 passed

```powershell
git add bondmon/util.py tests/test_util.py
git commit -m "feat: 添加 util 通用分批、切窗与清洗工具"
```

---

### Task 3: 凭据配置模块 (`bondmon/config.py`)

**Files:**
- Create: `bondmon/config.py`
- Test: `tests/test_config.py`

- [ ] **Step 1: 写失败测试 `tests/test_config.py`**

```python
from __future__ import annotations

import pytest

from bondmon.config import CLI_RISK_WARNING, CredentialError, Credentials, load_credentials


def test_env_takes_precedence_over_dotenv(monkeypatch, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("INNO_APP_KEY=dot_k\nINNO_APP_SECRET=dot_s\n", encoding="utf-8")
    monkeypatch.setenv("INNO_APP_KEY", "env_k")
    monkeypatch.setenv("INNO_APP_SECRET", "env_s")

    creds = load_credentials(dotenv_path=env_file)
    assert creds == Credentials(app_key="env_k", app_secret="env_s", origin="env")


def test_dotenv_used_without_mutating_os_environ(monkeypatch, tmp_path):
    monkeypatch.delenv("INNO_APP_KEY", raising=False)
    monkeypatch.delenv("INNO_APP_SECRET", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text("INNO_APP_KEY=dot_k\nINNO_APP_SECRET=dot_s\n", encoding="utf-8")

    creds = load_credentials(dotenv_path=env_file)
    assert creds.origin == "dotenv"
    assert creds.app_key == "dot_k"
    import os
    assert "INNO_APP_KEY" not in os.environ


def test_cli_fallback_prints_risk_warning_without_leaking_key(monkeypatch, tmp_path, capsys):
    monkeypatch.delenv("INNO_APP_KEY", raising=False)
    monkeypatch.delenv("INNO_APP_SECRET", raising=False)
    creds = load_credentials(cli_key="secret_k_123", cli_secret="secret_s_456", dotenv_path=tmp_path / ".env")
    captured = capsys.readouterr()
    assert creds.origin == "cli"
    assert CLI_RISK_WARNING in captured.err
    assert "secret_k_123" not in captured.err
    assert "secret_s_456" not in captured.err


def test_missing_credentials_raises_with_guidance(monkeypatch, tmp_path):
    monkeypatch.delenv("INNO_APP_KEY", raising=False)
    monkeypatch.delenv("INNO_APP_SECRET", raising=False)
    with pytest.raises(CredentialError) as exc:
        load_credentials(dotenv_path=tmp_path / ".env")
    msg = str(exc.value)
    assert "INNO_APP_KEY" in msg and ".env" in msg and "--app-key" in msg


def test_credentials_repr_masks_secrets():
    creds = Credentials(app_key="abcd1234", app_secret="wxyz9876", origin="env")
    r = repr(creds)
    assert "abcd1234" not in r and "wxyz9876" not in r
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_config.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'bondmon.config'`)

- [ ] **Step 3: 实现 `bondmon/config.py`**

```python
"""Credential loader: process env > project .env > CLI fallback with risk warning."""
from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import sys

from dotenv import dotenv_values

DEFAULT_DOTENV_PATH = Path(__file__).resolve().parents[1] / ".env"

CLI_RISK_WARNING = (
    "[风险提示] 当前凭据来自命令行参数（--app-key/--app-secret）。"
    "密钥会出现在命令行、进程列表与对话/平台日志中；仅用于本次运行，不会落盘。"
    "建议改用环境变量或项目根 .env，若疑泄露请联系 DM 重置 AppSecret。"
)


class CredentialError(Exception):
    """Raised when DM credentials cannot be resolved."""


@dataclass(frozen=True)
class Credentials:
    app_key: str
    app_secret: str
    origin: str  # "env" | "dotenv" | "cli"

    def __repr__(self) -> str:
        return f"Credentials(app_key='***', app_secret='***', origin={self.origin!r})"


def _clean(val: str | None) -> str:
    return (val or "").strip()


def load_credentials(
    cli_key: str | None = None,
    cli_secret: str | None = None,
    dotenv_path: Path = DEFAULT_DOTENV_PATH,
) -> Credentials:
    env_k = _clean(os.environ.get("INNO_APP_KEY"))
    env_s = _clean(os.environ.get("INNO_APP_SECRET"))
    if env_k and env_s:
        return Credentials(app_key=env_k, app_secret=env_s, origin="env")

    if dotenv_path.is_file():
        values = dotenv_values(dotenv_path)
        dot_k = _clean(values.get("INNO_APP_KEY"))
        dot_s = _clean(values.get("INNO_APP_SECRET"))
        if dot_k and dot_s:
            return Credentials(app_key=dot_k, app_secret=dot_s, origin="dotenv")

    arg_k = _clean(cli_key)
    arg_s = _clean(cli_secret)
    if arg_k and arg_s:
        print(CLI_RISK_WARNING, file=sys.stderr)
        return Credentials(app_key=arg_k, app_secret=arg_s, origin="cli")

    raise CredentialError(
        "未找到 DM 凭据。请通过以下任一方式提供 INNO_APP_KEY 与 INNO_APP_SECRET：\n"
        "1. 进程环境变量（DM 云端推荐）：INNO_APP_KEY / INNO_APP_SECRET\n"
        "2. 项目根 .env 文件（本地开发推荐）：参考 .env.example\n"
        "3. 命令行兜底参数（存在日志暴露风险）：--app-key <KEY> --app-secret <SECRET>"
    )
```

- [ ] **Step 4: 运行测试确认通过并提交**

Run: `python -m pytest tests/test_config.py -v`
Expected: 5 passed

```powershell
git add bondmon/config.py tests/test_config.py
git commit -m "feat: 实现凭据三级加载与 CLI 风险提示"
```

---

### Task 4: 权限闸门探测与夹具录制 (`scripts/probe_api.py`)

> **闸门说明**：本 Task 不走 TDD，属于实测。**若任一核心端点无权限或返回字段与手册不符，必须立即停下向用户汇报，不继续后续 Task。** 后续 Task 的字段映射以本 Task 录制的 `tests/fixtures/<endpoint>.json` 为准（如与设计约定有差异，只改字段映射常量，不改函数签名）。

**Files:**
- Create: `scripts/probe_api.py`
- Create: `tests/fixtures/*.json`

- [ ] **Step 1: 创建 `scripts/probe_api.py`**

```python
"""Step 0 permission gate: probe DM PythonAPI & MCP with representative bonds and save fixtures."""
from __future__ import annotations

from datetime import date, timedelta
import json
from pathlib import Path
import sys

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


def _probe_mcp(creds, service: str, tool: str, params: dict) -> list[dict]:
    resp = requests.post(
        f"{MCP_BASE}/{service}/",
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": tool, "arguments": {"params": {**params, "user_message": f"probe {tool}"}}},
        },
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "x-app-key": creds.app_key,
            "x-app-secret": creds.app_secret,
        },
        timeout=60,
    )
    resp.raise_for_status()
    text = resp.text.strip()
    if "data:" in text:
        text = [l[5:].strip() for l in text.splitlines() if l.strip().startswith("data:")][-1]
    rpc = json.loads(text)
    res = rpc.get("result", {})
    raw = (res.get("structuredContent") or {}).get("result")
    if isinstance(raw, str):
        raw = json.loads(raw)
    if raw is None and res.get("content"):
        raw = json.loads(res["content"][0]["text"])
    return raw if isinstance(raw, list) else (raw.get("data") or raw.get("list") or [raw])


def main() -> int:
    creds = load_credentials()
    client = DMQuantApiClient(app_key=creds.app_key, app_secret=creds.app_secret, pythonic=True)
    today = date.today()
    start_7d = (today - timedelta(days=7)).isoformat()
    start_30d = (today - timedelta(days=30)).isoformat()
    end_s = today.isoformat()

    api_probes = [
        ("date_258315", "/dm-quant-func-service/api/v1/bond/market-data/date",
         {"security_id_list": ["258315.SH"], "data_source_list": [1, 3], "start_date": start_30d, "end_date": end_s}),
        ("date_102480384", "/dm-quant-func-service/api/v1/bond/market-data/date",
         {"security_id_list": ["102480384.IB"], "data_source_list": [1], "start_date": start_30d, "end_date": end_s}),
        ("bars_102480384", "/dm-quant-func-service/api/v1/bond/market-data/bars",
         {"security_id_list": ["102480384.IB"], "data_source_list": [1], "kline_type": 6, "start_datetime": start_30d, "end_datetime": end_s}),
        ("realtime_quote", "/dm-quant-func-service/api/v1/bond/market-data/realtime-quote",
         {"security_id_list": ["258315.SH", "102480384.IB"]}),
        ("valuation", "/dm-quant-func-service/api/v1/bond/valuation/data",
         {"security_id_list": ["258315.SH", "102480384.IB"], "valuation_source": 1, "start_date": start_7d, "end_date": end_s}),
        ("outstanding_bonds", "/dm-quant-func-service/api/v1/bond/basic-info/outstanding-bonds",
         {"issuer_full_name": "鲁南发展投资控股(枣庄)集团有限公司"}),
        ("basic_info", "/dm-quant-func-service/api/v1/bond/basic-info/info",
         {"security_id_list": ["258315.SH", "102480384.IB"]}),
    ]

    print(f"{'端点':<20} | {'状态':<6} | {'行数':<5} | 字段")
    print("-" * 80)
    failed = False
    for name, path, body in api_probes:
        try:
            rows = clean_records(client.post_data(body, api_path=path))
            _save_fixture(name, rows)
            cols = ", ".join(list(rows[0].keys())[:8]) if rows else ""
            print(f"{name:<20} | OK     | {len(rows):<5} | {cols}")
        except Exception as exc:
            failed = True
            print(f"{name:<20} | FAIL   | 0     | {type(exc).__name__}: {exc}")

    for name, svc, tool, params in [
        ("mcp_valuation", "bond-market", "bond_valuation",
         {"security_id_list": ["258315.SH", "102480384.IB"], "valuation_source": 1, "start_date": start_7d, "end_date": end_s}),
        ("mcp_outstanding", "bond-analysis", "bond_outstanding_bonds",
         {"issuer_full_name": "鲁南发展投资控股(枣庄)集团有限公司"}),
    ]:
        try:
            rows = _probe_mcp(creds, svc, tool, params)
            _save_fixture(name, rows)
            cols = ", ".join(list(rows[0].keys())[:8]) if rows else ""
            print(f"{name:<20} | OK     | {len(rows):<5} | {cols}")
        except Exception as exc:
            failed = True
            print(f"{name:<20} | FAIL   | 0     | {type(exc).__name__}: {exc}")

    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 2: 运行实测探测并检查夹具**

Run: `python scripts/probe_api.py`
Expected: 所有核心端点状态为 `OK`，`tests/fixtures/*.json` 生成成功，退出码 0。若任一核心端点 `FAIL`，立即停止并汇报。

- [ ] **Step 3: 提交探测脚本与夹具**

```powershell
git add scripts/probe_api.py tests/fixtures
git commit -m "chore: 权限闸门实测通过并录制接口夹具"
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
from bondmon.sources.api import ApiError, BASIC_PATH, DATE_PATH, DmApi, REALTIME_PATH, VALUATION_PATH


class FakeQuantClient:
    def __init__(self, responder=None):
        self.calls = []
        self.responder = responder or (lambda data, path: [])

    def post_data(self, data, api_path):
        self.calls.append((api_path, data))
        return self.responder(data, api_path)


def test_date_series_batches_by_5_and_windows_by_90():
    fake = FakeQuantClient(lambda d, p: [{"security_id": c} for c in d["security_id_list"]])
    api = DmApi(Credentials("k", "s", "env"), client=fake)
    codes = [f"B{i}.IB" for i in range(7)]  # 2 batches (5 + 2)
    rows = api.date_series(codes, [1, 3], date(2026, 1, 1), date(2026, 4, 15))  # 105 days -> 2 windows
    assert len(fake.calls) == 4
    assert all(p == DATE_PATH for p, _ in fake.calls)
    assert len(rows) == 14


def test_realtime_quote_batches_by_200():
    fake = FakeQuantClient(lambda d, p: [{"security_id": d["security_id_list"][0]}])
    api = DmApi(Credentials("k", "s", "env"), client=fake)
    codes = [f"B{i}.IB" for i in range(205)]
    rows = api.realtime_quote(codes)
    assert len(fake.calls) == 2
    assert fake.calls[0][0] == REALTIME_PATH
    assert len(fake.calls[0][1]["security_id_list"]) == 200
    assert len(rows) == 2


def test_valuation_windows_by_7_days():
    fake = FakeQuantClient()
    api = DmApi(Credentials("k", "s", "env"), client=fake)
    api.valuation(["258315.SH"], 1, date(2026, 12, 1), date(2026, 12, 10))
    assert len(fake.calls) == 2
    assert fake.calls[0][0] == VALUATION_PATH


def test_error_classification_permission_and_rate_limit():
    fake_perm = FakeQuantClient(lambda d, p: (_ for _ in ()).throw(RuntimeError("HTTP 403 无权限")))
    api = DmApi(Credentials("k", "s", "env"), client=fake_perm)
    with pytest.raises(ApiError) as exc:
        api.basic_info(codes=["258315.SH"])
    assert exc.value.kind == "permission"

    fake_rl = FakeQuantClient(lambda d, p: (_ for _ in ()).throw(RuntimeError("429 限流")))
    api2 = DmApi(Credentials("k", "s", "env"), client=fake_rl)
    with pytest.raises(ApiError) as exc2:
        api2.basic_info(codes=["258315.SH"])
    assert exc2.value.kind == "rate_limit"
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_api.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'bondmon.sources'`)

- [ ] **Step 3: 实现 `bondmon/sources/__init__.py` 与 `bondmon/sources/api.py`**

`bondmon/sources/__init__.py`：
```python
"""Data source clients (DM PythonAPI & DM MCP)."""
```

`bondmon/sources/api.py`：
```python
"""DM PythonAPI wrapper with automatic batching, date-window splitting, and error classification."""
from __future__ import annotations

from datetime import date
import time
from typing import Any

import requests

from bondmon.config import Credentials
from bondmon.util import chunks, clean_records, date_windows

PREFIX = "/dm-quant-func-service/api/v1"
DATE_PATH = f"{PREFIX}/bond/market-data/date"
BARS_PATH = f"{PREFIX}/bond/market-data/bars"
REALTIME_PATH = f"{PREFIX}/bond/market-data/realtime-quote"
VALUATION_PATH = f"{PREFIX}/bond/valuation/data"
OUTSTANDING_PATH = f"{PREFIX}/bond/basic-info/outstanding-bonds"
BASIC_PATH = f"{PREFIX}/bond/basic-info/info"

KLINE_MAX_DAYS = {1: 1, 2: 7, 3: 14, 4: 31, 5: 62, 6: 365, 7: 730, 8: 1095}


class ApiError(Exception):
    def __init__(self, message: str, kind: str = "other") -> None:
        super().__init__(message)
        self.kind = kind


def _classify_error(exc: Exception) -> str:
    msg = str(exc)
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
                if kind in ("permission", "rate_limit"):
                    raise ApiError(f"{path} 调用失败 ({kind})", kind=kind) from exc
                last_exc = exc
                if attempt < 2 and kind == "network":
                    time.sleep(0.2 * (attempt + 1))
                    continue
                raise ApiError(f"{path} 调用失败: {type(exc).__name__}", kind=kind) from exc
        raise ApiError(f"{path} 调用失败: {type(last_exc).__name__}", kind="other")

    def date_series(
        self, codes: list[str], sources: list[int], start: date, end: date
    ) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for batch in chunks(codes, 5):
            for ws, we in date_windows(start, end, 90):
                out.extend(
                    self._post(
                        {
                            "security_id_list": batch,
                            "data_source_list": sources,
                            "start_date": ws.isoformat(),
                            "end_date": we.isoformat(),
                        },
                        DATE_PATH,
                    )
                )
        return out

    def bars(
        self, codes: list[str], kline_type: int, start: date, end: date
    ) -> list[dict[str, Any]]:
        max_days = KLINE_MAX_DAYS[kline_type]
        out: list[dict[str, Any]] = []
        for batch in chunks(codes, 5):
            for ws, we in date_windows(start, end, max_days):
                out.extend(
                    self._post(
                        {
                            "security_id_list": batch,
                            "data_source_list": [1],
                            "kline_type": kline_type,
                            "start_datetime": ws.isoformat(),
                            "end_datetime": we.isoformat(),
                        },
                        BARS_PATH,
                    )
                )
        return out

    def realtime_quote(self, codes: list[str]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for batch in chunks(codes, 200):
            out.extend(self._post({"security_id_list": batch}, REALTIME_PATH))
        return out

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
        body: dict[str, Any] = {}
        if society_code:
            body["society_code"] = society_code
        elif issuer_full_name:
            body["issuer_full_name"] = issuer_full_name
        return self._post(body, OUTSTANDING_PATH)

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
Expected: 4 passed

```powershell
git add bondmon/sources/__init__.py bondmon/sources/api.py tests/test_api.py
git commit -m "feat: 实现 DM PythonAPI 封装与自动分批切窗"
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


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = 0

    def post(self, url, json=None, headers=None, timeout=None):
        self.calls += 1
        return self.responses.pop(0)


def test_mcp_parses_sse_and_structured_content():
    payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "result": {
            "structuredContent": {
                "result": json.dumps({"data": [{"security_id": "258315.SH", "valuation_yield": 2.25}]})
            }
        },
    }
    sse = f"event: message\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
    sess = FakeSession([FakeResponse(200, sse)])
    client = McpClient(Credentials("k", "s", "env"), session=sess)
    rows = client.valuation(["258315.SH"], 1, date(2026, 12, 1), date(2026, 12, 7))
    assert rows == [{"security_id": "258315.SH", "valuation_yield": 2.25}]


def test_mcp_parses_plain_json_content_text():
    payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "result": {"content": [{"type": "text", "text": json.dumps([{"security_id": "258315.SH"}])}]},
    }
    sess = FakeSession([FakeResponse(200, json.dumps(payload))])
    client = McpClient(Credentials("k", "s", "env"), session=sess)
    rows = client.outstanding_bonds("鲁南发展投资控股(枣庄)集团有限公司")
    assert rows == [{"security_id": "258315.SH"}]


def test_mcp_429_circuit_breaker_stops_subsequent_calls():
    sess = FakeSession([FakeResponse(429, "GW-000-4005 额度已耗尽"), FakeResponse(200, "{}")])
    client = McpClient(Credentials("k", "s", "env"), session=sess)
    with pytest.raises(McpRateLimited):
        client.basic_info(["258315.SH"])
    with pytest.raises(McpRateLimited):
        client.basic_info(["258315.SH"])
    assert sess.calls == 1
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_mcp.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'bondmon.sources.mcp'`)

- [ ] **Step 3: 实现 `bondmon/sources/mcp.py`**

```python
"""Stateless Streamable-HTTP MCP fallback client with 429/GW-000-4005 circuit breaker."""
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
    if text.startswith("event:") or "\ndata:" in text or text.startswith("data:"):
        chunks = [line.strip()[5:].strip() for line in text.splitlines() if line.strip().startswith("data:")]
        text = chunks[-1] if chunks else ""
    if not text:
        return None
    try:
        return json.loads(text)
    except ValueError:
        return None


def _extract_rows(payload: Any) -> list[dict[str, Any]]:
    if payload is None:
        return []
    if isinstance(payload, list):
        out: list[dict[str, Any]] = []
        for item in payload:
            if isinstance(item, dict) and isinstance(item.get("list"), list):
                out.extend(x for x in item["list"] if isinstance(x, dict))
            elif isinstance(item, dict):
                out.append(item)
        return clean_records(out)
    if isinstance(payload, dict):
        if payload.get("_error"):
            return []
        for key in ("data", "list", "items", "rows", "records", "result"):
            val = payload.get(key)
            if isinstance(val, (list, dict)):
                rows = _extract_rows(val)
                if rows:
                    return rows
        return clean_records([payload])
    return []


class McpClient:
    def __init__(
        self,
        creds: Credentials,
        session: Any = None,
        base_url: str = "https://gapi-ext.innodealing.com/dm-mcp-service/publicapi/mcp/v1",
        timeout: int = 60,
    ) -> None:
        self._creds = creds
        self._session = session or requests.Session()
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout
        self._req_id = 0
        self._tripped = False

    def call(
        self, service: str, tool: str, params: dict[str, Any], user_message: str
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
                "arguments": {"params": {**params, "user_message": user_message}},
            },
        }
        try:
            resp = self._session.post(url, json=payload, headers=headers, timeout=self._timeout)
        except requests.RequestException as exc:
            raise McpError(f"DM MCP {service}.{tool} 网络异常: {type(exc).__name__}") from exc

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
            return _extract_rows(raw)

        content = res.get("content") or []
        if content and isinstance(content[0], dict):
            txt = content[0].get("text")
            if isinstance(txt, str):
                txt = json.loads(txt)
            return _extract_rows(txt)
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
Expected: 3 passed

```powershell
git add bondmon/sources/mcp.py tests/test_mcp.py
git commit -m "feat: 实现 DM MCP 无状态兜底客户端与熔断器"
```

---

### Task 7: 数据模型与标的解析 (`bondmon/models.py`, `bondmon/resolve.py`)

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
    assert res.bonds[0].security_id == "258315.SH"
    assert res.ambiguities == []

    api_multi = FakeApi(basic_rows=[
        {"security_id": "258315.SH", "sec_short_name": "25枣庄01"},
        {"security_id": "258316.SH", "sec_short_name": "25枣庄01"},
    ])
    res2 = resolve_targets(api_multi, FakeMcp(), bonds=["25枣庄01"], issuers=[])
    assert res2.ambiguities[0].kind == "multiple"


def test_resolve_issuer_falls_back_to_mcp_and_detects_not_found():
    api = FakeApi(fail_out=True)
    mcp = FakeMcp(out_rows=[
        {"security_id": "258315.SH", "sec_short_name": "25枣庄01", "issuer_name": "鲁南发展", "society_code": "91370400"}
    ])
    res = resolve_targets(api, mcp, bonds=[], issuers=["鲁南发展"])
    assert len(res.issuers) == 1
    assert res.issuers[0].society_code == "91370400"

    res_none = resolve_targets(FakeApi(), FakeMcp(), bonds=["999999.IB"], issuers=[])
    assert res_none.ambiguities[0].kind == "not_found"
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_resolve.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'bondmon.resolve'`)

- [ ] **Step 3: 实现 `bondmon/models.py` 与 `bondmon/resolve.py`**

`bondmon/models.py`：
```python
"""Core domain dataclasses shared across resolve, fetch, analyze, and monitor."""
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
git commit -m "feat: 实现标的模型与解析（含 MCP 兜底与歧义收集）"
```

---

### Task 8: 数据拉取与统一 Schema (`bondmon/fetch.py`)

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


class FakeApi:
    def __init__(self, fail_val=False, fail_date=False):
        self.fail_val = fail_val
        self.fail_date = fail_date

    def date_series(self, codes, sources, start, end):
        if self.fail_date:
            raise ApiError("boom", kind="network")
        return [
            {
                "security_id": "258315.SH",
                "sec_short_name": "25枣庄01",
                "issue_date": "2026-12-10",
                "data_source": 3,
                "yield": 2.25,
                "net_price": 102.30,
                "avg_yield": 2.26,
                "avg_net_price": 102.28,
                "trading_num": 4,
                "trading_volume": 2000,
                "trading_amount": 2046,
                "cb_ytm": 2.20,
                "cb_nptm": 102.40,
                "cb_yte": 2.22,
                "cb_npte": 102.35,
                "cs_ytm": 2.21,
                "cs_nptm": 102.38,
            }
        ]

    def realtime_quote(self, codes):
        return [
            {
                "security_id": "258315.SH",
                "sec_short_name": "25枣庄01",
                "broker_trade_yield": 2.30,
                "broker_trade_net_price": 102.10,
                "broker_bid_yield": 2.32,
                "broker_ofr_yield": 2.28,
                "broker_trade_num": 6,
                "broker_trade_time": "14:25:00",
            }
        ]

    def valuation(self, codes, source, start, end):
        if self.fail_val:
            raise ApiError("403", kind="permission")
        return [{"security_id": "258315.SH", "valuation_yield": 2.20, "valuation_net_price": 102.40, "valuation_date": "2026-12-18"}]


class FakeMcp:
    def valuation(self, codes, source, start, end):
        return [{"security_id": "258315.SH", "valuation_yield": 2.21, "valuation_net_price": 102.39, "valuation_date": "2026-12-18"}]


def test_fetch_history_schema_basis_and_dev_bp():
    bonds = [BondRef("258315.SH", "25枣庄01")]
    rows, missing = fetch_history(
        FakeApi(), FakeMcp(), bonds, date(2026, 12, 1), date(2026, 12, 18), ["sse"], ["cb", "cs"], "yte"
    )
    assert missing == []
    r = rows[0]
    assert r["cb_yield"] == 2.22
    assert r["cb_net_price"] == 102.35
    assert round(r["dev_cb_bp"], 2) == 3.0
    assert r["source"] == "api"


def test_fetch_snapshots_falls_back_to_mcp_for_valuation():
    bonds = [BondRef("258315.SH", "25枣庄01")]
    snaps, missing = fetch_snapshots(FakeApi(fail_val=True), FakeMcp(), bonds, ["cb"], "recommend")
    assert missing == []
    s = snaps["258315.SH"]
    assert s.values["cb_yield"] == 2.21
    assert s.source["cb"] == "mcp"
    assert round(s.values["dev_cb_bp"], 2) == 9.0


def test_fetch_history_records_missing_when_batch_fails():
    bonds = [BondRef("258315.SH", "25枣庄01")]
    rows, missing = fetch_history(
        FakeApi(fail_date=True), FakeMcp(), bonds, date(2026, 12, 1), date(2026, 12, 18), ["sse"], ["cb"], "recommend"
    )
    assert rows == []
    assert len(missing) == 1 and missing[0].security_id == "258315.SH"
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_fetch.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'bondmon.fetch'`)

- [ ] **Step 3: 实现 `bondmon/fetch.py`**

```python
"""Unified data fetching layer with basis selection and API->MCP fallback."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from bondmon.models import BondRef, MissingItem, Snapshot
from bondmon.sources.api import ApiError
from bondmon.sources.mcp import McpError
from bondmon.util import chunks, to_float

PRICE_SOURCE_CODES = {"broker": 1, "sse": 3, "sh_fixed": 4, "szse": 7}
VALUATION_SOURCE_CODES = {"cb": 1, "cs": 2, "spider": 3, "cfets": 4}


def _pick_embedded_valuation(row: dict[str, Any], prefix: str, basis: str) -> tuple[float | None, float | None]:
    if basis == "ytm":
        return to_float(row.get(f"{prefix}_ytm")), to_float(row.get(f"{prefix}_nptm"))
    if basis == "yte":
        return to_float(row.get(f"{prefix}_yte")), to_float(row.get(f"{prefix}_npte"))
    y = to_float(row.get(f"{prefix}_yte"))
    p = to_float(row.get(f"{prefix}_npte"))
    if y is None:
        y = to_float(row.get(f"{prefix}_ytm"))
    if p is None:
        p = to_float(row.get(f"{prefix}_nptm"))
    return y, p


def fetch_history(
    api: Any,
    mcp: Any,
    bonds: list[BondRef],
    start: date,
    end: date,
    price_sources: list[str],
    valuations: list[str],
    basis: str = "recommend",
) -> tuple[list[dict[str, Any]], list[MissingItem]]:
    del valuations, mcp  # historical cb/cs embedded in date_series
    src_codes = [PRICE_SOURCE_CODES[s] for s in price_sources if s in PRICE_SOURCE_CODES] or [1]
    rows: list[dict[str, Any]] = []
    missing: list[MissingItem] = []

    for batch in chunks(bonds, 5):
        codes = [b.security_id for b in batch]
        try:
            raw_rows = api.date_series(codes, src_codes, start, end)
        except ApiError as exc:
            for b in batch:
                missing.append(MissingItem(b.security_id, "history", str(exc)))
            continue
        for r in raw_rows:
            y = to_float(r.get("yield"))
            cb_y, cb_p = _pick_embedded_valuation(r, "cb", basis)
            cs_y, cs_p = _pick_embedded_valuation(r, "cs", basis)
            dev_bp = round((y - cb_y) * 100, 4) if (y is not None and cb_y is not None) else None
            trade_date = str(r.get("issue_date") or r.get("trade_date") or "")
            rows.append(
                {
                    "security_id": r.get("security_id"),
                    "sec_short_name": r.get("sec_short_name"),
                    "trade_date": trade_date,
                    "data_source": r.get("data_source"),
                    "yield": y,
                    "net_price": to_float(r.get("net_price")),
                    "avg_yield": to_float(r.get("avg_yield")),
                    "avg_net_price": to_float(r.get("avg_net_price")),
                    "trading_num": to_float(r.get("trading_num")),
                    "trading_volume": to_float(r.get("trading_volume")),
                    "trading_amount": to_float(r.get("trading_amount")),
                    "cb_yield": cb_y,
                    "cb_net_price": cb_p,
                    "cs_yield": cs_y,
                    "cs_net_price": cs_p,
                    "dev_cb_bp": dev_bp,
                    "source": "api",
                    "data_time": trade_date,
                }
            )
    return rows, missing


def _pick_val_row(rows: list[dict[str, Any]], basis: str) -> dict[str, Any] | None:
    if not rows:
        return None
    want = {"ytm": "到期", "yte": "行权", "recommend": "推荐"}.get(basis, "推荐")
    for r in rows:
        if want in str(r.get("valuation_type") or ""):
            return r
    return rows[0]


def fetch_snapshots(
    api: Any,
    mcp: Any,
    bonds: list[BondRef],
    valuations: list[str],
    basis: str = "recommend",
) -> tuple[dict[str, Snapshot], list[MissingItem]]:
    snaps: dict[str, Snapshot] = {
        b.security_id: Snapshot(b.security_id, b.sec_short_name, {}, {}, None) for b in bonds
    }
    missing: list[MissingItem] = []
    codes = [b.security_id for b in bonds]

    try:
        rt_rows = api.realtime_quote(codes)
        for r in rt_rows:
            sid = str(r.get("security_id") or "")
            if sid not in snaps:
                continue
            s = snaps[sid]
            s.values.update(
                {
                    "trade_yield": to_float(r.get("broker_trade_yield")),
                    "trade_net_price": to_float(r.get("broker_trade_net_price")),
                    "bid_yield": to_float(r.get("broker_bid_yield")),
                    "ofr_yield": to_float(r.get("broker_ofr_yield")),
                    "broker_trade_num": to_float(r.get("broker_trade_num")),
                }
            )
            s.source["realtime"] = "api"
            s.data_time = str(r.get("broker_trade_time") or r.get("broker_issue_time") or "") or s.data_time
    except ApiError as exc:
        for sid in codes:
            missing.append(MissingItem(sid, "realtime", str(exc)))

    end_d = date.today()
    start_d = end_d - timedelta(days=5)
    for v_name in valuations:
        v_code = VALUATION_SOURCE_CODES.get(v_name)
        if v_code is None:
            continue
        val_rows: list[dict[str, Any]] = []
        used_src = "api"
        if v_name == "cfets":
            used_src = "mcp"
            if mcp is not None:
                try:
                    val_rows = mcp.valuation(codes, v_code, start_d, end_d)
                except McpError as exc:
                    for sid in codes:
                        missing.append(MissingItem(sid, v_name, str(exc)))
        else:
            try:
                val_rows = api.valuation(codes, v_code, start_d, end_d)
            except ApiError:
                val_rows = []
            if not val_rows and mcp is not None:
                used_src = "mcp"
                try:
                    val_rows = mcp.valuation(codes, v_code, start_d, end_d)
                except McpError as exc:
                    for sid in codes:
                        missing.append(MissingItem(sid, v_name, str(exc)))

        grouped: dict[str, list[dict[str, Any]]] = {}
        for r in val_rows:
            grouped.setdefault(str(r.get("security_id") or ""), []).append(r)
        for sid, grp in grouped.items():
            if sid not in snaps:
                continue
            grp.sort(key=lambda x: str(x.get("valuation_date") or ""), reverse=True)
            picked = _pick_val_row(grp, basis)
            if not picked:
                continue
            s = snaps[sid]
            s.values[f"{v_name}_yield"] = to_float(picked.get("valuation_yield"))
            s.values[f"{v_name}_net_price"] = to_float(picked.get("valuation_net_price"))
            s.source[v_name] = used_src
            s.data_time = s.data_time or str(picked.get("valuation_date") or "")

    for s in snaps.values():
        ty = s.values.get("trade_yield")
        cby = s.values.get("cb_yield")
        s.values["dev_cb_bp"] = round((ty - cby) * 100, 4) if (ty is not None and cby is not None) else None

    return snaps, missing
```

- [ ] **Step 4: 运行测试确认通过并提交**

Run: `python -m pytest tests/test_fetch.py -v`
Expected: 3 passed

```powershell
git add bondmon/fetch.py tests/test_fetch.py
git commit -m "feat: 实现统一取数层与估值 MCP 兜底"
```

---

### Task 9: 区间分析模块 (`bondmon/analyze.py`)

**Files:**
- Create: `bondmon/analyze.py`
- Test: `tests/test_analyze.py`

- [ ] **Step 1: 写失败测试 `tests/test_analyze.py`**

```python
from __future__ import annotations

from bondmon.analyze import summarize


def test_summarize_computes_change_bp_and_totals():
    rows = [
        {"security_id": "258315.SH", "sec_short_name": "25枣庄01", "trade_date": "2026-12-01", "yield": 2.20, "trading_volume": 1000, "trading_amount": 1020, "dev_cb_bp": 2.0},
        {"security_id": "258315.SH", "sec_short_name": "25枣庄01", "trade_date": "2026-12-02", "yield": 2.35, "trading_volume": 3000, "trading_amount": 3050, "dev_cb_bp": 6.0},
    ]
    out = summarize(rows)
    assert len(out) == 1
    s = out[0]
    assert s["first_yield"] == 2.20
    assert s["last_yield"] == 2.35
    assert s["change_bp"] == 15.0
    assert s["min_yield"] == 2.20 and s["max_yield"] == 2.35
    assert s["total_volume"] == 4000.0
    assert s["total_amount"] == 4070.0
    assert s["trade_days"] == 2
    assert s["avg_dev_cb_bp"] == 4.0
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_analyze.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'bondmon.analyze'`)

- [ ] **Step 3: 实现 `bondmon/analyze.py`**

```python
"""Interval statistics and valuation deviation summary."""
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
        yields = [r["yield"] for r in grp_sorted if r.get("yield") is not None]
        devs = [r["dev_cb_bp"] for r in grp_sorted if r.get("dev_cb_bp") is not None]
        vols = [r["trading_volume"] for r in grp_sorted if r.get("trading_volume") is not None]
        amts = [r["trading_amount"] for r in grp_sorted if r.get("trading_amount") is not None]
        first_y = yields[0] if yields else None
        last_y = yields[-1] if yields else None
        change_bp = round((last_y - first_y) * 100, 2) if (first_y is not None and last_y is not None) else None
        summaries.append(
            {
                "security_id": sid,
                "sec_short_name": grp_sorted[-1].get("sec_short_name"),
                "first_yield": first_y,
                "last_yield": last_y,
                "change_bp": change_bp,
                "min_yield": min(yields) if yields else None,
                "max_yield": max(yields) if yields else None,
                "total_volume": round(sum(vols), 4) if vols else 0.0,
                "total_amount": round(sum(amts), 4) if amts else 0.0,
                "trade_days": len({r.get("trade_date") for r in grp_sorted if r.get("trade_date")}),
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
git commit -m "feat: 实现区间统计分析模块"
```

---

### Task 10: 监控规则引擎与去重状态机 (`bondmon/monitor.py`)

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
    apply_dedup,
    evaluate,
    parse_rule,
    threshold_suspicious,
)


def test_parse_rule_and_suspicious_threshold():
    r1 = parse_rule("issuer:鲁南发展投资控股(枣庄)集团有限公司 trade_net_price < 100")
    assert r1.target_kind == "issuer" and r1.op == "<" and r1.threshold == 100.0
    assert threshold_suspicious(r1) is None

    r2 = parse_rule("bond:258315.SH trade_yield >= 240")
    assert threshold_suspicious(r2) is not None

    with pytest.raises(RuleError):
        parse_rule("bond:258315.SH unknown_metric > 1")


def test_evaluate_missing_and_dedup_state_machine(tmp_path):
    r = parse_rule("bond:258315.SH trade_yield > 2.40")
    snap_hit = {"258315.SH": Snapshot("258315.SH", "25枣庄01", {"trade_yield": 2.50}, {"realtime": "api"}, "14:20")}
    snap_ok = {"258315.SH": Snapshot("258315.SH", "25枣庄01", {"trade_yield": 2.30}, {"realtime": "api"}, "14:25")}
    snap_miss = {"258315.SH": Snapshot("258315.SH", "25枣庄01", {"trade_yield": None}, {"realtime": "api"}, "14:30")}

    ev1 = evaluate([r], snap_hit, {}, {})
    n1, st1 = apply_dedup(ev1, {}, dedup=True, now="14:20")
    assert n1[0]["notify_status"] == "first_trigger"

    n2, st2 = apply_dedup(ev1, st1, dedup=True, now="14:22")
    assert n2 == []

    ev_ok = evaluate([r], snap_ok, {}, {})
    n3, st3 = apply_dedup(ev_ok, st2, dedup=True, now="14:25")
    assert n3[0]["notify_status"] == "recovered"

    ev_miss = evaluate([r], snap_miss, {}, {})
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
"""Monitoring rule parser, evaluator, deduplication state machine, and StateStore."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
from typing import Any

from bondmon.models import Snapshot

YIELD_METRICS = {"trade_yield", "bid_yield", "ofr_yield", "cb_yield", "cs_yield"}
PRICE_METRICS = {"trade_net_price", "cb_net_price", "cs_net_price"}
METRICS = YIELD_METRICS | PRICE_METRICS | {"dev_cb_bp", "trade_count_ratio", "trade_volume_ratio"}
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


def _metric_value(
    snap: Snapshot, metric: str, history_avg: dict[str, float]
) -> tuple[float | None, str | None]:
    if metric in ("trade_count_ratio", "trade_volume_ratio"):
        cnt = snap.values.get("broker_trade_num")
        avg = history_avg.get(snap.security_id)
        if cnt is None or not avg:
            return None, "缺少当日实时笔数或近20日均值"
        note = "按当日实时笔数÷近20日均笔数近似" if metric == "trade_volume_ratio" else None
        return round(cnt / avg, 4), note
    return snap.values.get(metric), None


def evaluate(
    rules: list[Rule],
    snapshots: dict[str, Snapshot],
    issuer_bonds: dict[str, list[str]],
    history_avg: dict[str, float],
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for r in rules:
        sids = [r.target] if r.target_kind == "bond" else issuer_bonds.get(r.target, [])
        if not sids:
            out.append(
                {
                    "rule_id": r.rule_id,
                    "security_id": r.target,
                    "metric": r.metric,
                    "value": None,
                    "threshold": r.threshold,
                    "op": r.op,
                    "status": "missing",
                    "reason": "未展开到存续债",
                    "source": "none",
                    "data_time": None,
                }
            )
            continue
        for sid in sids:
            snap = snapshots.get(sid)
            if snap is None:
                out.append(
                    {
                        "rule_id": r.rule_id,
                        "security_id": sid,
                        "metric": r.metric,
                        "value": None,
                        "threshold": r.threshold,
                        "op": r.op,
                        "status": "missing",
                        "reason": "未获取到快照数据",
                        "source": "none",
                        "data_time": None,
                    }
                )
                continue
            val, note = _metric_value(snap, r.metric, history_avg)
            src = ",".join(f"{k}:{v}" for k, v in sorted(snap.source.items())) or "none"
            if val is None:
                out.append(
                    {
                        "rule_id": r.rule_id,
                        "security_id": sid,
                        "metric": r.metric,
                        "value": None,
                        "threshold": r.threshold,
                        "op": r.op,
                        "status": "missing",
                        "reason": note or f"指标 {r.metric} 为空",
                        "source": src,
                        "data_time": snap.data_time,
                    }
                )
                continue
            hit = OPS[r.op](val, r.threshold)
            out.append(
                {
                    "rule_id": r.rule_id,
                    "security_id": sid,
                    "metric": r.metric,
                    "value": val,
                    "threshold": r.threshold,
                    "op": r.op,
                    "status": "triggered" if hit else "normal",
                    "reason": note or "",
                    "source": src,
                    "data_time": snap.data_time,
                }
            )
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
git commit -m "feat: 实现监控规则引擎与去重状态机"
```

---

### Task 11: 模板管理 (`bondmon/profiles.py`)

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
        "price_sources": ["broker", "sse"],
        "kline": "none",
        "valuations": ["cb"],
        "basis": "recommend",
        "outputs": ["md"],
        "rules": ["bond:258315.SH trade_net_price < 100"],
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
    assert loaded["dedup"] == "on"

    updated = update_profile(tmp_path, "模板A", {"dedup": "off"})
    assert updated["dedup"] == "off"


def test_validate_profile_missing_field_raises():
    bad = _sample_profile()
    del bad["targets"]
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
    "price_sources",
    "kline",
    "valuations",
    "basis",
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
git commit -m "feat: 实现模板读写与校验"
```

---

### Task 12: 多格式渲染层 (`bondmon/render/`)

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
    rows = [{"security_id": "258315.SH", "sec_short_name": "25枣庄01", "trade_date": "2026-12-10", "yield": 2.25, "net_price": 102.3, "trading_volume": 1000, "cb_yield": 2.20, "cs_yield": 2.21, "dev_cb_bp": 5.0, "source": "api", "data_time": "2026-12-10"}]
    sums = [{"security_id": "258315.SH", "sec_short_name": "25枣庄01", "first_yield": 2.25, "last_yield": 2.25, "change_bp": 0.0, "total_volume": 1000.0}]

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
    md_sum = render_summary([{"security_id": "258315.SH", "sec_short_name": "25枣庄01", "first_yield": 2.2, "last_yield": 2.3, "change_bp": 10.0, "total_volume": 500.0, "avg_dev_cb_bp": 3.0}], [MissingItem("102480384.IB", "history", "无成交")])
    assert "258315.SH" in md_sum and "102480384.IB" in md_sum

    quiet = render_alerts([], "鲁南净价监控", 12, "14:30")
    assert "14:30 检查 12 只券，无触发" in quiet

    alert = render_alerts([{"security_id": "258315.SH", "metric": "trade_yield", "value": 2.5, "op": ">", "threshold": 2.4, "notify_status": "first_trigger", "source": "realtime:api", "data_time": "14:30"}], "鲁南净价监控", 12, "14:30")
    assert "first_trigger" in alert and "258315.SH" in alert

    html = render_dashboard(
        [{"security_id": "258315.SH", "sec_short_name": "25枣庄01", "trade_date": "2026-12-10", "yield": 2.25, "net_price": 102.3, "cb_yield": 2.20, "cs_yield": 2.21, "trading_volume": 1000}],
        [{"security_id": "258315.SH", "sec_short_name": "25枣庄01"}],
        "测试看板",
    )
    assert "echarts" in html and "导出 PNG" in html and "chart_258315_SH" in html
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
    lines = ["# 债券行情与估值分析摘要", "", "| 债券代码 | 简称 | 期初收益率(%) | 期末收益率(%) | 变动(BP) | 成交量 | 均偏离中债(BP) |", "|---|---|---:|---:|---:|---:|---:|"]
    for s in summaries:
        lines.append(
            f"| {s.get('security_id')} | {s.get('sec_short_name') or ''} | "
            f"{s.get('first_yield')} | {s.get('last_yield')} | {s.get('change_bp')} | "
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
"""Single-file offline ECharts dashboard with PNG export button."""
from __future__ import annotations

from html import escape
import json
from pathlib import Path
import re
from typing import Any

ECHARTS_JS_PATH = Path(__file__).resolve().parent / "assets" / "echarts.min.js"


def _dom_id(sid: str) -> str:
    return "chart_" + re.sub(r"[^0-9A-Za-z_]", "_", sid)


def render_dashboard(rows: list[dict[str, Any]], summaries: list[dict[str, Any]], title: str) -> str:
    echarts_js = ECHARTS_JS_PATH.read_text(encoding="utf-8")
    grouped: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        sid = str(r.get("security_id") or "")
        if sid:
            grouped.setdefault(sid, []).append(r)

    cards_html: list[str] = []
    scripts: list[str] = []
    for sid, grp in grouped.items():
        grp.sort(key=lambda x: str(x.get("trade_date") or ""))
        cid = _dom_id(sid)
        name = grp[-1].get("sec_short_name") or sid
        dates = [g.get("trade_date") for g in grp]
        y_vals = [g.get("yield") for g in grp]
        p_vals = [g.get("net_price") for g in grp]
        cb_vals = [g.get("cb_yield") for g in grp]
        cs_vals = [g.get("cs_yield") for g in grp]
        vols = [g.get("trading_volume") or 0 for g in grp]
        cards_html.append(
            f'<div class="card"><div class="card-head"><h3>{escape(sid)} {escape(str(name))}</h3>'
            f'<button onclick="exportPng(\'{cid}\', \'{escape(sid)}\')">导出 PNG</button></div>'
            f'<div id="{cid}" class="chart"></div></div>'
        )
        option = {
            "tooltip": {"trigger": "axis", "axisPointer": {"type": "cross"}},
            "legend": {"data": ["成交收益率", "中债估值", "中证估值", "成交净价", "成交量"]},
            "axisPointer": {"link": [{"xAxisIndex": "all"}]},
            "grid": [{"left": 60, "right": 60, "top": 40, "height": "48%"}, {"left": 60, "right": 60, "top": "66%", "height": "22%"}],
            "xAxis": [{"type": "category", "data": dates, "gridIndex": 0}, {"type": "category", "data": dates, "gridIndex": 1}],
            "yAxis": [
                {"type": "value", "name": "收益率(%)", "scale": True, "gridIndex": 0},
                {"type": "value", "name": "净价(元)", "scale": True, "gridIndex": 0},
                {"type": "value", "name": "成交量", "gridIndex": 1},
            ],
            "series": [
                {"name": "成交收益率", "type": "line", "data": y_vals, "xAxisIndex": 0, "yAxisIndex": 0},
                {"name": "中债估值", "type": "line", "data": cb_vals, "xAxisIndex": 0, "yAxisIndex": 0},
                {"name": "中证估值", "type": "line", "data": cs_vals, "xAxisIndex": 0, "yAxisIndex": 0},
                {"name": "成交净价", "type": "line", "data": p_vals, "xAxisIndex": 0, "yAxisIndex": 1},
                {"name": "成交量", "type": "bar", "data": vols, "xAxisIndex": 1, "yAxisIndex": 2},
            ],
        }
        scripts.append(f"charts['{cid}'] = echarts.init(document.getElementById('{cid}')); charts['{cid}'].setOption({json.dumps(option, ensure_ascii=False)});")

    del summaries
    return (
        f"<!DOCTYPE html><html lang='zh-CN'><head><meta charset='utf-8'><title>{escape(title)}</title>"
        "<style>body{font-family:system-ui,sans-serif;background:#f5f6f8;margin:20px;}"
        ".card{background:#fff;border-radius:8px;padding:16px;margin-bottom:20px;box-shadow:0 1px 4px rgba(0,0,0,.08);}"
        ".card-head{display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;}"
        ".chart{width:100%;height:460px;}button{padding:6px 12px;cursor:pointer;}</style></head><body>"
        f"<h2>{escape(title)}</h2>"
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
git commit -m "feat: 实现 CSV/JSON、Markdown、Excel 与离线 HTML 看板渲染"
```

---

### Task 13: CLI 主入口 (`bondmon/cli.py`)

**Files:**
- Create: `bondmon/cli.py`
- Test: `tests/test_cli.py`

- [ ] **Step 1: 写失败测试 `tests/test_cli.py`**

```python
from __future__ import annotations

import json
import pytest

from bondmon.cli import main
from bondmon.config import CredentialError
from bondmon.models import BondRef, Snapshot


def test_cli_credential_error_returns_exit_3(monkeypatch, capsys):
    def boom(*args, **kwargs):
        raise CredentialError("missing creds")
    monkeypatch.setattr("bondmon.cli.load_credentials", boom)
    rc = main(["resolve", "--bonds", "258315.SH"])
    assert rc == 3
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is False


def test_cli_precheck_returns_2_on_ambiguity(monkeypatch, capsys):
    monkeypatch.setattr("bondmon.cli.load_credentials", lambda *a, **k: type("C", (), {"app_key": "k", "app_secret": "s", "origin": "env"})())
    monkeypatch.setattr("bondmon.cli.DmApi", lambda creds: object())
    monkeypatch.setattr("bondmon.cli.McpClient", lambda creds: object())

    from bondmon.models import Ambiguity
    from bondmon.resolve import Resolution
    monkeypatch.setattr("bondmon.cli.resolve_targets", lambda *a, **k: Resolution([], [], [Ambiguity("multiple", "25枣庄", [{"security_id": "258315.SH"}], "多候选")]))

    rc = main(["precheck", "--bonds", "25枣庄", "--rules", "bond:258315.SH trade_yield > 2.4"])
    assert rc == 2
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is False and len(out["ambiguities"]) == 1


def test_cli_monitor_quiet_line_and_fetch_outputs(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr("bondmon.cli.BASE_DIR", tmp_path)
    monkeypatch.setattr("bondmon.cli.load_credentials", lambda *a, **k: type("C", (), {"app_key": "k", "app_secret": "s", "origin": "env"})())
    monkeypatch.setattr("bondmon.cli.DmApi", lambda creds: object())
    monkeypatch.setattr("bondmon.cli.McpClient", lambda creds: object())

    from bondmon.profiles import save_profile
    save_profile(tmp_path / "profiles", {
        "name": "测试模板", "mode": "schedule", "created_at": "t", "last_used_at": "t",
        "targets": {"bonds": [{"security_id": "258315.SH", "sec_short_name": "25枣庄01"}], "issuers": []},
        "window": {"lookback": "3m", "start": None, "end": None}, "price_sources": ["broker"],
        "kline": "none", "valuations": ["cb"], "basis": "recommend", "outputs": ["md"],
        "rules": ["bond:258315.SH trade_yield > 3.0"], "dedup": "on", "quiet_mode": "line", "alert_chart": "off",
    })
    monkeypatch.setattr("bondmon.cli.fetch_snapshots", lambda *a, **k: ({"258315.SH": Snapshot("258315.SH", "25枣庄01", {"trade_yield": 2.2}, {"realtime": "api"}, "14:30")}, []))

    rc = main(["monitor", "--profile", "测试模板"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert "无触发" in out["markdown"]

    from bondmon.resolve import Resolution
    monkeypatch.setattr("bondmon.cli.resolve_targets", lambda *a, **k: Resolution([BondRef("258315.SH", "25枣庄01")], [], []))
    monkeypatch.setattr("bondmon.cli.fetch_history", lambda *a, **k: ([{"security_id": "258315.SH", "sec_short_name": "25枣庄01", "trade_date": "2026-12-10", "yield": 2.25, "net_price": 102.3, "trading_volume": 1000, "trading_amount": 1020, "cb_yield": 2.2, "cs_yield": 2.21, "dev_cb_bp": 5.0, "source": "api", "data_time": "2026-12-10"}], []))
    rc2 = main(["fetch", "--bonds", "258315.SH", "--lookback", "3m", "--outputs", "csv,json,md"])
    assert rc2 == 0
    out2 = json.loads(capsys.readouterr().out)
    assert len(out2["files"]) == 3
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
import sys
from typing import Any

from bondmon.analyze import summarize
from bondmon.config import CredentialError, load_credentials
from bondmon.fetch import fetch_history, fetch_snapshots
from bondmon.models import Ambiguity, BondRef
from bondmon.monitor import RuleError, StateStore, apply_dedup, evaluate, parse_rule, threshold_suspicious
from bondmon.profiles import list_profiles, load_profile, save_profile, update_profile
from bondmon.render.excel import write_workbook
from bondmon.render.html import render_dashboard
from bondmon.render.markdown import render_alerts, render_summary
from bondmon.render.tabular import write_csv, write_json
from bondmon.resolve import resolve_targets
from bondmon.sources.api import DmApi
from bondmon.sources.mcp import McpClient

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
    p_fetch.add_argument("--price-sources", default="broker,sse,szse")
    p_fetch.add_argument("--kline", default="none")
    p_fetch.add_argument("--valuations", default="cb,cs")
    p_fetch.add_argument("--basis", default="recommend")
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
            p = json.loads(args.json)
            path = save_profile(pdir, p)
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
        if all_bonds and not ambs:
            _, missing = fetch_snapshots(api, mcp, all_bonds, _split_csv(args.valuations), args.basis)
            for m in missing:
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
            api, mcp, all_bonds, start_d, end_d, _split_csv(args.price_sources), _split_csv(args.valuations), args.basis
        )
        sums = summarize(rows)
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
            html_p.write_text(render_dashboard(rows, sums, f"债券价格成交量看板 ({run_id})"), encoding="utf-8")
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
        snaps, _ = fetch_snapshots(api, mcp, unique_bonds, prof.get("valuations", ["cb"]), prof.get("basis", "recommend"))
        rules = [parse_rule(r) for r in prof.get("rules", [])]
        evals = evaluate(rules, snaps, issuer_map, {})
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
git commit -m "feat: 实现 CLI 主入口与子命令"
```

---

### Task 14: 编写对话协议 `SKILL.md`

**Files:**
- Create: `SKILL.md`

- [ ] **Step 1: 创建 `SKILL.md`**

```markdown
---
name: bondprice-monitor
description: 债券取数、价格成交量看板与定时阈值监控技能。当用户提到查询债券/发行人成交价、估值走势、价格成交量看板，或设置/执行债券收益率与净价定时监控提醒时触发。
---

# Bondprice-monitor 对话协议

所有取数、计算、规则判断与渲染均由 `python -m bondmon` 完成；本技能只负责自然语言意图识别、批量提问引导与参数映射。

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
- **基于模板修改部分项**（多选：标的 / 时间区间 / 价源 / 估值源与口径 / 产物 / 监控规则）
- **新建配置**

## 4. 一次性模式（once）批量提问

若新建配置，使用提问工具一次性批量询问以下 4 项（时间区间每次必问）：
1. **时间区间**：`1m`（近1个月）/ `3m`（近3个月）/ `6m`（近6个月）/ `1y`（近1年）/ 自定义起止日期
2. **价源范围**（多选）：`broker`（市场报价）/ `sse`（上交所）/ `sh_fixed`（上固收）/ `szse`（深交所）
3. **估值源与口径**：`cb`（中债）/ `cs`（中证）/ `spider`（上清所）+ `recommend`（推荐）/ `ytm`（到期）/ `yte`（行权）
4. **产物形态**（多选）：`csv`、`json`、`html`（交互看板，可导出PNG）、`md`（分析摘要）、`xlsx`（Excel）

执行：`python -m bondmon fetch --bonds ... --issuers ... --lookback ... --price-sources ... --valuations ... --basis ... --outputs ...`

## 5. 定时监控模式（schedule）先消歧再布置

1. **预检**：先调用 `python -m bondmon precheck --bonds ... --issuers ... --rules "..."`。
2. **消歧**：若退出码为 `2`，把 `ambiguities` 合并为**一次**提问工具批量选择消除，并重新运行 `precheck`，直到返回 `ok: true`。
3. **确认监控选项**（一次批量提问）：
   - 去重：`on`（仅首次触发和恢复正常时提醒）/ `off`（每次触发都提醒）
   - 无触发输出：`line`（单行心跳）/ `summary`（全量快照）
   - 告警附图：`on` / `off`
   - 附加产物：`md` / `html` / `csv` / `json` / `xlsx`
4. **固化**：`python -m bondmon profile save --json "..."`（存解析后的唯一 `security_id` 与 `society_code`），并输出固定提示词：`运行 bondprice-monitor 模板 <模板名>`。

## 6. 定时触发运行

直接运行 `python -m bondmon monitor --profile <模板名>`。**全程不提问**；若出现异常，直接输出“需人工确认（原因）”并标为数据缺失。

## 7. 自然语言 → CLI 参数对照

| 自然语言 | CLI 参数 |
|---|---|
| “25枣庄01” / “258315.SH” | `--bonds` |
| “鲁南发展名下的债” | `--issuers` |
| “近三个月” / “今年以来” | `--lookback 3m` / `--start YYYY-01-01` |
| “只看交易所” | `--price-sources sse,sh_fixed,szse` |
| “叠加中债估值、行权口径” | `--valuations cb --basis yte` |
| “收益率高于2.4%提醒” | `--rules "bond:... trade_yield > 2.4"` |
```

- [ ] **Step 2: 提交 `SKILL.md`**

```powershell
git add SKILL.md
git commit -m "docs: 添加 SKILL.md 对话协议"
```

---

### Task 15: 编写用户手册 `README.md`

**Files:**
- Create: `README.md`

- [ ] **Step 1: 创建 `README.md`（含参数表、自然语言对照、4 个提示词案例与产物说明）**

```markdown
# Bondprice-monitor

基于 DM PythonAPI（主力）与 DM 远程 MCP（兜底）的债券价格成交量看板及阈值监控 Skill。

## 环境准备

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

凭据读取优先级：`INNO_APP_KEY` / `INNO_APP_SECRET` 环境变量 > 项目根 `.env`（参考 `.env.example`）> 命令行 `--app-key` / `--app-secret`（兜底，不落盘）。

## CLI 参数与自然语言对照表

| CLI 参数 | 取值 | 自然语言说法示例 |
|---|---|---|
| `--bonds` | 代码或简称，逗号分隔 | “25枣庄01”“258315.SH,102480384.IB” |
| `--issuers` | 发行人全称或简称 | “鲁南发展名下的债” |
| `--lookback` / `--start` `--end` | `1m`/`3m`/`6m`/`1y` 或日期 | “近三个月”“2026-10-01 到今天” |
| `--price-sources` | `broker`,`sse`,`sh_fixed`,`szse` | “只看交易所成交” |
| `--kline` | `none`,`1m`,`5m`,`15m`,`30m`,`60m`,`1d` | “看今天 5 分钟走势” |
| `--valuations` | `cb`,`cs`,`spider`,`cfets` | “叠加中债和中证估值” |
| `--basis` | `recommend`,`ytm`,`yte` | “按行权口径” |
| `--outputs` | `csv`,`json`,`html`,`md`,`xlsx` | “出交互看板和 Excel” |
| `--rules` | `<bond\|issuer>:标的 指标 比较符 阈值` | “成交收益率高于 2.4% 提醒” |
| `--dedup` | `on`,`off` | “只在首次触发和恢复正常时提醒” |
| `--quiet-mode` | `line`,`summary` | “没触发就回一行” |
| `--alert-chart` | `on`,`off` | “告警附走势图” |

## 自然语言提示词案例与产物效果

1. **一次性单券分析**：`用 bondprice-monitor 查 25枣庄01 近三个月走势，出看板和摘要`  
   产物：`output/<run_id>/dashboard.html`（收益率+中债/中证估值+净价双轴与成交量柱图，支持右上角导出 PNG）、`summary.md`。
2. **一次性主体全量导出**：`用 bondprice-monitor 看鲁南发展名下所有债，近半年，导出 Excel 和 CSV`  
   产物：`workbook.xlsx`（明细 + 区间统计双 Sheet）、`data.csv`。
3. **定时单券收益率监控**：`每天用 bondprice-monitor 监控 258315.SH 成交收益率高于 2.40% 时提醒`  
   效果：先预检消歧并固化模板；无触发输出单行心跳，越线输出告警卡片。
4. **定时主体净价 + 去重监控**：`定时用 bondprice-monitor 监控鲁南发展名下所有债净价低于 100 元，只在首次触发和恢复时提醒`  
   效果：按模板展开存续债并记录 `state/<模板>.json`，连续越线不重复打扰，恢复正常时再通知一次。

## 看板效果图

![看板样例](docs/assets/dashboard.png)
```

- [ ] **Step 2: 提交 `README.md`**

```powershell
git add README.md
git commit -m "docs: 添加 README 参数表与使用案例"
```

---

### Task 16: 端到端实测冒烟、看板截图与收尾

**Files:**
- Create: `docs/assets/dashboard.png`

- [ ] **Step 1: 运行全量单元测试**

Run: `python -m pytest -v`
Expected: 全部测试通过。

- [ ] **Step 2: 实测一次性全产物流程与定时去重冒烟**

Run (PowerShell):
```powershell
python -m bondmon fetch --issuers "鲁南发展投资控股(枣庄)集团有限公司" --lookback 3m --outputs csv,json,html,md,xlsx
```
Expected: 返回 `"ok": true`，生成 `data.csv`、`data.json`、`dashboard.html`、`summary.md`、`workbook.xlsx` 共 5 个文件。

保存测试监控模板并连续运行两次 `monitor`：
```powershell
python -m bondmon profile save --json '{"name":"冒烟净价监控","mode":"schedule","created_at":"2026-12-18T14:00:00+08:00","last_used_at":"2026-12-18T14:00:00+08:00","targets":{"bonds":[{"security_id":"258315.SH","sec_short_name":"25枣庄01"}],"issuers":[]},"window":{"lookback":"3m","start":null,"end":null},"price_sources":["broker","sse"],"kline":"none","valuations":["cb"],"basis":"recommend","outputs":["md"],"rules":["bond:258315.SH trade_net_price < 200"],"dedup":"on","quiet_mode":"line","alert_chart":"off"}'
python -m bondmon monitor --profile 冒烟净价监控
python -m bondmon monitor --profile 冒烟净价监控
```
Expected: 第一次 `notify` 包含 `first_trigger`；第二次 `notify` 为空（去重抑制），`state/冒烟净价监控.json` 已落盘。

- [ ] **Step 3: 用 Chrome headless 截取看板样例图并提交**

Run (PowerShell，将 `<run_id>` 替换为 Step 2 实际生成的目录名):
```powershell
New-Item -ItemType Directory -Force -Path docs/assets | Out-Null
& "C:\Program Files\Google\Chrome\Application\chrome.exe" --headless --screenshot=docs/assets/dashboard.png --window-size=1400,900 "file:///E:/LLMproject/Github/Bondprice-monitor/output/<run_id>/dashboard.html"
git add docs/assets/dashboard.png
git commit -m "docs: 添加看板实测样例截图"
```
Expected: `docs/assets/dashboard.png` 生成成功并提交。
