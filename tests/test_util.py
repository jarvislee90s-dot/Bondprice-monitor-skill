from __future__ import annotations

from datetime import date
import math
import pandas as pd

from bondmon.util import chunks, clean_records, date_windows, to_float


def test_chunks_splits_evenly_and_tail():
    assert chunks([1, 2, 3, 4, 5], 2) == [[1, 2], [3, 4], [5]]
    assert chunks([], 5) == []


def test_date_windows_boundaries():
    d = date(2026, 12, 1)
    assert date_windows(d, d, 7) == [(d, d)]
    assert date_windows(date(2026, 12, 1), date(2026, 12, 7), 7) == [
        (date(2026, 12, 1), date(2026, 12, 7))
    ]
    wins = date_windows(date(2026, 12, 28), date(2027, 1, 5), 5)
    assert wins == [
        (date(2026, 12, 28), date(2027, 1, 1)),
        (date(2027, 1, 2), date(2027, 1, 5)),
    ]


def test_clean_records_handles_dataframe_nan_and_dict():
    df = pd.DataFrame([{"a": 1.5, "b": float("nan")}, {"a": None, "b": "ok"}])
    assert clean_records(df) == [{"a": 1.5, "b": None}, {"a": None, "b": "ok"}]
    assert clean_records({"x": math.nan, "y": 2}) == [{"x": None, "y": 2}]
    assert clean_records(None) == []


def test_to_float_variants():
    assert to_float("2.345") == 2.345
    assert to_float("--") is None
    assert to_float(float("nan")) is None
    assert to_float(True) is None
