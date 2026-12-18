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
