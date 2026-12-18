"""Monitoring rule parser, coverage requirement, evaluator, and dedup state machine."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
from typing import Any

from bondmon.models import Snapshot

YIELD_METRICS = {"cb_yield", "cs_yield", "spider_yield", "cfets_yield", "trade_yield", "best_bid_yield", "best_ofr_yield"}
PRICE_METRICS = {"cb_net_price", "cs_net_price", "spider_net_price", "cfets_net_price", "trade_net_price", "best_bid_net_price", "best_ofr_net_price"}
SPREAD_METRICS = {"spread_gov_bp", "spread_cdb_bp", "excess_spread_bp"}
QUOTE_METRICS = {"best_bid_yield", "best_ofr_yield", "best_bid_net_price", "best_ofr_net_price"}
TRADE_METRICS = {"trade_yield", "trade_net_price", "dev_cb_bp"} | QUOTE_METRICS
METRICS = YIELD_METRICS | PRICE_METRICS | SPREAD_METRICS | {"dev_cb_bp"}
OPS = {
    ">": lambda a, b: a > b,
    ">=": lambda a, b: a >= b,
    "<": lambda a, b: a < b,
    "<=": lambda a, b: a <= b,
}
RULE_RE = re.compile(r"^(bond|issuer):(.+?)\s+([a-z_]+)\s*(>=|<=|>|<)\s*(-?\d+(?:\.\d+)?)$")


class RuleError(ValueError):
    """Raised when a monitoring rule cannot be parsed."""


@dataclass(frozen=True)
class Rule:
    rule_id: str
    target_kind: str
    target: str
    metric: str
    op: str
    threshold: float


def required_coverage(metric: str) -> set[str]:
    if metric in QUOTE_METRICS:
        return {"platform_mcp"}
    if metric in ("trade_yield", "dev_cb_bp"):
        return {"interbank_spot", "platform_mcp"}
    if metric == "trade_net_price":
        return {"interbank_spot", "exchange_daily", "platform_mcp"}
    return {"interbank_spot", "exchange_daily", "none", "platform_mcp"}


def parse_rule(text: str) -> Rule:
    m = RULE_RE.match((text or "").strip())
    if not m:
        raise RuleError(f"规则格式无效：{text}")
    kind, target, metric, op, val = m.groups()
    if metric not in METRICS:
        raise RuleError(f"不支持的监控指标：{metric}")
    canon = f"{kind}:{target.strip()} {metric} {op} {float(val)}"
    rid = hashlib.sha1(canon.encode("utf-8")).hexdigest()[:10]
    return Rule(rid, kind, target.strip(), metric, op, float(val))


def threshold_suspicious(rule: Rule) -> str | None:
    if rule.metric in YIELD_METRICS and (rule.threshold <= 0 or rule.threshold > 30):
        return f"收益率阈值 {rule.threshold}% 超出常规区间 (0, 30]"
    if rule.metric in PRICE_METRICS and (rule.threshold < 30 or rule.threshold > 200):
        return f"净价阈值 {rule.threshold} 元超出常规区间 [30, 200]"
    if rule.metric in SPREAD_METRICS and (rule.threshold < -500 or rule.threshold > 5000):
        return f"利差阈值 {rule.threshold} BP 超出常规区间 [-500, 5000]"
    return None


def evaluate(
    rules: list[Rule],
    snapshots: dict[str, Snapshot],
    issuer_bonds: dict[str, list[str]],
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for r in rules:
        sids = [r.target] if r.target_kind == "bond" else issuer_bonds.get(r.target, [])
        if not sids:
            out.append({
                "rule_id": r.rule_id, "security_id": r.target, "metric": r.metric,
                "value": None, "threshold": r.threshold, "op": r.op,
                "status": "missing", "reason": "未展开到存续债", "source": "none", "data_time": None,
            })
            continue
        for sid in sids:
            snap = snapshots.get(sid)
            if snap is None:
                out.append({
                    "rule_id": r.rule_id, "security_id": sid, "metric": r.metric,
                    "value": None, "threshold": r.threshold, "op": r.op,
                    "status": "missing", "reason": "未获取到快照数据", "source": "none", "data_time": None,
                })
                continue
            val = snap.values.get(r.metric)
            src = ",".join(f"{k}:{v}" for k, v in sorted(snap.source.items())) or "none"
            is_outlier = bool(snap.values.get("_is_outlier", False))
            outlier_note = str(snap.values.get("_outlier_note") or "")
            if val is None:
                reason = "当日无成交" if r.metric in TRADE_METRICS else f"指标 {r.metric} 为空"
                out.append({
                    "rule_id": r.rule_id, "security_id": sid, "metric": r.metric,
                    "value": None, "threshold": r.threshold, "op": r.op,
                    "status": "missing", "reason": reason, "source": src, "data_time": snap.data_time,
                    "is_outlier": is_outlier, "outlier_note": outlier_note,
                })
                continue
            hit = OPS[r.op](val, r.threshold)
            out.append({
                "rule_id": r.rule_id, "security_id": sid, "metric": r.metric,
                "value": val, "threshold": r.threshold, "op": r.op,
                "status": "triggered" if hit else "normal",
                "reason": "", "source": src, "data_time": snap.data_time,
                "is_outlier": is_outlier, "outlier_note": outlier_note,
            })
    return out


def apply_dedup(
    evals: list[dict[str, Any]], prev_state: dict[str, Any], dedup: bool, now: str
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    new_state = dict(prev_state)
    notify: list[dict[str, Any]] = []
    for ev in evals:
        key = f"{ev['rule_id']}|{ev['security_id']}"
        prev = (prev_state.get(key) or {}).get("status", "normal")
        cur = ev["status"]
        if cur == "missing":
            notify.append({**ev, "notify_status": "missing"})
            continue
        if cur == "triggered":
            n_status = "first_trigger" if prev != "triggered" else "still_triggered"
            new_state[key] = {"status": "triggered", "updated_at": now}
            if not dedup or n_status == "first_trigger":
                notify.append({**ev, "notify_status": n_status})
        else:
            new_state[key] = {"status": "normal", "updated_at": now}
            if prev == "triggered":
                notify.append({**ev, "notify_status": "recovered"})
    return notify, new_state


def _slug(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|\s]+', "_", name.strip())


class StateStore:
    def __init__(self, state_dir: Path) -> None:
        self.dir = state_dir

    def load(self, profile: str) -> dict[str, Any]:
        p = self.dir / f"{_slug(profile)}.json"
        if not p.is_file():
            return {}
        return json.loads(p.read_text(encoding="utf-8"))

    def save(self, profile: str, state: dict[str, Any]) -> Path:
        self.dir.mkdir(parents=True, exist_ok=True)
        p = self.dir / f"{_slug(profile)}.json"
        p.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        return p
