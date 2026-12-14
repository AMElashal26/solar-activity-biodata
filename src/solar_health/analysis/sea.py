"""Superposed epoch analysis: average outcome trajectories aligned on event onset (day 0)."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy import stats

from solar_health.analysis.bootstrap import iid_bootstrap_mean_ci
from solar_health.utils.stats_helpers import apply_multiple_correction


@dataclass
class SEAResult:
    metric: str
    table: pd.DataFrame  # epoch_day, mean, ci_low, ci_high, p, p_adj, n_events
    n_events: int


def superposed_epoch_analysis(windows: pd.DataFrame, metric: str, normalize: bool = True,
                              n_bootstrap: int = 1000, alpha: float = 0.05,
                              min_events: int = 5, correction: str = "fdr_bh",
                              seed: int = 0) -> SEAResult:
    """Composite of `metric` around events.

    With `normalize`, each event's pre-event mean (epoch days < 0) is subtracted, so values
    are changes from that event's own baseline. Each post-onset day is tested against 0 with a
    Wilcoxon signed-rank test (events are independent units), adjusted across days.
    """
    w = windows[windows["metric"] == metric]
    wide = w.pivot_table(index="event_id", columns="epoch_day", values="value")
    n_events = len(wide)
    if n_events < min_events:
        raise ValueError(f"{metric}: only {n_events} events (< min_events={min_events})")
    if normalize:
        baseline = wide.loc[:, wide.columns < 0].mean(axis=1)
        wide = wide.sub(baseline, axis=0)

    rows = []
    for day in wide.columns:
        vals = wide[day].dropna().to_numpy()
        lo, hi = iid_bootstrap_mean_ci(vals, n_bootstrap, alpha, seed=seed + int(day) + 1000)
        p = np.nan
        if normalize and day >= 0 and np.any(vals != 0):
            p = float(stats.wilcoxon(vals).pvalue)
        rows.append({"epoch_day": int(day), "mean": float(np.mean(vals)), "ci_low": lo,
                     "ci_high": hi, "p": p, "n_events": len(vals)})
    table = pd.DataFrame(rows)
    table["p_adj"] = apply_multiple_correction(table["p"], correction)
    return SEAResult(metric, table, n_events)


def sea_by_storm_intensity(windows: pd.DataFrame, metric: str,
                           groups: dict[str, list[str]] | None = None,
                           **kwargs) -> dict[str, SEAResult]:
    """Stratified SEA using the `label` column (NOAA G-category) of the window table."""
    groups = groups or {"G1": ["G1"], "G2": ["G2"], "G3+": ["G3", "G4", "G5"]}
    out = {}
    for name, labels in groups.items():
        sub = windows[windows["label"].isin(labels)]
        try:
            out[name] = superposed_epoch_analysis(sub, metric, **kwargs)
        except ValueError:
            continue
    return out
