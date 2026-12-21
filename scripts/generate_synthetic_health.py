"""Generate the synthetic health cohort for the cached DONKI storm record and save it."""

from __future__ import annotations

import argparse

from solar_health.config import load_config
from solar_health.pipeline import build_health, load_solar


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", default=None)
    ap.add_argument("--effect", type=float, default=None,
                    help="effect_sd_per_kp; 0 for a null world (default: from config)")
    args = ap.parse_args()
    cfg = load_config(args.config)
    solar = load_solar(cfg, offline=True)
    panel, cohort = build_health(cfg, solar.daily, effect_sd_per_kp=args.effect)
    out = cfg.path(cfg.processed_dir)
    out.mkdir(parents=True, exist_ok=True)
    tag = f"effect{panel.attrs['effect_sd_per_kp']:g}"
    panel.to_parquet(out / f"health_panel_{tag}.parquet")
    cohort.to_parquet(out / f"health_cohort_{tag}.parquet")
    solar.daily.to_parquet(out / "solar_daily.parquet")
    print(f"panel {panel.shape}, cohort {cohort.shape} -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
