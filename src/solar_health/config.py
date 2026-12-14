from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config" / "default.toml"


@dataclass(frozen=True)
class Config:
    start_date: str = "2010-01-01"
    end_date: str = "2024-12-31"

    donki_base_url: str = "https://api.nasa.gov/DONKI"
    donki_api_key: str = "DEMO_KEY"
    donki_event_types: tuple[str, ...] = ("FLR", "GST", "CME", "SEP", "HSS", "IPS")
    chunk_days: int = 365
    cache_dir: str = "data/raw/donki"
    request_timeout: int = 60
    retry_attempts: int = 4

    health_source: str = "synthetic"
    health_data_path: str = "data/raw/health/cdc_wonder.txt"
    synthetic_seed: int = 42
    n_subjects: int = 50
    injection_strength: float = 0.15
    injection_lag_days: int = 2

    lag_days_max: int = 7
    alpha: float = 0.05
    n_bootstrap: int = 1000
    sea_window_before: int = 5
    sea_window_after: int = 10
    correction_method: str = "fdr_bh"
    min_events_sea: int = 5

    raw_dir: str = "data/raw"
    processed_dir: str = "data/processed"
    figures_dir: str = "figures"
    root: Path = field(default=PROJECT_ROOT, compare=False)

    def path(self, rel: str) -> Path:
        p = Path(rel)
        return p if p.is_absolute() else self.root / p

    def with_overrides(self, **kwargs) -> Config:
        return replace(self, **kwargs)


_SECTION_KEYS = {
    "dates": {"start_date": "start_date", "end_date": "end_date"},
    "donki": {
        "base_url": "donki_base_url",
        "api_key": "donki_api_key",
        "event_types": "donki_event_types",
        "chunk_days": "chunk_days",
        "cache_dir": "cache_dir",
        "request_timeout": "request_timeout",
        "retry_attempts": "retry_attempts",
    },
    "health": {
        "source": "health_source",
        "data_path": "health_data_path",
        "synthetic_seed": "synthetic_seed",
        "n_subjects": "n_subjects",
        "injection_strength": "injection_strength",
        "injection_lag_days": "injection_lag_days",
    },
    "analysis": {k: k for k in (
        "lag_days_max", "alpha", "n_bootstrap", "sea_window_before",
        "sea_window_after", "correction_method", "min_events_sea",
    )},
    "paths": {k: k for k in ("raw_dir", "processed_dir", "figures_dir")},
}


def load_config(path: str | Path | None = None) -> Config:
    path = Path(path) if path else DEFAULT_CONFIG_PATH
    with open(path, "rb") as fh:
        raw = tomllib.load(fh)

    kwargs: dict = {}
    for section, mapping in _SECTION_KEYS.items():
        for toml_key, attr in mapping.items():
            if toml_key in raw.get(section, {}):
                kwargs[attr] = raw[section][toml_key]
    if "donki_event_types" in kwargs:
        kwargs["donki_event_types"] = tuple(kwargs["donki_event_types"])

    env_key = os.environ.get("NASA_API_KEY")
    if env_key:
        kwargs["donki_api_key"] = env_key

    cfg = Config(**kwargs)
    start, end = date.fromisoformat(cfg.start_date), date.fromisoformat(cfg.end_date)
    if start > end:
        raise ValueError(f"start_date {start} is after end_date {end}")
    if cfg.health_source not in {"synthetic", "cdc_wonder"}:
        raise ValueError(f"unknown health source {cfg.health_source!r}")
    return cfg
