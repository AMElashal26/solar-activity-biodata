from __future__ import annotations

from typing import NamedTuple

import numpy as np
import pandas as pd
from scipy import stats

from solar_health.analysis.bootstrap import block_bootstrap_ci
from solar_health.utils.stats_helpers import apply_multiple_correction, pearson_fast, rank


class CorrelationResult(NamedTuple):
    r: float
    p: float
    ci_low: float
    ci_high: float
    n: int


def _clean(x, y):
    df = pd.concat([pd.Series(x).reset_index(drop=True), pd.Series(y).reset_index(drop=True)],
                   axis=1).dropna()
    return df.iloc[:, 0].to_numpy(float), df.iloc[:, 1].to_numpy(float)


def pearson_with_ci(x, y, alpha: float = 0.05, n_bootstrap: int = 1000,
                    seed: int = 0) -> CorrelationResult:
    x, y = _clean(x, y)
    r, p = stats.pearsonr(x, y)
    lo, hi = block_bootstrap_ci(x, y, pearson_fast, n_bootstrap, alpha, seed=seed)
    return CorrelationResult(float(r), float(p), lo, hi, len(x))


def spearman_with_ci(x, y, alpha: float = 0.05, n_bootstrap: int = 1000,
                     seed: int = 0) -> CorrelationResult:
    x, y = _clean(x, y)
    rho, p = stats.spearmanr(x, y)
    rx, ry = rank(x), rank(y)
    lo, hi = block_bootstrap_ci(rx, ry, pearson_fast, n_bootstrap, alpha, seed=seed)
    return CorrelationResult(float(rho), float(p), lo, hi, len(x))


def correlation_matrix(df: pd.DataFrame, method: str = "spearman",
                       correction: str = "fdr_bh") -> tuple[pd.DataFrame, pd.DataFrame]:
    """Pairwise correlations with p-values adjusted across the upper triangle."""
    cols = list(df.columns)
    corr = df.corr(method=method)
    pmat = pd.DataFrame(np.nan, index=cols, columns=cols)
    test = stats.spearmanr if method == "spearman" else stats.pearsonr
    pairs = []
    for i, a in enumerate(cols):
        for b in cols[i + 1:]:
            sub = df[[a, b]].dropna()
            if len(sub) > 3 and sub[a].nunique() > 1 and sub[b].nunique() > 1:
                pairs.append((a, b, test(sub[a], sub[b])[1]))
    adj = apply_multiple_correction([p for *_, p in pairs], correction)
    for (a, b, _), q in zip(pairs, adj):
        pmat.loc[a, b] = pmat.loc[b, a] = q
    return corr, pmat


def drivers_vs_outcomes(df: pd.DataFrame, drivers, outcomes, method: str = "spearman",
                        correction: str = "fdr_bh") -> pd.DataFrame:
    """Tidy table of every driver x outcome correlation with FDR-adjusted p-values."""
    test = stats.spearmanr if method == "spearman" else stats.pearsonr
    rows = []
    for d in drivers:
        for o in outcomes:
            sub = df[[d, o]].dropna()
            if sub[d].nunique() < 2:
                continue
            r, p = test(sub[d], sub[o])
            rows.append({"driver": d, "outcome": o, "r": float(r), "p": float(p), "n": len(sub)})
    out = pd.DataFrame(rows)
    if not out.empty:
        out["p_adj"] = apply_multiple_correction(out["p"], correction)
    return out
