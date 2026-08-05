"""Level-shift changepoint detection via binary segmentation. Author-built.

Model and documented limits:

* piecewise-constant mean with additive noise; gradual drifts are not
  changepoints under this model and will be missed or placed arbitrarily,
* only mean shifts are detected, variance shifts are invisible,
* the noise variance is estimated from first differences, which is robust to
  a slow trend but not to strong seasonality; deseasonalize first if needed,
* the split penalty is BIC-like; very small shifts near the noise floor will
  not clear it, which is intentional.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from ..logging_conf import get_logger, log_event

logger = get_logger(__name__)

ASSUMPTIONS = [
    "Piecewise constant mean model: gradual drifts are not detected as shifts.",
    "Mean shifts only; variance changes are invisible to this method.",
    "Noise variance is estimated from first differences, so strong "
    "seasonality should be removed before detection.",
    "BIC-like penalty: shifts near the noise floor are deliberately ignored.",
]


def _cumulative(x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    return np.concatenate([[0.0], np.cumsum(x)]), np.concatenate([[0.0], np.cumsum(x * x)])


def _segment_sse(cs: np.ndarray, css: np.ndarray, lo: int, hi: int) -> float:
    """Sum of squared deviations from the mean for x[lo:hi]."""
    n = hi - lo
    if n <= 0:
        return 0.0
    total = cs[hi] - cs[lo]
    total_sq = css[hi] - css[lo]
    return float(total_sq - total * total / n)


def _best_split(cs, css, lo: int, hi: int, min_segment: int) -> tuple[int, float]:
    parent = _segment_sse(cs, css, lo, hi)
    best_t, best_gain = -1, 0.0
    for t in range(lo + min_segment, hi - min_segment + 1):
        gain = parent - _segment_sse(cs, css, lo, t) - _segment_sse(cs, css, t, hi)
        if gain > best_gain:
            best_t, best_gain = t, gain
    return best_t, best_gain


def detect_changepoints(
    x: np.ndarray | pd.Series,
    max_changepoints: int = 3,
    min_segment: int = 8,
    penalty: float | None = None,
) -> list[dict]:
    """Binary segmentation on mean level. Returns accepted splits, sorted by index."""
    values = np.asarray(x, dtype=float)
    n = len(values)
    if n < 2 * min_segment:
        raise ValueError(f"need at least {2 * min_segment} points, got {n}")
    if penalty is None:
        sigma2 = float(np.var(np.diff(values)) / 2.0)  # robust to slow trends
        penalty = 3.0 * sigma2 * math.log(n)
    cs, css = _cumulative(values)

    accepted: list[dict] = []
    queue: list[tuple[int, int]] = [(0, n)]
    while queue and len(accepted) < max_changepoints:
        lo, hi = queue.pop(0)
        if hi - lo < 2 * min_segment:
            continue
        t, gain = _best_split(cs, css, lo, hi, min_segment)
        if t < 0 or gain <= penalty:
            continue
        accepted.append(
            {
                "index": t,
                "gain": gain,
                "mean_before": float(values[lo:t].mean()),
                "mean_after": float(values[t:hi].mean()),
            }
        )
        queue.extend([(lo, t), (t, hi)])
    accepted.sort(key=lambda item: item["index"])
    log_event(logger, "changepoints_detected", count=len(accepted), penalty=penalty)
    return accepted


def changepoint_analysis(series: pd.Series, **kwargs) -> dict:
    """Detect level shifts on a weekly series and label them with week starts."""
    found = detect_changepoints(series.to_numpy(), **kwargs)
    for item in found:
        item["week_start"] = str(pd.Timestamp(series.index[item["index"]]).date())
    return {
        "method": "binary segmentation on level shifts (author-built)",
        "changepoints": found,
        "assumptions": ASSUMPTIONS,
    }
