import matplotlib.pyplot as plt
import pandas as pd
import plotly.graph_objects as go
import pytest

from solar_health.analysis.correlation import drivers_vs_outcomes
from solar_health.analysis.crosscorr import cross_correlation_sweep
from solar_health.analysis.regression import distributed_lag_model
from solar_health.analysis.sea import sea_by_storm_intensity, superposed_epoch_analysis
from solar_health.analysis.timeseries import periodogram, stl_decompose
from solar_health.ingestion.health_loader import METRIC_NAMES, SyntheticHealthGenerator
from solar_health.processing.health_features import daily_cohort_mean
from solar_health.processing.merger import create_event_windows
from solar_health.processing.solar_features import kp_to_storm_category
from solar_health.visualization import correlation_plots, health_plots, sea_plots, solar_plots


@pytest.fixture
def world(cfg, solar_daily):
    daily = solar_daily.assign(storm_onset=solar_daily["storm_day"], cme_count=1, hss_count=0,
                               ips_count=0, sep_count=0, composite_index=solar_daily["gst_kp_max"])
    panel = SyntheticHealthGenerator(cfg).generate(solar_daily, effect_sd_per_kp=0.15)
    cohort = daily_cohort_mean(panel, METRIC_NAMES)
    days = solar_daily.index[solar_daily["storm_day"] == 1]
    labels = [kp_to_storm_category(k) for k in solar_daily.loc[days, "gst_kp_max"]]
    windows = create_event_windows(days, cohort, 5, 10, event_labels=labels)
    return daily, panel, cohort, windows


def _closes(fig):
    assert fig is not None
    plt.close("all")


def test_solar_plots(world):
    daily, *_ = world
    fig, _ = solar_plots.plot_event_counts_by_year(daily)
    _closes(fig)
    fig, _ = solar_plots.plot_kp_calendar(daily)
    _closes(fig)
    storms = pd.DataFrame({"category": ["G1", "G2", "G2", "G4"]})
    fig, _ = solar_plots.plot_storm_intensity_distribution(storms)
    _closes(fig)
    events = {"GST": pd.DataFrame({"event_id": ["a"], "kp_max": [7.0],
                                   "event_time": pd.to_datetime(["2024-05-10"], utc=True)})}
    assert isinstance(solar_plots.plot_event_timeline(events), go.Figure)


def test_health_plots(world):
    daily, panel, cohort, _ = world
    fig, _ = health_plots.plot_health_timeseries(cohort, METRIC_NAMES[:2], daily.index[:3])
    _closes(fig)
    fig, _ = health_plots.plot_health_distributions(panel, METRIC_NAMES)
    _closes(fig)
    fig, _ = health_plots.plot_seasonal_decomposition(stl_decompose(cohort["hrv_ms"]), "hrv_ms")
    _closes(fig)


def test_correlation_plots(world):
    daily, _, cohort, _ = world
    table = drivers_vs_outcomes(cohort.join(daily), ["gst_kp_max", "storm_day"], ["hrv_ms"])
    fig, _ = correlation_plots.plot_correlation_heatmap(table)
    _closes(fig)
    sweep = cross_correlation_sweep(daily["gst_kp_max"], cohort["hrv_ms"], 3, n_bootstrap=50,
                                    n_perm=50)
    fig, _ = correlation_plots.plot_lag_correlation({"hrv_ms": sweep, "sbp": sweep})
    _closes(fig)
    dl = distributed_lag_model(cohort.join(daily), "hrv_ms", "gst_kp_max", 4)
    fig, _ = correlation_plots.plot_distributed_lag(dl, "DL")
    _closes(fig)
    fig, _ = correlation_plots.plot_periodogram(periodogram(daily["gst_kp_max"]), "PG")
    _closes(fig)


def test_sea_plots(world):
    *_, windows = world
    res = superposed_epoch_analysis(windows, "hrv_ms", n_bootstrap=50)
    fig, _ = sea_plots.plot_sea_composite(res)
    _closes(fig)
    strat = sea_by_storm_intensity(windows, "hrv_ms", n_bootstrap=50, min_events=3)
    if strat:
        fig, _ = sea_plots.plot_sea_comparison(strat)
        _closes(fig)
    grid = {m: superposed_epoch_analysis(windows, m, n_bootstrap=50) for m in METRIC_NAMES[:3]}
    fig, _ = sea_plots.plot_sea_grid(grid)
    _closes(fig)
