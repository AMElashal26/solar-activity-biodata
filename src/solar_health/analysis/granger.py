"""Granger causality = predictive precedence, not physical causation (docs/DECISIONS.md D-008)."""

from __future__ import annotations

import warnings

import pandas as pd
from statsmodels.tsa.api import VAR
from statsmodels.tsa.stattools import grangercausalitytests

from solar_health.analysis.timeseries import differencing_pipeline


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
                            max_lag: int = 7, make_stationary: bool = True,
                            alpha: float = 0.05) -> pd.DataFrame:
    """Tests both directions; health -> solar acts as a sanity check that should come out null."""
    data = df[[solar_col, health_col]].dropna()
    diffs = {}
    if make_stationary:
        cols = {}
        for c in (solar_col, health_col):
            s, d = differencing_pipeline(data[c])
            cols[c], diffs[c] = s, d
        data = pd.concat(cols, axis=1).dropna()
    rows = _granger(data, solar_col, health_col, max_lag) + _granger(data, health_col, solar_col,
                                                                    max_lag)
    out = pd.DataFrame(rows)
    out["significant"] = out["p"] < alpha
    out.attrs["differencing_order"] = diffs
    return out


def var_model_summary(df: pd.DataFrame, cols: list[str], max_lag: int = 7):
    """Fits a VAR (lag order by AIC); call `.irf(10)` on the result for impulse responses."""
    data = df[cols].dropna()
    return VAR(data).fit(maxlags=max_lag, ic="aic")
