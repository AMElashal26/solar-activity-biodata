"""OLS with autocorrelation-robust (Newey-West HAC) inference and diagnostics."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
import statsmodels.api as sm
from statsmodels.stats.diagnostic import het_breuschpagan
from statsmodels.stats.outliers_influence import variance_inflation_factor
from statsmodels.stats.stattools import durbin_watson


@dataclass
class RegressionResult:
    model: object
    coefs: pd.DataFrame
    r2: float
    adj_r2: float
    aic: float
    bic: float
    durbin_watson: float
    breusch_pagan_p: float
    vif: pd.Series
    n: int


def _hac_lags(n: int) -> int:
    return int(np.floor(4 * (n / 100) ** (2 / 9)))


def ols_solar_health(df: pd.DataFrame, health_col: str, solar_predictors: list[str],
                     covariates: list[str] | None = None, lag: int = 0) -> RegressionResult:
    """health(t + lag) ~ solar(t) + covariates(t + lag), HAC standard errors."""
    covariates = covariates or []
    y = df[health_col].shift(-lag)
    X = pd.concat([df[solar_predictors], df[covariates].shift(-lag)], axis=1)
    data = pd.concat([y.rename(health_col), X], axis=1).dropna()
    Xc = sm.add_constant(data.drop(columns=health_col), has_constant="add")
    yv = data[health_col]
    fit = sm.OLS(yv, Xc).fit(cov_type="HAC", cov_kwds={"maxlags": _hac_lags(len(yv))})
    ci = fit.conf_int()
    coefs = pd.DataFrame({"coef": fit.params, "se": fit.bse, "t": fit.tvalues,
                          "p": fit.pvalues, "ci_low": ci[0], "ci_high": ci[1]})
    vif = pd.Series(
        [variance_inflation_factor(Xc.values, i) for i in range(1, Xc.shape[1])],
        index=Xc.columns[1:], name="vif",
    ) if Xc.shape[1] > 2 else pd.Series(dtype=float, name="vif")
    bp_p = het_breuschpagan(fit.resid, Xc)[1]
    return RegressionResult(fit, coefs, fit.rsquared, fit.rsquared_adj, fit.aic, fit.bic,
                            float(durbin_watson(fit.resid)), float(bp_p), vif, int(fit.nobs))


def distributed_lag_model(df: pd.DataFrame, health_col: str, solar_col: str, max_lag: int = 7,
                          covariates: list[str] | None = None) -> pd.DataFrame:
    """health(t) ~ sum_k b_k solar(t - k): shows how an effect is spread over lags."""
    covariates = covariates or []
    lagged = pd.concat({f"{solar_col}_L{k}": df[solar_col].shift(k) for k in range(max_lag + 1)},
                       axis=1)
    data = pd.concat([df[health_col], lagged, df[covariates]], axis=1).dropna()
    X = sm.add_constant(data.drop(columns=health_col), has_constant="add")
    fit = sm.OLS(data[health_col], X).fit(cov_type="HAC",
                                          cov_kwds={"maxlags": _hac_lags(len(data))})
    ci = fit.conf_int()
    names = list(lagged.columns)
    return pd.DataFrame({
        "lag": range(max_lag + 1), "coef": fit.params[names].to_numpy(),
        "se": fit.bse[names].to_numpy(), "p": fit.pvalues[names].to_numpy(),
        "ci_low": ci.loc[names, 0].to_numpy(), "ci_high": ci.loc[names, 1].to_numpy(),
    })


def stepwise_regression(df: pd.DataFrame, health_col: str, candidates: list[str],
                        base: list[str] | None = None) -> list[str]:
    """Forward selection by AIC, starting from `base` covariates."""
    selected = list(base or [])
    remaining = [c for c in candidates if c not in selected]

    def aic(cols):
        data = df[[health_col, *cols]].dropna()
        X = sm.add_constant(data[cols], has_constant="add") if cols else np.ones((len(data), 1))
        return sm.OLS(data[health_col], X).fit().aic

    best = aic(selected)
    while remaining:
        scores = {c: aic(selected + [c]) for c in remaining}
        cand, score = min(scores.items(), key=lambda kv: kv[1])
        if score >= best:
            break
        selected.append(cand)
        remaining.remove(cand)
        best = score
    return selected
