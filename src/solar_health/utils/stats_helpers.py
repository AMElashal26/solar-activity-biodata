from __future__ import annotations

import numpy as np
from statsmodels.stats.multitest import multipletests


def apply_multiple_correction(pvalues, method: str = "fdr_bh") -> np.ndarray:
    """Adjusted p-values; NaNs pass through untouched."""
    p = np.asarray(pvalues, dtype=float)
    out = np.full_like(p, np.nan)
    mask = ~np.isnan(p)
    if mask.any():
        out[mask] = multipletests(p[mask], method=method)[1]
    return out


def cohens_d(a, b) -> float:
    a, b = np.asarray(a, float), np.asarray(b, float)
    pooled = np.sqrt(((len(a) - 1) * a.var(ddof=1) + (len(b) - 1) * b.var(ddof=1))
                     / (len(a) + len(b) - 2))
    return float((a.mean() - b.mean()) / pooled) if pooled > 0 else np.nan


def rank(x) -> np.ndarray:
    from scipy.stats import rankdata
    return rankdata(x)


def pearson_fast(x: np.ndarray, y: np.ndarray) -> float:
    xc, yc = x - x.mean(), y - y.mean()
    denom = np.sqrt((xc @ xc) * (yc @ yc))
    return float(xc @ yc / denom) if denom > 0 else np.nan
