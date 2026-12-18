# Bondprice-monitor

一个面向中国境内债券投研与信评监控的 **Skill + Python CLI（`bondmon`）**。支持 **DMaster 云端原生 MCP** 与 **本地环境（DM PythonAPI + 远程 MCP + akshare）** 双环境自动适配，提供估值曲线、信用利差、全来源成交看板与去重阈值告警。

---

## 一句话介绍

`Bondprice-monitor` 把债券标的解析、多源估值（中债/中证/上清所/CFETS）、信用利差（国债/国开/超额利差）、成交数据叠加（云端平台全来源成交 / 本地公开成交）、区间统计、去重告警状态机与 5 类产物渲染（CSV / JSON / Markdown / 3-Sheet Excel / 离线 ECharts 看板）封装为独立 CLI 与对话技能。用户只需用自然语言点名债券或发行人，其余参数通过批量选项引导确认；定时任务固化模板后全自动执行，支持顺带落盘 Excel 与离线告警走势图。

---

## 为什么需要这个项目

在日常债券跟踪与信用监控中，分析师常遇到两类痛点：

- 查估值、算利差、核对经纪商/CFETS/上固收成交、导出 Excel 和走势图往往分散在多个终端与脚本中，手工重复劳动高；
- 同一个工具既要在 **DMaster 云端工作台**（已挂载平台原生 MCP、无需个人 AppKey）运行，又要在 **本地投研环境**（仅开通部分 PythonAPI/MCP 权限 + 免费公开源补充）可用。

`Bondprice-monitor` 通过「薄 `SKILL.md` 对话层 + `bondmon` 计算层」的解耦设计解决上述问题：

- **双环境自动路由**：云端检测到平台原生 MCP 时走 `--ingest` 全来源模式；本地自动走 PythonAPI + 外部 MCP + `akshare` 补充，同一套分析、规则、去重与渲染引擎零重复。
- **不欺骗口径、不掩盖缺失**：明确区分覆盖等级（`platform_mcp` / `interbank_spot` / `exchange_daily` / `none`）；含权债按 `--basis` 对齐行权/到期口径；极端偏离成交打标 `is_outlier` 提醒逐笔核实，绝不静默丢弃。
- **定时任务零歧义 & 状态去重**：布置前强制 `precheck` 消歧与覆盖确认；运行期支持首次触发/恢复正常去重、`quiet_mode` 单行心跳或全量快照，以及顺带落盘 3-Sheet Excel。

---

## 核心特点

- ✅ **双环境无缝切换**：DMaster 云端原生 MCP `--ingest` 喂数（免个人 AppKey）+ 本地 DM PythonAPI/MCP/`akshare` 自动回退。
- ✅ **四源估值 + 含权口径**：支持中债（`cb`）、中证（`cs`）、上清所（`spider`）、CFETS（`cfets`）估值，按 `recommend` / `ytm`（到期）/ `yte`（行权）自动对齐。
- ✅ **信用利差全链路**：支持国债利差（`spread_gov_bp`）、国开利差（`spread_cdb_bp`）、超额利差（`excess_spread_bp`）区间统计、看板 KPI 与阈值监控。
- ✅ **全来源成交、最优报价与日 K**：云端模式保留经纪商（含 `TKN`/`GVN`/`TRD`）、CFETS、上交所、上固收、深交所分来源明细，接入当日最优买卖报价（`bond_realtime_quote_by_source`）、每日买卖盘报价统计（`bond_market_data_date`）与成交日 K（`bond_market_data_bars`, `kline_type=6`），偏离中债超 `300bp` 或净价超 `5元` 自动打标 `is_outlier`。
- ✅ **五类产物一键输出**：CSV、JSON、Markdown 摘要/告警（含当日最优 Bid/Ofr 表）、5-Sheet Excel（`明细`/`区间统计`/`成交明细(分来源)`/`当日最优报价(Bid-Ofr)`/`成交日K(OHLC)`）、单文件离线 ECharts 看板（支持成交日 K 蜡烛图、最优 Bid/Ofr 线与导出 PNG）。
- ✅ **定时监控与去重状态机**：支持单券/主体（`society_code` 优先）规则监控、`first_trigger`/`recovered` 状态去重、`line`/`summary` 静默输出、告警 HTML 附图与定时顺带落盘 Excel。
- ✅ **安全与防呆守卫**：三级凭据优先级（环境变量 > `.env` > CLI 风险确认兜底），`429`/`GW-000-4005` 熔断保护，严禁将密钥写入配置或日志。

---

## 适用人群

- 信用债研究与投研人员（跟踪发行人存续债估值、信用利差与异常成交）。
- 需要在 **DMaster 云端技能广场** 部署一次性分析或定时监控任务的团队。
- 需要把债券取数与看板能力集成到自有 Agent 工作流的开发者。

---

## 快速开始

要求：Python >= 3.11。

```powershell
# 1. 克隆仓库并安装依赖
git clone https://github.com/jarvislee90s-dot/Bondprice-monitor-skill.git
cd Bondprice-monitor-skill

python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 2. 本地模式配置凭据（云端 --ingest 模式可跳过）
Copy-Item .env.example .env
# 在 .env 中填入 INNO_APP_KEY 与 INNO_APP_SECRET

# 3. 一次性取数并生成看板与 Excel
$env:OPENBLAS_NUM_THREADS = "1"
.\.venv\Scripts\python.exe -m bondmon fetch --bonds 102480384.IB --lookback 1m --valuations cb,cs --outputs csv,md,xlsx,html

# 4. 生成全套离线样板产物（零额度消耗）
.\.venv\Scripts\python.exe samples\generate_samples.py
```

### 在 DMaster 云端作为 Skill 使用
将本仓库（含根目录 [SKILL.md](SKILL.md)）挂载到支持 Skill 的 Agent 工作区即可。当对话环境存在 DM 平台原生 MCP 工具（如 `bond_market_data_date`、`bond_valuation`、`bond_yield_spread_data`）时，Agent 会自动按 [SKILL.md](SKILL.md) 第 0 节先拉数落盘 `state/ingest/<run_id>.json`，再通过 `--ingest` 调用 `bondmon`。

---

## 数据覆盖与口径一览

| 运行模式 / 债券类型 | 估值与信用利差 | 成交覆盖等级 | 成交数据与关键限制 |
|---|---|---|---|
| DMaster 云端（`--ingest`） | ✅ 全支持 | `platform_mcp` | 平台原生 MCP 全来源成交（经纪商含 `TKN`/`GVN`/`TRD`，CFETS、上交所、上固收、深交所），按 `--basis` 对齐含权口径，自动标注离群成交 |
| 银行间债（`.IB`，本地） | ✅ 全支持 | `interbank_spot` | `akshare.bond_spot_deal()` 当日快照（最新收益率、净价、交易量），每日运行自动归档至 `state/spot_deal/` 逐步累积历史 |
| 交易所公募债（`.SH`/`.SZ`，本地） | ✅ 全支持 | `exchange_daily` | 新浪日线收盘净价与成交量（**无成交收益率**） |
| 交易所私募 / 上固收等（本地） | ✅ 全支持 | `none` | 公开渠道无成交数据，本地 `precheck` 禁止设置成交类监控规则 |

> **平台成交 3 项口径提示**：① 含权债 `yield`/`closing_yte` 为行权收益率、`closing_ytm` 为到期收益率，切勿混用；② `tkn_trade_num`/`gvn_trade_num`/`trd_trade_num` 仅经纪商（`source=1`）有，且平台接口不返回成交金额；③ 极低净价或高收益率成交可能为特殊条款/处置成交，系统默认保留并打标 `is_outlier=True` 提示核实。

---

## 架构

```text
用户自然语言（“查某券近一月估值与利差” / “每天监控某主体净价低于100”）
        ↓
  SKILL.md（意图识别 → 批量选项提问 → 双环境自动路由）
        ├── DMaster 云端路径：平台原生 MCP（全来源成交 / 估值 / 利差 / 存续债）→ state/ingest/*.json
        └── 本地/外部路径  ：DM PythonAPI（估值主力）→ 外部 MCP（兜底 + 信用利差）→ akshare（公开成交）
        ↓
  bondmon CLI（resolve / precheck / fetch / monitor / profile）
        ├── ingest.py / fetch.py / coverage.py   （多来源归一化、口径对齐、离群打标、覆盖判定）
        ├── analyze.py / monitor.py              （区间统计、规则解析、去重状态机 state/*.json）
        └── render/（tabular / markdown / excel / html）
        ↓
  output/<run_id>/（data.csv, data.json, summary.md, workbook.xlsx, dashboard.html, alert_dashboard.html）
```

---

## 文件结构

```text
Bondprice-monitor-skill/
├── SKILL.md                     # Agent 对话协议：意图识别、双环境路由、批量提问、参数映射
├── README.md                    # 项目总览、架构、参数表、用例与样板索引
├── CHANGELOG.md                 # 版本演进记录（v2.0 → v2.2）
├── pyproject.toml               # 包配置与依赖声明
├── requirements.txt             # 运行依赖（含 dm_quant_api_client / akshare / openpyxl 等）
├── .env.example                 # 凭据环境变量模板（不含真实密钥）
├── bondmon/                     # 核心 Python 包
│   ├── cli.py                   # CLI 主入口：resolve / fetch / precheck / monitor / profile
│   ├── config.py                # 三级凭据加载（env > .env > CLI 参数兜底）
│   ├── models.py                # 数据模型（BondRef / IssuerRef / Ambiguity / MissingItem / Snapshot）
│   ├── resolve.py               # 代码/简称/发行人解析与歧义检测
│   ├── coverage.py              # 成交覆盖等级判定（platform_mcp / interbank_spot / exchange_daily / none）
│   ├── ingest.py                # 云端原生 MCP --ingest 解析、多来源成交归一化与离群打标
│   ├── fetch.py                 # 统一取数层（估值、信用利差、成交叠加与历史归档）
│   ├── analyze.py               # 区间统计（期初/期末/变动/最值/利差统计/离群计数）
│   ├── monitor.py               # 监控规则引擎、覆盖校验与首次/恢复去重状态机
│   ├── profiles.py              # 监控与取数模板读写（profiles/*.json）
│   ├── util.py                  # 分批（200）、闭区间切窗（7 天）、NaN 清洗与安全转换
│   ├── sources/
│   │   ├── api.py               # DM PythonAPI 封装（valuation / outstanding_bonds / basic_info）
│   │   ├── mcp.py               # DM 远程 MCP 客户端（平铺参数、SSE 拼接、yield_spread、429 熔断）
│   │   └── public.py            # akshare 公开成交补充与 state/spot_deal/YYYY-MM-DD.json 归档
│   └── render/
│       ├── tabular.py           # CSV / JSON 导出
│       ├── markdown.py          # 区间摘要、覆盖说明与告警/快照 Markdown 渲染
│       ├── excel.py             # 3-Sheet Excel 工作簿（明细 / 区间统计 / 成交明细(分来源)）
│       ├── html.py              # 单文件离线 ECharts 交互看板（含利差 KPI、离群高亮与导出 PNG）
│       └── assets/echarts.min.js
├── samples/                     # 可复现示例产物包
│   ├── generate_samples.py      # 离线（默认）或 --live 样板生成脚本
│   ├── README.md                # 样板目录说明
│   └── outputs/                 # 生成的 CSV / MD / 3-Sheet XLSX / HTML / 告警样例
├── docs/
│   ├── assets/dashboard.png     # 新版看板效果图
│   └── superpowers/             # 设计文档（specs）与实施计划（plans）
├── profiles/                    # 固化模板目录（含 .gitkeep）
├── scripts/probe_sources.py     # 接口权限与结构探测脚本
└── tests/                       # 全套单元测试与离线夹具（43 项）
```

---

## CLI 参数、模板字段与自然语言对照表

| CLI 参数 | 适用子命令 | 对应模板字段 | 取值 | 自然语言说法示例 |
|---|---|---|---|---|
| `--bonds` | `resolve/fetch/precheck` | `targets.bonds` | 代码或简称，逗号分隔 | “25枣庄01”“258315.SH,102480384.IB” |
| `--issuers` | `resolve/fetch/precheck` | `targets.issuers` | 发行人全称或简称 | “鲁南发展名下的债” |
| `--lookback` / `--start` `--end` | `fetch` | `window` | `1m`/`3m`/`6m`/`1y` 或 `YYYY-MM-DD` | “近三个月”“2026-10-01 到今天” |
| `--valuations` | `fetch/precheck` | `valuations` | `cb`,`cs`,`spider`,`cfets` | “看中债、中证和CFETS估值” |
| `--basis` | `fetch/precheck` | `basis` | `recommend`,`ytm`,`yte` | “按行权口径” |
| `--trade-overlay` | `fetch` | `trade_overlay` | `on`,`off` | “叠加成交”“只看估值” |
| `--outputs` | `fetch/monitor` | `outputs` | `csv`,`json`,`html`,`md`,`xlsx` | “导出 Excel 和看板”“定时监控顺带落盘 Excel” |
| `--ingest` | `fetch/precheck/monitor` | — | JSON 文件路径 | DMaster 云端原生 MCP 落盘喂数 |
| `--source-mode` | `precheck` | — | `auto`,`local`,`platform_mcp` | 云端预检放行全来源成交规则 |
| `--rules` | `precheck` | `rules` | `<bond\|issuer>:标的 指标 比较符 阈值` | “国债利差高于 150bp 提醒” |
| `--dedup` | `monitor` | `dedup` | `on`,`off` | “只在首次触发和恢复正常时提醒” |
| `--quiet-mode` | `monitor` | `quiet_mode` | `line`,`summary` | “没触发就回一行 / 回全量快照” |
| `--alert-chart` | `monitor` | `alert_chart` | `on`,`off` | “告警附带走势图” |

---

## 凭据与安全说明

- **本地模式读取优先级**：进程环境变量（`INNO_APP_KEY` / `INNO_APP_SECRET`）> 项目根 `.env` > CLI `--app-key` / `--app-secret`（仅当次运行有效，严禁写入磁盘并在 `stderr` 输出风险提示）。
- **DMaster 云端模式**：使用 `--ingest <json>` 时无需本地凭据。
- **Git 安全**：`.env`、`output/`、`state/` 已全部加入 `.gitignore`，严禁将真实 AppKey/AppSecret 提交到版本库或打印到日志。

---

## 自然语言提示词用例与产物样板

1. **一次性单券估值与利差看板**：`用 bondprice-monitor 查 102480384.IB 近一个月估值和国债利差走势，出看板和摘要`  
   产物：[`bond_dashboard.html`](samples/outputs/bond_dashboard.html)（估值折线 + 净价柱状图 + 国债利差 KPI + 导出 PNG）、[`bond_summary.md`](samples/outputs/bond_summary.md)。
2. **DMaster 云端多来源成交、最优报价与日 K 导出**：`在 DMaster 用 bondprice-monitor 查 25大横琴MTN002 近一月估值、信用利差、当日最优 Bid/Ofr 报价与经纪商成交日 K，导出看板和 Excel`  
   产物：[`bond_report.xlsx`](samples/outputs/bond_report.xlsx)（5-Sheet Excel，含 `明细`、`区间统计`、`成交明细(分来源)`、`当日最优报价(Bid-Ofr)`、`成交日K(OHLC)`）、[`bond_dashboard.html`](samples/outputs/bond_dashboard.html)（含最优 Bid/Ofr 线与成交日 K 蜡烛图）与 [`bond_summary.md`](samples/outputs/bond_summary.md)（含当日最优买卖报价表）。
3. **定时利差 / 最优报价监控 + 顺带落盘 Excel**：`每天用 bondprice-monitor 监控 102585385.IB 最优买价收益率（best_bid_yield）高于 4.5% 或国债利差高于 200bp 时提醒，并顺带落盘 Excel 和告警走势图`  
   产物：[`monitor_alert.md`](samples/outputs/monitor_alert.md)、`workbook.xlsx`、`alert_dashboard.html`。
4. **定时主体估值净价 + 去重监控**：`定时用 bondprice-monitor 监控鲁南发展名下所有债中债净价低于 100 元，只在首次触发和恢复时提醒`  
   效果：优先按 `society_code` 展开存续债并记录 `state/<模板>.json`，连续越线不重复打扰，恢复正常时再通知一次。

完整样板说明见 [`samples/README.md`](samples/README.md)。

### 看板效果图

![看板样例](docs/assets/dashboard.png)

---

## 测试

```powershell
$env:OPENBLAS_NUM_THREADS = "1"
.\.venv\Scripts\python.exe -m pytest -v
```

全部 43 项单元测试使用离线夹具与 mock，不消耗真实 DM API/MCP 额度。

---

## 注意事项与范围外

- **本地行情权限限制**：若账号未开通 DM PythonAPI/MCP 行情订阅（`GW-000-4006`），本地模式仅能取 DM 估值/利差 + `akshare` 公开成交；完整经纪商/CFETS/上固收成交请在 DMaster 云端原生 MCP 环境使用 `--ingest` 模式。
- **范围外**：Wind 数据源、DM 网页登录/CDP 爬虫、外部消息推送通道（钉钉/飞书/企微由定时任务平台本身承接）。
