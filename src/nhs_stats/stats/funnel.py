"""Funnel plots for provider comparison. Author-built.

Mechanism, established practice in healthcare performance monitoring and
popularized by Spiegelhalter: plot each provider's rate against its volume
and overlay control limits around the pooled rate p0,

    limit(n) = p0 +/- z * sqrt(p0 * (1 - p0) / n).

Providers inside the limits are statistically indistinguishable from the
pooled rate at their volume. Small providers get wide limits instead of being
ranked on noise, which is the honest alternative to a league table.

Overdispersion: real provider data usually varies more than binomial. We
estimate a multiplicative factor phi from winsorized z scores and, when phi
exceeds 1, widen the limits by sqrt(phi) so common-cause variation between
providers is not flagged as signal.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from ..logging_conf import get_logger, log_event

logger = get_logger(__name__)

Z_95 = 1.959964
Z_998 = 3.090232

ASSUMPTIONS = [
    "No case mix adjustment: a flagged provider may simply serve a "
    "different population.",
    "Limits assume independent binary outcomes within each provider.",
    "Overdispersion is handled multiplicatively from winsorized z scores "
    "(10 percent in each tail), a conventional but not optimal choice.",
    "The pooled rate treats all providers as one system; if the system "
    "itself is failing, being inside the funnel is no comfort.",
]


def binomial_limits(p0: float, n: np.ndarray | float, z: float, phi: float = 1.0):
    """Control limits around p0 at denominator n, widened by sqrt(phi)."""
    se = np.sqrt(p0 * (1.0 - p0) / np.asarray(n, dtype=float)) * math.sqrt(phi)
    return np.clip(p0 - z * se, 0.0, 1.0), np.clip(p0 + z * se, 0.0, 1.0)


def overdispersion_phi(p: np.ndarray, n: np.ndarray, p0: float, winsor: float = 0.1) -> float:
    """Multiplicative overdispersion from winsorized z scores. Floor is 1."""
    z = (np.asarray(p, float) - p0) / np.sqrt(p0 * (1.0 - p0) / np.asarray(n, float))
    lo, hi = np.quantile(z, [winsor, 1.0 - winsor])
    z_w = np.clip(z, lo, hi)
    return max(1.0, float(np.mean(z_w**2)))


def provider_rates(df: pd.DataFrame, flag_col: str, provider_col: str = "provider_code"):
    """Numerator, denominator and rate per provider for a binary outcome column."""
    grouped = df.groupby(provider_col)[flag_col].agg(numerator="sum", denominator="count")
    grouped["rate"] = grouped["numerator"] / grouped["denominator"]
    return grouped.reset_index()


def funnel(table: pd.DataFrame, adjust_overdispersion: bool = True) -> dict:
    """Funnel analysis for a table with columns [provider_code, numerator, denominator].

    Returns the annotated table, pooled rate, phi, flags at 95 and 99.8
    percent control limits and a smooth limit curve for plotting.
    """
    required = {"provider_code", "numerator", "denominator"}
    if not required.issubset(table.columns):
        raise ValueError(f"funnel input needs columns {sorted(required)}")
    out = table.copy()
    out["rate"] = out["numerator"] / out["denominator"]
    p0 = float(out["numerator"].sum() / out["denominator"].sum())
    phi_raw = overdispersion_phi(out["rate"].to_numpy(), out["denominator"].to_numpy(), p0)
    phi = phi_raw if adjust_overdispersion else 1.0

    n = out["denominator"].to_numpy()
    for label, z in (("95", Z_95), ("998", Z_998)):
        lo, hi = binomial_limits(p0, n, z, phi)
        out[f"lower_{label}"] = lo
        out[f"upper_{label}"] = hi
        out[f"outside_{label}"] = (out["rate"] < lo) | (out["rate"] > hi)

    grid = np.linspace(max(10, n.min() * 0.5), n.max() * 1.1, 200)
    lo95, hi95 = binomial_limits(p0, grid, Z_95, phi)
    lo998, hi998 = binomial_limits(p0, grid, Z_998, phi)
    curve = pd.DataFrame(
        {"n": grid, "lower_95": lo95, "upper_95": hi95, "lower_998": lo998, "upper_998": hi998}
    )
    log_event(logger, "funnel_computed", providers=len(out), p0=p0, phi=phi,
              outside_998=int(out["outside_998"].sum()))
    return {
        "table": out,
        "p0": p0,
        "phi": phi,
        "phi_raw": phi_raw,
        "adjusted": adjust_overdispersion and phi_raw > 1.0,
        "curve": curve,
        "assumptions": ASSUMPTIONS,
    }
