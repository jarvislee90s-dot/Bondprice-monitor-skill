"""Excel multi-sheet workbook exporter."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import openpyxl


def _append_sheet(wb: openpyxl.Workbook, title: str, items: list[dict[str, Any]]) -> None:
    ws = wb.create_sheet(title)
    if items:
        cols = list(items[0].keys())
        ws.append(cols)
        for item in items:
            ws.append([item.get(c) for c in cols])


def write_workbook(
    rows: list[dict[str, Any]],
    summaries: list[dict[str, Any]],
    path: Path,
    trade_details: list[dict[str, Any]] | None = None,
    realtime_quotes: list[dict[str, Any]] | None = None,
    bars: list[dict[str, Any]] | None = None,
) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.Workbook()
    ws1 = wb.active
    ws1.title = "明细"
    if rows:
        cols1 = list(rows[0].keys())
        ws1.append(cols1)
        for r in rows:
            ws1.append([r.get(c) for c in cols1])

    _append_sheet(wb, "区间统计", summaries)
    if trade_details is not None:
        _append_sheet(wb, "成交明细(分来源)", trade_details)
    if realtime_quotes is not None:
        _append_sheet(wb, "当日最优报价(Bid-Ofr)", realtime_quotes)
    if bars is not None:
        _append_sheet(wb, "成交日K(OHLC)", bars)

    wb.save(path)
    return path
