"""Client for NASA's public DONKI space-weather API (https://api.nasa.gov)."""

from __future__ import annotations

import logging
import time
from typing import Any

import numpy as np
import pandas as pd
import requests

from solar_health.config import Config
from solar_health.ingestion.cache import JsonCache
from solar_health.utils.dates import chunk_date_range, to_utc

log = logging.getLogger(__name__)

EVENT_TYPES = ("FLR", "GST", "CME", "SEP", "HSS", "IPS")


class RateLimitExhausted(RuntimeError):
    pass


class DonkiClient:
    def __init__(self, config: Config, session: requests.Session | None = None,
                 sleep=time.sleep):
        self.config = config
        self.session = session or requests.Session()
        self.cache = JsonCache(config.path(config.cache_dir))
        self._sleep = sleep
        self.rate_limit_remaining: int | None = None

    def _get(self, event_type: str, start: str, end: str) -> list[dict[str, Any]]:
        url = f"{self.config.donki_base_url.rstrip('/')}/{event_type}"
        params = {"startDate": start, "endDate": end, "api_key": self.config.donki_api_key}
        delay = 2.0
        for attempt in range(1, self.config.retry_attempts + 1):
            try:
                resp = self.session.get(url, params=params, timeout=self.config.request_timeout)
            except requests.RequestException as exc:
                log.warning("%s %s..%s attempt %d failed: %s", event_type, start, end, attempt, exc)
                if attempt == self.config.retry_attempts:
                    raise
                self._sleep(delay)
                delay *= 2
                continue

            remaining = resp.headers.get("X-RateLimit-Remaining")
            if remaining is not None and remaining.isdigit():
                self.rate_limit_remaining = int(remaining)

            if resp.status_code == 429:
                if attempt == self.config.retry_attempts:
                    raise RateLimitExhausted(
                        "api.nasa.gov rate limit hit. DEMO_KEY allows ~30 requests/hour; "
                        "set NASA_API_KEY (free at api.nasa.gov) or rerun later - "
                        "already-fetched windows are cached."
                    )
                self._sleep(delay)
                delay *= 2
                continue
            if resp.status_code >= 500:
                if attempt == self.config.retry_attempts:
                    resp.raise_for_status()
                self._sleep(delay)
                delay *= 2
                continue
            resp.raise_for_status()
            # DONKI returns an empty body (not "[]") when a window has no events.
            if not resp.content.strip():
                return []
            data = resp.json()
            return data if isinstance(data, list) else []
        raise RuntimeError("unreachable")

    def fetch_events(self, event_type: str, start: str | None = None, end: str | None = None,
                     use_cache: bool = True) -> list[dict[str, Any]]:
        if event_type not in EVENT_TYPES:
            raise ValueError(f"unsupported event type {event_type!r}")
        start = start or self.config.start_date
        end = end or self.config.end_date
        records: list[dict[str, Any]] = []
        for c_start, c_end in chunk_date_range(start, end, self.config.chunk_days):
            cached = self.cache.get(event_type, c_start, c_end) if use_cache else None
            if cached is None:
                cached = self._get(event_type, c_start, c_end)
                self.cache.put(event_type, c_start, c_end, cached)
                log.info("fetched %s %s..%s: %d records", event_type, c_start, c_end, len(cached))
            records.extend(cached)
        return records

    def fetch_all_events(self, start: str | None = None, end: str | None = None,
                         event_types=None) -> dict[str, list[dict[str, Any]]]:
        types = event_types or self.config.donki_event_types
        return {t: self.fetch_events(t, start, end) for t in types}

    @staticmethod
    def to_dataframes(raw: dict[str, list[dict[str, Any]]]) -> dict[str, pd.DataFrame]:
        return {t: PARSERS[t](recs) for t, recs in raw.items()}


def flare_class_to_flux(class_type: str | None) -> float:
    """GOES class string -> peak X-ray flux in W/m^2 (e.g. 'M5.1' -> 5.1e-5)."""
    if not class_type or not isinstance(class_type, str):
        return np.nan
    base = {"A": 1e-8, "B": 1e-7, "C": 1e-6, "M": 1e-5, "X": 1e-4}.get(class_type[0].upper())
    if base is None:
        return np.nan
    try:
        mult = float(class_type[1:]) if len(class_type) > 1 else 1.0
    except ValueError:
        return np.nan
    return base * mult


def _dedupe(df: pd.DataFrame, id_col: str) -> pd.DataFrame:
    # Yearly chunks can both return an event that straddles the boundary.
    return df.drop_duplicates(subset=id_col).sort_values("event_time").reset_index(drop=True)


def parse_flr(records: list[dict]) -> pd.DataFrame:
    cols = ["event_id", "event_time", "peak_time", "class_type", "peak_flux",
            "source_location", "active_region"]
    if not records:
        return pd.DataFrame(columns=cols)
    df = pd.DataFrame({
        "event_id": [r.get("flrID") for r in records],
        "event_time": to_utc([r.get("beginTime") for r in records]),
        "peak_time": to_utc([r.get("peakTime") for r in records]),
        "class_type": [r.get("classType") for r in records],
        "source_location": [r.get("sourceLocation") for r in records],
        "active_region": [r.get("activeRegionNum") for r in records],
    })
    df["peak_flux"] = df["class_type"].map(flare_class_to_flux)
    return _dedupe(df[cols], "event_id")


def parse_gst(records: list[dict]) -> pd.DataFrame:
    cols = ["event_id", "event_time", "kp_max", "n_kp_obs"]
    if not records:
        return pd.DataFrame(columns=cols)
    rows = []
    for r in records:
        kps = [k.get("kpIndex") for k in (r.get("allKpIndex") or []) if k.get("kpIndex") is not None]
        rows.append({
            "event_id": r.get("gstID"),
            "event_time": r.get("startTime"),
            "kp_max": max(kps) if kps else np.nan,
            "n_kp_obs": len(kps),
        })
    df = pd.DataFrame(rows)
    df["event_time"] = to_utc(df["event_time"])
    return _dedupe(df[cols], "event_id")


def parse_gst_kp(records: list[dict]) -> pd.DataFrame:
    """Every 3-hourly Kp observation DONKI attached to a storm (storm periods only)."""
    rows = [
        {"event_id": r.get("gstID"), "observed_time": k.get("observedTime"), "kp": k.get("kpIndex")}
        for r in records for k in (r.get("allKpIndex") or [])
    ]
    df = pd.DataFrame(rows, columns=["event_id", "observed_time", "kp"])
    df["observed_time"] = to_utc(df["observed_time"])
    return df.drop_duplicates(subset=["observed_time"]).sort_values("observed_time")


def _best_cme_analysis(analyses) -> dict:
    if not analyses:
        return {}
    accurate = [a for a in analyses if a.get("isMostAccurate")]
    return (accurate or analyses)[0]


def parse_cme(records: list[dict]) -> pd.DataFrame:
    cols = ["event_id", "event_time", "speed_kms", "half_angle", "cme_type", "source_location"]
    if not records:
        return pd.DataFrame(columns=cols)
    rows = []
    for r in records:
        a = _best_cme_analysis(r.get("cmeAnalyses"))
        rows.append({
            "event_id": r.get("activityID"),
            "event_time": r.get("startTime"),
            "speed_kms": a.get("speed"),
            "half_angle": a.get("halfAngle"),
            "cme_type": a.get("type"),
            "source_location": r.get("sourceLocation"),
        })
    df = pd.DataFrame(rows)
    df["event_time"] = to_utc(df["event_time"])
    df["speed_kms"] = pd.to_numeric(df["speed_kms"], errors="coerce")
    df["half_angle"] = pd.to_numeric(df["half_angle"], errors="coerce")
    return _dedupe(df[cols], "event_id")


def _simple_parser(id_key: str, time_key: str):
    def parse(records: list[dict]) -> pd.DataFrame:
        cols = ["event_id", "event_time"]
        if not records:
            return pd.DataFrame(columns=cols)
        df = pd.DataFrame({
            "event_id": [r.get(id_key) for r in records],
            "event_time": to_utc([r.get(time_key) for r in records]),
        })
        return _dedupe(df, "event_id")
    return parse


PARSERS = {
    "FLR": parse_flr,
    "GST": parse_gst,
    "CME": parse_cme,
    "SEP": _simple_parser("sepID", "eventTime"),
    "HSS": _simple_parser("hssID", "eventTime"),
    "IPS": _simple_parser("activityID", "eventTime"),
}
