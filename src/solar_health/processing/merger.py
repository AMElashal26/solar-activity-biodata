"""Aligns solar drivers with health outcomes. Positive lag always means solar leads health."""

from __future__ import annotations

import pandas as pd


def align_timeseries(solar: pd.DataFrame, health: pd.DataFrame, lag_days: int = 0) -> pd.DataFrame:
    """Row t holds solar(t) and health(t + lag_days)."""
    if lag_days < 0:
        raise ValueError("lag_days must be >= 0 (solar leads health)")
    shifted = health.shift(-lag_days)
    merged = solar.join(shifted, how="inner", lsuffix="_solar")
    return merged.dropna(subset=list(health.columns))


def build_lagged_panel(solar: pd.DataFrame, health: pd.DataFrame,
                       lags=range(0, 8)) -> dict[int, pd.DataFrame]:
    return {lag: align_timeseries(solar, health, lag) for lag in lags}


def decluster_events(days: pd.Series, min_separation: int) -> pd.Series:
    """Keep an event only if it starts at least `min_separation` days after the last kept one.

    Overlapping epochs would count the same health days twice and understate SEA uncertainty.
    """
    kept, last = [], None
    for d in sorted(pd.to_datetime(days)):
        if last is None or (d - last).days >= min_separation:
            kept.append(d)
            last = d
    return pd.Series(kept, dtype="datetime64[ns]")


def create_event_windows(event_days, daily: pd.DataFrame, window_before: int = 5,
                         window_after: int = 10, event_labels=None) -> pd.DataFrame:
    """Long table: event_id, epoch_day, metric, value. Events whose window runs off the data drop."""
    event_days = list(pd.to_datetime(pd.Series(event_days)))
    labels = list(event_labels) if event_labels is not None else [None] * len(event_days)
    rows = []
    for i, (day, label) in enumerate(zip(event_days, labels)):
        lo, hi = day - pd.Timedelta(days=window_before), day + pd.Timedelta(days=window_after)
        if lo < daily.index.min() or hi > daily.index.max():
            continue
        win = daily.loc[lo:hi]
        if len(win) != window_before + window_after + 1:
            continue
        epoch = (win.index - day).days
        long = win.assign(epoch_day=epoch).melt(id_vars="epoch_day", var_name="metric")
        long["event_id"] = i
        long["event_day"] = day
        long["label"] = label
        rows.append(long)
    cols = ["event_id", "event_day", "label", "epoch_day", "metric", "value"]
    if not rows:
        return pd.DataFrame(columns=cols)
    return pd.concat(rows, ignore_index=True)[cols]
