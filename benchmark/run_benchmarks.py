"""Wall time benchmarks for the full analysis pipeline.

Runs the complete flow (generate, save, load, compute every KPI weekly,
all statistical methods, report, validation) in a temporary directory at
each scale and records raw stage timings.

Usage, from the repo root:

    python benchmark/run_benchmarks.py

Scales come from NHS_STATS_BENCH_SCALES (comma separated, default "1,10").
The seed comes from NHS_STATS_SEED (default 42). Raw output is written to
benchmark/results/results.json and quoted, unedited, in the README.
"""

from __future__ import annotations

import json
import os
import platform
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

from nhs_stats.config import Config
from nhs_stats.generate import generate_admissions
from nhs_stats.io import load_admissions, save_admissions, weekly_counts, write_json
from nhs_stats.report import build_report, plan_actual_bed_days
from nhs_stats.semantic import compute_all, load_registry
from nhs_stats.stats.changepoint import changepoint_analysis
from nhs_stats.stats.funnel import funnel, provider_rates
from nhs_stats.stats.seasonality import month_effects, weekday_effects
from nhs_stats.stats.trend import trend_analysis
from nhs_stats.stats.variance import decompose
from nhs_stats.validate import run_validation

REPO = Path(__file__).resolve().parents[1]


def _timed(fn):
    start = time.perf_counter()
    result = fn()
    return round(time.perf_counter() - start, 3), result


def run_scale(scale: float, seed: int) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        cfg = Config(
            seed=seed,
            n_providers=8,
            n_weeks=156,
            scale=scale,
            data_dir=root / "data",
            reports_dir=root / "reports",
            kpi_file=REPO / "kpis" / "definitions.yml",
        )
        stages: dict[str, float] = {}

        def generate():
            df, truth = generate_admissions(cfg)
            save_admissions(df, cfg.admissions_path)
            write_json(truth, cfg.truth_path)
            return df

        stages["generate_and_save"], df = _timed(generate)
        stages["load_csv"], df = _timed(lambda: load_admissions(cfg.admissions_path))
        registry = load_registry(cfg.kpi_file)
        stages["kpi_compute_all_weekly"], _ = _timed(lambda: compute_all(df, registry))
        providers = sorted(df["provider_code"].unique())
        stages["trend_all_providers"], _ = _timed(
            lambda: [trend_analysis(weekly_counts(df, provider=p)) for p in providers]
        )
        stages["changepoint_all_providers"], _ = _timed(
            lambda: [changepoint_analysis(weekly_counts(df, provider=p)) for p in providers]
        )
        stages["variance_decomposition"], _ = _timed(
            lambda: decompose(*plan_actual_bed_days(df))
        )
        stages["seasonality_weekday_and_month"], _ = _timed(
            lambda: (weekday_effects(df), month_effects(df))
        )
        stages["funnel_readmission"], _ = _timed(
            lambda: funnel(provider_rates(df, "readmitted_28d"))
        )
        stages["report"], _ = _timed(lambda: build_report(cfg))
        stages["validate"], validation = _timed(lambda: run_validation(cfg))

        return {
            "scale": scale,
            "rows": int(len(df)),
            "csv_megabytes": round(cfg.admissions_path.stat().st_size / 1e6, 1),
            "stages_seconds": stages,
            "total_seconds": round(sum(stages.values()), 3),
            "validation_all_passed": validation["all_passed"],
        }


def main() -> None:
    scales = [float(s) for s in os.environ.get("NHS_STATS_BENCH_SCALES", "1,10").split(",")]
    seed = int(os.environ.get("NHS_STATS_SEED", "42"))
    runs = []
    for scale in scales:
        print(f"benchmarking scale {scale} ...", flush=True)
        runs.append(run_scale(scale, seed))
    result = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "machine": {
            "platform": platform.platform(),
            "python": platform.python_version(),
            "cpu_count": os.cpu_count(),
        },
        "seed": seed,
        "runs": runs,
    }
    out = REPO / "benchmark" / "results" / "results.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
