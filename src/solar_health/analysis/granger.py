"""Granger causality = predictive precedence, not physical causation (docs/DECISIONS.md D-008)."""

from __future__ import annotations

import warnings

import pandas as pd
from statsmodels.tsa.api import VAR
from statsmodels.tsa.stattools import grangercausalitytests

from solar_health.analysis.timeseries import deseasonalize, differencing_pipeline, remove_slow_trend
from solar_health.utils.stats_helpers import apply_multiple_correction


def _granger(df: pd.DataFrame, cause: str, effect: str, max_lag: int) -> list[dict]:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        res = grangercausalitytests(df[[effect, cause]].dropna(), maxlag=max_lag)
    rows = []
    for lag, (tests, _) in res.items():
        f, p, *_ = tests["ssr_ftest"]
        rows.append({"cause": cause, "effect": effect, "lag": int(lag), "F": float(f),
                     "p": float(p)})
    return rows


def granger_causality_table(df: pd.DataFrame, solar_col: str, health_col: str,
                            max_lag: int = 7, prewhiten: bool = True,
                            make_stationary: bool = True, alpha: float = 0.05,
                            correction: str = "fdr_bh") -> pd.DataFrame:
    """Tests both directions; health -> solar is a falsification check that should come out null.

    With `prewhiten`, the solar series loses its 365-day rolling mean (solar-cycle level shifts)
    and the health series its STL trend and season, so slow shared drifts can't pose as
    predictability. p-values are adjusted across lags within each direction (D-012).
    """
    data = df[[solar_col, health_col]].dropna()
    if prewhiten:
        data = pd.concat({solar_col: remove_slow_trend(data[solar_col]),
                          health_col: deseasonalize(data[health_col])}, axis=1).dropna()
    diffs = {}
    if make_stationary:
        cols = {}
        for c in (solar_col, health_col):
            s, d = differencing_pipeline(data[c])
            cols[c], diffs[c] = s, d
        data = pd.concat(cols, axis=1).dropna()
    out = pd.DataFrame(_granger(data, solar_col, health_col, max_lag)
                       + _granger(data, health_col, solar_col, max_lag))
    out["p_adj"] = float("nan")
    for cause in out["cause"].unique():
        mask = out["cause"] == cause
        out.loc[mask, "p_adj"] = apply_multiple_correction(out.loc[mask, "p"], correction)
    out["significant"] = out["p_adj"] < alpha
    out.attrs["differencing_order"] = diffs
    out.attrs["prewhitened"] = prewhiten
    return out


def var_model_summary(df: pd.DataFrame, cols: list[str], max_lag: int = 7):
    """Fits a VAR (lag order by AIC); call `.irf(10)` on the result for impulse responses."""
    data = df[cols].dropna()
    return VAR(data).fit(maxlags=max_lag, ic="aic")
