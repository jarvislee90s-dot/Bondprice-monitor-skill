"""Core domain dataclasses."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class BondRef:
    security_id: str
    sec_short_name: str
    issuer_name: str | None = None


@dataclass(frozen=True)
class IssuerRef:
    name: str
    society_code: str
    bonds: list[BondRef] = field(default_factory=list)


@dataclass(frozen=True)
class Ambiguity:
    kind: str  # multiple | not_found | no_permission | no_data | suspicious_threshold
    input: str
    candidates: list[dict]
    message: str


@dataclass(frozen=True)
class MissingItem:
    security_id: str
    item: str
    reason: str


@dataclass
class Snapshot:
    security_id: str
    sec_short_name: str
    values: dict[str, float | None]
    source: dict[str, str]
    data_time: str | None = None
