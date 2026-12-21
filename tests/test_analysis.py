import numpy as np
import pandas as pd
import pytest

from solar_health.analysis.bootstrap import circular_shift_pvalue
from solar_health.analysis.correlation import correlation_matrix, spearman_with_ci
from solar_health.analysis.crosscorr import cross_correlation_sweep, find_optimal_lag
from solar_health.analysis.granger import granger_causality_table
from solar_health.analysis.regression import distributed_lag_model, ols_solar_health
from solar_health.analysis.sea import superposed_epoch_analysis
from solar_health.analysis.timeseries import adf_kpss_tests, differencing_pipeline
from solar_health.ingestion.health_loader import METRIC_NAMES, SyntheticHealthGenerator
from solar_health.processing.health_features import add_season_covariates, daily_cohort_mean
from solar_health.processing.merger import create_event_windows
from solar_health.utils.stats_helpers import apply_multiple_correction, pearson_fast


def cohort(cfg, solar_daily, strength, lag=2):
    panel = SyntheticHealthGenerator(cfg).generate(solar_daily, effect_sd_per_kp=strength, lag=lag)
    return daily_cohort_mean(panel, METRIC_NAMES)


def test_perfect_correlation():
    x = np.arange(200.0)
    res = spearman_with_ci(x, x * 2 + 1, n_bootstrap=100)
    assert res.r == pytest.approx(1.0) and res.ci_low > 0.99


def test_fdr_rejects_at_least_as_many_as_bonferroni():
    p = np.array([0.001, 0.008, 0.02, 0.03, 0.2, 0.6])
    assert (apply_multiple_correction(p, "fdr_bh") < 0.05).sum() >= \
        (apply_multiple_correction(p, "bonferroni") < 0.05).sum()


def test_correlation_matrix_symmetric():
    rng = np.random.default_rng(0)
    df = pd.DataFrame(rng.normal(size=(100, 3)), columns=list("abc"))
    corr, p = correlation_matrix(df)
    assert np.allclose(corr, corr.T) and p.loc["a", "b"] == p.loc["b", "a"]


def test_circular_shift_null_is_not_overconfident():
    """Two independent random walks look correlated by naive tests; surrogates must not."""
    rng = np.random.default_rng(3)
    x, y = np.cumsum(rng.normal(size=600)), np.cumsum(rng.normal(size=600))
    p = circular_shift_pvalue(x, y, pearson_fast, n_perm=300)
    assert p > 0.01


def test_generator_is_seeded(cfg, solar_daily):
    a = SyntheticHealthGenerator(cfg).generate(solar_daily, n_subjects=3)
    b = SyntheticHealthGenerator(cfg).generate(solar_daily, n_subjects=3)
    pd.testing.assert_frame_equal(a, b)


def test_crosscorr_recovers_injected_lag(cfg, solar_daily):
    health = cohort(cfg, solar_daily, 0.15, lag=2)
    sweep = cross_correlation_sweep(solar_daily["gst_kp_max"], health["hrv_ms"], max_lag=5,
                                    n_bootstrap=100, n_perm=200)
    assert find_optimal_lag(sweep) == 2
    assert sweep.loc[2, "r"] < 0  # HRV drops after storms


def test_crosscorr_null_world_finds_nothing(cfg, solar_daily):
    health = cohort(cfg, solar_daily, 0.0)
    sweep = cross_correlation_sweep(solar_daily["gst_kp_max"], health["hrv_ms"], max_lag=5,
                                    n_bootstrap=100, n_perm=200)
    assert find_optimal_lag(sweep) is None


def test_sea_peak_at_injected_lag(cfg, solar_daily):
    health = cohort(cfg, solar_daily, 0.15, lag=2)
    days = solar_daily.index[solar_daily["gst_kp_max"] >= 5]
    w = create_event_windows(days, health, 5, 10)
    res = superposed_epoch_analysis(w, "sbp_mmhg", n_bootstrap=200)
    t = res.table.set_index("epoch_day")
    assert t["mean"].idxmax() == 2 and t.loc[2, "p_adj"] < 0.05


def test_sea_min_events_enforced(cfg, solar_daily):
    health = cohort(cfg, solar_daily, 0.15)
    w = create_event_windows(solar_daily.index[[100, 200]], health, 5, 10)
    with pytest.raises(ValueError):
        superposed_epoch_analysis(w, "hrv_ms", min_events=5)


def test_distributed_lag_peaks_at_injected_lag(cfg, solar_daily):
    health = add_season_covariates(cohort(cfg, solar_daily, 0.15, lag=3))
    df = health.join(solar_daily)
    dl = distributed_lag_model(df, "dbp_mmhg", "gst_kp_max", max_lag=6,
                               covariates=["season_sin", "season_cos"])
    assert int(dl.loc[dl["coef"].idxmax(), "lag"]) == 3


def test_ols_reports_diagnostics(cfg, solar_daily):
    df = add_season_covariates(cohort(cfg, solar_daily, 0.15)).join(solar_daily)
    res = ols_solar_health(df, "hrv_ms", ["gst_kp_max"], ["season_sin", "season_cos"], lag=2)
    assert res.coefs.loc["gst_kp_max", "coef"] < 0 and res.coefs.loc["gst_kp_max", "p"] < 0.05
    assert 0 < res.durbin_watson < 4 and res.n > 1000


def test_stationarity_and_differencing():
    rng = np.random.default_rng(0)
    walk = pd.Series(np.cumsum(rng.normal(size=500)))
    assert not adf_kpss_tests(walk)["stationary"]
    _, d = differencing_pipeline(walk)
    assert d == 1


def test_granger_forward_found_reverse_not(cfg, solar_daily):
    """Reverse direction is a falsification check: health can't drive storms (D-012)."""
    df = cohort(cfg, solar_daily, 0.15).join(solar_daily)
    g = granger_causality_table(df, "gst_kp_max", "hrv_ms", max_lag=3)
    assert set(g["cause"]) == {"gst_kp_max", "hrv_ms"}
    assert g[g["cause"] == "gst_kp_max"]["significant"].any()
    assert not g[g["cause"] == "hrv_ms"]["significant"].any()


def test_spiky_stationary_series_is_not_differenced(solar_daily):
    """Storm Kp is mostly zeros with spikes: stationary, so it must not be differenced."""
    _, d = differencing_pipeline(solar_daily["gst_kp_max"])
    assert d == 0
