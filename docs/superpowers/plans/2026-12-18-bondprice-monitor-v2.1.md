# Bondprice-monitor v2.1 实施计划（DMaster 原生 MCP 喂数 + 信用利差 + v2 缺口修复）

> **致执行者（子 Agent）**：本计划在 v2 底座上做增量扩展，严格遵循 **TDD（先写失败测试 → 实现 → 跑通测试）**。单元测试中禁止消耗真实 DM MCP 额度，全部使用 fake/mock 或离线 JSON 夹具。

**设计依据**：`docs/superpowers/specs/2026-12-18-bondprice-monitor-design.md` § 11（v2.1 增量设计）。  
**基础测试命令**：`$env:OPENBLAS_NUM_THREADS="1"; .\.venv\Scripts\python.exe -m pytest -v`

---

## Task 1：外部 MCP 信用利差接口 `yield_spread`

**文件**：`bondmon/sources/mcp.py`、`tests/test_mcp.py`

1. **先写测试（`tests/test_mcp.py`）**：
   - 新增 `test_mcp_yield_spread_windows_and_mapping`：构造 fake session，验证 `McpClient.yield_spread(["102480384.IB"], date(2026, 12, 1), date(2026, 12, 17))`：
     - 自动按 7 天切窗（`date_windows(start, end, 7)`）调用服务 `bond-market`、工具 `bond_yield_spread_data`；
     - 请求体 `arguments` 平铺 `bond_code_list`、`start_date`、`end_date`、`user_message`；
     - 返回记录保留 `bond_code`、`bond_short_name`、`spread_date`、`bond_credit_spread_gov`、`bond_credit_spread_cdb`、`bond_excess_spread`。
2. **跑测试确认失败**：`pytest tests/test_mcp.py -v`。
3. **实现（`bondmon/sources/mcp.py`）**：
   - 在 `McpClient` 新增方法：
     ```python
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
     ```
4. **验证**：`pytest tests/test_mcp.py -v` 全绿。

---

## Task 2：平台喂数解析与多来源成交归一化 `bondmon/ingest.py`

**文件**：`bondmon/ingest.py`（新建）、`tests/test_ingest.py`（新建）

1. **先写测试（`tests/test_ingest.py`）**：
   - `test_load_and_normalize_multi_source_trades_and_basis`：
     - 输入包含同一只券同一天的 `source=1`（经纪商，含 `tkn_trade_num`/`gvn_trade_num`/`trd_trade_num`）、`source=2`（CFETS）、`source=4`（上固收），且含权债同时提供 `yield`/`closing_yte`/`closing_ytm`；
     - 验证 `normalize_platform_trades(trades, basis="ytm")` 选用 `closing_ytm`，`basis="yte"`/`"recommend"` 选用 `closing_yte` 或 `yield`；
     - 验证来源映射 `1->broker, 2->cfets, 3->sse, 4->sse_fi, 7->szse`，非经纪商 `tkn_trade_num`/`gvn_trade_num`/`trd_trade_num` 为 `None`；
     - 验证 3 条「券 × 日 × 来源」明细均完整保留。
   - `test_mark_outliers_flags_without_dropping`：
     - 验证 `|trade_yield - cb_yield| * 100 > 300.0` 或 `|trade_net_price - cb_net_price| > 5.0` 时打标 `is_outlier=True` 与中文 `outlier_note`，且行不被删除；正常成交 `is_outlier=False`、`outlier_note=""`。
2. **跑测试确认失败**：`pytest tests/test_ingest.py -v`。
3. **实现（`bondmon/ingest.py`）**：
   - `TRADE_SOURCE_NAMES = {1: "broker", 2: "cfets", 3: "sse", 4: "sse_fi", 7: "szse", "1": "broker", "2": "cfets", "3": "sse", "4": "sse_fi", "7": "szse"}`。
   - `@dataclass class IngestBundle`: `bonds: list[dict]`, `valuations: list[dict]`, `trades: list[dict]`, `realtime_quotes: list[dict]`, `spreads: list[dict]`。
   - `load_ingest(path: Path) -> IngestBundle`：UTF-8 读取 JSON，缺失键默认 `[]`。
   - `normalize_platform_trades(trades: list[dict], basis: str = "recommend") -> list[dict]`：
     - 提取 `security_id`、`sec_short_name`、`trade_date`（取前 10 位）、`trade_source`（映射 `TRADE_SOURCE_NAMES`）；
     - 收益率按 `basis` 选值：`ytm` 优先 `closing_ytm` 后 `yield`；`yte`/`recommend` 优先 `closing_yte` 后 `yield`；
     - 净价优先 `net_price` 后 `closing_net_price`；
     - 笔数提取 `trading_num`、`tkn_trade_num`、`gvn_trade_num`、`trd_trade_num`（仅 `trade_source == "broker"` 保留 TKN/GVN/TRD，否则 `None`）。
   - `mark_outliers(rows: list[dict], yield_bp_threshold: float = 300.0, price_threshold: float = 5.0) -> list[dict]`：
     - 对每行计算 `dev_bp`（若有 `trade_yield`/`yield` 与 `cb_yield`）和净价差（若有 `trade_net_price`/`net_price` 与 `cb_net_price`）；
     - 超阈则置 `is_outlier=True` 与 `outlier_note=f"疑似离群成交（偏离中债估值 {round(dev_bp, 1)} bp），建议逐笔核实"`（若仅净价超阈则写净价偏离），否则 `False` / `""`。
4. **验证**：`pytest tests/test_ingest.py -v` 全绿。

---

## Task 3：覆盖等级 `platform_mcp`、利差监控指标与离群透传

**文件**：`bondmon/models.py`、`bondmon/coverage.py`、`bondmon/monitor.py`、`tests/test_coverage.py`、`tests/test_monitor.py`

1. **先写测试**：
   - `tests/test_coverage.py`：验证 `required_coverage` 对 `trade_yield`、`trade_net_price`、`dev_cb_bp` 均包含 `"platform_mcp"`；验证 `trade_coverage(bond, public, source_mode="platform_mcp")` 返回 `"platform_mcp"`（哪怕私募债 `.SH`）。
   - `tests/test_monitor.py`：
     - 验证 `parse_rule("bond:102480384.IB spread_gov_bp > 200")`、`spread_cdb_bp`、`excess_spread_bp` 解析成功；
     - 验证 `threshold_suspicious` 对利差指标在 `[-500, 5000]` 内不报错，超出提示可疑；
     - 验证 `Snapshot` 携带 `values["is_outlier"]` / `outlier_note`（或 `Snapshot.meta`）时，`evaluate()` 返回记录保留 `is_outlier` 与 `outlier_note`。
2. **跑测试确认失败**。
3. **实现**：
   - `bondmon/coverage.py`：`trade_coverage(bond, public=None, cache=None, source_mode="auto")` 增加 `source_mode` 参数；`source_mode == "platform_mcp"` 时直接返回 `"platform_mcp"`。
   - `bondmon/monitor.py`：
     - 新增 `SPREAD_METRICS = {"spread_gov_bp", "spread_cdb_bp", "excess_spread_bp"}`，并入 `METRICS`。
     - `required_coverage(metric)`：`trade_yield`/`dev_cb_bp` 返回 `{"interbank_spot", "platform_mcp"}`；`trade_net_price` 返回 `{"interbank_spot", "exchange_daily", "platform_mcp"}`；其余（含估值与利差）返回全集。
     - `threshold_suspicious(rule)` 增加 `SPREAD_METRICS` 区间 `[-500, 5000]` 校验。
     - `evaluate()` 输出字典补充 `"is_outlier": bool(snap.values.get("_is_outlier", False))` 与 `"outlier_note": str(snap.values.get("_outlier_note") or "")`（仅在 `metric in TRADE_METRICS` 时透传或统一透传）。
4. **验证**：`pytest tests/test_coverage.py tests/test_monitor.py -v` 全绿。

---

## Task 4：`fetch.py` 集成 `--ingest`、信用利差与 `cfets` 修复

**文件**：`bondmon/fetch.py`、`tests/test_fetch.py`

1. **先写测试（`tests/test_fetch.py`）**：
   - `test_fetch_history_with_cfets_and_spreads`：验证选中 `valuations=["cb", "cfets"]` 时行数据正确写入 `cfets_yield` / `cfets_net_price`；且调用 `mcp.yield_spread` 后写入 `spread_gov_bp`、`spread_cdb_bp`、`excess_spread_bp`（当 `mcp.yield_spread` 抛 `McpError` 时仅记 `MissingItem`，不阻塞估值返回）。
   - `test_fetch_history_with_ingest_bundle_preserves_details_and_marks_outliers`：传入 `IngestBundle`（无需真实 `api`/`mcp`），验证按 `--basis` 对齐 `trade_yield`、保留 `trade_details`（分来源含 TKN/GVN）并标记 `is_outlier`。
   - `test_fetch_snapshots_with_ingest_bundle`：验证 `fetch_snapshots(..., ingest=bundle)` 用 `ingest.valuations` / `ingest.spreads` / `ingest.realtime_quotes` / `ingest.trades` 构造完整 `Snapshot`（含利差与 `_is_outlier`）。
2. **跑测试确认失败**。
3. **实现（`bondmon/fetch.py`）**：
   - `_fetch_valuations` 在 `ingest is not None and ingest.valuations` 时直接从 `ingest.valuations` 分组（按 `valuation_source` 1/2/3/4 映射回 `cb`/`cs`/`spider`/`cfets`，`_src="platform_mcp"`），否则走原 API→MCP。
   - 新增 `_fetch_spreads(mcp, codes, start, end, ingest)`：优先读 `ingest.spreads`，否则若 `mcp` 有 `yield_spread` 则调用（捕获 `McpError` 记 `MissingItem(c, "spread", ...)` 不阻塞）。
   - `fetch_history(..., ingest: IngestBundle | None = None, include_spreads: bool = True)`：
     - 行循环遍历 `("cb", "cs", "spider", "cfets")` 写入 `{v}_yield`、`{v}_net_price`（修复 v2 遗漏 `cfets`）；
     - 写入 `spread_gov_bp`、`spread_cdb_bp`、`excess_spread_bp`；
     - 若 `ingest` 有 `trades`，用 `normalize_platform_trades(ingest.trades, basis)`：明细全部进入 `trade_details` 并执行 `mark_outliers`；日度主表按优先级 `broker > cfets > sse_fi > sse > szse` 选一条聚合入 `trade_map`（同时写入 `tkn_trade_num`/`gvn_trade_num`/`trd_trade_num`/`trading_num` 并执行 `mark_outliers`）。为保持向后兼容，可新增 `fetch_history_bundle(...)` 返回 `(rows, trade_details, missing)`，让原有 `fetch_history(...)` 仍返回 `(rows, missing)` 不破坏旧测试签名！
   - `fetch_snapshots(..., ingest: IngestBundle | None = None, include_spreads: bool = True)`：支持从 `ingest` 取最新估值、利差、实时/最新成交，并计算 `_is_outlier` / `_outlier_note`。
4. **验证**：`pytest tests/test_fetch.py -v` 全绿。

---

## Task 5：`analyze.py` 补充利差统计与离群计数

**文件**：`bondmon/analyze.py`、`tests/test_analyze.py`

1. **先写测试（`tests/test_analyze.py`）**：验证存在 `spread_gov_bp`、`excess_spread_bp`、`is_outlier` 时，`summarize` 输出 `first_spread_gov_bp`、`last_spread_gov_bp`、`spread_gov_change_bp`、`avg_spread_gov_bp`、`last_excess_spread_bp`、`outlier_count`。
2. **实现（`bondmon/analyze.py`）**并跑 `pytest tests/test_analyze.py -v` 全绿。

---

## Task 6：`render/` 缺口修复、利差展示、离群高亮与分来源成交 Sheet

**文件**：`bondmon/render/html.py`、`bondmon/render/markdown.py`、`bondmon/render/excel.py`、`tests/test_render.py`

1. **先写测试（`tests/test_render.py`）**：
   - `html.py`：当 `avg_dev_cb_bp` 为 `None` 时输出 `- BP`（**绝不出现 `None BP`**）；存在 `spread_gov_bp` 时 KPI 展示利差；存在 `is_outlier=True` 时包含离群提醒标识。
   - `markdown.py`：`render_alerts(..., quiet_mode="summary", snapshots=...)` 在无触发时输出全量快照表；有 `chart_path` 时末尾附路径；有 `outlier_note` 时告警行包含该提示。
   - `excel.py`：`write_workbook(rows, summaries, path, trade_details=details)` 生成第 3 个 Sheet `成交明细(分来源)`。
2. **实现**：
   - `html.py`：`COVERAGE_EXPLAIN` 增加 `"platform_mcp"`；新增 `_fmt(val)` 辅助函数处理 `None -> "-"`；KPI 增加期末国债利差；离群成交点使用红色样式标注并附 `outlier_note`。
   - `markdown.py`：`COVERAGE_EXPLAIN` 增加 `"platform_mcp"`；`render_summary` 增加 `期末利差(BP)`、`利差变动(BP)`；`render_alerts` 支持 `quiet_mode="summary"` 与 `chart_path`。
   - `excel.py`：`write_workbook` 支持可选 `trade_details: list[dict] | None = None`。
3. **验证**：`pytest tests/test_render.py -v` 全绿。

---

## Task 7：`cli.py` 对齐参数、支持 `--ingest` 与完整消费 `monitor` 模板

**文件**：`bondmon/cli.py`、`tests/test_cli.py`

1. **先写测试（`tests/test_cli.py`）**：
   - `test_cli_ingest_runs_without_local_credentials`：在无 `INNO_APP_KEY` 且无 `.env` 的环境下，传入 `--ingest <json>` 运行 `precheck`、`fetch`、`monitor` 均返回 `0`（不报 exit 3）。
   - `test_cli_monitor_society_code_quiet_summary_and_alert_chart`：
     - 验证 `monitor` 展开主体时优先调用 `api.outstanding_bonds(society_code=...)`；
     - 验证 `--quiet-mode summary` 在无触发时输出全量快照 Markdown；
     - 验证 `--alert-chart on`（或模板 `alert_chart="on"`）且有触发时生成 `alert_dashboard.html` 并把路径写入输出 JSON `chart_path`；
     - 验证 `--dedup off` 可临时覆盖模板的 `dedup="on"`。
2. **实现（`bondmon/cli.py`）**：
   - `fetch`、`precheck`、`monitor` 增加 `--ingest`（默认 `None`）；`precheck` 增加 `--source-mode`（`auto`/`local`/`platform_mcp`）。
   - `monitor` 增加 `--dedup`、`--quiet-mode`、`--alert-chart`（默认 `None`，未传时沿用模板值）。
   - 当 `--ingest` 提供或 `precheck --source-mode platform_mcp` 时，若无本地凭据不返回退出码 3（置 `api=None, mcp=None`）。
   - `fetch` 调用 `fetch_history_bundle`，把 `trade_details` 传给 `write_workbook` 与 `render_dashboard`。
   - `monitor` 优先按 `iss.get("society_code")` 查存续债，消费 `quiet_mode`、`alert_chart` 与模板 `outputs`。
3. **验证**：`pytest tests/test_cli.py -v` 全绿。

---

## Task 8：更新 `SKILL.md` 与 `README.md`

1. **`SKILL.md`**：
   - 新增「0. 环境自动路由（DMaster 云端 vs 本地）」：说明检测到平台原生 MCP 工具（如 `bond_market_data_date`）时自动走云端模式（先调平台 MCP 落盘 `state/ingest/<run_id>.json`，再调 `bondmon ... --ingest <path>`），并明确写出 3 项平台成交口径规则（含权债按 `closing_yte` vs `closing_ytm` 对齐；TKN/GVN 仅经纪商有且无成交金额；偏离超阈值自动标注离群）。
   - 更新覆盖等级表（加入 `platform_mcp`）、指标清单（加入 `spread_gov_bp`/`spread_cdb_bp`/`excess_spread_bp`）。
2. **`README.md`**：
   - 同步 CLI 参数表（明确标注 `--ingest`、`--source-mode`、`--dedup`、`--quiet-mode`、`--alert-chart` 与模板字段的对应关系，消除 v2 漂移）；
   - 增加 DMaster 云端原生 MCP 用法与信用利差案例。

---

## Task 9：全量测试与端到端冒烟验证

1. **全量单测**：`$env:OPENBLAS_NUM_THREADS="1"; .\.venv\Scripts\python.exe -m pytest -v`（必须 100% 通过）。
2. **离线 `--ingest` 端到端冒烟**：
   - 构造临时 `state/ingest/smoke_v21.json`（含 `258315.SH` 私募债的估值 + 经纪商 TKN/GVN + 上固收 + 一笔离群成交 + 利差）；
   - 依次跑 `precheck --ingest ... --rules "bond:258315.SH trade_yield > 3.0"`（应返回 `0` 且 `coverage="platform_mcp"`）、`fetch --ingest ... --outputs csv,json,md,xlsx,html`、`monitor`（验证 `quiet_mode=summary` 与 `alert_chart=on`）。
   - 冒烟完成后清理临时测试 profile/state（或确认均在 gitignore 目录内）。
3. **本机实时利差冒烟**：`.\.venv\Scripts\python.exe -m bondmon fetch --bonds 102480384.IB --lookback 1m --valuations cb --outputs json,html`，核验 `data.json` 中 `spread_gov_bp` 非空，且不泄露任何密钥。
4. **Git 卫生检查**：`git status --short` 确认无 `.env`、`output/`、`state/` 或密钥污染。
