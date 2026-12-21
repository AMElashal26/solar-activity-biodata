"""End-to-end analysis, shared by scripts/run_full_pipeline.py and the notebooks."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field

import pandas as pd

from solar_health.analysis.correlation import drivers_vs_outcomes
from solar_health.analysis.crosscorr import (
    coherence_at_period,
    cross_correlation_sweep,
    find_optimal_lag,
)
from solar_health.analysis.granger import granger_causality_table
from solar_health.analysis.regression import distributed_lag_model, ols_solar_health
from solar_health.analysis.sea import sea_by_storm_intensity, superposed_epoch_analysis
from solar_health.analysis.timeseries import adf_kpss_tests, deseasonalize, periodogram
from solar_health.config import Config
from solar_health.ingestion.donki_client import DonkiClient
from solar_health.ingestion.health_loader import METRIC_NAMES, SyntheticHealthGenerator
from solar_health.processing.health_features import (
    add_season_covariates,
    daily_cohort_mean,
    preprocess,
)
from solar_health.processing.merger import create_event_windows, decluster_events
from solar_health.processing.solar_features import build_daily_solar_index, storm_events

log = logging.getLogger(__name__)

DRIVERS = ["gst_kp_max", "storm_day", "cme_count", "cme_speed_max", "hss_count", "ips_count",
           "sep_count", "composite_index"]
SEASON = ["season_sin", "season_cos"]


@dataclass
class SolarData:
    events: dict[str, pd.DataFrame]
    daily: pd.DataFrame
    storms: pd.DataFrame
    unavailable: list[str] = field(default_factory=list)
    missing_windows: list = field(default_factory=list)


def load_solar(cfg: Config, offline: bool = True) -> SolarData:
    client = DonkiClient(cfg)
    raw = client.fetch_all_events(offline=offline)
    events = DonkiClient.to_dataframes(raw)
    daily = build_daily_solar_index(events, cfg.start_date, cfg.end_date, gst_raw=raw.get("GST"))
    empty = [t for t, recs in raw.items() if not recs]
    return SolarData(events, daily, storm_events(events.get("GST")),
                     sorted(set(client.unavailable) | set(empty)), client.missing_windows)


def build_health(cfg: Config, solar_daily: pd.DataFrame, effect_sd_per_kp: float | None = None):
    panel = SyntheticHealthGenerator(cfg).generate(solar_daily,
                                                   effect_sd_per_kp=effect_sd_per_kp)
    cohort = add_season_covariates(preprocess(daily_cohort_mean(panel, METRIC_NAMES)))
    return panel, cohort


def run_analyses(cfg: Config, solar: SolarData, cohort: pd.DataFrame,
                 metrics=METRIC_NAMES, n_perm: int = 500, n_boot: int = 500) -> dict:
    daily = solar.daily
    df = cohort.join(daily, how="inner")
    drivers = [d for d in DRIVERS if d in daily and daily[d].nunique() > 1]
    out: dict = {"drivers_used": drivers}

    best = {}
    sweeps, sweeps_deseason = {}, {}
    for m in metrics:
        sweeps[m] = cross_correlation_sweep(daily["gst_kp_max"], cohort[m], cfg.lag_days_max,
                                            n_bootstrap=n_boot, n_perm=n_perm,
                                            correction=cfg.correction_method)
        resid = deseasonalize(cohort[m])
        sweeps_deseason[m] = cross_correlation_sweep(daily["gst_kp_max"], resid, cfg.lag_days_max,
                                                     n_bootstrap=n_boot, n_perm=n_perm,
                                                     correction=cfg.correction_method)
        best[m] = find_optimal_lag(sweeps_deseason[m], cfg.alpha)
    out["crosscorr"] = sweeps
    out["crosscorr_deseasonalized"] = sweeps_deseason
    out["optimal_lag"] = best

    lag = cfg.injection_lag_days
    lagged = cohort[list(metrics)].shift(-lag).join(daily[drivers], how="inner")
    out["driver_matrix_lag"] = lag
    out["driver_matrix"] = drivers_vs_outcomes(lagged, drivers, list(metrics),
                                               correction=cfg.correction_method)

    out["distributed_lag"] = {m: distributed_lag_model(df, m, "gst_kp_max", cfg.lag_days_max,
                                                       covariates=SEASON) for m in metrics}
    ols_preds = [d for d in ("gst_kp_max", "cme_count", "hss_count") if d in drivers]
    out["ols"] = {m: ols_solar_health(df, m, ols_preds, SEASON, lag=lag) for m in metrics}
    out["granger"] = {m: granger_causality_table(df, "gst_kp_max", m, max_lag=5)
                      for m in metrics}
    out["stationarity"] = {c: adf_kpss_tests(df[c]) for c in [*metrics, "gst_kp_max"]}

    onsets = decluster_events(solar.storms["day"], cfg.sea_window_after)
    labels = solar.storms.drop_duplicates("day").set_index("day")["category"]
    windows = create_event_windows(onsets, cohort[list(metrics)], cfg.sea_window_before,
                                   cfg.sea_window_after,
                                   event_labels=[labels.get(d) for d in onsets])
    out["sea_windows"] = windows
    out["sea"] = {m: superposed_epoch_analysis(windows, m, n_bootstrap=n_boot,
                                               min_events=cfg.min_events_sea,
                                               correction=cfg.correction_method)
                  for m in metrics}
    out["sea_by_intensity"] = sea_by_storm_intensity(windows, "hrv_ms", n_bootstrap=n_boot,
                                                     min_events=cfg.min_events_sea)
    out["periodogram_composite"] = periodogram(daily["composite_index"])
    out["coherence_27d"] = {m: coherence_at_period(daily["composite_index"], cohort[m])
                            for m in metrics}
    return out


def summarize(results: dict, alpha: float) -> pd.DataFrame:
    """One row per metric: the headline numbers for the case study."""
    rows = []
    for m, sw in results["crosscorr_deseasonalized"].items():
        lag = results["optimal_lag"][m]
        sea = results["sea"][m].table.set_index("epoch_day")
        post = sea[sea.index >= 0]
        peak_day = int(post["mean"].abs().idxmax())
        dl = results["distributed_lag"][m]
        rows.append({
            "metric": m,
            "best_lag_crosscorr": lag,
            "r_at_best_lag": float(sw.set_index("lag").loc[lag, "r"]) if lag is not None else None,
            "n_sig_lags_fdr": int((sw["p_adj"] < alpha).sum()),
            "sea_peak_day": peak_day,
            "sea_peak_change": float(post.loc[peak_day, "mean"]),
            "sea_peak_q": float(post.loc[peak_day, "p_adj"]),
            "sea_n_events": results["sea"][m].n_events,
            "dl_peak_lag": int(dl.loc[dl["coef"].abs().idxmax(), "lag"]),
            "granger_min_q_solar_to_health": float(
                results["granger"][m].query("cause == 'gst_kp_max'")["p_adj"].min()),
            "granger_min_q_health_to_solar": float(
                results["granger"][m].query("cause != 'gst_kp_max'")["p_adj"].min()),
        })
    return pd.DataFrame(rows)


def save_json(obj, path) -> None:
    with open(path, "w") as fh:
        json.dump(obj, fh, indent=2, default=str)


def calibration_study(cfg: Config, solar: SolarData, effects=(0.0, 0.05), n_seeds: int = 20,
                      metric: str = "hrv_ms", n_perm: int = 200) -> pd.DataFrame:
    """Re-runs the two headline tests on many simulated cohorts.

    With effect 0 the rejection rate is the false-positive rate (should be near alpha); with the
    realistic effect it is the power. Uses the deseasonalized cross-correlation (any lag with
    FDR q < alpha) and the SEA (any post-onset day with FDR q < alpha).
    """
    onsets = decluster_events(solar.storms["day"], cfg.sea_window_after)
    rows = []
    for effect in effects:
        for i in range(n_seeds):
            seed = cfg.synthetic_seed + 1000 + i
            panel = SyntheticHealthGenerator(cfg).generate(solar.daily, effect_sd_per_kp=effect,
                                                           seed=seed)
            cohort = preprocess(daily_cohort_mean(panel, [metric]))
            sweep = cross_correlation_sweep(solar.daily["gst_kp_max"], deseasonalize(cohort[metric]),
                                            cfg.lag_days_max, n_bootstrap=50, n_perm=n_perm,
                                            seed=seed)
            windows = create_event_windows(onsets, cohort, cfg.sea_window_before,
                                           cfg.sea_window_after)
            sea = superposed_epoch_analysis(windows, metric, n_bootstrap=50, seed=seed).table
            post = sea[sea["epoch_day"] >= 0]
            rows.append({
                "effect_sd_per_kp": effect, "seed": seed,
                "crosscorr_detect": bool((sweep["p_adj"] < cfg.alpha).any()),
                "crosscorr_best_lag": find_optimal_lag(sweep, cfg.alpha),
                "sea_detect": bool((post["p_adj"] < cfg.alpha).any()),
            })
    return pd.DataFrame(rows)
