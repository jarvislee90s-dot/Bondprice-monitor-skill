"""Markdown summary and monitoring alert formatters."""
from __future__ import annotations

from typing import Any

from bondmon.models import MissingItem


def render_summary(summaries: list[dict[str, Any]], missing: list[MissingItem]) -> str:
    lines = ["# 债券估值与成交分析摘要", "", "| 债券代码 | 简称 | 期初估值(%) | 期末估值(%) | 变动(BP) | 成交量 | 均偏离中债(BP) |", "|---|---|---:|---:|---:|---:|---:|"]
    for s in summaries:
        lines.append(
            f"| {s.get('security_id')} | {s.get('sec_short_name') or ''} | "
            f"{s.get('first_cb_yield')} | {s.get('last_cb_yield')} | {s.get('change_bp')} | "
            f"{s.get('total_volume')} | {s.get('avg_dev_cb_bp')} |"
        )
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
