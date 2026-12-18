from __future__ import annotations

import json
import openpyxl

from bondmon.models import MissingItem
from bondmon.render.excel import write_workbook
from bondmon.render.html import render_dashboard
from bondmon.render.markdown import render_alerts, render_summary
from bondmon.render.tabular import write_csv, write_json


def test_tabular_and_excel_outputs(tmp_path):
    rows = [{"security_id": "258315.SH", "sec_short_name": "25枣庄01", "trade_date": "2026-12-10", "cb_yield": 2.20, "cb_net_price": 102.4, "cs_yield": 2.21, "trade_net_price": None, "trade_yield": None, "trade_volume": None, "trade_source": None, "dev_cb_bp": None, "source": "api", "data_time": "2026-12-10"}]
    sums = [{"security_id": "258315.SH", "sec_short_name": "25枣庄01", "first_cb_yield": 2.20, "last_cb_yield": 2.20, "change_bp": 0.0, "total_volume": 0.0}]

    csv_p = tmp_path / "data.csv"
    json_p = tmp_path / "data.json"
    xlsx_p = tmp_path / "workbook.xlsx"
    write_csv(rows, csv_p)
    write_json(rows, json_p)
    write_workbook(rows, sums, xlsx_p)

    assert "258315.SH" in csv_p.read_text(encoding="utf-8-sig")
    assert json.loads(json_p.read_text(encoding="utf-8"))[0]["security_id"] == "258315.SH"
    wb = openpyxl.load_workbook(xlsx_p)
    assert wb.sheetnames == ["明细", "区间统计"]


def test_markdown_and_html_outputs():
    md_sum = render_summary(
        [{"security_id": "258315.SH", "sec_short_name": "25枣庄01", "first_cb_yield": 2.2, "last_cb_yield": 2.3, "change_bp": 10.0, "total_volume": 0.0, "avg_dev_cb_bp": None}],
        [MissingItem("258315.SH", "trade", "无公开成交")],
        coverage_map={"258315.SH": "none"},
    )
    assert "258315.SH" in md_sum and "无公开成交" in md_sum and "什么情况不缺" in md_sum

    quiet = render_alerts([], "鲁南净价监控", 12, "14:30")
    assert "14:30 检查 12 只券，无触发" in quiet

    html = render_dashboard(
        [{"security_id": "258315.SH", "sec_short_name": "25枣庄01", "trade_date": "2026-12-10", "cb_yield": 2.20, "cb_net_price": 102.4, "cs_yield": 2.21, "spider_yield": None, "trade_net_price": None, "trade_yield": None, "trade_volume": 0}],
        [{"security_id": "258315.SH", "sec_short_name": "25枣庄01", "first_cb_yield": 2.2, "last_cb_yield": 2.2, "change_bp": 0.0}],
        "测试看板",
        coverage_map={"258315.SH": "none"},
    )
    assert "echarts" in html and "导出 PNG" in html and "chart_258315_SH" in html and "none" in html
    assert '"name": "中债净价", "type": "bar"' in html
    assert "什么情况不缺" in html
