# Checkpoint: how to resume this project

Last saved: 2026-12-15. Branch: `claude/nasa-solar-health-analysis-QZWYh`.

## State
- **Done and pushed:**
  - package scaffold and config
  - rate-limit-compliant NASA DONKI client (60-day windows, header key, stops on 429 or low quota)
  - health loader (synthetic + CDC WONDER)
  - processing
  - every analysis module
  - plotting modules
  - `pipeline.py`
  - 38 passing tests
  - docs: DECISIONS, DATA_ACCESS, CASE_STUDY, CHANGELOG, and PLAN (the full approved plan)
- **Data:** the full 2010-2024 DONKI catalogue was fetched with 461 requests:

  | Type | Records |
  |------|---------|
  | GST | 161 |
  | CME | 7,299 |
  | SEP | 399 |
  | HSS | 654 |
  | IPS | 1,193 |
  | FLR | 0 (gateway returns 404) |

  Saved as `data/snapshots/donki_cache_2010-2024.tar.gz` (1.9 MB) so no re-fetch is needed.

## Resume in a fresh environment
```bash
pip install -e ".[dev,notebooks]"
tar -xzf data/snapshots/donki_cache_2010-2024.tar.gz -C data/raw   # restores data/raw/donki
python -m pytest -q                                                 # expect 38 passed
```
Analysis runs use offline mode (`load_solar(cfg, offline=True)`) and never call the API.
Fetching anything new needs a NASA key: `NASA_API_KEY` locally, or the proxy credential for
`api.nasa.gov` in the cloud environment (see docs/DATA_ACCESS.md).

## Next steps (from docs/PLAN.md, "Progress checkpoint")
1. ~~**Calibration (D-011).**~~ DONE 2026-12-21. The injected effect is unrealistically strong at strength 0.15
   (cohort r ≈ 0.31, an HRV drop of ~19 ms). Set the default `injection_strength` to 0.02.
2. ~~**Reverse Granger (D-012).**~~ DONE 2026-12-21. Health → solar came out "significant" (p ≈ 1e-170). The
   suspected cause is storm persistence plus the lag-1 kernel weight. Investigate on the null
   world and with a kernel that has no lag-1 weight, then document the finding.
3. Add `tests/test_plots_smoke.py`.
4. Write `scripts/generate_synthetic_health.py` and `scripts/run_full_pipeline.py`. Run both
   the realistic and the null world; write figures, CSVs and `docs/RESULTS.md`.
5. Notebooks 00-05, generated with nbformat and executed with nbconvert.
6. README, `config/example.toml`, the CASE_STUDY results, and CHANGELOG.
