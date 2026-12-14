from __future__ import annotations

import numpy as np
import pandas as pd


def daily_cohort_mean(panel: pd.DataFrame, metrics) -> pd.DataFrame:
    """Average subjects per day, giving the population-level series the analyses use."""
    return panel.groupby("date")[list(metrics)].mean()


def preprocess(daily: pd.DataFrame, max_gap: int = 3) -> pd.DataFrame:
    """Reindex to a continuous daily calendar and fill short gaps by linear interpolation."""
    idx = pd.date_range(daily.index.min(), daily.index.max(), freq="D", name="date")
    out = daily.reindex(idx)
    return out.interpolate(method="linear", limit=max_gap, limit_area="inside")


def zscore(df: pd.DataFrame) -> pd.DataFrame:
    return (df - df.mean()) / df.std()


def add_season_covariates(df: pd.DataFrame) -> pd.DataFrame:
    doy = df.index.dayofyear.to_numpy()
    out = df.copy()
    out["season_sin"] = np.sin(2 * np.pi * doy / 365.25)
    out["season_cos"] = np.cos(2 * np.pi * doy / 365.25)
    return out
