# Case study: space weather and human physiology, a reproducible statistical pipeline

> Living document. Sections marked *(pending)* are filled in as the analysis runs.

## 1. Research question
Do geomagnetic storms and related solar events (CMEs, flares, high-speed streams) come before
measurable changes in human physiological markers such as heart-rate variability, blood
pressure, sleep and self-reported symptoms? If so, at what lag, and how large is the effect?

The literature on this question is mixed. Most reported effects are small, lagged by 0-3 days,
and sensitive to confounding by season.

## 2. Data provenance
- **Solar:** NASA/CCMC DONKI event catalogue via api.nasa.gov (see `DATA_ACCESS.md`).
- **Health:** a synthetic panel with a known injected effect (see D-007), plus a loader for
  CDC WONDER aggregate data.

## 3. Approach
Ingest, build daily features, align with lags, then run the analyses: correlation, cross-
correlation, time-series decomposition, regression with distributed lags, Granger causality and
superposed epoch analysis (SEA). Each choice is logged in `DECISIONS.md`.

## 4. Advantages of this design
- **Event catalogue from the authoritative source.** DONKI links each event to its causes
  (for example CME → IPS → GST).
- **Ground-truth validation.** A known injected effect plus a null run tests whether the
  pipeline finds real effects and avoids false ones.
- **Reproducible.** Seeded data, every API response cached, and the logic in a tested library
  rather than in notebooks.

## 5. Challenges encountered and solutions

| # | Challenge | Solution | Ref |
|---|-----------|----------|-----|
| 1 | The cloud network blocked NASA hosts by default | Allowlisted `api.nasa.gov` (plus the CCMC host) in the session environment | — |
| 2 | The CCMC host dropped connections | Use the public api.nasa.gov gateway, as the owner directed | D-002 |
| 3 | API rejects ranges over 60 days (HTTP 400) | Windows of 60 days or fewer | D-004 |
| 4 | `DEMO_KEY` capped at 10 requests/hour | Personal key via the secure proxy; stop before the quota runs out; cache | D-003, D-004 |
| 5 | FLR endpoint returns 404 | Skip and report; flare features are optional | D-005 |
| 6 | Kp present only during storms | Storm-day indicators; event-based methods | D-006 |
| 7 | No public daily individual-level health data | Synthetic panel with known truth plus a null calibration | D-007 |
| 8 | The first effect parametrization (share of variance) gave implausibly large storm-day effects | Reparametrized as SD per Kp unit; default 0.05 gives HRV −3.5% at peak | D-011 |
| 9 | Falsification check failed: health "Granger-caused" storms (p ≈ 1e-168) | Traced to over-differencing a spiky stationary series. ADF-only differencing, prewhitening and FDR across lags; the reverse direction is now null | D-012 |

## 6. Threats to validity
- **Synthetic outcomes:** results validate the method, not a biological effect.
- **Storm-only Kp:** exposure on quiet days is censored (D-006).
- **Multiple testing:** many metric × lag × feature combinations, handled with FDR.
- **Autocorrelation:** daily series are serially correlated, which inflates naive p-values.
  Handled with block-aware methods and by checking residual autocorrelation.
- **Confounding by season and solar cycle:** handled with STL deseasonalizing and seasonal
  covariates.
- **Ecological fallacy** (with CDC data): associations in population aggregates do not imply
  effects in individuals.

## 7. Results *(pending)*

## 8. What real evidence would require *(pending)*
