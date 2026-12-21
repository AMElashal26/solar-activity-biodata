"""Run the whole study offline from the DONKI cache: realistic world, null world, calibration.

Writes figures to figures/, tables to data/processed/results/, and a summary to docs/RESULTS.md.
"""

from __future__ import annotations

import argparse
import logging
import time
import warnings
from datetime import date

import matplotlib.pyplot as plt
import pandas as pd

from solar_health.analysis.timeseries import stl_decompose
from solar_health.config import load_config
from solar_health.ingestion.health_loader import METRIC_NAMES
from solar_health.pipeline import (
    build_health,
    calibration_study,
    load_solar,
    run_analyses,
    summarize,
)
from solar_health.visualization import correlation_plots, health_plots, sea_plots, solar_plots
from solar_health.visualization.style import footnote

log = logging.getLogger("pipeline")


def save(fig, path):
    fig.savefig(path)
    plt.close(fig)
    log.info("wrote %s", path.name)


def figures(cfg, solar, panel, cohort, res, res_null, fig_dir):
    d = solar.daily
    save(solar_plots.plot_event_counts_by_year(d)[0], fig_dir / "01_events_per_year.png")
    save(solar_plots.plot_kp_calendar(d)[0], fig_dir / "02_kp_calendar.png")
    save(solar_plots.plot_storm_intensity_distribution(solar.storms)[0],
         fig_dir / "03_storm_intensity.png")
    solar_plots.plot_event_timeline(
        {t: df for t, df in solar.events.items() if t in ("GST", "CME", "IPS", "HSS", "SEP")}
    ).write_html(fig_dir / "04_event_timeline.html", include_plotlyjs="cdn")
    window = cohort.loc["2024-03-01":"2024-07-31"]
    storms_in = d.index[(d["storm_day"] == 1) & d.index.isin(window.index)]
    save(health_plots.plot_health_timeseries(window, METRIC_NAMES, storms_in)[0],
         fig_dir / "05_health_timeseries_2024.png")
    save(health_plots.plot_health_distributions(panel, METRIC_NAMES)[0],
         fig_dir / "06_health_distributions.png")
    save(health_plots.plot_seasonal_decomposition(stl_decompose(cohort["hrv_ms"]), "hrv_ms")[0],
         fig_dir / "07_stl_hrv.png")
    save(correlation_plots.plot_correlation_heatmap(res["driver_matrix"], cfg.alpha)[0],
         fig_dir / "08_driver_outcome_heatmap.png")
    save(correlation_plots.plot_lag_correlation(res["crosscorr_deseasonalized"], cfg.alpha)[0],
         fig_dir / "09_lag_correlation_realistic.png")
    save(correlation_plots.plot_lag_correlation(res_null["crosscorr_deseasonalized"], cfg.alpha)[0],
         fig_dir / "10_lag_correlation_null.png")
    save(correlation_plots.plot_distributed_lag(
        res["distributed_lag"]["hrv_ms"], "Distributed-lag model: HRV on storm Kp")[0],
        fig_dir / "11_distributed_lag_hrv.png")
    save(correlation_plots.plot_periodogram(
        res["periodogram_composite"], "Periodogram of the composite solar activity index")[0],
        fig_dir / "12_periodogram_composite.png")
    save(sea_plots.plot_sea_grid(res["sea"], alpha=cfg.alpha)[0], fig_dir / "13_sea_all_metrics.png")
    if res["sea_by_intensity"]:
        save(sea_plots.plot_sea_comparison(res["sea_by_intensity"], alpha=cfg.alpha)[0],
             fig_dir / "14_sea_by_intensity_hrv.png")
    save(sea_plots.plot_sea_grid(res_null["sea"], alpha=cfg.alpha)[0],
         fig_dir / "15_sea_null_world.png")


def calibration_figure(cal, alpha, path):
    rates = cal.groupby("effect_sd_per_kp")[["crosscorr_detect", "sea_detect"]].mean()
    fig, ax = plt.subplots(figsize=(6.5, 3.6))
    x = range(len(rates))
    for i, (col, name) in enumerate([("crosscorr_detect", "Cross-correlation"),
                                     ("sea_detect", "Superposed epoch")]):
        bars = ax.bar([v + (i - 0.5) * 0.36 for v in x], rates[col], width=0.34, label=name,
                      color=["#257de0", "#f47230"][i])
        ax.bar_label(bars, labels=[f"{v:.0%}" for v in rates[col]], padding=2, fontsize=9)
    ax.axhline(alpha, color="#666666", lw=1, ls="--")
    ax.text(len(rates) - 0.5, alpha + 0.02, f"alpha = {alpha}", ha="right", fontsize=8,
            color="#666666")
    ax.set_xticks(list(x), [f"effect {e:g} SD/Kp" + (" (null)" if e == 0 else "")
                            for e in rates.index])
    ax.set(ylim=(0, 1.12), ylabel="Share of simulated cohorts flagged",
           title="Calibration: false-positive rate (null) and power (realistic)")
    ax.legend(loc="upper left", fontsize=8)
    footnote(fig, synthetic=True)
    fig.savefig(path)
    plt.close(fig)


def fmt(v, nd=3):
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return "—"
    if isinstance(v, float):
        return f"{v:.1e}" if (v != 0 and abs(v) < 10 ** -nd) else f"{v:.{nd}f}"
    return str(v)


def write_results(cfg, solar, cohort, summ, summ_null, cal, path, elapsed):
    rates = cal.groupby("effect_sd_per_kp")[["crosscorr_detect", "sea_detect"]].mean()
    lag_hits = cal[cal["effect_sd_per_kp"] > 0]["crosscorr_best_lag"]
    base = cohort[list(METRIC_NAMES)].mean()
    counts = {t: len(df) for t, df in solar.events.items()}
    lines = [
        "# Results",
        "",
        f"Generated by `scripts/run_full_pipeline.py` on {date.today().isoformat()} "
        f"({elapsed:.0f} s, offline from the DONKI cache).",
        "",
        "> **The health data is simulated.** These results show that the methods recover a known "
        "effect and stay quiet when there is none. They are **not** evidence of a real "
        "solar-health link (see docs/DECISIONS.md D-007).",
        "",
        "## Data",
        f"- Period: {cfg.start_date} to {cfg.end_date} ({len(solar.daily):,} days).",
        "- DONKI events: " + ", ".join(f"{t} {n:,}" for t, n in counts.items()) +
        (f". Unavailable: {', '.join(solar.unavailable)}." if solar.unavailable else "."),
        f"- Geomagnetic storms: {len(solar.storms)} (G-scale: " +
        ", ".join(f"{k} {v}" for k, v in solar.storms['category'].value_counts().sort_index()
                  .items()) + f"). Storm days: {int(solar.daily['storm_day'].sum())}.",
        f"- Simulated cohort: {cfg.n_subjects} subjects. Injected effect {cfg.effect_sd_per_kp} "
        f"SD per Kp unit above 4, peaking {cfg.injection_lag_days} days after the storm.",
        "",
        "## Realistic world",
        "",
        "| Metric | Best lag (d) | r | Lags sig. (FDR) | SEA peak day | SEA peak change | "
        "% of mean | SEA q | DL peak lag | Granger solar→health q | Granger health→solar q |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for _, r in summ.iterrows():
        lines.append(
            f"| {r.metric} | {fmt(r.best_lag_crosscorr)} | {fmt(r.r_at_best_lag)} | "
            f"{r.n_sig_lags_fdr} | {r.sea_peak_day} | {fmt(r.sea_peak_change)} | "
            f"{100 * r.sea_peak_change / base[r.metric]:+.1f}% | {fmt(r.sea_peak_q)} | "
            f"{r.dl_peak_lag} | {fmt(r.granger_min_q_solar_to_health)} | "
            f"{fmt(r.granger_min_q_health_to_solar)} |")
    lines += [
        "",
        "## Null world (no injected effect)",
        "",
        "| Metric | Best lag | Lags sig. (FDR) | SEA q at peak | Granger solar→health q | "
        "Granger health→solar q |",
        "|---|---|---|---|---|---|",
    ]
    for _, r in summ_null.iterrows():
        lines.append(f"| {r.metric} | {fmt(r.best_lag_crosscorr)} | {r.n_sig_lags_fdr} | "
                     f"{fmt(r.sea_peak_q)} | {fmt(r.granger_min_q_solar_to_health)} | "
                     f"{fmt(r.granger_min_q_health_to_solar)} |")
    lines += [
        "",
        f"## Calibration ({cal['seed'].nunique()} simulated cohorts per setting, HRV)",
        "",
        "| Effect (SD/Kp) | Cross-correlation flagged | SEA flagged |",
        "|---|---|---|",
    ]
    for eff, r in rates.iterrows():
        lines.append(f"| {eff:g}{' (null)' if eff == 0 else ''} | {r.crosscorr_detect:.0%} | "
                     f"{r.sea_detect:.0%} |")
    if len(lag_hits.dropna()):
        lines.append("")
        lines.append(f"Under the realistic effect, the cross-correlation picked the true lag "
                     f"({cfg.injection_lag_days} d) in "
                     f"{(lag_hits == cfg.injection_lag_days).mean():.0%} of cohorts.")
    lines += [
        "",
        "## Figures",
        "See `figures/`: events per year, Kp calendar, storm intensities, an interactive timeline "
        "(HTML), health series, STL decomposition, driver×outcome heatmap, lag correlations "
        "(realistic vs null), distributed-lag profile, periodogram, SEA composites "
        "(realistic, by intensity, null) and calibration.",
        "",
    ]
    path.write_text("\n".join(lines))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", default=None)
    ap.add_argument("--calibration-seeds", type=int, default=20)
    ap.add_argument("--n-perm", type=int, default=500)
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    warnings.simplefilter("ignore")
    t0 = time.time()

    cfg = load_config(args.config)
    solar = load_solar(cfg, offline=True)
    missing = [w for w in solar.missing_windows if w[0] not in solar.unavailable]
    if solar.unavailable:
        log.info("no cached data for %s (endpoint unavailable when fetched)",
                 ", ".join(solar.unavailable))
    if missing:
        log.warning("%d cache windows missing; run scripts/fetch_all_solar_data.py or restore "
                    "data/snapshots", len(missing))
    fig_dir = cfg.path(cfg.figures_dir)
    out_dir = cfg.path(cfg.processed_dir) / "results"
    fig_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    panel, cohort = build_health(cfg, solar.daily)
    _, cohort_null = build_health(cfg, solar.daily, effect_sd_per_kp=0.0)
    log.info("running analyses (realistic world)")
    res = run_analyses(cfg, solar, cohort, n_perm=args.n_perm, n_boot=args.n_perm)
    log.info("running analyses (null world)")
    res_null = run_analyses(cfg, solar, cohort_null, n_perm=args.n_perm, n_boot=args.n_perm)
    summ, summ_null = summarize(res, cfg.alpha), summarize(res_null, cfg.alpha)

    log.info("calibration study (%d seeds per setting)", args.calibration_seeds)
    cal = calibration_study(cfg, solar, effects=(0.0, cfg.effect_sd_per_kp),
                            n_seeds=args.calibration_seeds)

    solar.daily.to_csv(out_dir / "solar_daily.csv")
    solar.storms.to_csv(out_dir / "storms.csv", index=False)
    summ.to_csv(out_dir / "summary_realistic.csv", index=False)
    summ_null.to_csv(out_dir / "summary_null.csv", index=False)
    cal.to_csv(out_dir / "calibration.csv", index=False)
    res["driver_matrix"].to_csv(out_dir / "driver_outcome_correlations.csv", index=False)
    pd.concat({m: s for m, s in res["crosscorr_deseasonalized"].items()}, names=["metric"]) \
        .to_csv(out_dir / "crosscorr_deseasonalized.csv")
    pd.concat({m: r.table for m, r in res["sea"].items()}, names=["metric"]) \
        .to_csv(out_dir / "sea.csv")
    pd.concat({m: g for m, g in res["granger"].items()}, names=["metric"]) \
        .to_csv(out_dir / "granger.csv")

    figures(cfg, solar, panel, cohort, res, res_null, fig_dir)
    calibration_figure(cal, cfg.alpha, fig_dir / "16_calibration.png")
    write_results(cfg, solar, cohort, summ, summ_null, cal, cfg.path("docs/RESULTS.md"),
                  time.time() - t0)
    log.info("done in %.0f s", time.time() - t0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
