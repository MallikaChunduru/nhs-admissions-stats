import numpy as np
import pandas as pd
import pytest

from nhs_stats.stats.funnel import (
    Z_95,
    binomial_limits,
    funnel,
    overdispersion_phi,
    provider_rates,
)


def test_limits_match_hand_computed_binomial_values():
    # p0 = 0.1, n = 100, z = 1.959964
    # se = sqrt(0.1 * 0.9 / 100) = 0.03
    # limits = 0.1 -/+ 1.959964 * 0.03 = 0.04120108 and 0.15879892
    lo, hi = binomial_limits(0.1, 100.0, Z_95)
    assert lo == pytest.approx(0.04120108, abs=1e-8)
    assert hi == pytest.approx(0.15879892, abs=1e-8)


def test_limits_are_clipped_to_unit_interval():
    lo, hi = binomial_limits(0.05, 10.0, 3.090232)
    assert lo == 0.0
    assert 0.0 < hi < 1.0


def test_phi_close_to_one_for_pure_binomial_data():
    rng = np.random.default_rng(6)
    n = rng.integers(2000, 6000, 12)
    p = rng.binomial(n, 0.1) / n
    phi = overdispersion_phi(p, n, 0.1)
    assert phi < 1.5


def test_funnel_flags_injected_outlier_after_adjustment(session_data):
    _, df, truth = session_data
    table = provider_rates(df, "readmitted_28d")
    result = funnel(table)
    flagged = result["table"].loc[result["table"]["outside_998"], "provider_code"].tolist()
    assert truth["readmission"]["outlier_provider"] in flagged
    assert result["phi_raw"] > 1.0, "injected provider heterogeneity should show as phi > 1"


def test_adjusted_limits_are_wider():
    table = pd.DataFrame(
        {
            "provider_code": [f"P{i}" for i in range(8)],
            "numerator": [50, 60, 45, 70, 90, 55, 30, 120],
            "denominator": [500, 520, 480, 510, 505, 495, 490, 515],
        }
    )
    adjusted = funnel(table, adjust_overdispersion=True)
    raw = funnel(table, adjust_overdispersion=False)
    if adjusted["phi_raw"] > 1.0:
        assert (adjusted["table"]["upper_95"] >= raw["table"]["upper_95"]).all()


def test_funnel_rejects_bad_input():
    with pytest.raises(ValueError, match="funnel input needs"):
        funnel(pd.DataFrame({"provider_code": [], "numerator": []}))
