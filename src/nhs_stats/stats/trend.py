"""Trend analysis: STL decomposition plus a Mann-Kendall test and Sen's slope.

Provenance: STL is statsmodels.tsa.seasonal.STL. The Mann-Kendall test and
Sen's slope are implemented in this module (author-built) so the tie
correction and continuity correction are explicit and testable.

Assumptions and caveats are in ASSUMPTIONS and are printed with every report.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
from statsmodels.tsa.seasonal import STL

from ..logging_conf import get_logger, log_event

logger = get_logger(__name__)

ASSUMPTIONS = [
    "STL assumes a regular weekly series with seasonal period 52 and needs at "
    "least two full cycles; shorter series are rejected rather than guessed at.",
    "Mann-Kendall assumes independent observations. Positive autocorrelation "
    "inflates the false positive rate. We test the deseasonalized series, "
    "which removes the main autocorrelation source here, but no variance "
    "correction (for example Hamed-Rao) is applied, so p values on strongly "
    "autocorrelated residuals are optimistic.",
    "Sen's slope is the median pairwise slope in admissions per week and is "
    "only meaningful for an approximately monotonic trend.",
    "Direction calls combine statistical and practical significance: because "
    "the smoothed series makes p values collapse to zero even for tiny "
    "drifts, a trend is only called when the Sen slope also implies at least "
    "min_relative_change total change over the window.",
]


def stl_decompose(series: pd.Series, period: int = 52) -> pd.DataFrame:
    """Robust STL decomposition. Raises with a clear message on short series."""
    n = len(series)
    minimum = 2 * period + 1
    if n < minimum:
        raise ValueError(
            f"series has {n} points but STL with period {period} needs at least "
            f"{minimum}; extend the window or analyse at a coarser grain"
        )
    result = STL(series.astype(float), period=period, robust=True).fit()
    out = pd.DataFrame(
        {
            "observed": series.astype(float),
            "trend": result.trend,
            "seasonal": result.seasonal,
            "resid": result.resid,
        }
    )
    log_event(logger, "stl_decomposed", points=n, period=period)
    return out


def mann_kendall(x: np.ndarray | pd.Series, alpha: float = 0.05) -> dict:
    """Mann-Kendall trend test with tie-corrected variance.

    Returns the S statistic, tie-corrected variance, Z with continuity
    correction, two-sided p value and a direction call at the given alpha.
    """
    x = np.asarray(x, dtype=float)
    n = len(x)
    if n < 8:
        raise ValueError(f"Mann-Kendall needs at least 8 points, got {n}")
    diff = np.subtract.outer(x, x)  # diff[i, j] = x[i] - x[j]
    iu = np.triu_indices(n, k=1)
    s = float(np.sign(-diff[iu]).sum())  # sum over j > i of sign(x[j] - x[i])

    _, tie_counts = np.unique(x, return_counts=True)
    tie_term = float((tie_counts * (tie_counts - 1) * (2 * tie_counts + 5)).sum())
    var_s = (n * (n - 1) * (2 * n + 5) - tie_term) / 18.0

    if var_s <= 0:
        z = 0.0
    elif s > 0:
        z = (s - 1) / math.sqrt(var_s)
    elif s < 0:
        z = (s + 1) / math.sqrt(var_s)
    else:
        z = 0.0
    p_value = math.erfc(abs(z) / math.sqrt(2))  # two-sided

    if p_value < alpha:
        direction = "increasing" if s > 0 else "decreasing"
    else:
        direction = "no trend"
    return {
        "n": n,
        "s": s,
        "var_s": var_s,
        "z": z,
        "p_value": p_value,
        "alpha": alpha,
        "direction": direction,
    }


def sens_slope(x: np.ndarray | pd.Series) -> float:
    """Median of all pairwise slopes, in units per step."""
    x = np.asarray(x, dtype=float)
    n = len(x)
    idx = np.arange(n, dtype=float)
    iu = np.triu_indices(n, k=1)
    slopes = (x[iu[1]] - x[iu[0]]) / (idx[iu[1]] - idx[iu[0]])
    return float(np.median(slopes))


def trend_analysis(
    series: pd.Series,
    period: int = 52,
    alpha: float = 0.05,
    min_relative_change: float = 0.15,
) -> dict:
    """STL-deseasonalize, then Mann-Kendall and Sen's slope on the result.

    The direction call requires both a significant Mann-Kendall test and a
    material effect size: |Sen slope| x window length must be at least
    min_relative_change of the mean level. On smoothed weekly series the raw
    p value alone is meaningless, it flags 4 percent drifts at p < 1e-19.
    """
    decomposition = stl_decompose(series, period=period)
    deseasonalized = decomposition["observed"] - decomposition["seasonal"]
    mk = mann_kendall(deseasonalized.to_numpy(), alpha=alpha)
    slope = sens_slope(deseasonalized.to_numpy())
    mean_level = float(np.mean(decomposition["observed"]))
    relative_change = slope * (len(series) - 1) / mean_level if mean_level > 0 else 0.0
    if mk["direction"] != "no trend" and abs(relative_change) >= min_relative_change:
        call = mk["direction"]
    else:
        call = "no material trend"
    log_event(logger, "trend_analysis", call=call, p_value=mk["p_value"],
              sens_slope=slope, relative_change=relative_change)
    return {
        "method": "STL deseasonalization + Mann-Kendall + Sen's slope",
        "call": call,
        "mann_kendall": mk,
        "sens_slope_per_week": slope,
        "relative_change_over_window": relative_change,
        "min_relative_change": min_relative_change,
        "assumptions": ASSUMPTIONS,
        "decomposition": decomposition,
    }
