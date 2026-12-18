# 监控提醒：债券估值与利差定时监控 (16:30)

| 债券代码 | 指标 | 当前值 | 条件 | 状态 | 数据时间 | 来源 | 备注 |
|---|---|---:|---|---|---|---|---|
| 102480384.IB | spread_gov_bp | 273.0 | > 200.0 | first_trigger | 2026-12-18 | cb:platform_mcp,cs:platform_mcp,spread:platform_mcp,trade:platform_mcp | - |
| 258315.SH | trade_yield | 6.15 | > 3.5 | first_trigger | 2026-12-18 | cb:platform_mcp,spread:platform_mcp,trade:platform_mcp | 疑似离群成交（偏离中债估值 355.0 bp），建议逐笔核实 |

告警走势图：`samples/outputs/bond_dashboard.html`

已落盘产物：
- `samples/outputs/bond_report.xlsx`
- `samples/outputs/bond_valuation_spread.csv`
