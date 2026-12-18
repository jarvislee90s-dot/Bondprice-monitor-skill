"""Single-file offline ECharts dashboard (valuation lines + public trade overlay + PNG export)."""
from __future__ import annotations

from html import escape
import json
from pathlib import Path
import re
from typing import Any

ECHARTS_JS_PATH = Path(__file__).resolve().parent / "assets" / "echarts.min.js"


def _dom_id(sid: str) -> str:
    return "chart_" + re.sub(r"[^0-9A-Za-z_]", "_", sid)


def render_dashboard(
    rows: list[dict[str, Any]],
    summaries: list[dict[str, Any]],
    title: str,
    coverage_map: dict[str, str] | None = None,
) -> str:
    echarts_js = ECHARTS_JS_PATH.read_text(encoding="utf-8")
    cov = coverage_map or {}
    grouped: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        sid = str(r.get("security_id") or "")
        if sid:
            grouped.setdefault(sid, []).append(r)

    cov_badges = " | ".join(f"{escape(k)}: {escape(v)}" for k, v in sorted(cov.items()))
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
        cards_html.append(
            f'<div class="card"><div class="card-head"><h3>{escape(sid)} {escape(str(name))} <small>[成交覆盖: {cov_tag}]</small></h3>'
            f'<button onclick="exportPng(\'{cid}\', \'{escape(sid)}\')">导出 PNG</button></div>'
            f'<div id="{cid}" class="chart"></div></div>'
        )
        option = {
            "tooltip": {"trigger": "axis", "axisPointer": {"type": "cross"}},
            "legend": {"data": ["中债估值", "中证估值", "上清所估值", "成交收益率", "中债净价", "成交净价", "成交量"]},
            "axisPointer": {"link": [{"xAxisIndex": "all"}]},
            "grid": [{"left": 60, "right": 60, "top": 40, "height": "48%"}, {"left": 60, "right": 60, "top": "66%", "height": "22%"}],
            "xAxis": [{"type": "category", "data": dates, "gridIndex": 0}, {"type": "category", "data": dates, "gridIndex": 1}],
            "yAxis": [
                {"type": "value", "name": "收益率(%)", "scale": True, "gridIndex": 0},
                {"type": "value", "name": "净价(元)", "scale": True, "gridIndex": 0},
                {"type": "value", "name": "成交量", "gridIndex": 1},
            ],
            "series": [
                {"name": "中债估值", "type": "line", "data": cb_y, "xAxisIndex": 0, "yAxisIndex": 0},
                {"name": "中证估值", "type": "line", "data": cs_y, "xAxisIndex": 0, "yAxisIndex": 0},
                {"name": "上清所估值", "type": "line", "data": sp_y, "xAxisIndex": 0, "yAxisIndex": 0},
                {"name": "成交收益率", "type": "scatter", "data": tr_y, "xAxisIndex": 0, "yAxisIndex": 0},
                {"name": "中债净价", "type": "line", "data": cb_p, "xAxisIndex": 0, "yAxisIndex": 1},
                {"name": "成交净价", "type": "line", "data": tr_p, "xAxisIndex": 0, "yAxisIndex": 1},
                {"name": "成交量", "type": "bar", "data": vols, "xAxisIndex": 1, "yAxisIndex": 2},
            ],
        }
        scripts.append(f"charts['{cid}'] = echarts.init(document.getElementById('{cid}')); charts['{cid}'].setOption({json.dumps(option, ensure_ascii=False)});")

    del summaries
    return (
        f"<!DOCTYPE html><html lang='zh-CN'><head><meta charset='utf-8'><title>{escape(title)}</title>"
        "<style>body{font-family:system-ui,sans-serif;background:#f5f6f8;margin:20px;}"
        ".meta{color:#555;font-size:13px;margin-bottom:14px;}"
        ".card{background:#fff;border-radius:8px;padding:16px;margin-bottom:20px;box-shadow:0 1px 4px rgba(0,0,0,.08);}"
        ".card-head{display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;}"
        ".chart{width:100%;height:460px;}button{padding:6px 12px;cursor:pointer;}</style></head><body>"
        f"<h2>{escape(title)}</h2>"
        f"<div class='meta'>成交覆盖说明：{cov_badges or '估值主线'}</div>"
        + "\n".join(cards_html)
        + f"<script>{echarts_js}</script>"
        + "<script>const charts={}; function exportPng(id,name){const url=charts[id].getDataURL({type:'png',pixelRatio:2,backgroundColor:'#fff'});const a=document.createElement('a');a.href=url;a.download=name+'.png';a.click();}"
        + "\n".join(scripts)
        + "</script></body></html>"
    )
