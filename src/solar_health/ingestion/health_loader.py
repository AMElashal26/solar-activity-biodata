"""Health outcome data: a seeded synthetic panel with a known injected effect, or CDC WONDER."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from solar_health.config import Config
from solar_health.utils.dates import daily_index


@dataclass(frozen=True)
class MetricSpec:
    name: str
    mean: float
    sd: float
    direction: int  # sign of the injected storm effect
    seasonal_amp: float  # in units of sd; peaks in winter (northern hemisphere)
    lo: float
    hi: float


METRICS = (
    MetricSpec("hrv_ms", 45.0, 12.0, -1, 0.25, 5.0, 200.0),
    MetricSpec("sbp_mmhg", 122.0, 11.0, +1, 0.35, 80.0, 220.0),
    MetricSpec("dbp_mmhg", 78.0, 8.0, +1, 0.30, 45.0, 140.0),
    MetricSpec("symptoms_score", 2.5, 1.4, +1, 0.20, 0.0, 10.0),
    MetricSpec("sleep_hours", 7.1, 0.9, -1, 0.15, 2.0, 12.0),
)
METRIC_NAMES = tuple(m.name for m in METRICS)


def storm_exposure(solar_daily: pd.DataFrame) -> pd.Series:
    """Daily storm drive: Kp above the G1 threshold (Kp 5), 0 on quiet days."""
    return (solar_daily["gst_kp_max"].fillna(0) - 4.0).clip(lower=0.0)


def lagged_kernel_signal(exposure: pd.Series, lag: int) -> pd.Series:
    """Spread each storm day's drive over lag-1..lag+1 with weights 0.5/1/0.5, then standardize."""
    weights = {lag - 1: 0.5, lag: 1.0, lag + 1: 0.5}
    sig = sum(w * exposure.shift(k, fill_value=0.0) for k, w in weights.items() if k >= 0)
    sd = sig.std()
    return (sig - sig.mean()) / sd if sd > 0 else sig * 0.0


class SyntheticHealthGenerator:
    """Daily panel of n_subjects with AR(1) noise, an annual cycle and an injected storm effect.

    `injection_strength` is the share of each subject's daily variance attributable to the storm
    signal; 0 produces a null world in which no real association exists.
    """

    def __init__(self, config: Config):
        self.config = config

    def generate(self, solar_daily: pd.DataFrame, n_subjects: int | None = None,
                 injection_strength: float | None = None, lag: int | None = None,
                 seed: int | None = None) -> pd.DataFrame:
        n = n_subjects or self.config.n_subjects
        strength = self.config.injection_strength if injection_strength is None else injection_strength
        lag = self.config.injection_lag_days if lag is None else lag
        rng = np.random.default_rng(self.config.synthetic_seed if seed is None else seed)
        if not 0 <= strength < 1:
            raise ValueError("injection_strength must be in [0, 1)")

        dates = solar_daily.index
        t = len(dates)
        doy = dates.dayofyear.to_numpy()
        season = np.cos(2 * np.pi * (doy - 15) / 365.25)  # max mid-January
        signal = lagged_kernel_signal(storm_exposure(solar_daily), lag).to_numpy()
        beta = np.sqrt(strength / (1 - strength))  # var(signal part)/var(total) = strength

        frames = []
        phi = 0.6
        for sid in range(n):
            subj = {"date": dates, "subject_id": sid}
            for m in METRICS:
                eps = rng.normal(0, np.sqrt(1 - phi**2), t)
                ar = np.empty(t)
                ar[0] = rng.normal()
                for i in range(1, t):
                    ar[i] = phi * ar[i - 1] + eps[i]
                offset = rng.normal(0, 0.5)  # between-subject baseline
                z = ar + m.seasonal_amp * season + m.direction * beta * signal + offset
                subj[m.name] = np.clip(m.mean + m.sd * z, m.lo, m.hi)
            frames.append(pd.DataFrame(subj))
        panel = pd.concat(frames, ignore_index=True)
        panel.attrs.update(injection_strength=strength, injection_lag_days=lag, synthetic=True)
        return panel


class CDCWonderLoader:
    """Reads a CDC WONDER tab-delimited export (e.g. monthly deaths by cause).

    Expects a 'Month Code' column like '2015/03' and a 'Deaths' column; footnote rows and
    'Suppressed'/'Unreliable' cells become NaN.
    """

    def load(self, path: str) -> pd.DataFrame:
        df = pd.read_csv(path, sep="\t", dtype=str)
        df = df[df.get("Notes").isna()] if "Notes" in df.columns else df
        df = df.dropna(subset=["Month Code"])
        out = pd.DataFrame({
            "date": pd.to_datetime(df["Month Code"], format="%Y/%m", errors="coerce"),
            "deaths": pd.to_numeric(df["Deaths"], errors="coerce"),
        })
        if "Population" in df.columns:
            out["population"] = pd.to_numeric(df["Population"], errors="coerce")
            out["death_rate_per_100k"] = out["deaths"] / out["population"] * 1e5
        return out.dropna(subset=["date"]).sort_values("date").reset_index(drop=True)


def load_health_data(config: Config, solar_daily: pd.DataFrame) -> pd.DataFrame:
    if config.health_source == "synthetic":
        return SyntheticHealthGenerator(config).generate(solar_daily)
    return CDCWonderLoader().load(str(config.path(config.health_data_path)))


def empty_solar_frame(start: str, end: str) -> pd.DataFrame:
    return pd.DataFrame({"gst_kp_max": 0.0}, index=daily_index(start, end))
