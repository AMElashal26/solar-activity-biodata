"""Shared figure style: one validated palette, recessive chrome, thin marks."""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402

SURFACE = "#ffffff"
TEXT = "#191919"
TEXT_2 = "#666666"
GRID = "#e6e6e6"

SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
BLUE_RAMP = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
DIVERGING = LinearSegmentedColormap.from_list(
    "blue_gray_red", ["#1757ac", "#6aabf1", "#efefef", "#f18a8a", "#b8262a"])
SEQUENTIAL = LinearSegmentedColormap.from_list("blue_seq", BLUE_RAMP)

STORM_COLORS = {"G1": "#9dc8f7", "G2": "#519ced", "G3+": "#1757ac"}

ATTRIBUTION = "Space-weather data: NASA/CCMC DONKI via api.nasa.gov"
SYNTHETIC_NOTE = "Health data: SIMULATED (method demonstration, not evidence)"


def apply_style() -> None:
    plt.rcParams.update({
        "figure.facecolor": SURFACE, "axes.facecolor": SURFACE,
        "axes.edgecolor": GRID, "axes.labelcolor": TEXT, "text.color": TEXT,
        "xtick.color": TEXT_2, "ytick.color": TEXT_2,
        "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8,
        "axes.spines.top": False, "axes.spines.right": False,
        "axes.prop_cycle": matplotlib.cycler(color=SERIES),
        "lines.linewidth": 2.0, "font.size": 10, "axes.titlesize": 12,
        "axes.titleweight": "semibold", "legend.frameon": False,
        "figure.dpi": 110, "savefig.dpi": 200, "savefig.bbox": "tight",
    })


def footnote(fig, synthetic: bool = False) -> None:
    text = ATTRIBUTION + (f"  |  {SYNTHETIC_NOTE}" if synthetic else "")
    fig.text(0.01, -0.02, text, fontsize=7.5, color=TEXT_2, ha="left", va="top")


apply_style()
