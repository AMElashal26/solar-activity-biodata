from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import signal

from solar_health.analysis.bootstrap import block_bootstrap_ci, circular_shift_pvalue
from solar_health.utils.stats_helpers import apply_multiple_correction, pearson_fast, rank


def cross_correlation_sweep(solar: pd.Series, health: pd.Series, max_lag: int = 7,
                            method: str = "spearman", n_bootstrap: int = 500,
                            n_perm: int = 500, alpha: float = 0.05,
                            correction: str = "fdr_bh", seed: int = 0) -> pd.DataFrame:
    """Correlation of solar(t) with health(t + lag) for lag = 0..max_lag.

    p-values come from circular-shift surrogates (autocorrelation-aware) and are adjusted
    across lags; CIs come from a moving-block bootstrap.
    """
    rows = []
    for lag in range(max_lag + 1):
        pair = pd.concat([solar, health.shift(-lag)], axis=1).dropna()
        x, y = pair.iloc[:, 0].to_numpy(float), pair.iloc[:, 1].to_numpy(float)
        if method == "spearman":
            x, y = rank(x), rank(y)
        r = pearson_fast(x, y)
        p = circular_shift_pvalue(x, y, pearson_fast, n_perm=n_perm, seed=seed + lag)
        lo, hi = block_bootstrap_ci(x, y, pearson_fast, n_bootstrap, alpha, seed=seed + lag)
        rows.append({"lag": lag, "r": r, "p": p, "ci_low": lo, "ci_high": hi, "n": len(x)})
    out = pd.DataFrame(rows)
    out["p_adj"] = apply_multiple_correction(out["p"], correction)
    return out


def find_optimal_lag(sweep: pd.DataFrame, alpha: float = 0.05) -> int | None:
    sig = sweep[sweep["p_adj"] < alpha]
    if sig.empty:
        return None
    return int(sig.loc[sig["r"].abs().idxmax(), "lag"])


def coherence_at_period(solar: pd.Series, health: pd.Series, period_days: float = 27.0,
                        nperseg: int = 365) -> dict:
    """Magnitude-squared coherence near a period (27 d = synodic solar rotation)."""
    pair = pd.concat([solar, health], axis=1).dropna()
    x, y = pair.iloc[:, 0].to_numpy(float), pair.iloc[:, 1].to_numpy(float)
    nperseg = min(nperseg, len(x))
    f, cxy = signal.coherence(x, y, fs=1.0, nperseg=nperseg)
    target = 1.0 / period_days
    i = int(np.argmin(np.abs(f - target)))
    return {"period_days": float(1 / f[i]) if f[i] > 0 else np.inf,
            "coherence": float(cxy[i]), "freqs": f, "coherence_spectrum": cxy}
