"""Markdown report builder: KPI tables, statistical findings and figures.

Every KPI value comes from the compiled semantic layer, never from a formula
written here. Every statistical section prints the assumptions and caveats of
the method that produced it. Counts between 1 and 4 are suppressed to "<5",
standard small-number practice for health data even though this dataset is
synthetic.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from .config import Config  # noqa: E402
from .io import load_admissions, read_json, weekly_counts  # noqa: E402
from .logging_conf import get_logger, log_event  # noqa: E402
from .semantic import compute, load_registry  # noqa: E402
from .stats.changepoint import changepoint_analysis  # noqa: E402
from .stats.funnel import funnel, provider_rates  # noqa: E402
from .stats.seasonality import month_effects, weekday_effects  # noqa: E402
from .stats.trend import trend_analysis  # noqa: E402
from .stats.variance import decompose  # noqa: E402

logger = get_logger(__name__)

SUPPRESSION_THRESHOLD = 5
SOURCE_NOTE = "Source: seeded synthetic simulation from this repository. Not real NHS data."


def suppress_count(value: float, threshold: int = SUPPRESSION_THRESHOLD) -> str:
    """Small-number suppression: counts from 1 to threshold-1 render as <threshold."""
    if 0 < value < threshold:
        return f"<{threshold}"
    return str(int(value))


def suppress_counts(df: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    out = df.copy()
    for col in columns:
        out[col] = out[col].map(suppress_count)
    return out


def format_value(value: float, fmt: str) -> str:
    if fmt == "percent":
        return f"{value:.1%}"
    if fmt == "days":
        return f"{value:.2f} days"
    if fmt == "count":
        return suppress_count(value)
    return f"{value:.3f}"


def md_table(df: pd.DataFrame, max_rows: int | None = None) -> str:
    """Render a DataFrame as a GitHub markdown table without extra deps."""
    view = df if max_rows is None else df.head(max_rows)

    def cell(value) -> str:
        if isinstance(value, float):
            return f"{value:.4g}"
        return str(value)

    header = "| " + " | ".join(view.columns) + " |"
    rule = "|" + "|".join([" --- "] * len(view.columns)) + "|"
    rows = ["| " + " | ".join(cell(v) for v in row) + " |" for row in view.to_numpy()]
    return "\n".join([header, rule, *rows])


def stl_figure(decomposition: pd.DataFrame, title: str, path: Path) -> None:
    fig, axes = plt.subplots(4, 1, figsize=(9, 8), sharex=True)
    for ax, part in zip(axes, ["observed", "trend", "seasonal", "resid"], strict=True):
        ax.plot(decomposition.index, decomposition[part], linewidth=1.1)
        ax.set_ylabel(f"{part}\n(admissions/week)", fontsize=8)
        ax.grid(alpha=0.3)
    axes[0].set_title(title)
    axes[-1].set_xlabel("Week starting")
    fig.text(0.99, 0.01, SOURCE_NOTE, ha="right", fontsize=7, color="grey")
    fig.tight_layout(rect=(0, 0.02, 1, 1))
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150)
    plt.close(fig)


def funnel_figure(result: dict, title: str, ylabel: str, path: Path) -> None:
    table, curve = result["table"], result["curve"]
    fig, ax = plt.subplots(figsize=(9, 6))
    ax.plot(curve["n"], curve["upper_95"], "--", color="tab:orange", label="95% limits")
    ax.plot(curve["n"], curve["lower_95"], "--", color="tab:orange")
    ax.plot(curve["n"], curve["upper_998"], "-", color="tab:red", label="99.8% limits")
    ax.plot(curve["n"], curve["lower_998"], "-", color="tab:red")
    ax.axhline(result["p0"], color="grey", linewidth=1, label=f"pooled rate {result['p0']:.3f}")
    inside = ~table["outside_998"]
    ax.scatter(table.loc[inside, "denominator"], table.loc[inside, "rate"],
               color="tab:blue", zorder=3, label="providers")
    ax.scatter(table.loc[~inside, "denominator"], table.loc[~inside, "rate"],
               color="tab:red", marker="D", zorder=4, label="outside 99.8% limits")
    for _, row in table[~inside].iterrows():
        ax.annotate(row["provider_code"], (row["denominator"], row["rate"]),
                    textcoords="offset points", xytext=(6, 4), fontsize=9)
    ax.set_xlabel("Admissions in period (denominator), count")
    ax.set_ylabel(ylabel)
    ax.set_title(f"{title}\noverdispersion factor phi = {result['phi']:.2f}"
                 f"{' (limits widened)' if result['adjusted'] else ''}")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)
    fig.text(0.99, 0.01, SOURCE_NOTE, ha="right", fontsize=7, color="grey")
    fig.tight_layout(rect=(0, 0.02, 1, 1))
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plan_actual_bed_days(df: pd.DataFrame, window_weeks: int = 52):
    """Plan = first window of weeks, actual = last window. Volume x mean LOS."""
    weeks = sorted(df["week_start"].unique())
    if len(weeks) < 2 * window_weeks:
        raise ValueError(
            f"need at least {2 * window_weeks} weeks for plan vs actual windows, "
            f"got {len(weeks)}"
        )

    def window(frame: pd.DataFrame) -> pd.DataFrame:
        grouped = frame.groupby("specialty").agg(
            volume=("admission_id", "count"), rate=("los_days", "mean")
        )
        return grouped.reset_index().rename(columns={"specialty": "segment"})

    plan = window(df[df["week_start"].isin(weeks[:window_weeks])])
    actual = window(df[df["week_start"].isin(weeks[-window_weeks:])])
    return plan, actual


def _assumptions_block(items: list[str]) -> str:
    return "\n".join(f"* {item}" for item in items)


def build_report(cfg: Config) -> Path:
    """Build the full markdown report plus figures. Returns the report path."""
    df = load_admissions(cfg.admissions_path)
    truth = read_json(cfg.truth_path)
    registry = load_registry(cfg.kpi_file)
    figures = cfg.figures_dir
    lines: list[str] = []
    add = lines.append

    add("# Hospital admissions statistical report")
    add("")
    add(f"Generated {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} by nhs-stats.")
    add("")
    add(f"**Data: SIMULATION.** Seeded synthetic generator (seed {truth['seed']}), "
        f"{truth['n_rows']:,} admissions, {truth['n_providers']} providers, "
        f"{truth['n_weeks']} weeks. No real patients or NHS organisations.")
    add("")
    add(f"Small-number suppression: counts below {SUPPRESSION_THRESHOLD} are shown as "
        f"<{SUPPRESSION_THRESHOLD}, standard practice for health data.")

    # KPI summary from the semantic layer
    add("")
    add("## KPI summary (whole period, from the governed semantic layer)")
    add("")
    rows = []
    for kpi in registry.kpis:
        if kpi.pointwise_only:
            # only valid at its declared grain, so summarise the weekly values
            per_grain = compute(df, registry, kpi.name)
            value = f"{format_value(per_grain['value'].median(), kpi.format)} (median weekly)"
        else:
            overall = compute(df, registry, kpi.name, grain="overall", dimensions=[])
            value = format_value(overall.loc[0, "value"], kpi.format)
        rows.append({"KPI": kpi.label, "value": value, "owner": kpi.owner})
    add(md_table(pd.DataFrame(rows)))
    add("")
    add("KPI caveats, from kpis/definitions.yml:")
    add("")
    for kpi in registry.kpis:
        for caveat in kpi.caveats:
            add(f"* {kpi.label}: {caveat}")

    # Weekly emergency admission rate by provider, most recent 8 weeks
    add("")
    add("## Emergency admission rate, last 8 weeks by provider")
    add("")
    weekly = compute(df, registry, "emergency_admission_rate", dimensions=["provider_code"])
    recent = weekly[weekly["period"] >= sorted(weekly["period"].unique())[-8]].copy()
    recent["value"] = recent["value"].map(lambda v: f"{v:.1%}")
    recent["period"] = recent["period"].astype(str).str[:10]
    recent = suppress_counts(recent, ["n_admissions"])
    add(md_table(recent.pivot(index="period", columns="provider_code",
                              values="value").reset_index()))

    # Trend
    add("")
    add("## Trend by provider (STL + Mann-Kendall + Sen slope)")
    add("")
    trend_rows, best_provider, best_change, best_result = [], None, 0.0, None
    for provider in sorted(df["provider_code"].unique()):
        series = weekly_counts(df, provider=provider)
        result = trend_analysis(series)
        change = result["relative_change_over_window"]
        trend_rows.append({
            "provider": provider,
            "call": result["call"],
            "sen_slope_per_week": round(result["sens_slope_per_week"], 3),
            "relative_change": f"{change:+.1%}",
            "mk_p_value": f"{result['mann_kendall']['p_value']:.2e}",
        })
        if abs(change) > abs(best_change):
            best_provider, best_change, best_result = provider, change, result
    add(md_table(pd.DataFrame(trend_rows)))
    add("")
    stl_path = figures / f"stl_{best_provider}.png"
    stl_figure(best_result["decomposition"],
               f"STL decomposition, weekly admissions, provider {best_provider} (synthetic)",
               stl_path)
    add(f"![STL decomposition for {best_provider}](figures/{stl_path.name})")
    add("")
    add("Assumptions and caveats:")
    add("")
    add(_assumptions_block(best_result["assumptions"]))

    # Changepoints
    add("")
    add("## Level-shift changepoints by provider (binary segmentation)")
    add("")
    cp_rows = []
    cp_assumptions: list[str] = []
    for provider in sorted(df["provider_code"].unique()):
        series = weekly_counts(df, provider=provider)
        result = changepoint_analysis(series)
        cp_assumptions = result["assumptions"]
        for item in result["changepoints"]:
            cp_rows.append({
                "provider": provider,
                "week": item["week_start"],
                "mean_before": round(item["mean_before"], 1),
                "mean_after": round(item["mean_after"], 1),
            })
    add(md_table(pd.DataFrame(cp_rows)) if cp_rows else "No level shifts detected.")
    add("")
    add("Assumptions and caveats:")
    add("")
    add(_assumptions_block(cp_assumptions))

    # Variance decomposition
    add("")
    add("## Bed days, first year vs last year: volume, mix, rate decomposition")
    add("")
    plan, actual = plan_actual_bed_days(df)
    var = decompose(plan, actual)
    add(md_table(pd.DataFrame([
        {"component": "plan total (bed days)", "value": round(var["plan_total"], 1)},
        {"component": "actual total (bed days)", "value": round(var["actual_total"], 1)},
        {"component": "total variance", "value": round(var["total_variance"], 1)},
        {"component": "volume effect", "value": round(var["volume_effect"], 1)},
        {"component": "mix effect", "value": round(var["mix_effect"], 1)},
        {"component": "rate effect", "value": round(var["rate_effect"], 1)},
        {"component": "reconciliation residual", "value": f"{var['reconciliation_residual']:.2e}"},
    ])))
    add("")
    add("Assumptions and caveats:")
    add("")
    add(_assumptions_block(var["assumptions"]))

    # Seasonality
    add("")
    add("## Weekday and month effects (Poisson GLM with trend control)")
    add("")
    wd = weekday_effects(df)
    add("Rate ratios vs Monday, 95 percent CIs:")
    add("")
    add(md_table(wd["effects"].round(4)))
    add("")
    mo = month_effects(df)
    add("Rate ratios vs January, 95 percent CIs:")
    add("")
    add(md_table(mo["effects"].round(4)))
    add("")
    add(f"Pearson dispersion: weekday model {wd['dispersion']:.2f}, "
        f"month model {mo['dispersion']:.2f} "
        f"(flagged if above 1.5: weekday {wd['overdispersed']}, month {mo['overdispersed']}).")
    add("")
    add("Assumptions and caveats:")
    add("")
    add(_assumptions_block(wd["assumptions"]))

    # Funnel
    add("")
    add("## 28 day readmission funnel by provider")
    add("")
    fun = funnel(provider_rates(df, "readmitted_28d"))
    table = fun["table"].copy()
    table["rate"] = table["rate"].map(lambda v: f"{v:.3f}")
    table = suppress_counts(table, ["numerator", "denominator"])
    add(md_table(table[["provider_code", "numerator", "denominator", "rate", "outside_998"]]))
    add("")
    flagged = fun["table"].loc[fun["table"]["outside_998"], "provider_code"].tolist()
    add(f"Pooled rate {fun['p0']:.3f}, overdispersion phi {fun['phi']:.2f}. "
        f"Outside 99.8 percent limits after adjustment: {flagged or 'none'}.")
    add("")
    funnel_path = figures / "funnel_readmission.png"
    funnel_figure(fun, "28 day readmission funnel by provider (synthetic data)",
                  "28 day readmission rate", funnel_path)
    add(f"![Readmission funnel](figures/{funnel_path.name})")
    add("")
    add("Assumptions and caveats:")
    add("")
    add(_assumptions_block(fun["assumptions"]))
    add("")

    report_path = cfg.reports_dir / "report.md"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text("\n".join(lines))
    log_event(logger, "report_built", path=str(report_path), sections=7)
    return report_path
