---
name: bondprice-monitor
description: 债券估值取数、价格成交量看板、信用利差与定时阈值监控技能。当用户提到查询债券/发行人估值走势、利差、公开/平台成交叠加看板，或设置/执行债券收益率与净价定时监控提醒时触发。
---

# Bondprice-monitor 对话协议

> **核心铁律（必须严格遵守）**：
> 1. **严禁手写 HTML / ECharts / SVG / Excel / 统计脚本**。所有看板（`dashboard.html`）、Excel（`workbook.xlsx`）、摘要（`summary.md`）、CSV/JSON 与告警必须调用 `python -m bondmon` 生成并直接交付其 `output/<run_id>/` 产物。
> 2. 若 `python -m bondmon` 因缺包失败（云端 `--ingest` 模式仅依赖标准库与 `openpyxl`），先尝试 `pip install -q openpyxl`（或 `pip install -q -r requirements.txt`）；若仍失败须如实报错排查，**严禁静默绕过改为模型手写 HTML**。

## 0. 环境自动路由（DMaster 云端 vs 本地）

- **DMaster 云端模式**：若当前对话已挂载 DM 平台原生 MCP 工具（可见 `bond_market_data_date`、`bond_realtime_quote_by_source`、`bond_market_data_bars`、`bond_valuation`、`bond_yield_spread_data`、`bond_outstanding_bonds`），自动走云端模式，**固定按以下 3 步执行**：
  1. 调用平台原生 MCP 拉取全量数据（含每日买卖盘报价统计+成交 `bond_market_data_date`、当日最优 Bid/Ofr `bond_realtime_quote_by_source`、成交日 K `bond_market_data_bars(kline_type=6)`），并按下方 `--ingest` Schema 写入 `state/ingest/<run_id>.json`：
     ```json
     {
       "bonds": [{"security_id": "102585385.IB", "sec_short_name": "25大横琴MTN002", "issuer_name": "..."}],
       "valuations": [{"security_id": "102585385.IB", "valuation_date": "2026-12-17", "valuation_source": 1, "valuation_type": "推荐", "valuation_yield": 5.2763, "valuation_net_price": 96.97}],
       "trades": [{"security_id": "102585385.IB", "trade_date": "2026-12-17", "source": 1, "net_price": 96.95, "yield": 5.28, "closing_yte": 5.28, "closing_ytm": 5.30, "bid_yield": 5.30, "ofr_yield": 5.22, "bid_quote_num": 5, "ofr_quote_num": 4, "trading_num": 5, "tkn_trade_num": 3, "gvn_trade_num": 2, "trd_trade_num": 0}],
       "realtime_quotes": [{"security_id": "102585385.IB", "source": 1, "quote_time": "2026-12-18 16:20:00", "best_bid_yield": 5.35, "best_ofr_yield": 5.20, "best_bid_net_price": 96.80, "best_ofr_net_price": 97.10, "best_bid_vol": 3000, "best_ofr_vol": 2000}],
       "bars": [{"security_id": "102585385.IB", "trade_date": "2026-12-17", "source": 1, "open_yield": 5.20, "close_yield": 5.28, "high_yield": 5.32, "low_yield": 5.18, "trading_num": 5, "tkn_trade_num": 3, "gvn_trade_num": 2, "trd_trade_num": 0}],
       "spreads": [{"bond_code": "102585385.IB", "spread_date": "2026-12-17", "bond_credit_spread_gov": 423.2, "bond_credit_spread_cdb": 410.5, "bond_excess_spread": 272.2}]
     }
     ```
  2. 执行 `python -m bondmon fetch --bonds ... --lookback ... --valuations cb --basis ... --outputs ... --ingest state/ingest/<run_id>.json`（或 `precheck` / `monitor --ingest ...`），无需本地 AppKey。
  3. 读取命令返回的 `files` 列表，直接交付生成的 `dashboard.html`、`workbook.xlsx` 等文件，**不要自行重绘或改写文件名**。
  4. **平台成交口径 3 项约定**：
     - 含权债口径对齐：`--basis ytm` 取 `closing_ytm`，`--basis yte`/`recommend` 取 `closing_yte` 或 `yield`；
     - `tkn_trade_num`/`gvn_trade_num`/`trd_trade_num` 仅经纪商（`source=1`）有，且平台接口不返回成交金额；
     - 偏离中债估值超 `300 bp` 或净价偏离超 `5 元` 自动标注 `is_outlier=True`（不剔除），提醒逐笔核实。
- **本地模式**：未挂载平台原生 MCP 时，不传 `--ingest`，由 `bondmon` 自动走 DM PythonAPI + 外部 MCP（含 `bond_yield_spread_data` 信用利差）+ `akshare` 公开成交补充。

## 1. 意图识别

- 提示词包含“每天 / 定时 / 监控 / 提醒 / 预警 / 越线”→ **定时模式（schedule）**。
- 否则 → **一次性模式（once）**。

## 2. 凭据缺失兜底（仅本地模式环境变量与 `.env` 均缺失时触发）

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
3. **是否叠加成交**：`on`（叠加，云端走全来源/本地尽力而为）/ `off`（仅估值+利差）
4. **产物形态**（多选）：`csv`、`json`、`html`（交互看板，可导出PNG）、`md`（分析摘要）、`xlsx`（Excel，含分来源成交明细 Sheet）

执行：`python -m bondmon fetch --bonds ... --issuers ... --lookback ... --valuations ... --basis ... --trade-overlay ... --outputs ... [--ingest ...]`

## 5. 定时监控模式（schedule）先消歧再布置

1. **预检**：先调用 `python -m bondmon precheck --bonds ... --issuers ... --rules "..." [--ingest ... | --source-mode platform_mcp]`。
2. **消歧**：若退出码为 `2`（含标的多候选、未找到、阈值可疑、或成交类指标 `no_permission`），把 `ambiguities` 合并为**一次**提问工具批量选择消除，并重新运行 `precheck`，直到返回 `ok: true`。若目标券无成交数据覆盖（仅本地模式非 `platform_mcp` 时发生），提示用户改用估值/利差指标（`cb_yield`/`cb_net_price`/`spread_gov_bp` 等）或更换标的，**禁止保存模板**。
3. **布置前数据覆盖提醒（必须以表格形式向用户确认）**：根据 `precheck` 返回的 `data_availability`，在确认布置前用表格向用户明示提取数据类型与预计暂缺项（覆盖等级含 `platform_mcp`、`interbank_spot`、`exchange_daily`、`none`）：
   | 标的 | 覆盖等级 | 可提取数据类型 | 预计暂缺数据类型 | 原因与不缺的条件 |
   |---|---|---|---|---|
4. **确认监控选项**（一次批量提问）：
   - 去重：`on`（仅首次触发和恢复正常时提醒）/ `off`（每次触发都提醒）
   - 无触发输出：`line`（单行心跳）/ `summary`（全量快照）
   - 告警附图：`on` / `off`
   - 附加落盘产物：`xlsx`（3-Sheet Excel）/ `csv` / `json` / `html` / `md`
5. **固化**：`python -m bondmon profile save --json "..."`（存解析后的唯一 `security_id` 与 `society_code`），并输出固定提示词：`运行 bondprice-monitor 模板 <模板名>`。

## 6. 定时触发运行

直接运行 `python -m bondmon monitor --profile <模板名> [--ingest ...] [--outputs xlsx,csv]`。**全程不提问**；若模板 `outputs` 或 `--outputs` 包含 `xlsx`/`csv`/`json`/`html`/`md`，会在 `output/<run_id>/` 顺带落盘对应文件（含 3-Sheet Excel）并在末尾附带路径。若出现异常或当日无成交，直接输出“需人工确认（原因）”或“当日无成交”，标为数据缺失。

## 7. 监控指标与自然语言对照

- **估值与利差指标（全覆盖等级放行）**：`cb_yield`、`cb_net_price`、`cs_yield`、`cs_net_price`、`spider_yield`、`spider_net_price`、`cfets_yield`、`cfets_net_price`、`spread_gov_bp`（国债利差）、`spread_cdb_bp`（国开利差）、`excess_spread_bp`（超额利差）。
- **成交与报价指标（需对应覆盖）**：`trade_yield`、`dev_cb_bp`（`interbank_spot` 或 `platform_mcp`）、`trade_net_price`（`interbank_spot`、`exchange_daily` 或 `platform_mcp`）、`best_bid_yield` / `best_ofr_yield` / `best_bid_net_price` / `best_ofr_net_price`（仅 `platform_mcp`）。

| 自然语言 | CLI 参数 |
|---|---|
| “25枣庄01” / “258315.SH” | `--bonds` |
| “鲁南发展名下的债” | `--issuers` |
| “近三个月” / “今年以来” | `--lookback 3m` / `--start YYYY-01-01` |
| “看中债和CFETS估值、行权口径” | `--valuations cb,cfets --basis yte` |
| “国债利差高于 150bp 提醒” | `--rules "bond:... spread_gov_bp > 150"` |
| “最优买价收益率高于 4.5% 提醒” | `--rules "bond:... best_bid_yield > 4.5"` |
| “中债估值净价低于100提醒” | `--rules "bond:... cb_net_price < 100"` |
