from __future__ import annotations

from datetime import date, timedelta

import pandas as pd


def chunk_date_range(start: str, end: str, chunk_days: int) -> list[tuple[str, str]]:
    """Split [start, end] into contiguous, non-overlapping inclusive windows."""
    s, e = date.fromisoformat(start), date.fromisoformat(end)
    if s > e:
        raise ValueError("start after end")
    chunks = []
    cur = s
    while cur <= e:
        stop = min(cur + timedelta(days=chunk_days - 1), e)
        chunks.append((cur.isoformat(), stop.isoformat()))
        cur = stop + timedelta(days=1)
    return chunks


def to_utc(values) -> pd.Series | pd.DatetimeIndex:
    """Parse DONKI timestamps like '2024-05-10T17:00Z' into tz-aware UTC."""
    return pd.to_datetime(values, utc=True, errors="coerce", format="ISO8601")


def daily_index(start: str, end: str) -> pd.DatetimeIndex:
    return pd.date_range(start, end, freq="D", name="date")


def to_day(ts: pd.Series) -> pd.Series:
    """Floor UTC timestamps to naive calendar days, the join key for all daily tables."""
    return ts.dt.tz_convert("UTC").dt.tz_localize(None).dt.floor("D")
