"""Target resolution: bond codes/short names and issuers -> canonical references + ambiguities."""
from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Any

from bondmon.models import Ambiguity, BondRef, IssuerRef
from bondmon.sources.api import ApiError
from bondmon.sources.mcp import McpError

CODE_RE = re.compile(r"^[0-9A-Z]+\.(IB|SH|SZ|BJ)$", re.IGNORECASE)


@dataclass
class Resolution:
    bonds: list[BondRef] = field(default_factory=list)
    issuers: list[IssuerRef] = field(default_factory=list)
    ambiguities: list[Ambiguity] = field(default_factory=list)


def _to_bond_ref(row: dict[str, Any]) -> BondRef:
    return BondRef(
        security_id=str(row.get("security_id") or row.get("bond_code") or "").strip(),
        sec_short_name=str(row.get("sec_short_name") or row.get("bond_short_name") or "").strip(),
        issuer_name=(row.get("issuer_name") or row.get("issuer_full_name") or None),
    )


def resolve_targets(
    api: Any, mcp: Any, bonds: list[str], issuers: list[str]
) -> Resolution:
    res = Resolution()
    for raw in bonds:
        token = raw.strip()
        if not token:
            continue
        is_code = bool(CODE_RE.match(token))
        rows: list[dict[str, Any]] = []
        try:
            rows = api.basic_info(codes=[token.upper()]) if is_code else api.basic_info(short_names=[token])
        except ApiError:
            if is_code and mcp is not None:
                try:
                    rows = mcp.basic_info([token.upper()])
                except McpError:
                    rows = []
        refs = [_to_bond_ref(r) for r in rows if (r.get("security_id") or r.get("bond_code"))]
        unique = list({b.security_id: b for b in refs}.values())
        if not unique:
            res.ambiguities.append(Ambiguity("not_found", token, [], f"未找到债券标的：{token}"))
        elif len(unique) > 1:
            res.ambiguities.append(
                Ambiguity(
                    "multiple",
                    token,
                    [{"security_id": b.security_id, "sec_short_name": b.sec_short_name} for b in unique],
                    f"债券标的 {token} 匹配到 {len(unique)} 个候选",
                )
            )
        else:
            res.bonds.append(unique[0])

    for raw in issuers:
        token = raw.strip()
        if not token:
            continue
        rows = []
        try:
            rows = api.outstanding_bonds(issuer_full_name=token)
        except ApiError:
            rows = []
        if not rows and mcp is not None:
            try:
                rows = mcp.outstanding_bonds(token)
            except McpError:
                rows = []
        if not rows:
            res.ambiguities.append(Ambiguity("not_found", token, [], f"未找到发行人存续债：{token}"))
            continue
        by_soc: dict[str, list[dict[str, Any]]] = {}
        for r in rows:
            soc = str(r.get("society_code") or "").strip() or str(r.get("issuer_name") or token)
            by_soc.setdefault(soc, []).append(r)
        if len(by_soc) > 1:
            cands = [
                {"society_code": soc, "name": grp[0].get("issuer_name") or token}
                for soc, grp in by_soc.items()
            ]
            res.ambiguities.append(
                Ambiguity("multiple", token, cands, f"发行人 {token} 匹配到 {len(cands)} 个主体")
            )
        else:
            soc, grp = next(iter(by_soc.items()))
            name = str(grp[0].get("issuer_name") or token)
            bond_refs = [_to_bond_ref(r) for r in grp if (r.get("security_id") or r.get("bond_code"))]
            res.issuers.append(IssuerRef(name=name, society_code=soc, bonds=bond_refs))
    return res
