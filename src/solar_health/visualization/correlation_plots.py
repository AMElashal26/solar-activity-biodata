from __future__ import annotations

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from solar_health.visualization.style import DIVERGING, GRID, SERIES, TEXT, TEXT_2, footnote


def plot_correlation_heatmap(table: pd.DataFrame, alpha: float = 0.05, synthetic=True):
    """Driver x outcome Spearman r; '*' marks FDR-adjusted p < alpha."""
    r = table.pivot(index="driver", columns="outcome", values="r")
    q = table.pivot(index="driver", columns="outcome", values="p_adj").reindex_like(r)
    lim = max(0.05, float(np.nanmax(np.abs(r.to_numpy()))))
    fig, ax = plt.subplots(figsize=(1.4 * r.shape[1] + 3, 0.55 * r.shape[0] + 1.6))
    im = ax.imshow(r.to_numpy(), cmap=DIVERGING, vmin=-lim, vmax=lim, aspect="auto")
    for i in range(r.shape[0]):
        for j in range(r.shape[1]):
            star = "*" if q.iat[i, j] < alpha else ""
            ax.text(j, i, f"{r.iat[i, j]:+.2f}{star}", ha="center", va="center", fontsize=9,
                    color=TEXT)
    ax.set_xticks(range(r.shape[1]), r.columns, rotation=30, ha="right")
    ax.set_yticks(range(r.shape[0]), r.index)
    ax.grid(False)
    ax.set_title(f"Spearman r, solar driver vs health outcome (* FDR q < {alpha})")
    fig.colorbar(im, ax=ax, fraction=0.04, pad=0.02).set_label("r", color=TEXT_2)
    footnote(fig, synthetic)
    return fig, ax


def plot_lag_correlation(sweeps: dict[str, pd.DataFrame], alpha: float = 0.05, synthetic=True):
    """One panel per outcome: r by lag with block-bootstrap 95% CI; filled = FDR significant."""
    n = len(sweeps)
    fig, axes = plt.subplots(1, n, figsize=(3.1 * n, 3.3), sharey=True)
    axes = np.atleast_1d(axes)
    for ax, (name, sw) in zip(axes, sweeps.items()):
        sig = sw["p_adj"] < alpha
        ax.axhline(0, color=GRID, lw=1)
        ax.errorbar(sw["lag"], sw["r"], yerr=[sw["r"] - sw["ci_low"], sw["ci_high"] - sw["r"]],
                    fmt="none", ecolor=SERIES[0], elinewidth=1.5, capsize=3)
        ax.scatter(sw.loc[~sig, "lag"], sw.loc[~sig, "r"], s=40, facecolor="#ffffff",
                   edgecolor=SERIES[0], linewidth=1.5, zorder=3, label="not significant")
        ax.scatter(sw.loc[sig, "lag"], sw.loc[sig, "r"], s=40, color=SERIES[0], zorder=3,
                   edgecolor="#ffffff", linewidth=1, label=f"FDR q < {alpha}")
        ax.set_title(name, fontsize=10)
        ax.set_xlabel("Lag (days, solar leads)")
        ax.set_xticks(sw["lag"])
    axes[0].set_ylabel("Spearman r")
    handles, labels = axes[0].get_legend_handles_labels()
    if not handles:
        handles, labels = axes[-1].get_legend_handles_labels()
    fig.tight_layout(rect=(0, 0, 1, 0.9))
    fig.legend(handles, labels, loc="upper right", ncol=2, fontsize=8, bbox_to_anchor=(1, 1))
    footnote(fig, synthetic)
    return fig, axes


def plot_distributed_lag(dl: pd.DataFrame, title: str, synthetic=True):
    fig, ax = plt.subplots(figsize=(6, 3.5))
    ax.axhline(0, color=GRID, lw=1)
    ax.fill_between(dl["lag"], dl["ci_low"], dl["ci_high"], color=SERIES[0], alpha=0.18, lw=0)
    ax.plot(dl["lag"], dl["coef"], marker="o", ms=6, color=SERIES[0])
    ax.set(title=title, xlabel="Lag (days)", ylabel="Coefficient (HAC 95% CI)")
    footnote(fig, synthetic)
    return fig, ax


def plot_periodogram(pg: pd.DataFrame, title: str, mark_period: float = 27.0, synthetic=False):
    sub = pg[(pg["period_days"] >= 5) & (pg["period_days"] <= 400)]
    fig, ax = plt.subplots(figsize=(8, 3.3))
    ax.plot(sub["period_days"], sub["power"], lw=1.2, color=SERIES[0])
    ax.axvline(mark_period, color=SERIES[1], lw=1.5, ls="--")
    ax.annotate(f"{mark_period:g} d solar rotation", (mark_period, ax.get_ylim()[1] * 0.9),
                xytext=(6, 0), textcoords="offset points", color=TEXT_2, fontsize=9)
    ax.set_xscale("log")
    ax.set(title=title, xlabel="Period (days, log scale)", ylabel="Power")
    footnote(fig, synthetic)
    return fig, ax
