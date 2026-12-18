# Bondprice-monitor

基于 DM PythonAPI（估值主力）、DM 远程 MCP（兜底 + 信用利差）、`akshare`（本地公开成交补充）与 DMaster 云端原生 MCP `--ingest` 喂数的债券估值看板与阈值监控 Skill。

## 环境准备

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

凭据读取优先级（本地模式）：`INNO_APP_KEY` / `INNO_APP_SECRET` 环境变量 > 项目根 `.env`（参考 `.env.example`）> 命令行 `--app-key` / `--app-secret`（兜底，仅当次运行有效，不落盘）。DMaster 云端使用 `--ingest <json>` 时无需本地凭据。

## 数据覆盖说明

| 债券类型 / 模式 | 估值与信用利差 | 成交覆盖等级 | 说明 |
|---|---|---|---|
| DMaster 云端（`--ingest`） | ✅ 全支持 | `platform_mcp` | 平台原生 MCP 全来源成交（经纪商含 TKN/GVN/TRD、CFETS、上交所、上固收、深交所），按 `--basis` 对齐含权口径，自动标注离群成交 |
| 银行间债（`.IB`，本地） | ✅ 全支持 | `interbank_spot` | `bond_spot_deal` 当日快照（最新收益率、净价），历史需逐日运行归档 |
| 交易所公募债（`.SH`/`.SZ`，本地） | ✅ 全支持 | `exchange_daily` | 新浪日线收盘净价与成交量（无成交收益率） |
| 交易所私募 / 上固收等（本地） | ✅ 全支持 | `none` | 公开渠道无成交数据，本地禁止设置成交类监控规则 |

## CLI 参数、模板字段与自然语言对照表

| CLI 参数 | 适用子命令 | 对应模板字段 | 取值 | 自然语言说法示例 |
|---|---|---|---|---|
| `--bonds` | `resolve/fetch/precheck` | `targets.bonds` | 代码或简称，逗号分隔 | “25枣庄01”“258315.SH,102480384.IB” |
| `--issuers` | `resolve/fetch/precheck` | `targets.issuers` | 发行人全称或简称 | “鲁南发展名下的债” |
| `--lookback` / `--start` `--end` | `fetch` | `window` | `1m`/`3m`/`6m`/`1y` 或日期 | “近三个月”“2026-10-01 到今天” |
| `--valuations` | `fetch/precheck` | `valuations` | `cb`,`cs`,`spider`,`cfets` | “看中债、中证和CFETS估值” |
| `--basis` | `fetch/precheck` | `basis` | `recommend`,`ytm`,`yte` | “按行权口径” |
| `--trade-overlay` | `fetch` | `trade_overlay` | `on`,`off` | “叠加公开成交”“只看估值” |
| `--outputs` | `fetch` | `outputs` | `csv`,`json`,`html`,`md`,`xlsx` | “出交互看板和 Excel” |
| `--ingest` | `fetch/precheck/monitor` | - | JSON 文件路径 | DMaster 云端原生 MCP 落盘喂数 |
| `--source-mode` | `precheck` | - | `auto`,`local`,`platform_mcp` | 云端预检放行全来源成交规则 |
| `--rules` | `precheck` | `rules` | `<bond\|issuer>:标的 指标 比较符 阈值` | “国债利差高于 150bp 提醒” |
| `--dedup` | `monitor` | `dedup` | `on`,`off` | “只在首次触发和恢复正常时提醒” |
| `--quiet-mode` | `monitor` | `quiet_mode` | `line`,`summary` | “没触发就回一行 / 回全量快照” |
| `--alert-chart` | `monitor` | `alert_chart` | `on`,`off` | “告警附带走势图” |

## 自然语言提示词案例与产物效果

1. **一次性单券估值与利差看板**：`用 bondprice-monitor 查 102480384.IB 近一个月估值和国债利差走势，出看板和摘要`  
   产物：`output/<run_id>/dashboard.html`（估值收益率实线 + 净价柱状图 + 国债利差 KPI + 离群高亮 + 导出 PNG）、`summary.md`。
2. **DMaster 云端多来源成交导出**：`在 DMaster 用 bondprice-monitor 查 25枣庄01（258315.SH）近一月全来源成交与利差，导出 Excel`  
   产物：`workbook.xlsx`（`明细`、`区间统计`、`成交明细(分来源)` 3 个 Sheet，含经纪商 TKN/GVN/TRD 与离群提醒）。
3. **定时银行间券成交收益率 / 利差监控**：`每天用 bondprice-monitor 监控 102480384.IB 国债利差高于 150bp 时提醒，并附告警走势图`  
   效果：预检校验通过后固化模板；触发时生成 `alert_dashboard.html` 并附带路径，无触发按 `quiet_mode` 输出单行或全量快照。
4. **定时主体估值净价 + 去重监控**：`定时用 bondprice-monitor 监控鲁南发展名下所有债中债净价低于 100 元，只在首次触发和恢复时提醒`  
   效果：优先按 `society_code` 展开存续债并记录 `state/<模板>.json`，连续越线不重复打扰，恢复正常时再通知一次。

## 看板效果图

![看板样例](docs/assets/dashboard.png)
