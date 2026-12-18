# Bondprice-monitor Skill 设计说明

> 日期：2026-12-18  
> 仓库：`E:\LLMproject\Github\Bondprice-monitor`

---

## 1. 背景与目标

本项目从 `bond-observatory` 中提炼“债券取数 + 价格成交量看板 + 阈值监控”能力，封装为一个运行在 DM 云端的独立 Skill：

- **运行环境**：DM 云端自动注入 `app_key` / `app_secret`（Python SDK 默认读取环境变量 `INNO_APP_KEY` / `INNO_APP_SECRET`），支持 `pip` 安装第三方依赖，支持持久化工作目录。
- **数据源约束**：不使用 Wind，不使用 DM 网页登录或 Chrome CDP。
- **两种运行模式**：
  1. **一次性模式（once）**：自然语言取数 + 区间分析 + 可选多形态产物输出。
  2. **定时监控模式（schedule）**：按固化模板定期执行，检查阈值并输出固定格式的结果或告警。
- **自然语言唯一入口**：用户只需用自然语言“唤起技能 + 债券或主体名”，其余参数与确认全部通过 agent 的提问工具（如 `ask_question`）以批量选项引导完成，尽量减少手动打字。

---

## 2. 数据源设计（PythonAPI 主力 + MCP 兜底）

### 2.1 主力数据源：DM PythonAPI（V2.17）

- **SDK**：`dm_quant_api_client`（whl：`http://dm-download.oss-cn-shanghai.aliyuncs.com/dm_api_client/python/0.2.3/dm_quant_api_client-0.2.3-py3-none-any.whl`，依赖 `requests`、`pandas`、`gmssl`）。
- **调用方式**：`DMQuantApiClient(pythonic=True).post_data(data, api_path)`。
- **参考手册**：`E:\LLMproject\DM_dataset\DM PythonAPI数据调用用户手册V2.17(20261016).pdf`。

接口映射表（`api_path` 统一前缀 `/dm-quant-func-service/api/v1`）：

| 用途 | API Path | 关键参数与限制 | MCP 兜底 |
|---|---|---|---|
| 日度量价 + 估值历史（看板主数据） | `/bond/market-data/date` | `data_source_list`：`1` 市场报价(经纪商)、`3` 上交所、`4` 上固收、`7` 深交所；单次 ≤5 只券、跨度 ≤3 个月；行情次日更新，估值当日更新 | 无 |
| K 线（日内/高频走势） | `/bond/market-data/bars` | `kline_type` `1`–`8`（1 分钟至月线）；单次 ≤5 只券，时间跨度随频率受限（1m≤1 天、5m≤7 天、15m≤2 周、30m≤1 月、60m≤2 月、1d≤1 年） | 无 |
| 实时最优报价 + 最新成交（监控主数据） | `/bond/market-data/realtime-quote` | 单次 ≤200 只券，仅当天最新一条 | 无 |
| 估值（最新日 / 缺口补位） | `/bond/valuation/data` | `valuation_source`：`1` 中债、`2` 中证、`3` 上清所；单次 ≤200 只券，跨度 ≤1 周 | `bond-market.bond_valuation`（`valuation_source`：`1` 中债、`2` 中证、`3` 上清所、`4` CFETS） |
| 主体名下存续债 | `/bond/basic-info/outstanding-bonds` | 按发行人展开债券代码清单 | `bond-analysis.bond_outstanding_bonds` |
| 基础资料 / 标的解析 | `/bond/basic-info/info` | 简称、代码、发行人互查 | `bond-analysis.bond_basic_info` |

历史估值走势线优先复用 `/bond/market-data/date` 回包中内嵌的 `cb_*`（中债）、`cs_*`（中证）字段；`/bond/valuation/data` 专用于最新日估值与历史缺口补位。

### 2.2 兜底数据源：DM 远程 MCP

- **端点格式**：`https://gapi-ext.innodealing.com/dm-mcp-service/publicapi/mcp/v1/<service>/`（Streamable HTTP JSON-RPC）。
- **请求头**：`x-app-key`、`x-app-secret`、`Accept: application/json, text/event-stream`。
- **调用约定**：业务参数包在 `params` 内，且 `params.user_message` 必填；响应优先解析 `structuredContent`（回退解析 `content[].text`）。
- **熔断保护**：遇到 HTTP `429` 或业务码 `GW-000-4005` 立即熔断停止，不重试死循环。
- **兜底触发条件**：PythonAPI 在“估值”或“主体名下债 / 基础资料”接口出现异常抛出、权限不足，或返回为空但该券按业务预期应有数据时，自动切换 MCP 对应工具并在结果中标注 `source=mcp`。

### 2.3 已知数据缺口

1. **无逐笔成交明细**：最细粒度为 1 分钟 K 线与日度汇总，不提供单笔成交明细列表。
2. **价源覆盖边界**：`date` 接口价源仅含市场报价（经纪商）及上交所、上固收、深交所，不含银行间 CFETS 非经纪成交。
3. **报价粒度**：`realtime-quote` 仅提供汇总后的最优买/卖报价及最新成交，不提供分经纪商报价明细表。

### 2.4 凭据读取

- **变量名**：`INNO_APP_KEY` 与 `INNO_APP_SECRET`（与 Python SDK 默认环境变量一致）；MCP 兜底复用同一对值作为请求头 `x-app-key` 与 `x-app-secret`。
- **读取顺序**（优先级由高到低）：
  1. **进程环境变量**：DM 云端自动注入时走此路径；
  2. **项目根目录 `.env`**：本地开发使用 `python-dotenv` 加载，**不覆盖**已存在的进程环境变量；
  3. **CLI 参数（兜底）**：`--app-key` / `--app-secret` 是**向用户索取凭据的兜底**，只有前两处都没有时才允许。agent 必须先用提问工具明示风险并取得确认，选项为：①我去配置环境变量或 `.env`（推荐）②本次在对话中提供（已知风险）。风险说明须包含：key 会出现在对话记录、命令行和进程列表里，云端平台日志也可能记录；泄露后需要找 DM 重置 AppSecret。用户提供的 key 只用于当次运行，**不得写入** `profiles/`、`state/`、`output/` 或 `.env`。CLI 检测到凭据来自命令行参数时，向 `stderr` 输出风险提示，提示内容不含 key 值。
- **缺失处理**：三处均未获取到有效凭据时立即报错退出，提示上述三种配置方式，**严禁在日志或报错中回显任何密钥值**。
- **安全约束**：`.env` 与 `.env.*` 已加入 `.gitignore`，仓库仅提交 `.env.example`。

---

## 3. 整体架构（薄 SKILL.md + Python CLI）

采用“对话层与计算层彻底分离”的架构：所有取数、分批、切窗、兜底、指标计算、规则判定、去重状态与产物渲染全部在 Python CLI（`bondmon`）中实现；`SKILL.md` 仅负责自然语言意图识别、批量提问引导、参数映射与调用 CLI。

```text
E:\LLMproject\Github\Bondprice-monitor\
├── SKILL.md                  # 对话协议：意图识别 → 批量提问 → 参数映射 → CLI 调用
├── README.md                 # 参数表 / 自然语言对照 / 提示词案例 / 产物样例
├── .gitignore
├── .env.example              # 凭据环境变量模板（不含真实密钥）
├── bondmon/
│   ├── __init__.py
│   ├── __main__.py
│   ├── cli.py                # 入口：python -m bondmon <resolve|fetch|precheck|monitor|profile>（precheck 用于定时任务预检消歧，对应 §6.4）
│   ├── config.py             # 凭据读取：进程环境变量 > 项目根 .env（python-dotenv，不覆盖已有环境变量）> CLI --app-key/--app-secret；严禁打印凭据
│   ├── sources/
│   │   ├── api.py            # PythonAPI 封装：自动分批（5 只 / 200 只）、按跨度切窗、指数退避重试
│   │   └── mcp.py            # MCP 兜底客户端：bond_valuation / bond_outstanding_bonds / bond_basic_info
│   ├── resolve.py            # 简称 / 代码 / 主体名 → 标准化 security_id 列表（含歧义候选集）
│   ├── fetch.py              # 统一数据集 schema，每行强制标注 source(api|mcp) 与 data_time
│   ├── analyze.py            # 区间统计、成交偏离估值 BP、成交笔数/量活跃度
│   ├── monitor.py            # 规则解析校验、阈值判定引擎、去重状态读写
│   ├── profiles.py           # 模板保存、列出、加载、按字段修改、差异对比
│   └── render/
│       ├── html.py           # ECharts 单文件交互看板（内置导出 PNG 按钮）
│       ├── markdown.py       # Markdown 摘要与告警卡片
│       ├── excel.py          # Excel 多 Sheet 工作簿
│       └── tabular.py        # 统一 schema CSV / JSON 导出
├── profiles/                 # 固化的参数与监控模板（JSON）
├── state/                    # 去重状态文件（state/<profile>.json）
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
| `--price-sources` | `broker`,`sse`,`sh_fixed`,`szse`，逗号分隔 | “只看交易所成交”“市场报价和上交所” |
| `--kline` | `none`,`1m`,`5m`,`15m`,`30m`,`60m`,`1d` | “看今天 5 分钟走势” |
| `--valuations` | `cb`,`cs`,`spider`,`cfets`，逗号分隔 | “叠加中债和中证估值” |
| `--basis` | `recommend`,`ytm`,`yte` | “按行权口径”“到期收益率口径” |
| `--outputs` | `csv`,`json`,`html`,`md`,`xlsx`，多选 | “出交互看板和 Excel” |
| `--profile` | 模板名称 | “按上次鲁南模板运行” |
| `--rules` | 规则表达式（见第 5 节），可传多条 | “成交收益率高于 2.4% 提醒” |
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
  - `bond:258315.SH trade_yield > 2.40`
  - `issuer:鲁南发展投资控股(枣庄)集团有限公司 trade_net_price < 100`
- 以 `issuer:` 开头的规则在每次运行时动态展开为该主体当前名下全部存续债（当日内缓存展开结果，避免重复调用）。

### 5.2 指标与字段映射

| 指标名 | 单位 | 数据来源与计算口径 |
|---|---|---|
| `trade_yield` | `%` | `realtime-quote` 的 `broker_trade_yield` |
| `trade_net_price` | 元 | `realtime-quote` 的 `broker_trade_net_price` |
| `bid_yield` | `%` | `realtime-quote` 的 `broker_bid_yield` |
| `ofr_yield` | `%` | `realtime-quote` 的 `broker_ofr_yield` |
| `cb_yield` / `cb_net_price` | `%` / 元 | `valuation`（按 `--basis` 选取 `recommend` 推荐 / `ytm` 到期 / `yte` 行权），异常时兜底 MCP |
| `cs_yield` / `cs_net_price` | `%` / 元 | `valuation`（按 `--basis` 选取），异常时兜底 MCP |
| `dev_cb_bp` | BP | `(trade_yield - cb_yield) * 100` |
| `trade_count_ratio` | 倍数 | 当日 `realtime-quote.broker_trade_num` ÷ 近 20 个交易日 `market-data/date.trading_num` 均值 |
| `trade_volume_ratio` | 倍数 | 由于 `market-data/date` 行情次日更新、当日无实时成交面额，当日采用 `broker_trade_num` ÷ 近 20 个交易日 `trading_num` 均值近似（在输出中显式标注口径为笔数比近似） |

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
2. **价源范围**：市场报价（经纪商）/ 上交所 / 上固收 / 深交所（可多选）；
3. **估值源与口径**：中债 / 中证 / 上清所（可多选）+ 推荐 / 到期 / 行权口径；
4. **产物形态**：`csv`/`json`、`html` 交互看板、`md` 文字摘要、`xlsx` 工作簿（可多选）。

运行完成后，询问用户是否将本次配置保存为模板。若用户在原始话语中明确要求“按哪次操作作为模板”，则直接保存。

### 6.4 定时监控模式（schedule）先消歧再布置

1. **首次配置与预检（dry-run）**：
   - 解析自然语言中的规则后，先执行**预检**：解析全部标的（债券简称/代码 → 唯一 `security_id`；主体名 → 唯一发行人全称 + 统一社会信用代码），校验规则语法、指标名与阈值单位（收益率 `%` / 净价 元），并对每个标的实测一次 `realtime-quote` 与估值接口，确认具备数据权限。
   - 若发现任何歧义或问题（多候选、无匹配、无权限、无数据、阈值单位可疑如收益率写成 `240`），合并为**一次**提问工具批量选择来消除；消除后重新预检，直到**零歧义**。
   - 同步通过提问工具批量确认：是否开启去重（`dedup`: `on` / `off`）、无触发输出（`line` / `summary`）、告警附图（`alert_chart`: `on` / `off`）及附加产物形式（`md` / `html` / `csv` / `json` / `xlsx`）。
2. **固化与提示词输出**：**只有预检零歧义才允许保存模板**为 `profiles/<name>.json`。模板中保存解析后的唯一标识（`security_id`、发行人全称 + 统一社会信用代码），不存原始模糊名称；随后向用户输出一句可复制使用的固定定时任务提示词，例如：`运行 Bondprice-monitor 模板 鲁南净价监控`。
3. **定时触发运行**：直接加载对应模板执行，**完全不提问**。若运行时出现新的异常（例如债券到期、主体名下债为空、接口无权限），不挂起等待，而是输出“需人工确认（原因）”并标记为数据缺失，**严禁**归类为“无触发”。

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
      { "name": "鲁南发展投资控股(枣庄)集团有限公司", "society_code": "91370400MA3C000000" }
    ]
  },
  "window": { "lookback": "3m", "start": null, "end": null },
  "price_sources": ["broker", "sse", "szse"],
  "kline": "none",
  "valuations": ["cb", "cs"],
  "basis": "recommend",
  "outputs": ["html", "csv", "md"],
  "rules": [
    "issuer:鲁南发展投资控股(枣庄)集团有限公司 trade_net_price < 100"
  ],
  "dedup": "on",
  "quiet_mode": "line",
  "alert_chart": "on"
}
```

---

## 7. 产物与输出规范

### 7.1 一次性模式产物（写入 `output/<run_id>/`）

- `data.csv` / `data.json`：统一字段 schema（含 `security_id`、`sec_short_name`、`trade_date`、`data_source`、`yield`、`net_price`、`volume`、`cb_yield`、`cs_yield`、`source`、`data_time`）。
- `dashboard.html`：单文件离线可打开的 ECharts 交互看板，主图展示收益率/净价走势并叠加中债/中证估值线，副图展示成交量柱状图；右上角内置“导出 PNG”按钮。
- `summary.md`：区间涨跌、成交活跃度、偏离中债估值（BP）分布及异常点说明。
- `workbook.xlsx`：按明细、估值对比、区间统计分 Sheet 导出。

### 7.2 定时监控模式输出

- **无触发**：
  - `quiet_mode=line`：仅输出单行状态（如 `14:30 检查 12 只券，无触发 [来源: api, 数据时间: 14:29]`）。
  - `quiet_mode=summary`：输出全量监控标的最新快照表。
- **有触发（或开启去重后的首次触发 / 恢复正常）**：
  - 输出结构化告警卡片：标的、规则指标、当前值、阈值、触发状态（首次触发 / 持续触发 / 恢复正常）、数据时间、数据来源；`alert_chart=on` 时附带最近走势图。
- **去重状态持久化**：读写 `state/<profile>.json`，记录每条 `(security_id, rule_id)` 的上一次状态（`normal` / `triggered`）及触发时间。
- **数据缺失处理**：当目标券取数失败或关键字段为空时，明确输出 `数据缺失（原因）`，**严禁**将其归类为“无触发”。

---

## 8. 错误处理与容错边界

1. **凭据缺失**：未检测到 `INNO_APP_KEY` / `INNO_APP_SECRET`（且未传 `--app-key` / `--app-secret`）时立即报错退出，错误信息不回显任何密钥内容。
2. **API 限流或权限不足**：估值与主体名下债自动切换至 MCP 兜底；无 MCP 兜底的接口（如 `date`、`bars`、`realtime-quote`）如实标记该券为“数据缺失”，不静默跳过。
3. **分批请求失败**：单次 5 只（行情）或 200 只（实时/估值）分批调用中任一批次失败，在运行回执中明确列出失败批次及原因，不静默丢弃。
4. **溯源标记**：所有输出表格、JSON 与告警卡片均强制携带 `source`（`api` / `mcp`）和 `data_time`。

---

## 9. 测试、权限闸门与验收标准

### 9.1 第 0 步权限闸门（前置阻塞检查）

在正式开发前，先安装 `dm_quant_api_client`，使用以下两只代表券逐一实测接口权限与返回字段：
- 交易所债券：`258315.SH`（25枣庄01）
- 银行间债券：`102480384.IB`（24格力MTN001）

逐个验证 `/bond/market-data/date`、`/bond/market-data/bars`、`/bond/market-data/realtime-quote`、`/bond/valuation/data`、`/bond/basic-info/outstanding-bonds`、`/bond/basic-info/info`。**若任一核心接口无权限或字段与手册不符，立即停下汇报，不继续后续实现。**

### 9.2 单元测试与冒烟验证

- **单元测试**：基于真实录制回包构建测试夹具，覆盖：5/200 自动分批、3 个月/1 周跨度切窗、API→MCP 兜底切换、规则解析与判定、去重状态机（正常→首次触发→持续触发→恢复正常）、模板读写与字段修改。
- **端到端冒烟**：
  1. 一次性模式：以“鲁南发展投资控股(枣庄)集团有限公司”近 3 个月数据跑通全部产物（`csv`/`json`/`html`/`md`/`xlsx`）。
  2. 定时模式：构造一条净价阈值规则连续运行两次，验证首次触发、去重抑制及状态文件落盘。

### 9.3 README 验收标准

`README.md` 必须包含：
1. 完整 CLI 参数表与取值说明；
2. 每个参数对应的自然语言表达对照表；
3. 至少 4 个可直接复制使用的自然语言提示词案例（一次性单券、一次性主体、定时单券收益率、定时主体净价+去重）；
4. 对应案例的产物效果说明与样例截图。

---

## 10. 范围外（Out of Scope）

以下内容不在本 Skill 范围内：
- 逐笔成交明细列表；
- 分经纪商报价明细台；
- Wind 数据源与本地 Excel 插件；
- DM 网页账号密码登录及 Chrome CDP 采集；
- 外部消息推送渠道（钉钉/飞书/企微等由 DM 云端定时任务平台本身负责）。
