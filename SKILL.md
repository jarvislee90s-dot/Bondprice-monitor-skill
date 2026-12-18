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
