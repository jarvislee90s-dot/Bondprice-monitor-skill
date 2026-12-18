"""CLI entry point for bondmon: resolve, fetch, precheck, monitor, profile."""
from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta
import json
from pathlib import Path
import sys
from typing import Any

from bondmon.analyze import summarize
from bondmon.config import CredentialError, load_credentials
from bondmon.coverage import trade_coverage
from bondmon.fetch import fetch_history, fetch_snapshots
from bondmon.models import Ambiguity, BondRef
from bondmon.monitor import (
    RuleError,
    StateStore,
    TRADE_METRICS,
    apply_dedup,
    evaluate,
    parse_rule,
    required_coverage,
    threshold_suspicious,
)
from bondmon.profiles import list_profiles, load_profile, save_profile, update_profile
from bondmon.render.excel import write_workbook
from bondmon.render.html import render_dashboard
from bondmon.render.markdown import COVERAGE_EXPLAIN, render_alerts, render_summary
from bondmon.render.tabular import write_csv, write_json
from bondmon.resolve import resolve_targets
from bondmon.sources.api import DmApi
from bondmon.sources.mcp import McpClient
from bondmon.sources.public import PublicSource, SpotDealArchive

BASE_DIR = Path(__file__).resolve().parents[1]
LOOKBACK_DAYS = {"1m": 30, "3m": 90, "6m": 180, "1y": 365}


def _split_csv(val: str | None) -> list[str]:
    return [x.strip() for x in (val or "").split(",") if x.strip()]


def _parse_window(start_s: str | None, end_s: str | None, lookback: str | None) -> tuple[date, date]:
    end_d = date.fromisoformat(end_s) if end_s else date.today()
    if start_s:
        return date.fromisoformat(start_s), end_d
    days = LOOKBACK_DAYS.get(lookback or "3m", 90)
    return end_d - timedelta(days=days), end_d


def _emit(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, ensure_ascii=False))


def _build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--app-key", default=None)
    common.add_argument("--app-secret", default=None)

    parser = argparse.ArgumentParser(prog="bondmon")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_res = sub.add_parser("resolve", parents=[common])
    p_res.add_argument("--bonds", default="")
    p_res.add_argument("--issuers", default="")

    p_fetch = sub.add_parser("fetch", parents=[common])
    p_fetch.add_argument("--bonds", default="")
    p_fetch.add_argument("--issuers", default="")
    p_fetch.add_argument("--start", default=None)
    p_fetch.add_argument("--end", default=None)
    p_fetch.add_argument("--lookback", default="3m")
    p_fetch.add_argument("--valuations", default="cb,cs")
    p_fetch.add_argument("--basis", default="recommend")
    p_fetch.add_argument("--trade-overlay", choices=("on", "off"), default="on")
    p_fetch.add_argument("--outputs", default="csv,html")

    p_pre = sub.add_parser("precheck", parents=[common])
    p_pre.add_argument("--bonds", default="")
    p_pre.add_argument("--issuers", default="")
    p_pre.add_argument("--rules", action="append", default=[])
    p_pre.add_argument("--valuations", default="cb,cs")
    p_pre.add_argument("--basis", default="recommend")

    p_mon = sub.add_parser("monitor", parents=[common])
    p_mon.add_argument("--profile", required=True)

    p_prof = sub.add_parser("profile", parents=[common])
    psub = p_prof.add_subparsers(dest="paction", required=True)
    psub.add_parser("list")
    ps_show = psub.add_parser("show")
    ps_show.add_argument("--name", required=True)
    ps_save = psub.add_parser("save")
    ps_save.add_argument("--json", required=True)
    ps_upd = psub.add_parser("update")
    ps_upd.add_argument("--name", required=True)
    ps_upd.add_argument("--json", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass

    args = _build_parser().parse_args(argv)
    if args.cmd == "profile":
        pdir = BASE_DIR / "profiles"
        if args.paction == "list":
            _emit({"ok": True, "profiles": list_profiles(pdir)})
            return 0
        if args.paction == "show":
            _emit({"ok": True, "profile": load_profile(pdir, args.name)})
            return 0
        if args.paction == "save":
            path = save_profile(pdir, json.loads(args.json))
            _emit({"ok": True, "path": str(path)})
            return 0
        if args.paction == "update":
            p = update_profile(pdir, args.name, json.loads(args.json))
            _emit({"ok": True, "profile": p})
            return 0

    try:
        creds = load_credentials(args.app_key, args.app_secret, dotenv_path=BASE_DIR / ".env")
    except CredentialError as exc:
        _emit({"ok": False, "error": str(exc)})
        return 3

    api = DmApi(creds)
    mcp = McpClient(creds)
    public = PublicSource()
    archive = SpotDealArchive(BASE_DIR / "state" / "spot_deal")

    if args.cmd == "resolve":
        res = resolve_targets(api, mcp, _split_csv(args.bonds), _split_csv(args.issuers))
        _emit({
            "ok": not res.ambiguities,
            "bonds": [b.__dict__ for b in res.bonds],
            "issuers": [{"name": i.name, "society_code": i.society_code, "bond_count": len(i.bonds)} for i in res.issuers],
            "ambiguities": [a.__dict__ for a in res.ambiguities],
        })
        return 2 if res.ambiguities else 0

    if args.cmd == "precheck":
        parsed_rules = []
        ambs: list[Ambiguity] = []
        for raw in args.rules:
            try:
                r = parse_rule(raw)
                parsed_rules.append(r)
                warn = threshold_suspicious(r)
                if warn:
                    ambs.append(Ambiguity("suspicious_threshold", raw, [], warn))
            except RuleError as exc:
                ambs.append(Ambiguity("not_found", raw, [], str(exc)))

        res = resolve_targets(api, mcp, _split_csv(args.bonds), _split_csv(args.issuers))
        ambs.extend(res.ambiguities)
        all_bonds = list({b.security_id: b for b in (res.bonds + [b for i in res.issuers for b in i.bonds])}.values())

        cov_cache: dict[str, str] = {}
        for r in parsed_rules:
            if r.metric in TRADE_METRICS:
                need = required_coverage(r.metric)
                target_bonds = [b for b in all_bonds if b.security_id == r.target] if r.target_kind == "bond" else [
                    b for i in res.issuers if i.name == r.target for b in i.bonds
                ]
                for tb in target_bonds:
                    cov = trade_coverage(tb, public, cov_cache)
                    if cov not in need:
                        ambs.append(
                            Ambiguity(
                                "no_permission",
                                tb.security_id,
                                [],
                                f"当前数据源无该券成交数据（覆盖等级 {cov}），不能监控指标 {r.metric}",
                            )
                        )

        if all_bonds and not ambs:
            _, missing = fetch_snapshots(api, mcp, public, archive, all_bonds, _split_csv(args.valuations), args.basis)
            for m in missing:
                if m.item != "trade":
                    ambs.append(Ambiguity("no_permission", m.security_id, [], f"{m.item}: {m.reason}"))

        data_availability = []
        for tb in all_bonds:
            cov = trade_coverage(tb, public, cov_cache)
            avail, miss_desc, cond = COVERAGE_EXPLAIN.get(cov, COVERAGE_EXPLAIN["none"])
            data_availability.append({
                "security_id": tb.security_id,
                "sec_short_name": tb.sec_short_name,
                "coverage": cov,
                "available": avail,
                "expected_missing": miss_desc,
                "available_when": cond,
            })

        _emit({
            "ok": not ambs,
            "resolved": {
                "bonds": [b.__dict__ for b in res.bonds],
                "issuers": [{"name": i.name, "society_code": i.society_code} for i in res.issuers],
            },
            "data_availability": data_availability,
            "ambiguities": [a.__dict__ for a in ambs],
        })
        return 2 if ambs else 0

    if args.cmd == "fetch":
        res = resolve_targets(api, mcp, _split_csv(args.bonds), _split_csv(args.issuers))
        if res.ambiguities:
            _emit({"ok": False, "ambiguities": [a.__dict__ for a in res.ambiguities]})
            return 2
        all_bonds = list({b.security_id: b for b in (res.bonds + [b for i in res.issuers for b in i.bonds])}.values())
        start_d, end_d = _parse_window(args.start, args.end, args.lookback)
        rows, missing = fetch_history(
            api, mcp, public, archive, all_bonds, start_d, end_d,
            _split_csv(args.valuations), args.basis, args.trade_overlay == "on",
        )
        sums = summarize(rows)
        cov_map = {b.security_id: trade_coverage(b, public, {}) for b in all_bonds} if args.trade_overlay == "on" else {}
        run_id = datetime.now().strftime("%Y%m%d-%H%M%S")
        out_dir = BASE_DIR / "output" / run_id
        files: list[str] = []
        outs = set(_split_csv(args.outputs))
        if "csv" in outs:
            files.append(str(write_csv(rows, out_dir / "data.csv")))
        if "json" in outs:
            files.append(str(write_json(rows, out_dir / "data.json")))
        if "md" in outs:
            md_p = out_dir / "summary.md"
            md_p.parent.mkdir(parents=True, exist_ok=True)
            md_p.write_text(render_summary(sums, missing, cov_map), encoding="utf-8")
            files.append(str(md_p))
        if "xlsx" in outs:
            files.append(str(write_workbook(rows, sums, out_dir / "workbook.xlsx")))
        if "html" in outs:
            html_p = out_dir / "dashboard.html"
            html_p.parent.mkdir(parents=True, exist_ok=True)
            html_p.write_text(render_dashboard(rows, sums, f"债券估值与成交看板 ({run_id})", cov_map, missing), encoding="utf-8")
            files.append(str(html_p))
        _emit({"ok": True, "run_id": run_id, "files": files, "summaries": sums, "missing": [m.__dict__ for m in missing]})
        return 0

    if args.cmd == "monitor":
        prof = load_profile(BASE_DIR / "profiles", args.profile)
        bonds = [BondRef(b["security_id"], b.get("sec_short_name", "")) for b in prof["targets"].get("bonds", [])]
        issuer_map: dict[str, list[str]] = {}
        for iss in prof["targets"].get("issuers", []):
            res = resolve_targets(api, mcp, [], [iss["name"]])
            if res.issuers:
                issuer_map[iss["name"]] = [b.security_id for b in res.issuers[0].bonds]
                bonds.extend(res.issuers[0].bonds)
            else:
                issuer_map[iss["name"]] = []
        unique_bonds = list({b.security_id: b for b in bonds}.values())
        snaps, _ = fetch_snapshots(api, mcp, public, archive, unique_bonds, prof.get("valuations", ["cb"]), prof.get("basis", "recommend"))
        rules = [parse_rule(r) for r in prof.get("rules", [])]
        evals = evaluate(rules, snaps, issuer_map)
        now_s = datetime.now().strftime("%H:%M")
        store = StateStore(BASE_DIR / "state")
        prev = store.load(prof["name"])
        notify, new_state = apply_dedup(evals, prev, prof.get("dedup") == "on", now_s)
        store.save(prof["name"], new_state)
        md = render_alerts(notify, prof["name"], len(unique_bonds), now_s)
        _emit({"ok": True, "notify": notify, "markdown": md})
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
