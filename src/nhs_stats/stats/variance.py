"""Plan versus actual variance decomposition into volume, mix and rate.

The classic commercial analysis question: the total moved, how much of that
was more activity (volume), a different composition of activity (mix), and a
different per-unit value within each segment (rate)?

Model: total = sum over segments of volume_i x rate_i. Author-built.

Assumptions:
* the metric must be expressible as volume x rate per segment,
* segments missing on one side are treated as zero volume there,
* effects are evaluated against plan rates, so rate and mix effects are
  stated at actual volumes (a standard, but not unique, convention).
"""

from __future__ import annotations

import pandas as pd

from ..logging_conf import get_logger, log_event

logger = get_logger(__name__)

ASSUMPTIONS = [
    "Metric must decompose as segment volume times segment rate.",
    "Segments absent from one side enter with zero volume on that side.",
    "Rate effects are weighted by actual volumes and mix effects are priced "
    "at plan rates, one standard convention among several.",
    "Components must reconcile to the total variance exactly; the test "
    "suite enforces a residual below 1e-9.",
]


def decompose(plan: pd.DataFrame, actual: pd.DataFrame, segment_col: str = "segment") -> dict:
    """Split (actual total - plan total) into volume, mix and rate effects.

    Both frames need columns [segment_col, volume, rate].
    """
    for name, frame in (("plan", plan), ("actual", actual)):
        missing = {segment_col, "volume", "rate"} - set(frame.columns)
        if missing:
            raise ValueError(f"{name} frame is missing columns: {sorted(missing)}")

    merged = plan.set_index(segment_col)[["volume", "rate"]].join(
        actual.set_index(segment_col)[["volume", "rate"]],
        how="outer",
        lsuffix="_plan",
        rsuffix="_actual",
    )
    merged["volume_plan"] = merged["volume_plan"].fillna(0.0)
    merged["volume_actual"] = merged["volume_actual"].fillna(0.0)
    avg_plan_rate = (
        (merged["volume_plan"] * merged["rate_plan"]).sum() / merged["volume_plan"].sum()
    )
    merged["rate_plan"] = merged["rate_plan"].fillna(avg_plan_rate)
    merged["rate_actual"] = merged["rate_actual"].fillna(merged["rate_plan"])

    plan_total = float((merged["volume_plan"] * merged["rate_plan"]).sum())
    actual_total = float((merged["volume_actual"] * merged["rate_actual"]).sum())
    sum_plan_vol = float(merged["volume_plan"].sum())
    sum_actual_vol = float(merged["volume_actual"].sum())

    volume_effect = (sum_actual_vol - sum_plan_vol) * (plan_total / sum_plan_vol)
    # Mix compares actual volumes to plan volumes SCALED to the actual total.
    # Comparing against raw plan volumes double counts the volume shift,
    # because the overall growth is embedded in every segment.
    scaling = sum_actual_vol / sum_plan_vol
    merged["mix_effect"] = (
        merged["volume_actual"] - merged["volume_plan"] * scaling
    ) * merged["rate_plan"]
    merged["rate_effect"] = merged["volume_actual"] * (
        merged["rate_actual"] - merged["rate_plan"]
    )
    mix_effect = float(merged["mix_effect"].sum())
    rate_effect = float(merged["rate_effect"].sum())

    total_variance = actual_total - plan_total
    residual = total_variance - (volume_effect + mix_effect + rate_effect)
    result = {
        "plan_total": plan_total,
        "actual_total": actual_total,
        "total_variance": total_variance,
        "volume_effect": volume_effect,
        "mix_effect": mix_effect,
        "rate_effect": rate_effect,
        "reconciliation_residual": residual,
        "by_segment": merged.reset_index(),
        "assumptions": ASSUMPTIONS,
    }
    log_event(logger, "variance_decomposed", total=total_variance, volume=volume_effect,
              mix=mix_effect, rate=rate_effect, residual=residual)
    return result
