# Changelog

## 2026-12-14
- Scaffolded the package, the TOML config, the disk cache and the DONKI client.
- Found the API constraints: requests capped at 60 days, `DEMO_KEY` capped at 10 requests per
  hour, and FLR returning 404. Changed the client to request 60-day windows, send the key as a
  header, stop on 429 or low quota, and skip unavailable endpoints (D-002 to D-005).
- Started the documentation: decision log, data-access policy and case study.
- Saved the personal NASA key as a proxy-injected credential for the environment. The quota is
  confirmed at 2,500 requests per hour. Started the full 2010-2024 fetch.
- Added the health loader, daily solar features, lag alignment, SEA windows and every analysis
  module. 38 tests pass, including recovery of the injected lag and a null-world check (D-009).

## 2026-12-15
- Full DONKI fetch completed: 461 requests, within quota. FLR still returns 404.
- Added `pipeline.py`, the plotting modules and offline cache mode.
- Checkpoint: committed a compressed snapshot of the DONKI cache, `docs/PLAN.md` and
  `docs/CHECKPOINT.md` so work can resume from a fresh environment.

## 2026-12-21
- Resolved the reverse-Granger artifact: over-differencing Kp (D-012). Differencing now uses
  ADF only; Granger prewhitens and applies FDR across lags; 2 regression tests added.
- Reparametrized the synthetic effect as `effect_sd_per_kp`, default 0.05, giving
  literature-scale storm effects (D-011). 39 tests pass.
- Added `run_full_pipeline.py` (realistic world, null world, calibration across 20 seeds per
  setting), `generate_synthetic_health.py`, `build_notebooks.py`, plot smoke tests (43 tests),
  README and `config/example.toml`.
- Full run: the true 2-day lag was recovered on all metrics. The null world is clean.
  Calibration: false-positive rate 0-5%, power 100%. Figures and result CSVs are now
  committed. CASE_STUDY results and the "what real evidence needs" section are written.
- Fixed the lag-plot legend covering a data point, a font-weight warning, and a misleading
  cache warning for the unavailable FLR endpoint.
- Executed all six notebooks with outputs saved: 0 errors, 16 embedded charts. Notebook 02
  reproduces the pipeline (lag 2 for every metric in the realistic world, none in the null
  world). Fixed the style module forcing the Agg backend, which had blocked inline charts, and a
  pandas 3 timezone comparison in notebook 00.
