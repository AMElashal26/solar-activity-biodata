from __future__ import annotations

import matplotlib.pyplot as plt
import pandas as pd

from solar_health.visualization.style import SERIES, TEXT_2, footnote

LABELS = {"hrv_ms": "HRV (ms)", "sbp_mmhg": "Systolic BP (mmHg)", "dbp_mmhg": "Diastolic BP (mmHg)",
          "symptoms_score": "Symptom score (0-10)", "sleep_hours": "Sleep (h)"}


def plot_health_timeseries(health: pd.DataFrame, metrics, storm_days=None, synthetic=True):
    fig, axes = plt.subplots(len(metrics), 1, figsize=(12, 1.9 * len(metrics)), sharex=True)
    for ax, m in zip(axes, metrics):
        ax.plot(health.index, health[m], lw=1.0, color=SERIES[0], alpha=0.55)
        ax.plot(health.index, health[m].rolling(30, center=True).mean(), lw=2, color=SERIES[0])
        if storm_days is not None:
            for d in storm_days:
                ax.axvline(d, color=SERIES[1], lw=0.6, alpha=0.35)
        ax.set_ylabel(LABELS.get(m, m), fontsize=9)
    axes[0].set_title("Cohort-mean daily health metrics (line = 30-day mean; orange = storm days)")
    footnote(fig, synthetic)
    fig.tight_layout()
    return fig, axes


def plot_health_distributions(panel: pd.DataFrame, metrics, synthetic=True):
    fig, axes = plt.subplots(1, len(metrics), figsize=(3 * len(metrics), 3.2))
    for ax, m in zip(axes, metrics):
        ax.hist(panel[m].dropna(), bins=50, color=SERIES[0], edgecolor="#ffffff", linewidth=0.5)
        ax.set_title(LABELS.get(m, m), fontsize=10)
        ax.set_yticks([])
    footnote(fig, synthetic)
    fig.tight_layout()
    return fig, axes


def plot_seasonal_decomposition(stl_result, metric: str, synthetic=True):
    parts = [("Observed", stl_result.observed), ("Trend", stl_result.trend),
             ("Seasonal", stl_result.seasonal), ("Residual", stl_result.resid)]
    fig, axes = plt.subplots(4, 1, figsize=(12, 7), sharex=True)
    for ax, (name, s) in zip(axes, parts):
        ax.plot(s.index, s.to_numpy(), lw=1.2 if name != "Residual" else 0.8, color=SERIES[0])
        ax.set_ylabel(name, color=TEXT_2)
    axes[0].set_title(f"STL decomposition: {LABELS.get(metric, metric)}")
    footnote(fig, synthetic)
    fig.tight_layout()
    return fig, axes
