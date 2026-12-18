"""Excel multi-sheet workbook exporter."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import openpyxl


def write_workbook(
    rows: list[dict[str, Any]],
    summaries: list[dict[str, Any]],
    path: Path,
    trade_details: list[dict[str, Any]] | None = None,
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

    ws2 = wb.create_sheet("区间统计")
    if summaries:
        cols2 = list(summaries[0].keys())
        ws2.append(cols2)
        for s in summaries:
            ws2.append([s.get(c) for c in cols2])

    if trade_details is not None:
        ws3 = wb.create_sheet("成交明细(分来源)")
        if trade_details:
            cols3 = list(trade_details[0].keys())
            ws3.append(cols3)
            for d in trade_details:
                ws3.append([d.get(c) for c in cols3])

    wb.save(path)
    return path
