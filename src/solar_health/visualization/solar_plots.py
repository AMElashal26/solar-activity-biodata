from __future__ import annotations

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import plotly.graph_objects as go

from solar_health.visualization.style import BLUE_RAMP, SERIES, SEQUENTIAL, TEXT_2, footnote


def plot_event_counts_by_year(daily: pd.DataFrame,
                              cols=("cme_count", "hss_count", "ips_count", "sep_count")):
    yearly = daily[[c for c in cols if c in daily]].groupby(daily.index.year).sum()
    storms = daily["storm_onset"].groupby(daily.index.year).sum()
    fig, axes = plt.subplots(1, 2, figsize=(12, 4), gridspec_kw={"width_ratios": [2, 1]})
    for i, c in enumerate(yearly.columns):
        axes[0].plot(yearly.index, yearly[c], marker="o", ms=4, color=SERIES[i],
                     label=c.replace("_count", "").upper())
    axes[0].set(title="DONKI events per year", xlabel="Year", ylabel="Events")
    axes[0].legend(ncol=len(yearly.columns), loc="upper left")
    axes[1].bar(storms.index, storms.values, color=SERIES[0], width=0.7)
    axes[1].set(title="Geomagnetic storms (GST) per year", xlabel="Year", ylabel="Storms")
    footnote(fig)
    fig.tight_layout()
    return fig, axes


def plot_kp_calendar(daily: pd.DataFrame):
    """Year x day-of-year heat strip of daily max Kp (0 on non-storm days)."""
    kp = daily["gst_kp_max"]
    years = sorted(kp.index.year.unique())
    grid = np.full((len(years), 366), np.nan)
    for i, y in enumerate(years):
        s = kp[kp.index.year == y]
        grid[i, s.index.dayofyear - 1] = s.to_numpy()
    fig, ax = plt.subplots(figsize=(12, 0.35 * len(years) + 1.2))
    masked = np.ma.masked_where(~(grid >= 5), grid)
    ax.imshow(np.zeros_like(grid), cmap="Greys", vmin=0, vmax=20, aspect="auto")
    im = ax.imshow(masked, cmap=SEQUENTIAL, vmin=5, vmax=9, aspect="auto",
                   interpolation="nearest")
    ax.set_yticks(range(len(years)), years)
    months = pd.date_range("2001-01-01", periods=12, freq="MS")
    ax.set_xticks(months.dayofyear - 1, months.strftime("%b"))
    ax.grid(False)
    ax.set_title("Storm days by maximum Kp (blank = no DONKI storm)")
    cb = fig.colorbar(im, ax=ax, pad=0.01, fraction=0.03)
    cb.set_label("Kp", color=TEXT_2)
    footnote(fig)
    return fig, ax


def plot_storm_intensity_distribution(storms: pd.DataFrame):
    counts = storms["category"].value_counts().reindex(["G1", "G2", "G3", "G4", "G5"],
                                                       fill_value=0)
    fig, ax = plt.subplots(figsize=(6, 3.5))
    bars = ax.bar(counts.index, counts.values, color=BLUE_RAMP[2:7], width=0.65)
    ax.bar_label(bars, padding=2, color=TEXT_2, fontsize=9)
    ax.set(title="Storms by NOAA G-scale", xlabel="Category", ylabel="Storms")
    footnote(fig)
    return fig, ax


def plot_event_timeline(events: dict[str, pd.DataFrame]) -> go.Figure:
    """Interactive timeline: one row per event type, hover shows id and time."""
    fig = go.Figure()
    for i, (t, df) in enumerate(events.items()):
        if df is None or df.empty:
            continue
        hover = df["event_id"].astype(str)
        if "kp_max" in df:
            hover = hover + "<br>Kp max " + df["kp_max"].round(2).astype(str)
        fig.add_trace(go.Scattergl(
            x=df["event_time"].dt.tz_localize(None), y=[t] * len(df), mode="markers", name=t,
            marker=dict(size=8, color=SERIES[i % len(SERIES)], line=dict(width=1, color="#fff")),
            hovertext=hover, hoverinfo="text+x"))
    fig.update_layout(template="plotly_white", height=360, title="DONKI event timeline",
                      xaxis_title="Date (UTC)", hovermode="closest",
                      annotations=[dict(text="NASA/CCMC DONKI via api.nasa.gov", showarrow=False,
                                        xref="paper", yref="paper", x=0, y=-0.25,
                                        font=dict(size=10, color=TEXT_2))])
    return fig
