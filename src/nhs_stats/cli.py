"""Command line interface for the nhs-stats toolkit."""

from __future__ import annotations

import argparse
import json
import sys

import pandas as pd

from .config import Config
from .generate import generate_admissions
from .io import load_admissions, save_admissions, weekly_counts, write_json
from .report import build_report, plan_actual_bed_days
from .semantic import compute, lint, load_registry
from .stats.changepoint import changepoint_analysis
from .stats.funnel import funnel, provider_rates
from .stats.seasonality import month_effects, weekday_effects
from .stats.trend import trend_analysis
from .stats.variance import decompose
from .validate import run_validation


def _print_json(obj) -> None:
    def clean(value):
        if isinstance(value, pd.DataFrame):
            return value.to_dict("records")
        if isinstance(value, dict):
            return {k: clean(v) for k, v in value.items()}
        if isinstance(value, list | tuple):
            return [clean(v) for v in value]
        return value

    print(json.dumps(clean(obj), indent=2, default=str))


def _cmd_generate(cfg: Config, _args) -> int:
    df, truth = generate_admissions(cfg)
    save_admissions(df, cfg.admissions_path)
    write_json(truth, cfg.truth_path)
    _print_json({"admissions": str(cfg.admissions_path), "truth": str(cfg.truth_path),
                 "rows": len(df), "simulation": True})
    return 0


def _cmd_kpi(cfg: Config, args) -> int:
    registry = load_registry(cfg.kpi_file)
    if args.kpi_command == "lint":
        issues = lint(registry)
        _print_json({"issues": issues, "errors": sum(i["severity"] == "error" for i in issues)})
        return 1 if any(i["severity"] == "error" for i in issues) else 0
    df = load_admissions(cfg.admissions_path)
    names = [args.name] if args.name else registry.names
    frames = []
    for name in names:
        dims = args.by.split(",") if args.by else []
        out = compute(df, registry, name, grain=args.grain, dimensions=dims)
        out.insert(0, "kpi", name)
        frames.append(out)
    result = pd.concat(frames, ignore_index=True)
    if args.out:
        result.to_csv(args.out, index=False)
        _print_json({"written": args.out, "rows": len(result)})
    else:
        _print_json(result)
    return 0


def _trend_summary(result: dict) -> dict:
    return {
        "call": result["call"],
        "sens_slope_per_week": result["sens_slope_per_week"],
        "relative_change_over_window": result["relative_change_over_window"],
        "mann_kendall": result["mann_kendall"],
    }


def _cmd_analyze(cfg: Config, args) -> int:
    df = load_admissions(cfg.admissions_path)
    providers = [args.provider] if args.provider else sorted(df["provider_code"].unique())
    if args.method == "trend":
        results = {p: _trend_summary(trend_analysis(weekly_counts(df, provider=p)))
                   for p in providers}
        from .stats.trend import ASSUMPTIONS
        _print_json({"method": "trend", "providers": results, "assumptions": ASSUMPTIONS})
    elif args.method == "changepoint":
        results = {p: changepoint_analysis(weekly_counts(df, provider=p)) for p in providers}
        assumptions = next(iter(results.values()))["assumptions"]
        for value in results.values():
            value.pop("assumptions")
        _print_json({"method": "changepoint", "providers": results, "assumptions": assumptions})
    elif args.method == "variance":
        plan, actual = plan_actual_bed_days(df)
        _print_json({"method": "variance", **decompose(plan, actual)})
    elif args.method == "funnel":
        _print_json({"method": "funnel", "metric": args.metric,
                     **funnel(provider_rates(df, args.metric))})
    elif args.method == "seasonality":
        _print_json({"method": "seasonality", "weekday": weekday_effects(df),
                     "month": month_effects(df)})
    return 0


def _cmd_report(cfg: Config, _args) -> int:
    path = build_report(cfg)
    _print_json({"report": str(path), "figures": str(cfg.figures_dir)})
    return 0


def _cmd_validate(cfg: Config, _args) -> int:
    result = run_validation(cfg)
    _print_json(result)
    return 0 if result["all_passed"] else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="nhs-stats",
        description="Statistical toolkit for hospital admissions with a governed KPI layer. "
                    "Configuration via NHS_STATS_* environment variables.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("generate", help="generate the seeded synthetic dataset")

    kpi = sub.add_parser("kpi", help="governed KPI operations")
    kpi_sub = kpi.add_subparsers(dest="kpi_command", required=True)
    kpi_sub.add_parser("lint", help="validate kpis/definitions.yml")
    kpi_compute = kpi_sub.add_parser("compute", help="compute KPIs from the single definition")
    kpi_compute.add_argument("--name", help="KPI name, default all")
    kpi_compute.add_argument("--grain", choices=["week", "month", "overall"], default=None)
    kpi_compute.add_argument(
        "--by", help="comma separated dimensions, default none (fully aggregated)"
    )
    kpi_compute.add_argument("--out", help="write CSV here instead of stdout")

    analyze = sub.add_parser("analyze", help="run a statistical method")
    analyze.add_argument("method",
                         choices=["trend", "variance", "funnel", "seasonality", "changepoint"])
    analyze.add_argument("--provider", help="restrict to one provider code")
    analyze.add_argument("--metric", default="readmitted_28d",
                         help="binary outcome column for funnel")

    sub.add_parser("report", help="build the full markdown report with figures")
    sub.add_parser("validate", help="run known-answer checks against truth labels")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    cfg = Config.from_env()
    handlers = {
        "generate": _cmd_generate,
        "kpi": _cmd_kpi,
        "analyze": _cmd_analyze,
        "report": _cmd_report,
        "validate": _cmd_validate,
    }
    try:
        return handlers[args.command](cfg, args)
    except FileNotFoundError as exc:
        print(json.dumps({"error": f"missing input: {exc}",
                          "hint": "run 'nhs-stats generate' first"}), file=sys.stderr)
        return 2
    except ValueError as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
