# Bondprice-monitor Skill 设计说明

> 日期：2026-12-18  
> 修订 2026-12-18 v2：行情接口无订阅，改为估值版 + akshare 公开成交补充  
> 修订 2026-12-18 v2.1：支持 DMaster 云端原生 MCP `--ingest` 喂数、信用利差与 v2 验收缺口修复  
> 仓库：`E:\LLMproject\Github\Bondprice-monitor`

---

## 1. 背景与目标

本项目从 `bond-observatory` 中提炼“债券取数 + 价格成交量看板 + 阈值监控”能力，封装为一个运行在 DM 云端的独立 Skill：

- **数据目标**：以 **DM 估值为主线 + 公开成交数据（akshare）补充**。当前账号的 DM 行情接口（`/bond/market-data/date`、`/bond/market-data/bars`、`/bond/market-data/realtime-quote`、`/bond/trade-stats`）返回 `GW-000-4006 无订阅套餐`，已从本期架构中排除。
- **运行环境**：DM 云端自动注入 `app_key` / `app_secret`（Python SDK 默认读取环境变量 `INNO_APP_KEY` / `INNO_APP_SECRET`），支持 `pip` 安装第三方依赖，支持持久化工作目录。
- **数据源约束**：不使用 Wind，不使用 DM 网页登录或 Chrome CDP。
- **两种运行模式**：
  1. **一次性模式（once）**：自然语言取数 + 区间分析 + 可选多形态产物输出。
  2. **定时监控模式（schedule）**：按固化模板定期执行，检查阈值并输出固定格式的结果或告警。
- **自然语言唯一入口**：用户只需用自然语言“唤起技能 + 债券或主体名”，其余参数与确认全部通过 agent 的提问工具（如 `ask_question`）以批量选项引导完成，尽量减少手动打字。

---

## 2. 数据源设计（DM PythonAPI 主力 + DM MCP 兜底 + akshare 公开补充）

### 2.1 主力数据源：DM PythonAPI（V2.17）

- **SDK**：`dm_quant_api_client`（whl：`http://dm-download.oss-cn-shanghai.aliyuncs.com/dm_api_client/python/0.2.3/dm_quant_api_client-0.2.3-py3-none-any.whl`，依赖 `requests`、`pandas`、`gmssl`）。
- **调用方式**：`DMQuantApiClient(pythonic=True).post_data(data, api_path)`。
- **参考手册**：`E:\LLMproject\DM_dataset\DM PythonAPI数据调用用户手册V2.17(20261016).pdf`。

可用接口映射表（`api_path` 统一前缀 `/dm-quant-func-service/api/v1`）：

| 用途 | API Path | 关键参数与限制 | MCP 兜底 |
|---|---|---|---|
| 估值（历史走势 + 最新日） | `/bond/valuation/data` | `valuation_source`：`1` 中债、`2` 中证、`3` 上清所；单次 ≤200 只券，跨度 ≤1 周（自动按 7 天切窗） | `bond-market.bond_valuation`（`valuation_source`：`1` 中债、`2` 中证、`3` 上清所、`4` CFETS） |
| 主体名下存续债 | `/bond/basic-info/outstanding-bonds` | 返回 `list` + `max_offset` 分页结构，按 `offset` / `limit=200` 翻页并展开 `list` | `bond-analysis.bond_outstanding_bonds` |
| 基础资料 / 标的解析 | `/bond/basic-info/info` | 简称、代码、发行人互查，单次 ≤200 只券 | `bond-analysis.bond_basic_info` |

### 2.2 兜底数据源：DM 远程 MCP

- **端点格式**：`https://gapi-ext.innodealing.com/dm-mcp-service/publicapi/mcp/v1/<service>/`（Streamable HTTP JSON-RPC）。
- **请求头**：`x-app-key`、`x-app-secret`、`Accept: application/json, text/event-stream`。
- **调用约定**：
  - `arguments` 必须**平铺**：业务参数与 `user_message` 处于同一层级（例如 `{"security_id_list": [...], "valuation_source": 1, "user_message": "..."}`），**不能**再包一层 `params`。
  - 响应为 SSE（`\r\n` 换行），需把同一事件内所有 `data:` 行拼接后再 `json.loads`；优先解析 `result.structuredContent.result`（JSON 字符串，解析后结构为 `{"data": [...], "output_mapping": {...}}`），回退解析 `result.content[0].text`；若 `data` 内存在 `[{"list": [...], ...}]` 分页嵌套需展开。
- **熔断保护**：遇到 HTTP `429` 或业务码 `GW-000-4005` / `额度已耗尽` 立即熔断停止，不重试死循环。
- **兜底工具与触发条件**：`bond_valuation`（含 `4` CFETS）、`bond_outstanding_bonds`、`bond_basic_info`。当 PythonAPI 出现异常抛出、权限不足，或返回为空但该券按业务预期应有数据时，自动切换 MCP 对应工具并在结果中标注 `source=mcp`。

### 2.3 已知数据缺口

1. **无经纪商报价与 bid/ofr**：不提供分经纪商报价及最优买卖报价。
2. **无逐笔成交**：不提供逐笔成交明细列表。
3. **交易所无成交收益率**：`bond_zh_hs_daily_sina` 仅返回收盘净价与成交量，无成交收益率。
4. **银行间仅当日快照**：`bond_spot_deal` 仅含当日快照（无代码、无成交时间、无历史），历史趋势需依赖每日运行归档逐步累积。
5. **私募与固收平台券无公开成交数据**：新浪交易所日线不覆盖私募债（报 `KeyError`）及上固收平台券。

### 2.4 凭据读取

- **变量名**：`INNO_APP_KEY` 与 `INNO_APP_SECRET`（与 Python SDK 默认环境变量一致）；MCP 兜底复用同一对值作为请求头 `x-app-key` 与 `x-app-secret`。
- **读取顺序**（优先级由高到低）：
  1. **进程环境变量**：DM 云端自动注入时走此路径；
  2. **项目根目录 `.env`**：本地开发使用 `python-dotenv` 加载，**不覆盖**已存在的进程环境变量；
  3. **CLI 参数（兜底）**：`--app-key` / `--app-secret` 是**向用户索取凭据的兜底**，只有前两处都没有时才允许。agent 必须先用提问工具明示风险并取得确认，选项为：①我去配置环境变量或 `.env`（推荐）②本次在对话中提供（已知风险）。风险说明须包含：key 会出现在对话记录、命令行和进程列表里，云端平台日志也可能记录；泄露后需要找 DM 重置 AppSecret。用户提供的 key 只用于当次运行，**不得写入** `profiles/`、`state/`、`output/` 或 `.env`。CLI 检测到凭据来自命令行参数时，向 `stderr` 输出风险提示，提示内容不含 key 值。
- **缺失处理**：三处均未获取到有效凭据时立即报错退出，提示上述三种配置方式，**严禁在日志或报错中回显任何密钥值**。
- **安全约束**：`.env` 与 `.env.*` 已加入 `.gitignore`，仓库仅提交 `.env.example`。

### 2.5 公开成交补充（akshare，尽力而为）

- **交易所公募债**：调用 `ak.bond_zh_hs_daily_sina(symbol=...)`，提供日线 `open/high/low/close`（净价）与 `volume`（无收益率）；私募/固收平台券不覆盖。
- **银行间现券**：调用 `ak.bond_spot_deal()` 获取当日成交快照，通过 `basic-info` 获得的 `sec_short_name` 精确匹配；每次运行把当日快照归档写入 `state/spot_deal/YYYY-MM-DD.json`（同日覆盖），历史序列从首次运行起累积。
- **云端可用性说明**：akshare 依赖新浪、中国货币网等公开站点，云端出口 IP 访问可能被限流（如货币网 HTTP 421）或拦截；拉取失败时一律标记为 `数据缺失（原因）`，不阻塞估值主线。
- **成交覆盖等级**：
  - `.IB` → `interbank_spot`
  - `.SH` / `.SZ` 且新浪日线可拉到数据 → `exchange_daily`
  - 其余（如交易所私募、上固收等） → `none`

---

## 3. 整体架构（薄 SKILL.md + Python CLI）

采用“对话层与计算层彻底分离”的架构：所有取数、分批、切窗、兜底、覆盖判定、指标计算、规则判定、去重状态与产物渲染全部在 Python CLI（`bondmon`）中实现；`SKILL.md` 仅负责自然语言意图识别、批量提问引导、参数映射与调用 CLI。

```text
E:\LLMproject\Github\Bondprice-monitor\
├── SKILL.md                  # 对话协议：意图识别 → 批量提问 → 参数映射 → CLI 调用
├── README.md                 # 参数表 / 自然语言对照 / 覆盖说明 / 提示词案例 / 产物样例
├── .gitignore
├── .env.example              # 凭据环境变量模板（不含真实密钥）
├── bondmon/
│   ├── __init__.py
│   ├── __main__.py
│   ├── cli.py                # 入口：python -m bondmon <resolve|fetch|precheck|monitor|profile>（precheck 用于定时任务预检消歧，对应 §6.4）
│   ├── config.py             # 凭据读取：进程环境变量 > 项目根 .env（python-dotenv，不覆盖已有环境变量）> CLI --app-key/--app-secret；严禁打印凭据
│   ├── util.py               # 分批、闭区间切窗、NaN 清洗、数值转换
│   ├── models.py             # 核心数据模型（BondRef/IssuerRef/Ambiguity/MissingItem/Snapshot）
│   ├── coverage.py           # 成交覆盖等级判定（interbank_spot / exchange_daily / none）
│   ├── sources/
│   │   ├── api.py            # PythonAPI 封装：valuation(7天切窗)、outstanding_bonds(分页展开)、basic_info
│   │   ├── mcp.py            # MCP 兜底客户端：平铺参数、SSE 拼接、429/GW-000-4005 熔断
│   │   └── public.py         # akshare 公开成交补充 + state/spot_deal/YYYY-MM-DD.json 归档
│   ├── resolve.py            # 简称 / 代码 / 主体名 → 标准化标的对象（含歧义候选集）
│   ├── fetch.py              # 统一数据集 schema，每行强制标注 source 与 data_time
│   ├── analyze.py            # 区间统计、成交偏离中债估值 BP、成交量统计
│   ├── monitor.py            # 规则解析校验、覆盖前置检查、阈值判定引擎、去重状态读写
│   ├── profiles.py           # 模板保存、列出、加载、按字段修改
│   └── render/
│       ├── html.py           # ECharts 单文件交互看板（内置导出 PNG 按钮，顶部显示覆盖说明）
│       ├── markdown.py       # Markdown 摘要与告警卡片
│       ├── excel.py          # Excel 多 Sheet 工作簿
│       └── tabular.py        # 统一 schema CSV / JSON 导出
├── profiles/                 # 固化的参数与监控模板（JSON）
├── state/                    # 去重状态（state/<profile>.json）与银行间快照归档（state/spot_deal/）
├── output/                   # 按 run_id 隔离的输出目录（output/<run_id>/）
└── tests/                    # 夹具单元测试与集成冒烟脚本
```

---

## 4. CLI 参数规范与自然语言对照

所有子命令共享统一的核心参数集，`README.md` 同步维护本表与自然语言映射示例：

| 参数 | 取值说明 | 自然语言示例 |
|---|---|---|
| `--bonds` | 债券代码或简称，逗号分隔 | “25枣庄01”“258315.SH,102480384.IB” |
| `--issuers` | 发行人全称或简称，逗号分隔 | “鲁南发展名下的债”“珠海格力所有存续债” |
| `--start` / `--end` / `--lookback` | `YYYY-MM-DD` 或 `1m`,`3m`,`6m`,`1y` | “近三个月”“2026-09-01 到今天” |
| `--valuations` | `cb`,`cs`,`spider`,`cfets`，逗号分隔 | “看中债和中证估值” |
| `--basis` | `recommend`,`ytm`,`yte` | “按行权口径”“到期收益率口径” |
| `--trade-overlay` | `on`,`off` | “叠加公开成交”“只看估值” |
| `--outputs` | `csv`,`json`,`html`,`md`,`xlsx`，多选 | “出交互看板和 Excel” |
| `--profile` | 模板名称 | “按上次鲁南模板运行” |
| `--rules` | 规则表达式（见第 5 节），可传多条 | “中债估值高于 2.4% 提醒” |
| `--dedup` | `on`,`off` | “只在首次触发和恢复正常时提醒” |
| `--quiet-mode` | `line`,`summary` | “没触发就只回一行” |
| `--alert-chart` | `on`,`off` | “告警时附带走势图” |
| `--mode` | `once`,`schedule` | 由用户意图自动判断 |
| `--app-key` / `--app-secret` | 仅在环境变量和 `.env` 都没有时使用 | 一般无需用户提供 |

---

## 5. 监控规则引擎

### 5.1 规则语法

```text
<bond:<代码>|issuer:<主体名>> <指标> <比较符> <阈值>
```

- 比较符支持：`>`、`>=`、`<`、`<=`。
- 示例：
  - `bond:258315.SH cb_net_price < 100`
  - `bond:102480384.IB trade_yield > 3.50`
  - `issuer:鲁南发展投资控股(枣庄)集团有限公司 cb_yield >= 2.50`
- 以 `issuer:` 开头的规则在每次运行时动态展开为该主体当前名下全部存续债。

### 5.2 指标与字段映射

| 指标名 | 单位 | 要求覆盖 | 数据来源与计算口径 |
|---|---|---|---|
| `cb_yield` / `cb_net_price` | `%` / 元 | 全部券 | `valuation`（按 `--basis` 选取推荐 / 到期 / 行权），异常时兜底 MCP |
| `cs_yield` / `cs_net_price` | `%` / 元 | 全部券 | `valuation`（按 `--basis` 选取），异常时兜底 MCP |
| `spider_yield` / `spider_net_price` | `%` / 元 | 全部券 | `valuation`（上清所），异常时兜底 MCP |
| `trade_yield` | `%` | 仅 `interbank_spot` | `bond_spot_deal` 的 `最新收益率` |
| `trade_net_price` | 元 | `interbank_spot` 或 `exchange_daily` | `interbank_spot` 取 `成交净价`；`exchange_daily` 取最新交易日 `close`（标注“日线收盘”） |
| `dev_cb_bp` | BP | 仅 `interbank_spot` | `(trade_yield - cb_yield) * 100` |

---

## 6. 交互流程与模板机制

### 6.1 意图识别

- 提示词包含“每天 / 定时 / 监控 / 提醒 / 预警 / 越线”等关键词，判定为 `schedule`（定时模式）；否则为 `once`（一次性模式）。

### 6.2 模板优先引导

当 `profiles/` 目录下已存在模板时，先发起一次单选/多选提问：

1. 直接使用最近一次模板（展示模板名与摘要）；
2. 基于模板修改部分配置（通过多选勾选需要修改的列，仅对勾选项追问）；
3. 新建本次配置。

### 6.3 一次性模式（once）引导

若选择新建或未命中模板，使用提问工具**一次性批量询问**以下 4 项（时间区间每次必问，不设静默默认）：

1. **时间区间**：`1m`（近 1 个月）/ `3m`（近 3 个月）/ `6m`（近 6 个月）/ `1y`（近 1 年）/ 自定义起止日期；
2. **估值源与口径**：中债 / 中证 / 上清所 / CFETS（可多选）+ 推荐 / 到期 / 行权口径；
3. **是否叠加公开成交**：`on`（叠加，尽力而为）/ `off`（仅估值）；
4. **产物形态**：`csv`/`json`、`html` 交互看板、`md` 文字摘要、`xlsx` 工作簿（可多选）。

运行完成后，询问用户是否将本次配置保存为模板。若用户在原始话语中明确要求“按哪次操作作为模板”，则直接保存。

### 6.4 定时监控模式（schedule）先消歧再布置

1. **首次配置与预检（dry-run）**：
   - 解析自然语言中的规则后，先执行**预检**：解析全部标的（债券简称/代码 → 唯一 `security_id`；主体名 → 唯一发行人全称 + 统一社会信用代码），校验规则语法、指标名与阈值单位（收益率 `%` / 净价 元），实测一次估值接口确认权限，并执行**成交覆盖检查**：若规则指标属于成交类且标的覆盖等级不满足，输出 `no_permission` 歧义，提示“当前数据源无该券成交数据，不能监控该指标”，必须改规则或删标的才能继续（注意区分：覆盖等级满足但当天暂无成交，属于运行时“当日无成交”，不是缺失权限）。
   - 若发现任何歧义或问题（多候选、无匹配、无权限、无成交覆盖、阈值单位可疑如收益率写成 `240`），合并为**一次**提问工具批量选择来消除；消除后重新预检，直到**零歧义**。
   - 同步通过提问工具批量确认：是否开启去重（`dedup`: `on` / `off`）、无触发输出（`line` / `summary`）、告警附图（`alert_chart`: `on` / `off`）及附加产物形式（`md` / `html` / `csv` / `json` / `xlsx`）。
2. **固化与提示词输出**：**只有预检零歧义才允许保存模板**为 `profiles/<name>.json`。模板中保存解析后的唯一标识（`security_id`、发行人全称 + 统一社会信用代码），不存原始模糊名称；随后向用户输出一句可复制使用的固定定时任务提示词，例如：`运行 Bondprice-monitor 模板 鲁南净价监控`。
3. **定时触发运行**：直接加载对应模板执行，**完全不提问**。若运行时出现新的异常（例如债券到期、主体名下债为空、接口无权限、当日无成交），不挂起等待，而是输出“需人工确认（原因）”或“当日无成交”并标记为数据缺失，**严禁**归类为“无触发”。

### 6.5 模板 Schema（`profiles/<name>.json`）

采用“债券/主体标的 + 后面一列列可选条件”的表格结构化思维存储 JSON：

```json
{
  "name": "鲁南净价监控",
  "mode": "schedule",
  "created_at": "2026-12-18T14:10:00+08:00",
  "last_used_at": "2026-12-18T14:10:00+08:00",
  "targets": {
    "bonds": [
      { "security_id": "258315.SH", "sec_short_name": "25枣庄01" }
    ],
    "issuers": [
      { "name": "鲁南发展投资控股(枣庄)集团有限公司", "society_code": "91370400MA3QPALU9G" }
    ]
  },
  "window": { "lookback": "3m", "start": null, "end": null },
  "valuations": ["cb", "cs"],
  "basis": "recommend",
  "trade_overlay": "on",
  "outputs": ["html", "csv", "md"],
  "rules": [
    "issuer:鲁南发展投资控股(枣庄)集团有限公司 cb_net_price < 100"
  ],
  "dedup": "on",
  "quiet_mode": "line",
  "alert_chart": "on"
}
```

---

## 7. 产物与输出规范

### 7.1 一次性模式产物（写入 `output/<run_id>/`）

- `data.csv` / `data.json`：统一字段 schema（含 `security_id`、`sec_short_name`、`trade_date`、`cb_yield`、`cb_net_price`、`cs_yield`、`cs_net_price`、`spider_yield`、`spider_net_price`、`trade_net_price`、`trade_yield`、`trade_volume`、`trade_source`、`dev_cb_bp`、`source`、`data_time`）。
- `dashboard.html`：单文件离线可打开的 ECharts 交互看板，页面顶部显示每只券的成交覆盖等级说明；主图展示估值收益率线（中债/中证/上清所）与净价副轴，若启用 `trade_overlay=on`，叠加交易所日线收盘净价 + 成交量柱，或银行间快照点（加权收益率散点）；右上角内置“导出 PNG”按钮。
- `summary.md`：区间估值涨跌、成交天数与成交量、偏离中债估值（BP）分布及数据缺失说明。
- `workbook.xlsx`：按明细、区间统计分 Sheet 导出。

### 7.2 定时监控模式输出

- **无触发**：
  - `quiet_mode=line`：仅输出单行状态（如 `14:30 检查 12 只券，无触发 [来源: api, 数据时间: 2026-12-18]`）。
  - `quiet_mode=summary`：输出全量监控标的最新快照表。
- **有触发（或开启去重后的首次触发 / 恢复正常）**：
  - 输出结构化告警卡片：标的、规则指标、当前值、阈值、触发状态（首次触发 / 持续触发 / 恢复正常）、数据时间、数据来源；`alert_chart=on` 时附带最近走势图。
- **去重状态持久化**：读写 `state/<profile>.json`，记录每条 `(security_id, rule_id)` 的上一次状态（`normal` / `triggered`）及触发时间。
- **数据缺失处理**：当目标券取数失败、当日无成交或关键字段为空时，明确输出 `数据缺失（原因）`，**严禁**将其归类为“无触发”。

---

## 8. 错误处理与容错边界

1. **凭据缺失**：未检测到 `INNO_APP_KEY` / `INNO_APP_SECRET`（且未传 `--app-key` / `--app-secret`）时立即报错退出，错误信息不回显任何密钥内容。
2. **API 限流或权限不足**：估值、基础资料与主体名下债自动切换至 MCP 兜底；MCP 遇 `429` / `GW-000-4005` 立即熔断；公开成交源（akshare）限流或失败时标记为数据缺失，不阻塞估值。
3. **分批请求失败**：单次 200 只分批或 7 天切窗调用中任一批次失败，在运行回执中明确列出失败批次及原因，不静默丢弃。
4. **溯源标记**：所有输出表格、JSON 与告警卡片均强制携带 `source`（`api` / `mcp` / `akshare`）和 `data_time`。

---

## 9. 测试、权限闸门与验收标准

### 9.1 第 0 步权限闸门（前置阻塞检查）

在正式开发前，逐一实测以下数据源与返回字段：
- **DM PythonAPI**：`/bond/valuation/data`、`/bond/basic-info/info`、`/bond/basic-info/outstanding-bonds`（样本：`258315.SH`、`102480384.IB`、`鲁南发展投资控股(枣庄)集团有限公司`）；
- **DM MCP**（平铺参数）：`bond_valuation`、`bond_outstanding_bonds`、`bond_basic_info`；
- **akshare 公开成交**：`bond_zh_hs_daily_sina("sh188000")`、`bond_spot_deal()`。

**若任一 DM 核心接口或 MCP 工具失败，立即停下汇报；akshare 失败记录警告但不阻塞估值主线。**

### 9.2 单元测试与冒烟验证

- **单元测试**：基于真实录制回包构建测试夹具，覆盖：200 只分批、7 天切窗、`outstanding_bonds` 分页展开、API→MCP 兜底切换、akshare 覆盖判定与 `spot_deal` 归档、规则解析与预检覆盖阻断、去重状态机、模板读写。
- **端到端冒烟**：
  1. 一次性模式：以“鲁南发展投资控股(枣庄)集团有限公司”近 3 个月数据跑通全部产物（`csv`/`json`/`html`/`md`/`xlsx`）。
  2. 预检对照：`102480384.IB` 的 `trade_yield` 规则通过预检；`258315.SH` 的 `trade_yield` 规则预检返回 `no_permission`。
  3. 定时模式：以 `cb_net_price` 规则连续运行两次 `monitor`，验证首次触发、去重抑制及状态文件落盘。

### 9.3 README 验收标准

`README.md` 必须包含：
1. 完整 CLI 参数表与取值说明；
2. 每个参数对应的自然语言表达对照表；
3. 公开成交数据覆盖说明表；
4. 至少 4 个可直接复制使用的自然语言提示词案例（一次性单券估值看板、一次性主体导出、定时银行间券成交收益率监控、定时主体估值净价+去重）及对应产物效果与样例截图。

---

## 10. 范围外（Out of Scope）

以下内容不在本 Skill 范围内：
- DM 行情接口（`date`/`bars`/`realtime-quote`/`trade-stats`，待账号开通订阅后另行立项）；
- 经纪商报价明细台与逐笔成交明细；
- Wind 数据源与本地 Excel 插件；
- DM 网页账号密码登录及 Chrome CDP 采集；
- 外部消息推送渠道（钉钉/飞书/企微等由 DM 云端定时任务平台本身负责）。

---

## 11. v2.1 增量设计（DMaster 云端原生 MCP 喂数 + 信用利差 + v2 验收缺口修复）

### 11.1 双环境架构与 `--ingest <json>` 喂数契约

- **DMaster 云端环境**：Agent 检测到平台原生挂载 MCP 工具（如 `bond_market_data_date`、`bond_realtime_quote`、`bond_valuation`、`bond_yield_spread_data`、`bond_outstanding_bonds`）时，直接调用平台 MCP 拉取全量数据并落盘至 `state/ingest/<run_id>.json`，随后传 `--ingest <path>` 给 `bondmon fetch` / `bondmon precheck` / `bondmon monitor`。云端模式无需配置个人 AppKey，不受外部 `GW-000-4006` 订阅限制。
- **本地 / 外部环境**：不传 `--ingest` 时自动走 PythonAPI + 外部 MCP + akshare 公开补充，并通过外部 MCP 已实测有权限的 `bond-market.bond_yield_spread_data` 补齐信用利差。
- **标准 `--ingest` JSON Schema**（5 个顶层字段均为可选数组）：
  ```json
  {
    "bonds": [{"security_id": "258315.SH", "sec_short_name": "25枣庄01", "issuer_name": "..."}],
    "valuations": [{"security_id": "258315.SH", "valuation_date": "2026-12-17", "valuation_source": 1, "valuation_type": "推荐", "valuation_yield": 2.35, "valuation_net_price": 102.1}],
    "trades": [{"security_id": "258315.SH", "trade_date": "2026-12-17", "source": 1, "net_price": 102.2, "yield": 2.34, "closing_yte": 2.34, "closing_ytm": 4.98, "trading_num": 3, "tkn_trade_num": 2, "gvn_trade_num": 1, "trd_trade_num": 0}],
    "realtime_quotes": [{"security_id": "258315.SH", "broker_trade_net_price": 102.2, "broker_trade_yield": 2.34, "tkn_trade_num": 2, "gvn_trade_num": 1}],
    "spreads": [{"bond_code": "258315.SH", "spread_date": "2026-12-17", "bond_credit_spread_gov": 120.5, "bond_credit_spread_cdb": 110.2, "bond_excess_spread": 85.0}]
  }
  ```

### 11.2 多来源成交归一化、口径对齐与离群标注（`bondmon/ingest.py`）

- **成交来源映射**：`1 -> broker`（经纪商）、`2 -> cfets`（外汇交易中心）、`3 -> sse`（上交所）、`4 -> sse_fi`（上固收）、`7 -> szse`（深交所）。
- **明细全保留**：按「券 × 日 × 来源」保留完整成交明细，包含 `net_price`、`yield`、`closing_yte`、`closing_ytm`、`trading_num`、`tkn_trade_num`、`gvn_trade_num`、`trd_trade_num`（非经纪商来源的 TKN/GVN/TRD 保持为 `None`）。
- **含权债口径对齐**：
  - `--basis ytm` 优先取 `closing_ytm`（回退 `yield`）；
  - `--basis yte` 或 `recommend` 优先取 `closing_yte` 或 `yield`，杜绝行权与到期口径混用放大偏离。
- **离群成交标注（不剔除）**：当 `|trade_yield - cb_yield| * 100 > 300.0`（默认阈值 `300.0` bp）或 `|trade_net_price - cb_net_price| > 5.0`（默认阈值 `5.0` 元）时，标记 `is_outlier=True` 与 `outlier_note="疑似离群成交（偏离中债估值 X bp），建议逐笔核实"`。看板高亮提醒、监控告警附注，绝不静默丢弃。
- **新增覆盖等级 `platform_mcp`**：当使用 `--ingest` 或 `precheck --source-mode platform_mcp` 时，覆盖等级判定为 `platform_mcp`，放行所有成交类监控指标（含私募债 / 上固收平台券）。

### 11.3 信用利差全链路支持

- **外部 MCP 补齐**：`bondmon/sources/mcp.py` 新增 `yield_spread(codes, start, end)`，按 7 天窗口调用 `bond-market.bond_yield_spread_data`，映射 `bond_credit_spread_gov`（国债利差 `spread_gov_bp`）、`bond_credit_spread_cdb`（国开利差 `spread_cdb_bp`）、`bond_excess_spread`（超额利差 `excess_spread_bp`）；云端通过 `--ingest.spreads` 传入。
- **统计与监控**：`analyze.summarize` 新增 `first_spread_gov_bp`、`last_spread_gov_bp`、`spread_gov_change_bp`、`avg_spread_gov_bp`、`last_excess_spread_bp`、`outlier_count`；`monitor.METRICS` 新增 `spread_gov_bp`、`spread_cdb_bp`、`excess_spread_bp`（均归属非成交类估值/利差指标，任意覆盖等级放行）。

### 11.4 修复 v2 验收发现的 4 处缺口

1. **`monitor` 完整消费模板配置**：落实 `quiet_mode`（`line` 单行心跳 / `summary` 全量快照表）、`alert_chart`（`on` 且有触发时生成离线 HTML 告警图 `output/<run_id>/alert_dashboard.html`）与模板 `outputs`。
2. **`cli.py` 与 `README.md` 参数对齐**：`monitor` 新增 `--dedup`（`on`/`off`）、`--quiet-mode`（`line`/`summary`）、`--alert-chart`（`on`/`off`）临时覆盖参数；`README.md` 清楚区分 CLI 参数与模板配置项。
3. **主体存续债优先按 `society_code` 查询**：`monitor` 展开模板中的 `issuers` 时优先使用已固化的 `society_code` 调用 `api.outstanding_bonds(society_code=...)`，再回退名称查询。
4. **渲染与估值列修复**：`html.py` 修复 KPI `None BP` 显示为 `-`，新增利差 KPI 与离群点红色高亮；`fetch_history` 补齐 `cfets_yield`/`cfets_net_price` 落列；`excel.py` 新增第 3 个 Sheet「成交明细(分来源)」（含 TKN/GVN/TRD 与离群标记）。

### 11.5 `SKILL.md` 双环境自动路由

在 `SKILL.md` 开头增加环境判定协议：若当前对话已挂载 DM 平台 MCP 工具（可见 `bond_market_data_date`），自动走 **DMaster 云端模式**（先调平台 MCP 落盘 `--ingest`，再调用 `bondmon`，并明确提示含权债口径、TKN/GVN 仅经纪商有、离群值核实 3 项口径注意事项）；否则走 **本地模式**。
