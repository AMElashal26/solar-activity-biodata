# Decision log

Each entry records the **context**, the **decision**, the **alternatives** considered, and the
**consequences**. Entries are added as work happens; they are never rewritten after the fact.
If a decision is reversed, a new entry supersedes the old one.

---

## D-001 Package layout: `src/solar_health` with ingest, process, analyze and visualize layers
- **Context:** A research codebase that has to be testable and reused by several notebooks.
- **Decision:** Use a src-layout package. Notebooks are thin and only call library functions.
- **Alternatives:** Notebook-only analysis, which is quick to start but cannot be tested or
  reproduced. A flat layout, where tests can accidentally import uninstalled code.
- **Consequences:** Every statistical step is unit-testable, and the notebooks stay readable.

## D-002 Solar data source: the public api.nasa.gov DONKI gateway
- **Context:** DONKI is served by the CCMC host (`kauai.ccmc.gsfc.nasa.gov`) and by the public
  gateway `api.nasa.gov`. The project owner asked for the public API.
- **Decision:** Use `https://api.nasa.gov/DONKI/<TYPE>`.
- **Evidence:** From this environment, the CCMC host dropped connections
  (`ws_closed_mid_exchange`) and later returned 503. The gateway answered reliably.
- **Consequences:** We are bound by the gateway's key and quota rules (see D-004 and
  DATA_ACCESS.md).

## D-003 API key handling: send it as a header and inject it through the secure proxy
- **Context:** Keys must not be committed or pasted into chat.
- **Decision:** The client sends `X-Api-Key: <key>`, which api.data.gov supports in place of
  the `api_key` query parameter. In the cloud session the proxy substitutes the real key.
  Locally, the `NASA_API_KEY` environment variable is used.
- **Consequences:** No secret ever touches the repo, and URLs in logs carry no key.

## D-004 Respect the API's limits; never work around them
- **Context:** First contact with the API showed two hard limits. The date range is capped at
  60 days (HTTP 400), and `DEMO_KEY` is capped at 10 requests per hour. The project owner
  required that we follow the normal operating procedure and not engineer around constraints.
- **Decision:** Use windows of 60 days or fewer, sequential requests with a 1 s delay, and a
  permanent disk cache. Stop on 429, and stop before the quota is exhausted.
- **Rejected:** Parallel requests, retry loops on 429, rotating keys or IPs, scraping the DONKI
  web UI, and alternative mirrors.
- **Consequences:** A full 2010-2024 fetch needs a personal key, about 550 requests, which is
  under an hour. A partial fetch can be resumed at any time without wasting quota.

## D-005 The FLR endpoint returns 404: skip it and record it, don't retry
- **Context:** Every `/DONKI/FLR` request returned 404 from the gateway's upstream
  (`/DONKI-API/get/FLR/`), whatever the date range. The other endpoints worked.
- **Decision:** The client raises `EndpointUnavailable`, the event type is skipped for that run,
  and the run reports it. Analyses treat flare features as optional.
- **Consequences:** Flare-based features may be missing. This is noted as a limitation in the
  case study. A later run picks FLR up automatically if the endpoint comes back.

## D-006 Geomagnetic Kp exists only during storms, so use storm indicators
- **Context:** DONKI's GST records carry Kp observations only for storm periods (Kp of 5 or
  more). There is no Kp for quiet days.
- **Decision:** The daily table records `storm_day` (0/1), `gst_kp_max` (0 on non-storm days)
  and storm counts. Analyses frame exposure as storm versus non-storm days rather than as a
  continuous Kp.
- **Alternative:** A continuous Kp series from another provider (for example GFZ Potsdam) was
  deferred. The owner asked for the NASA public API, and it would add a second data contract.
- **Consequences:** Exposure is partly binary and zero-inflated. Spearman and event-based
  methods (superposed epoch analysis) suit this better than Pearson or OLS on raw Kp.

## D-007 Health outcome data: synthetic with a tunable injected effect, plus a real-data loader
- **Context:** Daily physiological data from individuals (HRV, blood pressure) is not publicly
  downloadable without credentialed access. Public CDC WONDER data is monthly and aggregated.
- **Decision:** Default to a seeded synthetic panel with an AR(1) baseline, an annual season and
  noise. A storm-driven effect is injected at a known lag and strength. A CDC WONDER loader is
  provided for real aggregate data.
- **Why it is still useful:** Because the true effect is known, the pipeline can be *validated*.
  It should recover the injected lag and size, and it should find nothing when the injection
  strength is 0 (null calibration).
- **Consequences:** Results on synthetic data demonstrate the method. **They are not evidence**
  of a real solar-health link. This is stated in the README and the case study.

## D-008 Statistics defaults
- **Spearman with bootstrap CIs** over Pearson with Fisher-z: exposure is zero-inflated and the
  outcomes are skewed.
- **Benjamini-Hochberg FDR** as the default multiple-testing correction. With metrics × lags ×
  solar features there are hundreds of tests, and Bonferroni is overly conservative. Bonferroni
  is still available.
- **Wilcoxon signed-rank in superposed epoch analysis** over the t-test, for non-normal epoch
  differences.
- **Deseasonalize (STL) before cross-correlation:** the annual cycles in health data and the
  ~11-year solar cycle can create spurious correlations.
- **Granger causality only on stationary series** (checked with ADF and KPSS, differencing if
  needed). Granger tests predictive precedence, not physical causation.

## D-009 Inference that accounts for autocorrelated daily series
- **Context:** Daily health series are strongly autocorrelated (AR(1), seasonality), and storms
  cluster. Naive Spearman or OLS p-values assume independent days and become badly
  over-confident. A unit test shows two independent random walks "correlating".
- **Decision:**
  - Cross-correlation p-values come from a **circular-shift surrogate test**. The health series
    is rotated against the solar series, which preserves each series' autocorrelation.
  - CIs use a **moving-block bootstrap** (block ≈ n^(1/3)).
  - Regression uses **Newey-West HAC** standard errors.
  - SEA treats **events** as the independent units, with optional declustering so that
    overlapping storm windows aren't double-counted.
- **Consequences:** CIs are wider and p-values more honest. In the null-world test the pipeline
  reports no significant lag, while the injected 2-day effect is still recovered.

## D-010 Adapting to library changes (statsmodels 0.15, pandas 3)
- **Context:** statsmodels 0.15 removed the `verbose` argument from `grangercausalitytests`, and
  `adfuller` warns ahead of a change to its return type. pandas 3 enables copy-on-write and a
  default string dtype.
- **Decision:** Call the new signatures and pass `result_object=False` to `adfuller`, with a
  fallback for older versions. Avoid chained assignment.
- **Consequences:** Runs on current releases without deprecation noise. Minimum versions stay in
  `pyproject.toml`.

## D-011 Specify the injected effect per storm, not as a share of variance
- **Context:** The first parametrization, `injection_strength` (the share of each subject's
  daily variance driven by storms), gave implausible effects on the real storm record. Strength
  0.15 produced HRV drops of 19 ms. Even 0.02 gave 6.7 ms (15% of mean HRV). Storms fill only
  about 3% of days, so a small variance share concentrates into large jumps on storm days. The
  parameter was also hard to interpret.
- **Decision:** Replace it with `effect_sd_per_kp`: the per-subject shift at the peak lag, in
  SDs of the metric, for each Kp unit above 4. The default is **0.05**, so a Kp 7 (G3) storm
  moves each person 0.15 SD. 0.15 is kept as an explicit "strong" scenario in the tests.
- **Result on the real 2010-2024 storms (50 subjects):** HRV −1.6 ms (−3.5%), systolic BP
  +1.4 mmHg, sleep −7 minutes at storm peaks. This is the order of magnitude reported in the
  literature, and the pipeline still recovers the 2-day lag.
- **Consequences:** The effect size reads like a clinical effect, and power can be reasoned about
  directly: how many subjects and storms are needed to detect a given SD shift.

## D-012 Reverse Granger artifact: over-differencing a spiky stationary series
- **Context:** A falsification check, health → solar Granger causality, came out "significant"
  at p ≈ 1e-168. That is physically impossible; health cannot cause storms.
- **Investigation:**
  1. *Hypothesis 1, storm persistence plus the kernel's lag-1 weight:* rejected. Kp's lag-1
     autocorrelation is only 0.23, and a single-lag kernel still gave p ≈ 1e-144.
  2. *Hypothesis 2, over-differencing:* confirmed. Kp is stationary by ADF (stat −10.6,
     p ≈ 0), but KPSS rejects marginally (p = 0.041) because storm frequency drifts with the
     11-year solar cycle. The old rule required *both* tests to agree, so Kp was differenced and
     HRV was not. Differencing a stationary spiky series makes it non-invertible, and the
     health series, which carries undifferenced Kp information, then "predicts" it. Testing in
     levels dropped the reverse p from 1e-168 to about 0.006.
  3. *What remained:* slow shared drift (the solar cycle in Kp) plus taking the minimum of 5
     uncorrected lag p-values. Removing Kp's 365-day rolling mean, using the STL residual for
     health and FDR-adjusting across lags made reverse results null in 5 of 6 seed × effect
     runs. The null world stayed clean.
- **Decision:**
  - `differencing_pipeline` differences only when ADF cannot reject a unit root. KPSS is
    reported as a `level_shifts` diagnostic, which calls for detrending, not differencing.
  - `granger_causality_table` prewhitens by default and reports `p_adj` (FDR across lags,
    within each direction). `significant` uses `p_adj`.
  - Regression tests: a storm-like spiky series must not be differenced, and reverse Granger
    must not come out significant in the strong-effect scenario.
- **Lesson for the study:** Granger tests on zero-inflated event exposures are fragile.
  Preprocessing choices alone can produce "causality" in a direction that is impossible.
  Always run the reverse direction as a negative control, and report preprocessing alongside
  results.
