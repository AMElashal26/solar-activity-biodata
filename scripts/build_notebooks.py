"""Generate notebooks/00-05 as thin wrappers over solar_health. Rerun after editing the cells here."""

from __future__ import annotations

from pathlib import Path

import nbformat as nbf

ROOT = Path(__file__).resolve().parents[1]
NB_DIR = ROOT / "notebooks"

SETUP = """\
import warnings; warnings.simplefilter("ignore")
import pandas as pd
import matplotlib.pyplot as plt
from IPython.display import display
from solar_health.config import load_config
from solar_health.pipeline import load_solar, build_health
from solar_health.ingestion.health_loader import METRIC_NAMES
pd.set_option("display.width", 160); pd.set_option("display.max_columns", 20)
%matplotlib inline

cfg = load_config()
solar = load_solar(cfg, offline=True)          # reads the DONKI cache only; never calls the API
panel, cohort = build_health(cfg, solar.daily)  # simulated cohort, realistic effect
daily = solar.daily
print(f"{len(daily):,} days | {len(solar.storms)} storms | effect {cfg.effect_sd_per_kp} SD/Kp")"""

DISCLAIMER = ("> **Health data in this notebook is simulated** with a known injected storm effect "
              "(docs/DECISIONS.md D-007, D-011). Results demonstrate the method; they are not "
              "evidence of a real solar-health link.")

NOTEBOOKS = {
    "00_data_acquisition": [
        ("md", "# 00 · Data acquisition\n\nSolar events come from NASA's DONKI catalogue via "
               "`https://api.nasa.gov/DONKI/`. The client follows the API's limits (60-day "
               "windows, sequential requests, stop on HTTP 429), see `docs/DATA_ACCESS.md`.\n\n"
               "This notebook **reads the cache only**. To fetch, run "
               "`python scripts/fetch_all_solar_data.py` with a NASA key, or restore "
               "`data/snapshots/donki_cache_2010-2024.tar.gz`."),
        ("code", SETUP),
        ("md", "## What DONKI returned"),
        ("code", "pd.DataFrame({t: {'records': len(df)} for t, df in solar.events.items()}).T"),
        ("code", "print('Unavailable endpoints:', solar.unavailable or 'none')\n"
                 "print('Missing cache windows:', len(solar.missing_windows))"),
        ("md", "## A storm record, parsed\nThe May 2024 \"Gannon\" storm reached Kp 9 (G5)."),
        ("code", "gst = solar.events['GST']\n"
                 "gst[(gst.event_time >= pd.Timestamp('2024-05-01', tz='UTC')) &\n"
                 "    (gst.event_time < pd.Timestamp('2024-06-01', tz='UTC'))]"),
        ("md", "## Daily feature table\nOne row per UTC day. DONKI reports Kp only *during* "
               "storms, so quiet days have `gst_kp_max = 0` and `storm_day = 0` (D-006)."),
        ("code", "daily.describe().T.round(3)"),
        ("md", "## Data quality"),
        ("code", "quality = pd.DataFrame({\n"
                 "    'non_zero_days': (daily > 0).sum(),\n"
                 "    'missing': daily.isna().sum(),\n"
                 "})\nquality"),
        ("code", "out = cfg.path(cfg.processed_dir); out.mkdir(parents=True, exist_ok=True)\n"
                 "daily.to_parquet(out / 'solar_daily.parquet')\n"
                 "cohort.to_parquet(out / 'health_cohort.parquet')\nprint('saved to', out)"),
    ],
    "01_exploratory_analysis": [
        ("md", "# 01 · Exploratory analysis\n\n" + DISCLAIMER),
        ("code", SETUP),
        ("code", "from solar_health.visualization import solar_plots, health_plots"),
        ("md", "## Solar activity over solar cycle 24 into 25"),
        ("code", "fig, _ = solar_plots.plot_event_counts_by_year(daily)"),
        ("code", "fig, _ = solar_plots.plot_kp_calendar(daily)"),
        ("code", "fig, _ = solar_plots.plot_storm_intensity_distribution(solar.storms)\n"
                 "solar.storms['category'].value_counts().sort_index()"),
        ("md", "## Interactive event timeline (hover for IDs)"),
        ("code", "solar_plots.plot_event_timeline({t: solar.events[t] for t in ('GST', 'IPS', 'HSS', 'SEP')})"),
        ("md", "## Health metrics"),
        ("code", "fig, _ = health_plots.plot_health_distributions(panel, METRIC_NAMES)"),
        ("code", "window = cohort.loc['2024-03-01':'2024-07-31']\n"
                 "storms = daily.index[(daily.storm_day == 1) & daily.index.isin(window.index)]\n"
                 "fig, _ = health_plots.plot_health_timeseries(window, METRIC_NAMES, storms)"),
        ("md", "## Summary statistics"),
        ("code", "cohort[list(METRIC_NAMES)].describe().T.round(2)"),
    ],
    "02_correlation_analysis": [
        ("md", "# 02 · Correlation analysis\n\n" + DISCLAIMER + "\n\n"
               "p-values for lagged correlations use **circular-shift surrogates**, which keep "
               "each series' autocorrelation; CIs use a moving-block bootstrap; FDR (BH) "
               "corrects across lags (D-008, D-009)."),
        ("code", SETUP),
        ("code", "from solar_health.analysis.correlation import drivers_vs_outcomes, spearman_with_ci\n"
                 "from solar_health.analysis.crosscorr import cross_correlation_sweep, find_optimal_lag\n"
                 "from solar_health.analysis.timeseries import deseasonalize\n"
                 "from solar_health.pipeline import DRIVERS\n"
                 "from solar_health.visualization import correlation_plots"),
        ("md", "## Naive same-day correlation\nOne test, lag 0. Expect little: the injected "
               "effect peaks 2 days after a storm."),
        ("code", "spearman_with_ci(daily['gst_kp_max'], cohort['hrv_ms'], n_bootstrap=300)"),
        ("md", "## Every driver × outcome at the injected lag, FDR corrected"),
        ("code", "lag = cfg.injection_lag_days\n"
                 "drivers = [d for d in DRIVERS if daily[d].nunique() > 1]\n"
                 "table = drivers_vs_outcomes(cohort[list(METRIC_NAMES)].shift(-lag).join(daily[drivers]),\n"
                 "                            drivers, list(METRIC_NAMES))\n"
                 "fig, _ = correlation_plots.plot_correlation_heatmap(table)\n"
                 "table.sort_values('p_adj').head(10)"),
        ("md", "## Lag sweep, 0 to 7 days (deseasonalized health)"),
        ("code", "sweeps = {m: cross_correlation_sweep(daily['gst_kp_max'], deseasonalize(cohort[m]),\n"
                 "                                     cfg.lag_days_max, n_bootstrap=300, n_perm=300)\n"
                 "          for m in METRIC_NAMES}\n"
                 "fig, _ = correlation_plots.plot_lag_correlation(sweeps)\n"
                 "{m: find_optimal_lag(s) for m, s in sweeps.items()}"),
        ("md", "## Negative control: the same sweep in a null world"),
        ("code", "_, null = build_health(cfg, daily, effect_sd_per_kp=0.0)\n"
                 "null_sweeps = {m: cross_correlation_sweep(daily['gst_kp_max'], deseasonalize(null[m]),\n"
                 "                                          cfg.lag_days_max, n_bootstrap=300, n_perm=300)\n"
                 "               for m in METRIC_NAMES}\n"
                 "fig, _ = correlation_plots.plot_lag_correlation(null_sweeps)\n"
                 "{m: find_optimal_lag(s) for m, s in null_sweeps.items()}"),
    ],
    "03_time_series_analysis": [
        ("md", "# 03 · Time-series analysis\n\n" + DISCLAIMER),
        ("code", SETUP),
        ("code", "from solar_health.analysis.timeseries import (adf_kpss_tests, stl_decompose,\n"
                 "    detect_anomalies, periodogram)\n"
                 "from solar_health.analysis.crosscorr import coherence_at_period\n"
                 "from solar_health.visualization import health_plots, correlation_plots"),
        ("md", "## Stationarity\nADF (H0: unit root) and KPSS (H0: stationary). Kp is "
               "stationary by ADF but shows `level_shifts` from the solar cycle, so it is "
               "**detrended, not differenced**. Differencing it caused the reverse-Granger "
               "artifact documented in D-012."),
        ("code", "pd.DataFrame({c: adf_kpss_tests(s) for c, s in\n"
                 "              {**{m: cohort[m] for m in METRIC_NAMES}, 'gst_kp_max': daily['gst_kp_max'],\n"
                 "               'composite_index': daily['composite_index']}.items()}).T"),
        ("md", "## STL decomposition of HRV (annual period)"),
        ("code", "fig, _ = health_plots.plot_seasonal_decomposition(stl_decompose(cohort['hrv_ms']), 'hrv_ms')"),
        ("md", "## Anomalies around major storms"),
        ("code", "flags = detect_anomalies(cohort['hrv_ms'], method='zscore', threshold=2.5)\n"
                 "big = solar.storms.query('kp_max >= 8')['day']\n"
                 "near = [any(abs((d - b).days) <= 4 for b in big) for d in flags[flags].index]\n"
                 "print(f\"{flags.sum()} anomalous HRV days; {sum(near)} within 4 days of a G4+ storm\")"),
        ("md", "## Periodicity: the 27-day solar rotation"),
        ("code", "pg = periodogram(daily['composite_index'])\n"
                 "fig, _ = correlation_plots.plot_periodogram(pg, 'Composite solar index')\n"
                 "pg.query('20 <= period_days <= 35').nlargest(5, 'power')"),
        ("code", "{m: round(coherence_at_period(daily['composite_index'], cohort[m])['coherence'], 3)\n"
                 " for m in METRIC_NAMES}"),
    ],
    "04_regression_and_causality": [
        ("md", "# 04 · Regression and Granger causality\n\n" + DISCLAIMER + "\n\nOLS uses "
               "Newey-West (HAC) standard errors because daily residuals are autocorrelated. "
               "Granger causality means *predictive precedence*, not physical causation."),
        ("code", SETUP),
        ("code", "from solar_health.analysis.regression import (ols_solar_health,\n"
                 "    distributed_lag_model, stepwise_regression)\n"
                 "from solar_health.analysis.granger import granger_causality_table, var_model_summary\n"
                 "from solar_health.pipeline import SEASON\n"
                 "from solar_health.visualization import correlation_plots\n"
                 "df = cohort.join(daily)"),
        ("md", "## OLS: HRV 2 days after storms, with season control"),
        ("code", "res = ols_solar_health(df, 'hrv_ms', ['gst_kp_max', 'cme_count', 'hss_count'], SEASON, lag=2)\n"
                 "print(f'R2={res.r2:.3f}  DW={res.durbin_watson:.2f}  BP p={res.breusch_pagan_p:.3f}  n={res.n}')\n"
                 "display(res.coefs.round(4)); res.vif.round(2)"),
        ("md", "## Distributed-lag model: when does the effect land?"),
        ("code", "dl = distributed_lag_model(df, 'hrv_ms', 'gst_kp_max', cfg.lag_days_max, covariates=SEASON)\n"
                 "fig, _ = correlation_plots.plot_distributed_lag(dl, 'HRV on storm Kp, lags 0-7')\ndl.round(4)"),
        ("md", "## Forward selection by AIC"),
        ("code", "stepwise_regression(df.assign(kp_lag2=df['gst_kp_max'].shift(2)), 'hrv_ms',\n"
                 "                   ['kp_lag2', 'gst_kp_max', 'cme_count', 'hss_count', 'ips_count', 'sep_count'],\n"
                 "                   base=SEASON)"),
        ("md", "## Granger causality, both directions\nThe reverse direction "
               "(health → solar) is a **negative control** and must come out null."),
        ("code", "g = granger_causality_table(df, 'gst_kp_max', 'hrv_ms', max_lag=5)\n"
                 "print('differencing:', g.attrs['differencing_order'])\ng.round(4)"),
        ("md", "## VAR impulse response"),
        ("code", "var = var_model_summary(df.assign(hrv_resid=df['hrv_ms'] - df['hrv_ms'].rolling(365, center=True, min_periods=180).mean()),\n"
                 "                        ['gst_kp_max', 'hrv_resid'], max_lag=5)\n"
                 "fig = var.irf(10).plot(impulse='gst_kp_max', response='hrv_resid', figsize=(7, 3.5))"),
    ],
    "05_superposed_epoch_analysis": [
        ("md", "# 05 · Superposed epoch analysis (SEA)\n\n" + DISCLAIMER + "\n\n"
               "SEA is the standard heliophysics method: align every storm on its onset "
               "(day 0), subtract each storm's own pre-storm baseline, and average. Storms are "
               "declustered so overlapping windows aren't double-counted; each post-onset day "
               "is tested with a Wilcoxon signed-rank test, FDR across days."),
        ("code", SETUP),
        ("code", "from solar_health.analysis.sea import superposed_epoch_analysis, sea_by_storm_intensity\n"
                 "from solar_health.processing.merger import create_event_windows, decluster_events\n"
                 "from solar_health.visualization import sea_plots"),
        ("code", "onsets = decluster_events(solar.storms['day'], cfg.sea_window_after)\n"
                 "labels = solar.storms.drop_duplicates('day').set_index('day')['category']\n"
                 "windows = create_event_windows(onsets, cohort[list(METRIC_NAMES)], cfg.sea_window_before,\n"
                 "                               cfg.sea_window_after, event_labels=[labels.get(d) for d in onsets])\n"
                 "print(f'{len(solar.storms)} storms -> {len(onsets)} after declustering -> '\n"
                 "      f'{windows.event_id.nunique()} with complete windows')"),
        ("md", "## HRV composite"),
        ("code", "sea_hrv = superposed_epoch_analysis(windows, 'hrv_ms', n_bootstrap=500)\n"
                 "fig, _ = sea_plots.plot_sea_composite(sea_hrv)\nsea_hrv.table.round(4)"),
        ("md", "## All metrics"),
        ("code", "seas = {m: superposed_epoch_analysis(windows, m, n_bootstrap=500) for m in METRIC_NAMES}\n"
                 "fig, _ = sea_plots.plot_sea_grid(seas)"),
        ("md", "## Dose-response by storm intensity\nA real effect should grow with storm "
               "strength (G1 < G2 < G3+)."),
        ("code", "strat = sea_by_storm_intensity(windows, 'hrv_ms', n_bootstrap=500)\n"
                 "fig, _ = sea_plots.plot_sea_comparison(strat)\n"
                 "pd.DataFrame({k: v.table.set_index('epoch_day')['mean'] for k, v in strat.items()}).loc[0:4].round(3)"),
        ("md", "## Negative control: null world"),
        ("code", "_, null = build_health(cfg, daily, effect_sd_per_kp=0.0)\n"
                 "wn = create_event_windows(onsets, null[list(METRIC_NAMES)], cfg.sea_window_before, cfg.sea_window_after)\n"
                 "fig, _ = sea_plots.plot_sea_grid({m: superposed_epoch_analysis(wn, m, n_bootstrap=500) for m in METRIC_NAMES})"),
    ],
}


def build() -> list[Path]:
    NB_DIR.mkdir(exist_ok=True)
    paths = []
    for name, cells in NOTEBOOKS.items():
        nb = nbf.v4.new_notebook()
        nb.metadata["kernelspec"] = {"name": "python3", "display_name": "Python 3",
                                     "language": "python"}
        nb.cells = [nbf.v4.new_markdown_cell(src) if kind == "md" else nbf.v4.new_code_cell(src)
                    for kind, src in cells]
        path = NB_DIR / f"{name}.ipynb"
        nbf.write(nb, path)
        paths.append(path)
    return paths


if __name__ == "__main__":
    for p in build():
        print("wrote", p.relative_to(ROOT))
