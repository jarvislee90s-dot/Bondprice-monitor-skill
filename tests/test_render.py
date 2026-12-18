from __future__ import annotations

import json
import openpyxl

from bondmon.models import MissingItem, Snapshot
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


def test_render_v21_none_bp_fix_spread_outlier_summary_and_excel_details(tmp_path):
    rows = [
        {"security_id": "258315.SH", "sec_short_name": "25枣庄01", "trade_date": "2026-12-10", "cb_yield": 2.20, "cb_net_price": 102.4, "cs_yield": 2.21, "spider_yield": None, "cfets_yield": 2.22, "spread_gov_bp": 95.5, "trade_net_price": 95.0, "trade_yield": 5.80, "trade_volume": 3, "is_outlier": True, "outlier_note": "疑似离群成交（偏离中债估值 360.0 bp），建议逐笔核实"}
    ]
    sums = [{"security_id": "258315.SH", "sec_short_name": "25枣庄01", "first_cb_yield": 2.2, "last_cb_yield": 2.2, "change_bp": 0.0, "avg_dev_cb_bp": None, "last_spread_gov_bp": 95.5, "spread_gov_change_bp": 5.0, "outlier_count": 1}]
    html = render_dashboard(rows, sums, "v21看板", coverage_map={"258315.SH": "platform_mcp"})
    assert "None BP" not in html
    assert "<b>-</b> BP" in html
    assert "95.5" in html
    assert "离群" in html

    snaps = {"258315.SH": Snapshot("258315.SH", "25枣庄01", {"cb_yield": 2.20, "spread_gov_bp": 95.5}, {"cb": "platform_mcp"}, "2026-12-10")}
    summary_alert = render_alerts([], "测试模板", 1, "15:00", quiet_mode="summary", snapshots=snaps)
    assert "258315.SH" in summary_alert and "95.5" in summary_alert

    trig_alert = render_alerts(
        [{"security_id": "258315.SH", "metric": "trade_yield", "value": 5.8, "op": ">", "threshold": 3.0, "notify_status": "first_trigger", "data_time": "2026-12-10", "source": "trade:platform_mcp", "outlier_note": "疑似离群成交（偏离中债估值 360.0 bp），建议逐笔核实"}],
        "测试模板", 1, "15:00", chart_path="output/run1/alert_dashboard.html",
    )
    assert "疑似离群成交" in trig_alert and "alert_dashboard.html" in trig_alert

    xlsx_p = tmp_path / "wb_v21.xlsx"
    details = [{"security_id": "258315.SH", "trade_date": "2026-12-10", "trade_source": "broker", "tkn_trade_num": 2, "is_outlier": True}]
    write_workbook(rows, sums, xlsx_p, trade_details=details)
    wb = openpyxl.load_workbook(xlsx_p)
    assert wb.sheetnames == ["明细", "区间统计", "成交明细(分来源)"]


def test_render_quotes_and_daily_kline_outputs(tmp_path):
    rows = [
        {
            "security_id": "102585385.IB",
            "sec_short_name": "25大横琴MTN002",
            "trade_date": "2026-12-17",
            "cb_yield": 5.27,
            "cb_net_price": 96.97,
            "spread_gov_bp": 423.2,
            "trade_yield": 5.28,
            "trade_net_price": 96.95,
            "trade_volume": 5,
            "bid_yield": 5.30,
            "ofr_yield": 5.22,
            "open_yield": 5.20,
            "close_yield": 5.28,
            "high_yield": 5.32,
            "low_yield": 5.18,
            "is_outlier": False,
        }
    ]
    sums = [{"security_id": "102585385.IB", "sec_short_name": "25大横琴MTN002", "first_cb_yield": 5.27, "last_cb_yield": 5.27, "change_bp": 0.0, "last_spread_gov_bp": 423.2, "trade_days": 1, "total_volume": 5}]
    quotes = [{"security_id": "102585385.IB", "sec_short_name": "25大横琴MTN002", "trade_source": "broker", "best_bid_yield": 5.35, "best_bid_vol": 3000, "best_ofr_yield": 5.20, "best_ofr_vol": 2000, "quote_time": "14:30"}]
    bars = [{"security_id": "102585385.IB", "trade_date": "2026-12-17", "open_yield": 5.20, "close_yield": 5.28, "high_yield": 5.32, "low_yield": 5.18}]

    html = render_dashboard(rows, sums, "报价与日K看板", {"102585385.IB": "platform_mcp"})
    assert "最优Bid" in html and "最优Ofr" in html and "成交日K" in html and "candlestick" in html

    md = render_summary(sums, [], {"102585385.IB": "platform_mcp"}, realtime_quotes=quotes)
    assert "当日最优买卖报价" in md and "5.35" in md

    xlsx_p = tmp_path / "wb_qb.xlsx"
    write_workbook(rows, sums, xlsx_p, trade_details=[{"security_id": "102585385.IB"}], realtime_quotes=quotes, bars=bars)
    wb = openpyxl.load_workbook(xlsx_p)
    assert wb.sheetnames == ["明细", "区间统计", "成交明细(分来源)", "当日最优报价(Bid-Ofr)", "成交日K(OHLC)"]
