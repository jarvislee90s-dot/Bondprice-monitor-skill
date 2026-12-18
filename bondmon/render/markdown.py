"""Markdown summary and monitoring alert formatters."""
from __future__ import annotations

from typing import Any

from bondmon.models import MissingItem

COVERAGE_EXPLAIN = {
    "interbank_spot": ("估值 + 银行间当日快照（最新收益率、净价、交易量）", "历史成交序列（或当日无成交）", "每日定时运行归档后逐步累积历史；银行间当日有成交即不缺"),
    "exchange_daily": ("估值 + 交易所日线收盘净价与成交量", "成交收益率（新浪日线无收益率字段）", "交易所公募债均有日线净价与量；如需成交收益率需开通 DM 行情或换银行间券"),
    "none": ("仅估值（中债/中证/上清所/CFETS）", "成交净价、成交收益率与成交量", "私募债/上固收平台券无公开成交源；改用交易所公募债或银行间券（.IB）即不缺"),
}


def render_summary(
    summaries: list[dict[str, Any]],
    missing: list[MissingItem],
    coverage_map: dict[str, str] | None = None,
) -> str:
    lines = [
        "# 债券估值与成交分析摘要",
        "",
        "| 债券代码 | 简称 | 期初估值(%) | 期末估值(%) | 变动(BP) | 成交天数 | 成交量 | 均偏离中债(BP) |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for s in summaries:
        lines.append(
            f"| {s.get('security_id')} | {s.get('sec_short_name') or ''} | "
            f"{s.get('first_cb_yield')} | {s.get('last_cb_yield')} | {s.get('change_bp')} | "
            f"{s.get('trade_days', 0)} | {s.get('total_volume')} | {s.get('avg_dev_cb_bp')} |"
        )
    if coverage_map:
        lines.extend([
            "",
            "## 数据覆盖与缺失说明",
            "",
            "| 标的 | 覆盖等级 | 已提取数据类型 | 预计/实际暂缺及原因 | 什么情况不缺 |",
            "|---|---|---|---|---|",
        ])
        for sid, level in sorted(coverage_map.items()):
            avail, miss_desc, cond = COVERAGE_EXPLAIN.get(level, COVERAGE_EXPLAIN["none"])
            lines.append(f"| {sid} | `{level}` | {avail} | {miss_desc} | {cond} |")
    if missing:
        lines.extend(["", "## 数据缺失说明"])
        for m in missing:
            lines.append(f"- `{m.security_id}` ({m.item}): {m.reason}")
    return "\n".join(lines) + "\n"


def render_alerts(notify: list[dict[str, Any]], profile_name: str, checked: int, now: str) -> str:
    if not notify:
        return f"{now} 检查 {checked} 只券，无触发 [模板: {profile_name}]"
    lines = [
        f"# 监控提醒：{profile_name} ({now})",
        "",
        "| 债券代码 | 指标 | 当前值 | 条件 | 状态 | 数据时间 | 来源 |",
        "|---|---|---:|---|---|---|---|",
    ]
    for n in notify:
        lines.append(
            f"| {n['security_id']} | {n['metric']} | {n.get('value')} | "
            f"{n['op']} {n['threshold']} | {n['notify_status']} | {n.get('data_time') or '-'} | {n.get('source')} |"
        )
    return "\n".join(lines) + "\n"
