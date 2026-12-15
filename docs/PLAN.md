# Plan: NASA Solar Activity ↔ Human Health Statistical Analysis Project

## Context
Build a research-quality Python project linking NASA's DONKI space weather API (solar flares, geomagnetic storms, CMEs, etc.) with human health biomarker data, performing a full statistical treatment: correlation, time-series, regression, Granger causality, and superposed epoch analysis. The repo is currently empty. The project will use synthetic health data (with tunable solar injection) by default, plus a CDC WONDER loader for real data.

**Solar data source (user direction): the public NASA API at `https://api.nasa.gov/DONKI/{FLR,GST,CME,SEP,HSS,IPS}`.**
- Verified live from this container: `GET https://api.nasa.gov/DONKI/GST?startDate=2024-05-01&endDate=2024-05-31&api_key=DEMO_KEY` returns JSON (incl. the May-2024 Kp 9 "Gannon" storm with `allKpIndex` 3-hourly values). Network allowlist already updated for `api.nasa.gov`.
- The direct CCMC host (`kauai.ccmc.gsfc.nasa.gov`) drops connections — not used.
- See "API access policy" below: ≤60-day windows, cached, sequential, stops at low remaining quota; the user's free personal key is required for multi-year fetches.
- Caveat handled in code: DONKI GST records Kp only during storms (Kp ≥ 5). Non-storm days get `gst_kp_max = 0` and a `storm_day` flag (0/1); analyses use storm indicators/counts rather than pretending to have continuous Kp.

### Status so far (already pushed: scaffold commit on `claude/nasa-solar-health-analysis-QZWYh`)
Uncommitted local changes: client now sends the key as `X-Api-Key` header, 60-day chunks, 404 → `EndpointUnavailable` (skip type), 400 → clear `ValueError`. Commit + push these first.

### Progress checkpoint (resume here)
Done and pushed: scaffold, client and access policy, docs seed, health loader, processing, all analysis modules, 38 passing tests.
Done locally, not yet committed: `src/solar_health/pipeline.py`, `visualization/` (style, solar, health, correlation and SEA plots), and offline mode in the client.
Full DONKI fetch complete: 2010–2024, 461 requests, 2,482/2,500 quota left. Records: GST 161, CME 7,299, SEP 399, HSS 654, IPS 1,193. FLR is 404 (skipped).

Two findings from the smoke run on real storms (112 declustered storms):
1. **The injected effect is unrealistically strong.** Strength 0.15 per subject, averaged over 50 subjects, gives a cohort-level r ≈ 0.31 and an HRV drop of ~19 ms in the SEA. The literature reports effects of a few percent. Fix: default `injection_strength = 0.02` in `config/default.toml`; keep 0.15 only as an explicit "strong" scenario in tests. Log as D-011.
2. **Reverse Granger (health → solar) comes out "significant" (p ≈ 1e-170).** Likely cause: storms last several days (Kp persistence), and the kernel's lag-1 weight means today's health carries yesterday's storm, which predicts today's Kp. Investigate by testing reverse Granger on the null world and on a kernel without the lag-1 weight. Document it as a lesson (Granger misleads with persistent, spiky exposures) in D-012 and in the case study, and report the reverse direction as a falsification check.

Remaining steps, each followed by commit + push:
1. Commit pipeline + visualization + offline mode.
2. Calibration fix and Granger investigation (D-011, D-012). Add plot smoke tests (`tests/test_plots_smoke.py`).
3. `scripts/generate_synthetic_health.py` and `scripts/run_full_pipeline.py`. Run both the realistic and null worlds; write PNGs to `figures/`, CSVs to `data/processed/`, and a results table to `docs/RESULTS.md`.
4. Notebooks 00–05, generated with nbformat as thin wrappers over `pipeline.py`, executed with `jupyter nbconvert --execute` so outputs are saved.
5. README (quick start, key setup, disclaimer, attribution), `config/example.toml`. Fill in CASE_STUDY results and the "what real evidence needs" section. Update CHANGELOG and DATA_ACCESS (actual request count 461).

### API access policy — work *within* NASA's limits, never around them (user requirement)
Observed directly from api.nasa.gov responses (authoritative for our key):
- `Date range cannot exceed 60 days` (HTTP 400) → requests are chunked into ≤60-day windows.
- `X-RateLimit-Limit: 10` on DEMO_KEY right now; `X-RateLimit-Remaining` returned on every call.
- FLR currently returns 404 from the gateway (`/DONKI-API/get/FLR/`) for every range → recorded as an upstream outage; retried once per run at most, never hammered.
NASA's documented policy (api.nasa.gov page is JS-rendered so it couldn't be fetched here; user to confirm on the page they have open): personal key ≈ 1,000 requests/hour (rolling); DEMO_KEY is for exploration only; exceeding limits → HTTP 429 and temporary block.
Rules the code enforces:
1. One API key, the user's own free personal key, delivered via the secure credential form for `api.nasa.gov` (proxy injects it as the `X-Api-Key` header; never committed, never in chat).
2. Sequential requests only (no parallelism), ~1 s polite delay between calls, stop fetching when `X-RateLimit-Remaining` ≤ 5 and tell the user when to resume — no key rotation, IP tricks, scraping, or mirror hosts.
3. On 429: stop the run (cached windows are kept) rather than retry-looping.
4. Every response cached on disk forever; reruns never re-request a cached window.
5. Attribution to NASA/CCMC DONKI in README and figures.
Volume check: 2010–2024 ≈ 92 windows × 6 types ≈ 550 requests → fits inside one hour of a personal key; with DEMO_KEY we only fetch a small demo range.

### Decision log & case-study documentation (user requirement)
Create `docs/` and keep it updated *as work happens*, committed with the code it explains:
- `docs/DECISIONS.md` — numbered ADR-style entries (context → decision → alternatives considered → consequences). Seed entries: src layout; DONKI via public api.nasa.gov (vs CCMC host, which drops connections); key in header via secure proxy; 60-day chunking + caching; respecting rate limits (no workarounds); FLR outage handling; GST-only-during-storms caveat → storm indicators instead of fake continuous Kp; synthetic health data with tunable injection + null calibration; Spearman + bootstrap CIs; FDR-BH over Bonferroni; Wilcoxon in SEA; STL deseasonalising before cross-correlation; Granger only on stationary series.
- `docs/CASE_STUDY.md` — narrative reflection: research question, data provenance, advantages, challenges hit (network allowlist, 60-day limit, DEMO_KEY quota, FLR 404, pandas 3 changes), solutions, threats to validity (synthetic outcome data, storm-only Kp, multiple testing, autocorrelation, solar-cycle confounding with seasonality), results summary, and what real health data would be needed to make a real claim.
- `docs/DATA_ACCESS.md` — the access policy above, how to get a key, quotas, caching layout, attribution.
- `docs/CHANGELOG.md` — dated log of each pushed milestone.

### Commit cadence (user requirement: push often)
Commit + push after each milestone: (1) client fixes + docs seed, (2) live data fetched + ingestion tests, (3) health loader + processing, (4) each analysis module group, (5) visualization, (6) scripts, (7) each notebook, (8) final case study with results.

**Environment facts:** Python 3.13, pandas 3.x, numpy 2.x, statsmodels 0.15 already installed. Use stdlib `tomllib` (no `toml` dependency).

---

## Directory Structure

```
solar-activity-biodata/
├── src/solar_health/
│   ├── config.py                   # Config dataclass + TOML loader
│   ├── ingestion/
│   │   ├── donki_client.py         # public api.nasa.gov DONKI client (6 event types, yearly chunks, cached, rate-limit aware)
│   │   ├── health_loader.py        # Synthetic generator + CDC WONDER loader
│   │   └── cache.py                # Disk-based HTTP response cache
│   ├── processing/
│   │   ├── solar_features.py       # Normalize, classify, build composite solar index
│   │   ├── health_features.py      # Resample, interpolate, normalize health metrics
│   │   └── merger.py               # Temporal alignment + lag-shifted joins + event windows
│   ├── analysis/
│   │   ├── correlation.py          # Pearson/Spearman + bootstrap CI + multiple corrections
│   │   ├── crosscorr.py            # Cross-correlation sweep over lags 0–7 days
│   │   ├── regression.py           # OLS, multiple regression, distributed lag model
│   │   ├── granger.py              # Granger causality + VAR model
│   │   ├── sea.py                  # Superposed Epoch Analysis (heliophysics standard)
│   │   ├── timeseries.py           # STL decomposition, ADF/KPSS, anomaly detection
│   │   └── bootstrap.py            # Bootstrap CIs, permutation tests
│   ├── visualization/
│   │   ├── solar_plots.py          # Event timelines, Kp heatmaps, flare frequency
│   │   ├── health_plots.py         # Health time series, distributions, STL plots
│   │   ├── correlation_plots.py    # Correlograms, lag-correlation bars, scatter+OLS
│   │   └── sea_plots.py            # SEA epoch composites + storm intensity comparison
│   └── utils/
│       ├── dates.py                # UTC normalization, epoch window helpers
│       └── stats_helpers.py        # FDR correction, effect sizes, CI helpers
├── data/
│   ├── raw/donki/                  # Cached JSON from DONKI API (gitignored)
│   ├── raw/health/                 # Source health CSVs (gitignored)
│   └── processed/                  # Merged parquet files (gitignored)
├── notebooks/
│   ├── 00_data_acquisition.ipynb
│   ├── 01_exploratory_analysis.ipynb
│   ├── 02_correlation_analysis.ipynb
│   ├── 03_time_series_analysis.ipynb
│   ├── 04_regression_and_causality.ipynb
│   └── 05_superposed_epoch_analysis.ipynb
├── tests/                          # pytest suite with mock HTTP fixtures
├── scripts/
│   ├── fetch_all_solar_data.py
│   ├── generate_synthetic_health.py
│   └── run_full_pipeline.py
├── config/
│   ├── default.toml
│   └── example.toml
├── pyproject.toml
├── requirements.txt
├── requirements-dev.txt
├── README.md
└── .gitignore
```

---

## Key Module Details

### `config.py`
- `Config` dataclass with sections: dates (2010–2023), DONKI (base URL, API key, event types, chunking), health (source, synthetic seed, injection strength), analysis (lag range, alpha, bootstrap count, SEA window), paths
- `load_config(path)` reads TOML via `tomllib`, applies `NASA_API_KEY` env var override (default `DEMO_KEY`), validates dates

### `ingestion/donki_client.py`
- `DonkiClient` hits `https://api.nasa.gov/DONKI/<type>?startDate&endDate&api_key` for FLR, GST, CME, SEP, HSS, IPS
- Chunks requests into 60-day windows; sequential with ~1 s delay; stops (no retry loop) on 429 or when `X-RateLimit-Remaining` ≤ 5; retries only network errors/5xx (exponential, max 4); 404 → skip that event type for the run
- Type-specific parsers normalize each to a common `event_time` UTC DatetimeIndex
- GST → `kp_index`; FLR → numeric `flr_class` (A=1…X=500 log-linear scale)
- `cache.py` stores raw JSON keyed by `(event_type, start, end)` so reruns skip HTTP

### `ingestion/health_loader.py`
- `SyntheticHealthGenerator.generate(solar_gst, n_subjects=50)` — AR(1) baseline + seasonal component + convolution with GST Kp at configurable lag and `injection_strength=0.15` (15% of variance)
- Produces daily metrics: `hrv_ms`, `sbp_mmhg`, `dbp_mmhg`, `symptoms_score`, `sleep_hours`
- `CDCWonderLoader.load(path)` — handles CDC tab-delimited format with suppressed cells
- `load_health_data(config, solar_gst)` factory selects path based on config

### `processing/solar_features.py`
- `build_daily_solar_index()` — one row per day: `gst_kp_max`, `gst_kp_sum`, `flr_count`, `flr_max_class_numeric`, `cme_speed_max`, `composite_index`
- `composite_index` = weighted sum of normalized sub-indices (analogous to Ap index)
- `kp_to_storm_category()` maps Kp → NOAA G1–G5 labels

### `processing/merger.py`
- `align_timeseries(solar, health, lag_days)` — shifts health forward by `lag_days` (solar leads)
- `build_lagged_panel(solar, health, lags=range(0,8))` — dict of DataFrames per lag
- `create_event_windows(events, daily, window_before=5, window_after=10)` — long-format epoch table for SEA

### `analysis/correlation.py`
- `pearson_with_ci` / `spearman_with_ci` — bootstrap CIs (not Fisher-z, distribution-free)
- `correlation_matrix(df, method, correction)` — returns `(corr_matrix, adj_pvalue_matrix)`
- `apply_multiple_correction(pvalues, method)` — wraps `statsmodels.multipletests`

### `analysis/crosscorr.py`
- `cross_correlation_sweep(solar, health, max_lag=7)` — DataFrame of `(lag, r, p, ci_low, ci_high)`
- `phase_coherence(solar, health, period_days=27)` — 27-day Bartels solar rotation coherence via Hilbert transform

### `analysis/sea.py`
- `superposed_epoch_analysis(event_windows, metric, normalize=True, n_bootstrap=1000)` — mean epoch composite with bootstrap CI
- Significance test: Wilcoxon signed-rank vs pre-event baseline (non-normal data)
- `sea_by_storm_intensity(event_windows, kp_bins=[0,4,6,9])` — stratified by G1/G2/G3+

### `analysis/regression.py`
- `ols_solar_health()` via statsmodels (full inference: t-stats, CIs, AIC, BIC, VIF, Durbin-Watson, Breusch-Pagan)
- `distributed_lag_model()` — all lags simultaneously, shows lag weight profile
- `stepwise_regression()` — forward selection by AIC

### `analysis/granger.py`
- `granger_causality_table()` — wraps `statsmodels.grangercausalitytests`, both directions
- `var_model_summary()` — VAR model for impulse-response analysis

### `analysis/timeseries.py`
- `stl_decompose()` — statsmodels STL, annual period, robust=True
- `adf_kpss_tests()` — stationarity required before Granger
- `differencing_pipeline()` — iterates until ADF rejects unit root
- `detect_anomalies()` — IQR / z-score / isolation forest

---

## Notebooks (thin wrappers over library functions)

| Notebook | Key content |
|----------|-------------|
| 00 | Config, API walkthrough, fetch all events, save parquets, data quality report |
| 01 | Solar overview (counts/year, Kp dist, solar cycle), health distributions, joint timeline |
| 02 | Correlations at lag=0, full corrected matrix, cross-correlation sweep 0–7 days, scatter plots |
| 03 | Stationarity tests, STL decomposition, deseasonalized cross-corr, anomaly detection, periodogram |
| 04 | OLS summaries, multiple regression, distributed lag model, Granger table, VAR impulse response |
| 05 | SEA theory, G1+ storm composites for HRV/BP/symptoms, stratified by intensity, significance |

---

## Data Flow

```
DONKI API → DonkiClient → raw JSON cache → to_dataframes()
                                                 ↓
                              solar_features.build_daily_solar_index()
                                                 ↓
                                         solar_daily.parquet
                                                 ↓
                            SyntheticHealthGenerator.generate(solar_gst)
                                                 ↓
                              health_features.preprocess()
                                                 ↓
                                        health_daily.parquet
                                                 ↓
                              merger.build_lagged_panel() → lag dict
                              merger.create_event_windows() → epoch table
                                                 ↓
                          analysis modules → results → visualization → notebooks
```

---

## Dependencies

**`requirements.txt`**: pandas≥2.2, numpy≥1.26, scipy≥1.11, statsmodels≥0.14, scikit-learn≥1.3, matplotlib≥3.8, seaborn≥0.13, plotly≥5.18, requests≥2.31, pyarrow≥14.0, nbformat, nbconvert, ipykernel (no `toml`: stdlib `tomllib`)

**`requirements-dev.txt`**: adds pytest, pytest-cov, ruff, ipykernel, responses (mock HTTP)

---

## Testing Strategy

- `conftest.py`: fixtures for sample GST/FLR DataFrames, synthetic health DataFrame, pre-merged panel, `responses`-mocked DONKI API
- `test_donki_client.py`: chunked date ranges don't overlap, null field handling, cache hit skips HTTP, retry on 429
- `test_merger.py`: lag=0 aligns dates, lag=3 shifts health by 3, no boundary data loss
- `test_sea.py`: inject signal at epoch_day=+1, verify SEA peak there; n_events threshold enforced
- `test_correlation.py`: perfect correlation → r=1.0; FDR rejects more than Bonferroni
- `test_plots_smoke.py`: all plot functions return correct figure type without error

---

## Implementation Order

1. `pyproject.toml`, `requirements.txt`, `.gitignore`, `README.md`
2. `config.py` + `config/default.toml`
3. `ingestion/cache.py` → `ingestion/donki_client.py` + tests
4. `ingestion/health_loader.py` + tests
5. `utils/dates.py`, `utils/stats_helpers.py`
6. `processing/solar_features.py` → `processing/health_features.py` → `processing/merger.py` + tests
7. Analysis modules: `correlation.py` → `crosscorr.py` → `timeseries.py` → `regression.py` → `granger.py` → `bootstrap.py` → `sea.py`
8. Visualization modules
9. `scripts/` CLI scripts
10. Notebooks 00–05

---

## Verification

```bash
pip install -e ".[dev]"
pytest --cov=solar_health                          # full test suite (HTTP mocked with `responses`)
python scripts/fetch_all_solar_data.py --start 2023-01-01 --end 2024-12-31   # live api.nasa.gov fetch + cache (fits DEMO_KEY quota)
python scripts/run_full_pipeline.py                # end-to-end on cached real DONKI data + synthetic health
jupyter nbconvert --to notebook --execute notebooks/*.ipynb   # notebooks execute top-to-bottom
```
Science sanity checks built into the pipeline run: (1) with `injection_strength=0.15, lag=2` the cross-correlation and SEA recover a peak at lag 2; (2) with `injection_strength=0` (null), FDR-corrected results show no significant associations. README states clearly that synthetic-health findings are a method demo, not evidence of a real solar–health effect.

Commit and push to `claude/nasa-solar-health-analysis-QZWYh` when done.
