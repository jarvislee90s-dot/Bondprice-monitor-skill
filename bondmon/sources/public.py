"""Best-effort public trade data via akshare + local spot_deal daily archive."""
from __future__ import annotations

from datetime import date
import json
from pathlib import Path
from typing import Any

from bondmon.util import clean_records, to_float


class PublicSourceError(Exception):
    def __init__(self, message: str, kind: str = "upstream_error") -> None:
        super().__init__(message)
        self.kind = kind  # not_covered | upstream_error


def _to_sina_symbol(security_id: str) -> str | None:
    sid = security_id.strip().upper()
    if sid.endswith(".SH"):
        return "sh" + sid[:-3]
    if sid.endswith(".SZ"):
        return "sz" + sid[:-3]
    return None


class PublicSource:
    def __init__(self, ak_module: Any = None) -> None:
        self._ak = ak_module

    def _akshare(self) -> Any:
        if self._ak is None:
            import akshare as ak

            self._ak = ak
        return self._ak

    def exchange_daily(self, security_id: str) -> list[dict[str, Any]]:
        sym = _to_sina_symbol(security_id)
        if not sym:
            raise PublicSourceError(f"{security_id} 非沪深交易所债券", kind="not_covered")
        try:
            df = self._akshare().bond_zh_hs_daily_sina(symbol=sym)
        except KeyError as exc:
            raise PublicSourceError(f"{security_id} 在公开交易所日线无覆盖", kind="not_covered") from exc
        except Exception as exc:  # noqa: BLE001
            raise PublicSourceError(f"交易所日线拉取失败: {type(exc).__name__}", kind="upstream_error") from exc

        rows = clean_records(df)
        if not rows:
            raise PublicSourceError(f"{security_id} 交易所日线返回为空", kind="not_covered")
        return [
            {
                "trade_date": str(r.get("date") or "")[:10],
                "open": to_float(r.get("open")),
                "high": to_float(r.get("high")),
                "low": to_float(r.get("low")),
                "close": to_float(r.get("close")),
                "volume": to_float(r.get("volume")),
            }
            for r in rows
        ]

    def interbank_spot_deal(self) -> list[dict[str, Any]]:
        try:
            df = self._akshare().bond_spot_deal()
        except Exception as exc:  # noqa: BLE001
            raise PublicSourceError(f"银行间现券快照拉取失败: {type(exc).__name__}", kind="upstream_error") from exc

        rows = clean_records(df)
        return [
            {
                "sec_short_name": str(r.get("债券简称") or "").strip(),
                "net_price": to_float(r.get("成交净价")),
                "latest_yield": to_float(r.get("最新收益率")),
                "change_bp": to_float(r.get("涨跌")),
                "wavg_yield": to_float(r.get("加权收益率")),
                "volume": to_float(r.get("交易量")),
            }
            for r in rows
            if str(r.get("债券简称") or "").strip()
        ]


class SpotDealArchive:
    def __init__(self, archive_dir: Path) -> None:
        self.dir = archive_dir

    def save(self, day: date, rows: list[dict[str, Any]]) -> Path:
        self.dir.mkdir(parents=True, exist_ok=True)
        path = self.dir / f"{day.isoformat()}.json"
        path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    def load_range(self, start: date, end: date) -> list[dict[str, Any]]:
        if not self.dir.is_dir():
            return []
        out: list[dict[str, Any]] = []
        for path in sorted(self.dir.glob("*.json")):
            try:
                d = date.fromisoformat(path.stem)
            except ValueError:
                continue
            if start <= d <= end:
                items = json.loads(path.read_text(encoding="utf-8"))
                for it in items:
                    out.append({**it, "trade_date": d.isoformat()})
        return out
