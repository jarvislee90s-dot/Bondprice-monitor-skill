"""Generate reproducible sample outputs under samples/outputs/ (offline by default, or --live)."""
from __future__ import annotations

import argparse
from datetime import date, timedelta
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bondmon.analyze import summarize
from bondmon.fetch import fetch_history_bundle, fetch_snapshots
from bondmon.ingest import IngestBundle, normalize_bars, normalize_realtime_quotes
from bondmon.models import BondRef, MissingItem
from bondmon.monitor import apply_dedup, evaluate, parse_rule
from bondmon.render.excel import write_workbook
from bondmon.render.html import render_dashboard
from bondmon.render.markdown import render_alerts, render_summary
from bondmon.render.tabular import write_csv


def _offline_bundle() -> tuple[list[BondRef], IngestBundle]:
    bonds = [
        BondRef("102480384.IB", "24格力MTN001", "珠海格力集团有限公司"),
        BondRef("258315.SH", "25枣庄01", "鲁南发展投资控股(枣庄)集团有限公司"),
    ]
    base_d = date(2026, 11, 20)
    valuations = []
    spreads = []
    trades = []
    bars = []
    for i in range(15):
        d = (base_d + timedelta(days=i * 2)).isoformat()
        cb_y1 = round(2.28 + i * 0.055, 4)
        cb_p1 = round(100.12 - i * 0.08, 4)
        valuations.append({
            "security_id": "102480384.IB", "valuation_date": d, "valuation_source": 1,
            "valuation_type": "推荐", "valuation_yield": cb_y1, "valuation_net_price": cb_p1,
        })
        valuations.append({
            "security_id": "102480384.IB", "valuation_date": d, "valuation_source": 2,
            "valuation_type": "推荐", "valuation_yield": round(cb_y1 - 0.04, 4), "valuation_net_price": round(cb_p1 + 0.05, 4),
        })
        spreads.append({
            "bond_code": "102480384.IB", "spread_date": d,
            "bond_credit_spread_gov": round(112.0 + i * 11.5, 2),
            "bond_credit_spread_cdb": round(100.0 + i * 11.0, 2),
            "bond_excess_spread": round(78.0 + i * 9.5, 2),
        })

        cb_y2 = round(2.32 + i * 0.02, 4)
        cb_p2 = round(102.30 - i * 0.04, 4)
        valuations.append({
            "security_id": "258315.SH", "valuation_date": d, "valuation_source": 1,
            "valuation_type": "推荐", "valuation_yield": cb_y2, "valuation_net_price": cb_p2,
        })
        spreads.append({
            "bond_code": "258315.SH", "spread_date": d,
            "bond_credit_spread_gov": round(92.0 + i * 2.5, 2),
            "bond_credit_spread_cdb": round(82.0 + i * 2.2, 2),
            "bond_excess_spread": round(60.0 + i * 1.8, 2),
        })

        if i in (2, 5, 8, 12):
            ty1 = round(cb_y1 + 0.03, 4)
            tp1 = round(cb_p1 - 0.03, 4)
            trades.append({
                "security_id": "102480384.IB", "sec_short_name": "24格力MTN001", "trade_date": d,
                "source": 1, "net_price": tp1, "closing_yte": ty1, "closing_ytm": ty1,
                "bid_yield": round(ty1 + 0.04, 4), "ofr_yield": round(ty1 - 0.04, 4),
                "bid_quote_num": 5, "ofr_quote_num": 4,
                "trading_num": 3, "tkn_trade_num": 2, "gvn_trade_num": 1, "trd_trade_num": 0,
            })
            bars.append({
                "security_id": "102480384.IB", "sec_short_name": "24格力MTN001", "trade_date": d, "source": 1,
                "open_yield": round(ty1 - 0.03, 4), "close_yield": ty1,
                "high_yield": round(ty1 + 0.05, 4), "low_yield": round(ty1 - 0.05, 4),
                "open_net_price": round(tp1 + 0.03, 4), "close_net_price": tp1,
                "high_net_price": round(tp1 + 0.05, 4), "low_net_price": round(tp1 - 0.04, 4),
                "trading_num": 3, "tkn_trade_num": 2, "gvn_trade_num": 1, "trd_trade_num": 0,
            })
        if i in (3, 7, 11):
            ty2 = round(cb_y2 + 0.02, 4)
            tp2 = round(cb_p2 - 0.02, 4)
            trades.append({
                "security_id": "258315.SH", "sec_short_name": "25枣庄01", "trade_date": d,
                "source": 1, "net_price": tp2, "closing_yte": ty2, "closing_ytm": 4.98,
                "bid_yield": round(ty2 + 0.05, 4), "ofr_yield": round(ty2 - 0.05, 4),
                "bid_quote_num": 4, "ofr_quote_num": 3,
                "trading_num": 2, "tkn_trade_num": 2, "gvn_trade_num": 0, "trd_trade_num": 0,
            })
            trades.append({
                "security_id": "258315.SH", "sec_short_name": "25枣庄01", "trade_date": d,
                "source": 4, "net_price": round(cb_p2 - 0.01, 4), "closing_yte": round(cb_y2 + 0.01, 4),
                "closing_ytm": 4.95, "trading_num": 4,
            })
            bars.append({
                "security_id": "258315.SH", "sec_short_name": "25枣庄01", "trade_date": d, "source": 1,
                "open_yield": round(ty2 - 0.02, 4), "close_yield": ty2,
                "high_yield": round(ty2 + 0.04, 4), "low_yield": round(ty2 - 0.03, 4),
                "open_net_price": round(tp2 + 0.02, 4), "close_net_price": tp2,
                "high_net_price": round(tp2 + 0.04, 4), "low_net_price": round(tp2 - 0.03, 4),
                "trading_num": 2, "tkn_trade_num": 2, "gvn_trade_num": 0, "trd_trade_num": 0,
            })
        if i == 14:
            # Outlier trade (>300bp vs CB valuation)
            trades.append({
                "security_id": "258315.SH", "sec_short_name": "25枣庄01", "trade_date": d,
                "source": 1, "net_price": 94.50, "closing_yte": 6.15,
                "closing_ytm": 6.40, "trading_num": 1, "tkn_trade_num": 0, "gvn_trade_num": 1, "trd_trade_num": 0,
            })

    realtime_quotes = [
        {
            "security_id": "102480384.IB", "sec_short_name": "24格力MTN001", "source": 1,
            "quote_time": "2026-12-18 16:25:00",
            "best_bid_yield": 3.12, "best_ofr_yield": 3.01,
            "best_bid_net_price": 99.02, "best_ofr_net_price": 99.18,
            "best_bid_vol": 3000, "best_ofr_vol": 2000,
        },
        {
            "security_id": "258315.SH", "sec_short_name": "25枣庄01", "source": 1,
            "quote_time": "2026-12-18 16:20:00",
            "best_bid_yield": 2.72, "best_ofr_yield": 2.55,
            "best_bid_net_price": 101.60, "best_ofr_net_price": 101.85,
            "best_bid_vol": 1000, "best_ofr_vol": 1500,
        },
    ]

    bundle = IngestBundle(
        bonds=[{"security_id": b.security_id, "sec_short_name": b.sec_short_name, "issuer_name": b.issuer_name} for b in bonds],
        valuations=valuations,
        trades=trades,
        realtime_quotes=realtime_quotes,
        spreads=spreads,
        bars=bars,
    )
    return bonds, bundle


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate sample outputs for Bondprice-monitor")
    parser.add_argument("--live", action="store_true", help="Fetch live data for 102480384.IB instead of offline sample data")
    args = parser.parse_args()

    out_dir = ROOT / "samples" / "outputs"
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.live:
        from bondmon.config import load_credentials
        from bondmon.coverage import trade_coverage
        from bondmon.resolve import resolve_targets
        from bondmon.sources.api import DmApi
        from bondmon.sources.mcp import McpClient
        from bondmon.sources.public import PublicSource, SpotDealArchive

        creds = load_credentials(dotenv_path=ROOT / ".env")
        api, mcp, public = DmApi(creds), McpClient(creds), PublicSource()
        archive = SpotDealArchive(ROOT / "state" / "spot_deal")
        res = resolve_targets(api, mcp, ["102480384.IB"], [])
        bonds = res.bonds
        end_d = date.today()
        start_d = end_d - timedelta(days=30)
        rows, trade_details, missing = fetch_history_bundle(
            api, mcp, public, archive, bonds, start_d, end_d, ["cb", "cs"], "recommend", True
        )
        cov_map = {b.security_id: trade_coverage(b, public, {}) for b in bonds}
        snaps, _ = fetch_snapshots(api, mcp, public, archive, bonds, ["cb", "cs"], "recommend")
        rt_quotes = None
        bar_rows = None
    else:
        bonds, bundle = _offline_bundle()
        rows, trade_details, missing = fetch_history_bundle(
            None, None, None, None, bonds, date(2026, 11, 20), date(2026, 12, 18),
            ["cb", "cs"], "recommend", True, ingest=bundle,
        )
        cov_map = {b.security_id: "platform_mcp" for b in bonds}
        snaps, _ = fetch_snapshots(None, None, None, None, bonds, ["cb", "cs"], "recommend", ingest=bundle)
        rt_quotes = normalize_realtime_quotes(bundle.realtime_quotes) or None
        bar_rows = normalize_bars(bundle.bars, "recommend") or None

    sums = summarize(rows)
    write_csv(rows, out_dir / "bond_valuation_spread.csv")
    (out_dir / "bond_summary.md").write_text(
        render_summary(sums, missing, cov_map, realtime_quotes=rt_quotes), encoding="utf-8"
    )
    write_workbook(
        rows, sums, out_dir / "bond_report.xlsx",
        trade_details=trade_details or None,
        realtime_quotes=rt_quotes,
        bars=bar_rows,
    )
    (out_dir / "bond_dashboard.html").write_text(
        render_dashboard(rows, sums, "债券估值、信用利差与全来源成交看板（样板）", cov_map, missing),
        encoding="utf-8",
    )

    rules = [
        parse_rule(f"bond:{bonds[0].security_id} spread_gov_bp > 200"),
        parse_rule(f"bond:{bonds[-1].security_id} trade_yield > 3.5"),
    ]
    evals = evaluate(rules, snaps, {})
    notify, _ = apply_dedup(evals, {}, dedup=True, now="16:30")
    alert_md = render_alerts(
        notify,
        "债券估值与利差定时监控",
        len(bonds),
        "16:30",
        chart_path="samples/outputs/bond_dashboard.html",
        files=["samples/outputs/bond_report.xlsx", "samples/outputs/bond_valuation_spread.csv"],
    )
    (out_dir / "monitor_alert.md").write_text(alert_md, encoding="utf-8")
    print(f"Generated 5 sample outputs in {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
