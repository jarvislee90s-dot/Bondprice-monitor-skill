"""Markdown summary and monitoring alert formatters."""
from __future__ import annotations

from typing import Any

from bondmon.models import MissingItem, Snapshot

COVERAGE_EXPLAIN = {
    "platform_mcp": ("估值 + 利差 + 平台全来源成交（含经纪商 TKN/GVN/交易所/固收）", "非经纪商来源无 TKN/GVN/TRD", "DMaster 云端原生 MCP 全覆盖"),
    "interbank_spot": ("估值 + 银行间当日快照（最新收益率、净价、交易量）", "历史成交序列（或当日无成交）", "每日定时运行归档后逐步累积历史；银行间当日有成交即不缺"),
    "exchange_daily": ("估值 + 交易所日线收盘净价与成交量", "成交收益率（新浪日线无收益率字段）", "交易所公募债均有日线净价与量；如需成交收益率需开通 DM 行情或换银行间券"),
    "none": ("仅估值（中债/中证/上清所/CFETS）", "成交净价、成交收益率与成交量", "私募债/上固收平台券无公开成交源；改用交易所公募债或银行间券（.IB）即不缺"),
}


def _fmt(val: Any) -> str:
    return "-" if val is None else str(val)


def render_summary(
    summaries: list[dict[str, Any]],
    missing: list[MissingItem],
    coverage_map: dict[str, str] | None = None,
    realtime_quotes: list[dict[str, Any]] | None = None,
) -> str:
    lines = [
        "# 债券估值与成交分析摘要",
        "",
        "| 债券代码 | 简称 | 期初估值(%) | 期末估值(%) | 变动(BP) | 期末利差(BP) | 利差变动(BP) | 成交天数 | 成交量 | 均偏离中债(BP) |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for s in summaries:
        lines.append(
            f"| {s.get('security_id')} | {s.get('sec_short_name') or ''} | "
            f"{_fmt(s.get('first_cb_yield'))} | {_fmt(s.get('last_cb_yield'))} | {_fmt(s.get('change_bp'))} | "
            f"{_fmt(s.get('last_spread_gov_bp'))} | {_fmt(s.get('spread_gov_change_bp'))} | "
            f"{s.get('trade_days', 0)} | {_fmt(s.get('total_volume'))} | {_fmt(s.get('avg_dev_cb_bp'))} |"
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
    if realtime_quotes:
        lines.extend([
            "",
            "## 当日最优买卖报价（Bid / Ofr）",
            "",
            "| 债券代码 | 简称 | 来源 | 最优Bid(%) | 最优Bid量 | 最优Ofr(%) | 最优Ofr量 | 报价时间 |",
            "|---|---|---|---:|---:|---:|---:|---|",
        ])
        for q in realtime_quotes:
            lines.append(
                f"| {q.get('security_id')} | {q.get('sec_short_name') or ''} | {q.get('trade_source') or ''} | "
                f"{_fmt(q.get('best_bid_yield'))} | {_fmt(q.get('best_bid_vol'))} | "
                f"{_fmt(q.get('best_ofr_yield'))} | {_fmt(q.get('best_ofr_vol'))} | {q.get('quote_time') or '-'} |"
            )
    if missing:
        lines.extend(["", "## 数据缺失说明"])
        for m in missing:
            lines.append(f"- `{m.security_id}` ({m.item}): {m.reason}")
    return "\n".join(lines) + "\n"


def render_alerts(
    notify: list[dict[str, Any]],
    profile_name: str,
    checked: int,
    now: str,
    quiet_mode: str = "line",
    snapshots: dict[str, Snapshot] | None = None,
    chart_path: str | None = None,
    files: list[str] | None = None,
) -> str:
    file_footer = (
        ["", "已落盘产物："] + [f"- `{p}`" for p in files]
        if files
        else []
    )
    if not notify:
        if quiet_mode == "summary" and snapshots:
            lines = [
                f"# 监控快照：{profile_name} ({now} 检查 {checked} 只券，无触发)",
                "",
                "| 债券代码 | 简称 | 中债估值(%) | 中债净价 | 国债利差(BP) | 成交收益率(%) | 成交净价 | 数据时间 | 来源 |",
                "|---|---|---:|---:|---:|---:|---:|---|---|",
            ]
            for sid, snap in sorted(snapshots.items()):
                src = ",".join(f"{k}:{v}" for k, v in sorted(snap.source.items())) or "none"
                lines.append(
                    f"| {sid} | {snap.sec_short_name} | {_fmt(snap.values.get('cb_yield'))} | "
                    f"{_fmt(snap.values.get('cb_net_price'))} | {_fmt(snap.values.get('spread_gov_bp'))} | "
                    f"{_fmt(snap.values.get('trade_yield'))} | {_fmt(snap.values.get('trade_net_price'))} | "
                    f"{snap.data_time or '-'} | {src} |"
                )
            lines.extend(file_footer)
            return "\n".join(lines) + "\n"
        base = f"{now} 检查 {checked} 只券，无触发 [模板: {profile_name}]"
        if file_footer:
            return base + "\n" + "\n".join(file_footer) + "\n"
        return base
    lines = [
        f"# 监控提醒：{profile_name} ({now})",
        "",
        "| 债券代码 | 指标 | 当前值 | 条件 | 状态 | 数据时间 | 来源 | 备注 |",
        "|---|---|---:|---|---|---|---|---|",
    ]
    for n in notify:
        note = n.get("outlier_note") or n.get("reason") or "-"
        lines.append(
            f"| {n['security_id']} | {n['metric']} | {n.get('value')} | "
            f"{n['op']} {n['threshold']} | {n['notify_status']} | {n.get('data_time') or '-'} | {n.get('source')} | {note} |"
        )
    if chart_path:
        lines.extend(["", f"告警走势图：`{chart_path}`"])
    lines.extend(file_footer)
    return "\n".join(lines) + "\n"
