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
