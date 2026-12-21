# Case study: space weather and human physiology, a reproducible statistical pipeline

> Living document, updated as the work progresses.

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

## 7. Results

Full tables are in `RESULTS.md`, figures in `figures/`. The solar data is the real NASA DONKI
record for 2010-2024: 161 geomagnetic storms (112 after declustering), 7,299 CMEs, 1,193 IPS,
654 HSS and 399 SEP events. The health cohort is simulated: 50 subjects, with an effect of
0.05 SD per Kp unit above 4, peaking 2 days after a storm.

**1. The methods recover a known, realistic-sized effect.** Every analysis pointed to the true
2-day lag for all five metrics:

| Method | HRV result |
|---|---|
| Deseasonalized lag sweep | r = −0.13 at lag 2, FDR q < 0.05 |
| Superposed epoch analysis | Peak at day +2, −1.6 ms (−3.5%), q ≈ 6e-10 |
| Distributed-lag model | Largest coefficient at lag 2 |
| Granger, solar → health | q ≈ 7e-23 |

Effects at storm peaks were of the order the literature reports:

| Metric | Change at peak |
|---|---|
| HRV | −3.5% |
| Systolic BP | +1.1% (+1.4 mmHg) |
| Diastolic BP | +1.0% |
| Sleep | −1.7% (about 7 minutes) |
| Symptom score | +6.3% |

**2. The methods stay quiet when there is nothing to find.** In the null world, no metric had
a significant lag, a significant SEA day, or a significant Granger result in either direction.

**3. Calibration across 20 simulated cohorts per setting:**

| Setting | Cross-correlation flagged | SEA flagged |
|---|---|---|
| Null world (false-positive rate) | 0% | 5% (nominal 5%) |
| Realistic effect (power) | 100% | 100% |

The lag sweep identified the true lag in 100% of the realistic cohorts.

**4. Negative control.** Health → solar Granger causality was null for every metric
(q ≥ 0.10). Before the D-012 fix this check failed spectacularly (p ≈ 1e-168).

**5. What the solar data alone shows.**
- Storm activity follows the solar cycle. It was high in 2011-2017, quiet in 2018-2021 near
  solar minimum, and intense again in 2023-2024. The May 2024 G5 storm is the strongest in the
  record.
- The composite activity index has spectral power near the 27-day solar rotation (see the
  periodogram), as expected.

### Lessons
- **A failed negative control is the most valuable result in a study.** The impossible
  health → solar finding exposed a preprocessing bug (over-differencing). That bug would have
  silently distorted every Granger result.
- **Parametrize effects the way they are reported.** Effects specified as a share of
  variance turned into implausible per-storm jumps, because storms are rare.
- **Autocorrelation-aware inference is not optional.** Naive tests on daily series overstate
  significance. Circular-shift surrogates held the false-positive rate at or below 5%.
- **Respecting the data provider's limits cost nothing.** 461 polite requests, cached once,
  serve every later run offline.

## 8. What real evidence would require

The pipeline is ready for real outcome data. A credible study would need:

1. **Individual-level daily physiology** such as wearable HRV, home blood pressure or sleep,
   for hundreds of people over several years. The calibration shows that 50 subjects detect a
   0.05 SD/Kp effect easily when noise is independent across people. Real cohorts share
   confounders (weather, holidays, illness waves), so more subjects and more covariates are
   needed.
2. **Continuous geomagnetic indices** (Kp or Ap for every day, e.g. GFZ Potsdam, or SYM-H).
   DONKI provides Kp only during storms, so quiet days are censored (D-006).
3. **Confounder controls:** temperature, air pressure, air pollution, daylight, day of week,
   and public holidays. Storms are not randomized, and the solar cycle overlaps other
   multi-year trends.
4. **Pre-registration** of the outcome, lags and tests before looking at the data. Many
   metrics × lags × drivers otherwise invite garden-of-forking-paths findings, even with FDR.
5. **Replication** across cohorts and geomagnetic latitudes. A dose-response (G1 < G2 < G3+)
   and a latitude gradient would make a causal story far more credible than any single
   p-value.
6. **The same negative controls:** a time-shifted (placebo) exposure, a reverse-direction
   Granger test, and outcomes that should not respond.

If such data were plugged in through `CDCWonderLoader` or a new loader, every module here
(cross-correlation, SEA, distributed-lag models, prewhitened Granger, calibration) applies
unchanged.
