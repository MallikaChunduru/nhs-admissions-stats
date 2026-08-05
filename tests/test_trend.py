import numpy as np
import pandas as pd
import pytest

from nhs_stats.io import weekly_counts
from nhs_stats.stats.trend import mann_kendall, sens_slope, stl_decompose, trend_analysis


def test_mann_kendall_hand_computed_small_case():
    result = mann_kendall(np.array([1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0]))
    # all 28 pairs increase, so S = n(n-1)/2 = 28 and variance has no tie term
    assert result["s"] == 28
    assert result["var_s"] == pytest.approx(8 * 7 * 21 / 18)
    assert result["direction"] == "increasing"


def test_mann_kendall_detects_known_trend():
    rng = np.random.default_rng(1)
    x = 0.5 * np.arange(120) + rng.normal(0, 5, 120)
    result = mann_kendall(x)
    assert result["direction"] == "increasing"
    assert result["p_value"] < 0.01


def test_mann_kendall_flat_noise_is_not_significant():
    rng = np.random.default_rng(2)
    result = mann_kendall(rng.normal(0, 5, 120))
    assert result["direction"] == "no trend"
    assert result["p_value"] > 0.05


def test_sens_slope_recovers_exact_line():
    x = 3.0 + 0.7 * np.arange(50)
    assert sens_slope(x) == pytest.approx(0.7)


def test_stl_rejects_short_series():
    series = pd.Series(np.arange(60, dtype=float))
    with pytest.raises(ValueError, match="at least 105"):
        stl_decompose(series, period=52)


def test_trend_analysis_recovers_injected_trend(session_data):
    _, df, truth = session_data
    series = weekly_counts(df, provider=truth["trend"]["provider"])
    result = trend_analysis(series)
    assert result["call"] == truth["trend"]["direction"]
    assert result["sens_slope_per_week"] > 0
    assert result["relative_change_over_window"] > 0.15
    assert result["assumptions"]


def test_trend_analysis_stable_provider_no_trend(session_data):
    _, df, _ = session_data
    series = weekly_counts(df, provider="P01")
    result = trend_analysis(series)
    # raw Mann-Kendall flags a 4 percent drift at absurd significance, which
    # is the documented autocorrelation trap; the practical call must not
    assert result["call"] == "no material trend"
    assert result["mann_kendall"]["p_value"] < 0.05
