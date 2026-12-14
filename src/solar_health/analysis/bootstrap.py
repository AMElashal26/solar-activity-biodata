"""Resampling methods that respect serial correlation in daily series."""

from __future__ import annotations

from collections.abc import Callable

import numpy as np


def moving_block_indices(n: int, block: int, rng: np.random.Generator) -> np.ndarray:
    n_blocks = int(np.ceil(n / block))
    starts = rng.integers(0, n - block + 1, size=n_blocks)
    return (starts[:, None] + np.arange(block)).ravel()[:n]


def default_block_length(n: int) -> int:
    # Politis-White style rule of thumb, n^(1/3).
    return max(1, int(round(n ** (1 / 3))))


def block_bootstrap_ci(x, y, stat: Callable[[np.ndarray, np.ndarray], float],
                       n_boot: int = 1000, alpha: float = 0.05, block: int | None = None,
                       seed: int = 0) -> tuple[float, float]:
    """Percentile CI for a paired statistic using a moving-block bootstrap."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    n = len(x)
    block = block or default_block_length(n)
    rng = np.random.default_rng(seed)
    vals = np.empty(n_boot)
    for b in range(n_boot):
        idx = moving_block_indices(n, block, rng)
        vals[b] = stat(x[idx], y[idx])
    vals = vals[~np.isnan(vals)]
    if not len(vals):
        return np.nan, np.nan
    return float(np.quantile(vals, alpha / 2)), float(np.quantile(vals, 1 - alpha / 2))


def iid_bootstrap_mean_ci(values, n_boot: int = 1000, alpha: float = 0.05,
                          seed: int = 0) -> tuple[float, float]:
    v = np.asarray(values, float)
    v = v[~np.isnan(v)]
    if len(v) < 2:
        return np.nan, np.nan
    rng = np.random.default_rng(seed)
    means = rng.choice(v, size=(n_boot, len(v)), replace=True).mean(axis=1)
    return float(np.quantile(means, alpha / 2)), float(np.quantile(means, 1 - alpha / 2))


def circular_shift_pvalue(x, y, stat: Callable[[np.ndarray, np.ndarray], float],
                          n_perm: int = 1000, min_shift: int = 30, seed: int = 0) -> float:
    """Two-sided p-value against surrogates that rotate y relative to x.

    Rotation keeps each series' own autocorrelation and seasonality intact, so the null
    distribution reflects how often two unrelated, autocorrelated series correlate by chance.
    """
    x, y = np.asarray(x, float), np.asarray(y, float)
    n = len(x)
    if n <= 2 * min_shift:
        raise ValueError("series too short for circular-shift test")
    observed = stat(x, y)
    rng = np.random.default_rng(seed)
    shifts = rng.integers(min_shift, n - min_shift, size=n_perm)
    null = np.array([stat(x, np.roll(y, s)) for s in shifts])
    return float((1 + np.sum(np.abs(null) >= abs(observed))) / (n_perm + 1))
