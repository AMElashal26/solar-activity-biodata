from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
from scipy import signal
from statsmodels.tsa.seasonal import STL
from statsmodels.tsa.stattools import adfuller, kpss


def stl_decompose(series: pd.Series, period: int = 365, robust: bool = True):
    return STL(series.interpolate(limit_direction="both"), period=period, robust=robust).fit()


def deseasonalize(series: pd.Series, period: int = 365) -> pd.Series:
    """Series minus its STL seasonal and trend parts (i.e. the residual)."""
    res = stl_decompose(series, period)
    return pd.Series(res.resid, index=series.index, name=series.name)


def adf_kpss_tests(series: pd.Series, alpha: float = 0.05) -> dict:
    """ADF (H0: unit root) plus KPSS (H0: stationary). Stationary = ADF rejects and KPSS doesn't."""
    x = series.dropna().to_numpy(float)
    try:
        adf_stat, adf_p, *_ = adfuller(x, autolag="AIC", result_object=False)
    except TypeError:  # statsmodels < 0.15
        adf_stat, adf_p, *_ = adfuller(x, autolag="AIC")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # KPSS warns when p is outside its lookup table
        kpss_stat, kpss_p, *_ = kpss(x, regression="c", nlags="auto")
    return {
        "adf_stat": float(adf_stat), "adf_p": float(adf_p),
        "kpss_stat": float(kpss_stat), "kpss_p": float(kpss_p),
        "stationary": bool(adf_p < alpha and kpss_p >= alpha),
        "unit_root": bool(adf_p >= alpha),
        # ADF rejects a unit root but KPSS rejects level-stationarity: typical of a stationary
        # series with slow mean shifts (e.g. the solar cycle). Detrend, don't difference.
        "level_shifts": bool(adf_p < alpha and kpss_p < alpha),
    }


def differencing_pipeline(series: pd.Series, max_d: int = 2) -> tuple[pd.Series, int]:
    """Difference only while ADF cannot reject a unit root.

    Requiring KPSS to agree as well over-differences spiky stationary series such as storm Kp,
    which manufactures spurious Granger results (docs/DECISIONS.md D-012).
    """
    s = series.dropna()
    for d in range(max_d + 1):
        if not adf_kpss_tests(s)["unit_root"]:
            return s, d
        if d < max_d:
            s = s.diff().dropna()
    return s, max_d


def remove_slow_trend(series: pd.Series, window: int = 365) -> pd.Series:
    """Subtract a centered rolling mean, removing solar-cycle and other slow level shifts."""
    trend = series.rolling(window, center=True, min_periods=window // 2).mean()
    return (series - trend).rename(series.name)


def detect_anomalies(series: pd.Series, method: str = "zscore",
                     threshold: float = 3.0) -> pd.Series:
    x = series.astype(float)
    if method == "zscore":
        z = (x - x.mean()) / x.std()
        return z.abs() > threshold
    if method == "iqr":
        q1, q3 = x.quantile([0.25, 0.75])
        iqr = q3 - q1
        return (x < q1 - 1.5 * iqr) | (x > q3 + 1.5 * iqr)
    if method == "isolation_forest":
        from sklearn.ensemble import IsolationForest
        valid = x.dropna()
        model = IsolationForest(random_state=0, contamination="auto")
        flags = model.fit_predict(valid.to_frame()) == -1
        return pd.Series(flags, index=valid.index).reindex(x.index, fill_value=False)
    raise ValueError(f"unknown method {method!r}")


def periodogram(series: pd.Series) -> pd.DataFrame:
    x = series.interpolate(limit_direction="both").to_numpy(float)
    f, pxx = signal.periodogram(x - x.mean(), fs=1.0, detrend="linear")
    keep = f > 0
    return pd.DataFrame({"freq": f[keep], "period_days": 1 / f[keep], "power": pxx[keep]})
