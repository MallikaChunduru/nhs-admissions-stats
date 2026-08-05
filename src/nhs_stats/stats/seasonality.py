"""Weekday and month effects with confidence intervals.

Provenance: the GLM machinery is statsmodels (Poisson family, log link). The
aggregation, contrast choice and presentation are author-built.

Method: aggregate admissions to daily counts on a complete calendar grid,
then regress counts on weekday (or month) dummies plus a linear time index
that soaks up slow trend. Effects are rate ratios exp(beta) against the
reference level, with 95 percent confidence intervals.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import statsmodels.api as sm
import statsmodels.formula.api as smf

from ..logging_conf import get_logger, log_event

logger = get_logger(__name__)

ASSUMPTIONS = [
    "Poisson GLM confidence intervals are too narrow when daily counts are "
    "overdispersed; the Pearson dispersion is reported and flagged above 1.5.",
    "A linear time index absorbs slow trend, but one-off events (strikes, "
    "holidays) still contaminate the seasonal contrasts.",
    "Days are treated as independent observations.",
    "Month effects on short series are confounded with trend: with under two "
    "full years, month and calendar time are nearly collinear.",
]

WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def _daily_counts(df: pd.DataFrame, date_col: str = "admission_date") -> pd.DataFrame:
    daily = df.groupby(date_col).size()
    full = pd.date_range(daily.index.min(), daily.index.max(), freq="D")
    daily = daily.reindex(full, fill_value=0)
    out = pd.DataFrame({"y": daily.to_numpy()}, index=full)
    out["weekday"] = pd.Categorical(
        [WEEKDAYS[d] for d in full.dayofweek], categories=WEEKDAYS, ordered=True
    )
    out["month"] = full.month
    out["t"] = np.arange(len(out)) / len(out)
    return out


def _effects_from_fit(fit, prefix: str) -> pd.DataFrame:
    rows = []
    conf = fit.conf_int()
    for term, coef in fit.params.items():
        if not term.startswith(prefix):
            continue
        level = term[len(prefix):].rstrip("]")
        rows.append(
            {
                "level": level,
                "rate_ratio": float(np.exp(coef)),
                "ci_low": float(np.exp(conf.loc[term, 0])),
                "ci_high": float(np.exp(conf.loc[term, 1])),
                "p_value": float(fit.pvalues[term]),
            }
        )
    return pd.DataFrame(rows)


def _fit(daily: pd.DataFrame, formula: str, prefix: str, reference: str) -> dict:
    fit = smf.glm(formula, data=daily, family=sm.families.Poisson()).fit()
    dispersion = float(fit.pearson_chi2 / fit.df_resid)
    effects = _effects_from_fit(fit, prefix)
    log_event(logger, "seasonal_effects_fit", terms=len(effects), dispersion=dispersion)
    return {
        "reference": reference,
        "effects": effects,
        "dispersion": dispersion,
        "overdispersed": dispersion > 1.5,
        "assumptions": ASSUMPTIONS,
    }


def weekday_effects(df: pd.DataFrame, date_col: str = "admission_date") -> dict:
    """Admission rate ratios by weekday, Monday as reference."""
    daily = _daily_counts(df, date_col)
    return _fit(
        daily,
        "y ~ C(weekday, Treatment('Mon')) + t",
        "C(weekday, Treatment('Mon'))[T.",
        "Mon",
    )


def month_effects(df: pd.DataFrame, date_col: str = "admission_date") -> dict:
    """Admission rate ratios by calendar month, January as reference."""
    daily = _daily_counts(df, date_col)
    return _fit(
        daily,
        "y ~ C(month, Treatment(1)) + t",
        "C(month, Treatment(1))[T.",
        "1",
    )
