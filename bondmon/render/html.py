"""Single-file offline ECharts dashboard (valuation lines + net-price bars + trade overlay + PNG export)."""
from __future__ import annotations

from html import escape
import json
from pathlib import Path
import re
from typing import Any

from bondmon.models import MissingItem

ECHARTS_JS_PATH = Path(__file__).resolve().parent / "assets" / "echarts.min.js"

COVERAGE_EXPLAIN = {
    "interbank_spot": ("仅当日快照", "缺少历史成交序列（当日无成交时为空）", "每日定时运行归档后逐步累积历史；银行间当日有成交即不缺"),
    "exchange_daily": ("日线收盘净价+成交量", "缺少成交收益率（新浪日线无收益率字段）", "仅提供收盘净价与成交量；如需成交收益率需开通 DM 行情或换银行间券"),
    "none": ("仅估值（无公开成交）", "缺少成交净价、成交收益率与成交量", "私募债/上固收券无公开行情；改用交易所公募债（如上交所/深交所公募债）或银行间券（.IB）即有成交数据"),
}


def _dom_id(sid: str) -> str:
    return "chart_" + re.sub(r"[^0-9A-Za-z_]", "_", sid)


def render_dashboard(
    rows: list[dict[str, Any]],
    summaries: list[dict[str, Any]],
    title: str,
    coverage_map: dict[str, str] | None = None,
    missing: list[MissingItem] | None = None,
) -> str:
    echarts_js = ECHARTS_JS_PATH.read_text(encoding="utf-8")
    cov = coverage_map or {}
    sum_by_sid = {str(s.get("security_id") or ""): s for s in (summaries or [])}
    grouped: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        sid = str(r.get("security_id") or "")
        if sid:
            grouped.setdefault(sid, []).append(r)

    cov_rows_html: list[str] = []
    for sid, level in sorted(cov.items()):
        avail, miss_desc, cond = COVERAGE_EXPLAIN.get(level, COVERAGE_EXPLAIN["none"])
        cov_rows_html.append(
            f"<tr><td>{escape(sid)}</td><td><code>{escape(level)}</code></td>"
            f"<td>{escape(avail)}</td><td>{escape(miss_desc)}</td><td>{escape(cond)}</td></tr>"
        )
    if missing:
        for m in missing:
            cov_rows_html.append(
                f"<tr><td>{escape(m.security_id)}</td><td><code>missing</code></td>"
                f"<td>{escape(m.item)}</td><td>{escape(m.reason)}</td><td>请检查数据源或稍后重试</td></tr>"
            )
    cov_table_html = (
        "<table class='cov-table'><thead><tr>"
        "<th>标的</th><th>覆盖等级</th><th>已获取数据</th><th>暂缺数据及原因</th><th>什么情况不缺</th>"
        "</tr></thead><tbody>" + "".join(cov_rows_html) + "</tbody></table>"
        if cov_rows_html
        else "<div class='meta'>估值主线（未开启公开成交叠加）</div>"
    )

    cards_html: list[str] = []
    scripts: list[str] = []
    for sid, grp in grouped.items():
        grp.sort(key=lambda x: str(x.get("trade_date") or ""))
        cid = _dom_id(sid)
        name = grp[-1].get("sec_short_name") or sid
        dates = [g.get("trade_date") for g in grp]
        cb_y = [g.get("cb_yield") for g in grp]
        cs_y = [g.get("cs_yield") for g in grp]
        sp_y = [g.get("spider_yield") for g in grp]
        cb_p = [g.get("cb_net_price") for g in grp]
        tr_p = [g.get("trade_net_price") for g in grp]
        tr_y = [g.get("trade_yield") for g in grp]
        vols = [g.get("trade_volume") or 0 for g in grp]
        cov_tag = escape(cov.get(sid, "none"))
        s = sum_by_sid.get(sid, {})
        kpi_html = (
            f"<div class='kpi'>"
            f"<span>期初/期末中债: <b>{s.get('first_cb_yield', '-')}</b>% → <b>{s.get('last_cb_yield', '-')}</b>% ({s.get('change_bp', '-')} BP)</span>"
            f"<span>成交天数: <b>{s.get('trade_days', 0)}</b></span>"
            f"<span>总成交量: <b>{s.get('total_volume', 0)}</b></span>"
            f"<span>均偏离中债: <b>{s.get('avg_dev_cb_bp', '-')}</b> BP</span>"
            f"</div>"
        )
        cards_html.append(
            f'<div class="card"><div class="card-head"><div><h3>{escape(sid)} {escape(str(name))} <small>[成交覆盖: {cov_tag}]</small></h3>{kpi_html}</div>'
            f'<button onclick="exportPng(\'{cid}\', \'{escape(sid)}\')">导出 PNG</button></div>'
            f'<div id="{cid}" class="chart"></div></div>'
        )
        option = {
            "tooltip": {"trigger": "axis", "axisPointer": {"type": "cross"}},
            "legend": {"data": ["中债估值", "中证估值", "上清所估值", "成交收益率", "中债净价", "成交净价", "成交量"]},
            "axisPointer": {"link": [{"xAxisIndex": "all"}]},
            "grid": [{"left": 60, "right": 60, "top": 46, "height": "46%"}, {"left": 60, "right": 60, "top": "66%", "height": "22%"}],
            "xAxis": [{"type": "category", "data": dates, "gridIndex": 0}, {"type": "category", "data": dates, "gridIndex": 1}],
            "yAxis": [
                {"type": "value", "name": "收益率(%)", "scale": True, "gridIndex": 0},
                {"type": "value", "name": "净价(元)", "scale": True, "gridIndex": 0},
                {"type": "value", "name": "成交量", "gridIndex": 1},
            ],
            "series": [
                {"name": "中债估值", "type": "line", "data": cb_y, "xAxisIndex": 0, "yAxisIndex": 0, "z": 5},
                {"name": "中证估值", "type": "line", "data": cs_y, "xAxisIndex": 0, "yAxisIndex": 0, "z": 5},
                {"name": "上清所估值", "type": "line", "data": sp_y, "xAxisIndex": 0, "yAxisIndex": 0, "z": 5},
                {"name": "成交收益率", "type": "scatter", "data": tr_y, "xAxisIndex": 0, "yAxisIndex": 0, "z": 6},
                {"name": "中债净价", "type": "bar", "data": cb_p, "xAxisIndex": 0, "yAxisIndex": 1, "barMaxWidth": 10, "itemStyle": {"opacity": 0.45}},
                {"name": "成交净价", "type": "bar", "data": tr_p, "xAxisIndex": 0, "yAxisIndex": 1, "barMaxWidth": 10, "itemStyle": {"opacity": 0.75}},
                {"name": "成交量", "type": "bar", "data": vols, "xAxisIndex": 1, "yAxisIndex": 2},
            ],
        }
        scripts.append(f"charts['{cid}'] = echarts.init(document.getElementById('{cid}')); charts['{cid}'].setOption({json.dumps(option, ensure_ascii=False)});")

    return (
        f"<!DOCTYPE html><html lang='zh-CN'><head><meta charset='utf-8'><title>{escape(title)}</title>"
        "<style>body{font-family:system-ui,sans-serif;background:#f5f6f8;margin:20px;}"
        ".meta{color:#555;font-size:13px;margin-bottom:14px;}"
        ".cov-table{width:100%;border-collapse:collapse;background:#fff;margin-bottom:16px;font-size:13px;box-shadow:0 1px 4px rgba(0,0,0,.06);}"
        ".cov-table th,.cov-table td{border:1px solid #e5e7eb;padding:8px 10px;text-align:left;}"
        ".cov-table th{background:#f9fafb;color:#374151;}"
        ".card{background:#fff;border-radius:8px;padding:16px;margin-bottom:20px;box-shadow:0 1px 4px rgba(0,0,0,.08);}"
        ".card-head{display:flex;justify-content:space-between;align-items:flex-start;margin-bottom:8px;}"
        ".kpi{display:flex;gap:16px;flex-wrap:wrap;font-size:12px;color:#4b5563;margin-top:4px;}"
        ".chart{width:100%;height:460px;}button{padding:6px 12px;cursor:pointer;}</style></head><body>"
        f"<h2>{escape(title)}</h2>"
        + cov_table_html
        + "\n".join(cards_html)
        + f"<script>{echarts_js}</script>"
        + "<script>const charts={}; function exportPng(id,name){const url=charts[id].getDataURL({type:'png',pixelRatio:2,backgroundColor:'#fff'});const a=document.createElement('a');a.href=url;a.download=name+'.png';a.click();}"
        + "\n".join(scripts)
        + "</script></body></html>"
    )
