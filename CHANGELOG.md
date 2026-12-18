# Changelog

## v2.2 (2026-12-18)

- **最优报价与成交日 K 接入**：接入 `bond_realtime_quote_by_source`（当日最优 Bid/Ofr 报价与量）、`bond_market_data_date` 每日买卖盘报价统计与 `bond_market_data_bars`（`kline_type=6` 成交日 K OHLC + TKN/GVN/TRD）；支持 `best_bid_yield`/`best_ofr_yield`/`best_bid_net_price`/`best_ofr_net_price` 监控指标；Excel 扩展至 5 个 Sheet（新增 `当日最优报价(Bid-Ofr)` 与 `成交日K(OHLC)`），HTML 看板新增最优 Bid/Ofr 线与成交日 K 蜡烛图。
- **定时监控顺带落盘**：`bondmon monitor` 新增 `--outputs` 参数并支持直接消费模板 `outputs`（`xlsx`/`csv`/`json`/`html`/`md`），在触发或静默检查时同步落盘 5-Sheet Excel 等产物并在回执与 Markdown 末尾列出文件路径。
- **示例产物样板包**：新增 `samples/generate_samples.py`、`samples/README.md` 与 `samples/outputs/` 全套 5 类可复现样板产物，更新 `docs/assets/dashboard.png` 效果图。
- **文档与仓库整理**：按开源交付体例重构 `README.md`，新增 `CHANGELOG.md` 与 `profiles/.gitkeep`。

## v2.1 (2026-12-18)

- **DMaster 云端原生 MCP 喂数（`--ingest`）**：新增 `bondmon/ingest.py`，支持云端原生 MCP 拉取全来源成交/估值/利差后通过 `--ingest <json>` 喂数，免本地个人 AppKey；新增 `platform_mcp` 覆盖等级放行私募债/上固收券成交监控。
- **多来源成交口径与离群标注**：保留 `broker`/`cfets`/`sse`/`sse_fi`/`szse` 分来源明细（含经纪商 `TKN`/`GVN`/`TRD`），按 `--basis` 对齐 `closing_ytm` 与 `closing_yte`/`yield`，对偏离中债估值超 `300bp` 或净价超 `5元` 自动打标 `is_outlier=True`（不剔除）。
- **信用利差全链路**：`McpClient.yield_spread` 接入 `bond_yield_spread_data`（7 天切窗），支持 `spread_gov_bp`/`spread_cdb_bp`/`excess_spread_bp` 监控与区间统计。
- **修复 v2 验收缺口**：`monitor` 完整支持 `quiet_mode=summary`、`alert_chart=on` 与优先按 `society_code` 展开主体；修复看板 `None BP` 与 `cfets` 落列；Excel 新增「成交明细(分来源)」Sheet。

## v2.0 (2026-12-18)

- 完成薄 `SKILL.md` + `bondmon` Python CLI 架构：三级凭据加载（`env` > `.env` > CLI 风险兜底）、DM PythonAPI 估值主线 + 远程 MCP 兜底、`akshare` 公开成交补充与 `spot_deal` 按日归档。
- 实现 `resolve`/`precheck`/`fetch`/`monitor`/`profile` 子命令、去重状态机、与离线 ECharts 看板（支持 PNG 导出）。
