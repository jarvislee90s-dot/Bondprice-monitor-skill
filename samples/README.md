# 产物样板包（`samples/`）

本目录用于展示 `Bondprice-monitor` 在自然语言驱动与定时监控下可产出的各类成果物（CSV、Markdown 摘要/告警、多 Sheet Excel、离线 ECharts 交互看板）。

## 生成脚本

```powershell
$env:OPENBLAS_NUM_THREADS = "1"
.\.venv\Scripts\python.exe samples\generate_samples.py         # 离线生成（内置样板数据，零额度消耗，稳定可复现）
.\.venv\Scripts\python.exe samples\generate_samples.py --live  # 联网拉取 102480384.IB 近 1 个月真实估值与利差重新生成
```

## 产物清单（`samples/outputs/`）

| 产物文件 | 类型 | 对应自然语言场景 |
|---|---|---|
| [`bond_valuation_spread.csv`](outputs/bond_valuation_spread.csv) | 估值+利差+成交宽表 | 「拉取 24格力MTN001 和 25枣庄01 近一月估值、国债/国开/超额利差与成交明细，导出 CSV」 |
| [`bond_summary.md`](outputs/bond_summary.md) | 区间统计、报价与覆盖说明 | 「生成这两只券的期初/期末估值、利差变动(BP)、当日最优 Bid/Ofr 报价及数据覆盖说明摘要」 |
| [`bond_report.xlsx`](outputs/bond_report.xlsx) | 5-Sheet Excel 工作簿 | 「导出 Excel 报告（明细、区间统计、分来源成交含 TKN/GVN/TRD 与离群标记、当日最优报价 Bid/Ofr、成交日K OHLC）」 |
| [`bond_dashboard.html`](outputs/bond_dashboard.html) | 离线交互 HTML 看板 | 「生成带国债利差 KPI、最优 Bid/Ofr 线、成交日 K 线、净价柱状图、离群高亮与导出 PNG 的交互看板」 |
| [`monitor_alert.md`](outputs/monitor_alert.md) | 定时监控告警输出 | 「每天定时监控国债利差高于 200bp 或成交收益率高于 3.5% 时告警，并顺带落盘 Excel」 |
