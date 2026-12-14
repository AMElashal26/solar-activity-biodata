"""Turns DONKI event tables into one row per UTC day."""

from __future__ import annotations

import numpy as np
import pandas as pd

from solar_health.ingestion.donki_client import parse_gst_kp
from solar_health.utils.dates import daily_index, to_day

STORM_LEVELS = [(9.0, "G5"), (8.0, "G4"), (7.0, "G3"), (6.0, "G2"), (5.0, "G1")]


def kp_to_storm_category(kp: float) -> str:
    """NOAA G-scale: Kp 5 -> G1 ... Kp 9 -> G5; below 5 is 'G0' (no storm)."""
    if kp is None or np.isnan(kp):
        return "G0"
    for threshold, label in STORM_LEVELS:
        if kp >= threshold - 1e-9:
            return label
    return "G0"


def _daily_counts(df: pd.DataFrame, idx: pd.DatetimeIndex) -> pd.Series:
    if df is None or df.empty:
        return pd.Series(0, index=idx, dtype="int64")
    days = to_day(df["event_time"].dropna())
    return days.value_counts().reindex(idx, fill_value=0).astype("int64")


def build_daily_solar_index(events: dict[str, pd.DataFrame], start: str, end: str,
                            gst_raw: list[dict] | None = None) -> pd.DataFrame:
    """One row per day.

    Kp comes only from DONKI storm records, so quiet days have gst_kp_max = 0 and
    storm_day = 0 (see docs/DECISIONS.md D-006).
    """
    idx = daily_index(start, end)
    out = pd.DataFrame(index=idx)

    if gst_raw:
        kp = parse_gst_kp(gst_raw)
        kp = kp.assign(day=to_day(kp["observed_time"]))
        daily_kp = kp.groupby("day")["kp"]
        out["gst_kp_max"] = daily_kp.max().reindex(idx).fillna(0.0)
        out["gst_kp_sum"] = daily_kp.sum().reindex(idx).fillna(0.0)
    else:
        out["gst_kp_max"] = 0.0
        out["gst_kp_sum"] = 0.0
    out["storm_day"] = (out["gst_kp_max"] >= 5.0).astype("int64")
    out["storm_onset"] = _daily_counts(events.get("GST"), idx).clip(upper=1)

    for t in ("CME", "FLR", "SEP", "HSS", "IPS"):
        out[f"{t.lower()}_count"] = _daily_counts(events.get(t), idx)

    cme = events.get("CME")
    if cme is not None and not cme.empty:
        speed = cme.assign(day=to_day(cme["event_time"])).groupby("day")["speed_kms"].max()
        out["cme_speed_max"] = speed.reindex(idx).fillna(0.0)
    else:
        out["cme_speed_max"] = 0.0

    flr = events.get("FLR")
    if flr is not None and not flr.empty:
        flux = flr.assign(day=to_day(flr["event_time"])).groupby("day")["peak_flux"].max()
        out["flr_log_flux_max"] = np.log10(flux.reindex(idx)).fillna(np.nan)
        out["flr_mx_count"] = _daily_counts(flr[flr["peak_flux"] >= 1e-5], idx)
    else:
        out["flr_log_flux_max"] = np.nan
        out["flr_mx_count"] = 0

    out["composite_index"] = compute_composite_index(out)
    out.index.name = "date"
    return out


def compute_composite_index(daily: pd.DataFrame) -> pd.Series:
    """Equal-weight mean of z-scored drivers; a descriptive summary, not a physical index."""
    parts = []
    for col in ("gst_kp_max", "cme_count", "hss_count", "ips_count", "sep_count", "flr_mx_count"):
        if col in daily and daily[col].std() > 0:
            x = np.log1p(daily[col].astype(float))
            parts.append((x - x.mean()) / x.std())
    if not parts:
        return pd.Series(0.0, index=daily.index)
    return pd.concat(parts, axis=1).mean(axis=1)


def storm_events(gst: pd.DataFrame, min_kp: float = 5.0) -> pd.DataFrame:
    """Storm onsets (one row per DONKI GST record) with day, Kp max and G-category."""
    if gst is None or gst.empty:
        return pd.DataFrame(columns=["event_id", "day", "kp_max", "category"])
    df = gst[gst["kp_max"] >= min_kp].copy()
    df["day"] = to_day(df["event_time"])
    df["category"] = df["kp_max"].map(kp_to_storm_category)
    return df[["event_id", "day", "kp_max", "category"]].reset_index(drop=True)
