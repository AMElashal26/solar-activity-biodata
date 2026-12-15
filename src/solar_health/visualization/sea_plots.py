from __future__ import annotations

import matplotlib.pyplot as plt
import numpy as np

from solar_health.analysis.sea import SEAResult
from solar_health.visualization.health_plots import LABELS
from solar_health.visualization.style import GRID, SERIES, STORM_COLORS, TEXT_2, footnote


def _draw(ax, res: SEAResult, color, label=None, alpha=0.05):
    t = res.table
    ax.fill_between(t["epoch_day"], t["ci_low"], t["ci_high"], color=color, alpha=0.18, lw=0)
    ax.plot(t["epoch_day"], t["mean"], color=color, lw=2, label=label)
    sig = t["p_adj"] < alpha
    ax.scatter(t.loc[sig, "epoch_day"], t.loc[sig, "mean"], s=36, color=color, zorder=3,
               edgecolor="#ffffff", linewidth=1)


def plot_sea_composite(res: SEAResult, synthetic=True, alpha=0.05):
    fig, ax = plt.subplots(figsize=(7, 3.8))
    ax.axhline(0, color=GRID, lw=1)
    ax.axvline(0, color=TEXT_2, lw=1, ls="--")
    _draw(ax, res, SERIES[0], alpha=alpha)
    ax.set(title=f"Superposed epoch: {LABELS.get(res.metric, res.metric)} (n={res.n_events} storms)",
           xlabel="Days from storm onset", ylabel="Change from pre-storm baseline")
    ax.text(0.99, 0.02, f"band = bootstrap 95% CI; dot = Wilcoxon FDR q < {alpha}",
            transform=ax.transAxes, ha="right", fontsize=8, color=TEXT_2)
    footnote(fig, synthetic)
    return fig, ax


def plot_sea_comparison(results: dict[str, SEAResult], synthetic=True, alpha=0.05):
    fig, ax = plt.subplots(figsize=(7, 3.8))
    ax.axhline(0, color=GRID, lw=1)
    ax.axvline(0, color=TEXT_2, lw=1, ls="--")
    for name, res in results.items():
        color = STORM_COLORS.get(name, SERIES[0])
        _draw(ax, res, color, f"{name} (n={res.n_events})", alpha)
        t = res.table
        ax.annotate(name, (t["epoch_day"].iloc[-1], t["mean"].iloc[-1]), xytext=(4, 0),
                    textcoords="offset points", fontsize=9, color=TEXT_2, va="center")
    metric = next(iter(results.values())).metric
    ax.set(title=f"SEA by storm intensity: {LABELS.get(metric, metric)}",
           xlabel="Days from storm onset", ylabel="Change from pre-storm baseline")
    ax.legend(loc="upper left", fontsize=8)
    footnote(fig, synthetic)
    return fig, ax


def plot_sea_grid(results: dict[str, SEAResult], synthetic=True, alpha=0.05):
    n = len(results)
    fig, axes = plt.subplots(1, n, figsize=(3.2 * n, 3.2))
    for ax, (m, res) in zip(np.atleast_1d(axes), results.items()):
        ax.axhline(0, color=GRID, lw=1)
        ax.axvline(0, color=TEXT_2, lw=1, ls="--")
        _draw(ax, res, SERIES[0], alpha=alpha)
        ax.set_title(LABELS.get(m, m), fontsize=10)
        ax.set_xlabel("Days from onset")
    footnote(fig, synthetic)
    fig.tight_layout()
    return fig, axes
