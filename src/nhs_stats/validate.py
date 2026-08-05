"""Known-answer validation of the statistical engine against the labeled
synthetic ground truth in data/truth.json.

Each check compares a detection result with the injected effect. Results are
written to reports/validation.json and quoted in the README, so this module
is the source of every accuracy claim in the project.
"""

from __future__ import annotations

from datetime import datetime, timezone

from .config import Config
from .io import load_admissions, read_json, weekly_counts, write_json
from .logging_conf import get_logger, log_event
from .report import plan_actual_bed_days
from .stats.changepoint import changepoint_analysis
from .stats.funnel import funnel, provider_rates
from .stats.seasonality import weekday_effects
from .stats.trend import trend_analysis
from .stats.variance import decompose

logger = get_logger(__name__)

CHANGEPOINT_TOLERANCE_WEEKS = 4


def run_validation(cfg: Config) -> dict:
    """Run every known-answer check and write reports/validation.json."""
    df = load_admissions(cfg.admissions_path)
    truth = read_json(cfg.truth_path)
    checks: list[dict] = []

    # 1. changepoint recovered within tolerance
    cp_truth = truth["changepoint"]
    cp_series = weekly_counts(df, provider=cp_truth["provider"])
    cp_result = changepoint_analysis(cp_series)
    if cp_result["changepoints"]:
        best = max(cp_result["changepoints"], key=lambda item: item["gain"])
        error_weeks = abs(best["index"] - cp_truth["week_index"])
    else:
        error_weeks = None
    checks.append({
        "name": "changepoint_recovered",
        "passed": error_weeks is not None and error_weeks <= CHANGEPOINT_TOLERANCE_WEEKS,
        "detail": {
            "true_week_index": cp_truth["week_index"],
            "detected_week_index": best["index"] if error_weeks is not None else None,
            "error_weeks": error_weeks,
            "tolerance_weeks": CHANGEPOINT_TOLERANCE_WEEKS,
        },
    })

    # 2. injected trend direction called correctly
    trend_truth = truth["trend"]
    trend_result = trend_analysis(weekly_counts(df, provider=trend_truth["provider"]))
    checks.append({
        "name": "trend_direction_correct",
        "passed": trend_result["call"] == trend_truth["direction"],
        "detail": {
            "expected": trend_truth["direction"],
            "call": trend_result["call"],
            "relative_change": round(trend_result["relative_change_over_window"], 4),
            "mk_p_value": trend_result["mann_kendall"]["p_value"],
        },
    })

    # 3. no false trend calls on stable providers
    injected = {trend_truth["provider"], cp_truth["provider"]}
    false_calls = {}
    for provider in sorted(df["provider_code"].unique()):
        if provider in injected:
            continue
        result = trend_analysis(weekly_counts(df, provider=provider))
        if result["call"] != "no material trend":
            false_calls[provider] = result["call"]
    checks.append({
        "name": "no_false_trend_calls_on_stable_providers",
        "passed": not false_calls,
        "detail": {"false_calls": false_calls,
                   "stable_providers_checked": truth["n_providers"] - len(injected)},
    })

    # 4. variance decomposition reconciles exactly
    plan, actual = plan_actual_bed_days(df)
    var = decompose(plan, actual)
    checks.append({
        "name": "variance_components_reconcile",
        "passed": abs(var["reconciliation_residual"]) < 1e-9,
        "detail": {
            "total_variance_bed_days": round(var["total_variance"], 2),
            "volume_effect": round(var["volume_effect"], 2),
            "mix_effect": round(var["mix_effect"], 2),
            "rate_effect": round(var["rate_effect"], 2),
            "reconciliation_residual": var["reconciliation_residual"],
        },
    })

    # 5. funnel flags the injected readmission outlier and sees overdispersion
    fun = funnel(provider_rates(df, "readmitted_28d"))
    flagged = fun["table"].loc[fun["table"]["outside_998"], "provider_code"].tolist()
    outlier = truth["readmission"]["outlier_provider"]
    checks.append({
        "name": "funnel_flags_injected_outlier",
        "passed": outlier in flagged and fun["phi_raw"] > 1.0,
        "detail": {"expected_outlier": outlier, "flagged": flagged,
                   "phi": round(fun["phi_raw"], 3), "pooled_rate": round(fun["p0"], 4)},
    })

    # 6. weekend deficit detected with CI excluding 1
    effects = weekday_effects(df)["effects"].set_index("level")
    sat, sun = effects.loc["Sat"], effects.loc["Sun"]
    expected_ratio = 0.115 / 0.165  # injected Saturday vs Monday weights
    checks.append({
        "name": "weekend_deficit_detected",
        "passed": bool(sat["ci_high"] < 1.0 and sun["ci_high"] < 1.0
                       and abs(sat["rate_ratio"] - expected_ratio) < 0.05),
        "detail": {
            "saturday_rate_ratio": round(float(sat["rate_ratio"]), 4),
            "injected_ratio": round(expected_ratio, 4),
            "saturday_ci": [round(float(sat["ci_low"]), 4), round(float(sat["ci_high"]), 4)],
        },
    })

    result = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "dataset": {
            "simulation": True,
            "seed": truth["seed"],
            "rows": truth["n_rows"],
            "providers": truth["n_providers"],
            "weeks": truth["n_weeks"],
        },
        "checks": checks,
        "passed": sum(1 for c in checks if c["passed"]),
        "total": len(checks),
        "all_passed": all(c["passed"] for c in checks),
    }
    write_json(result, cfg.reports_dir / "validation.json")
    log_event(logger, "validation_complete", passed=result["passed"], total=result["total"])
    return result
