"""Tests that pin down the behaviors documented in the README failure modes."""

import numpy as np
import pandas as pd
import pytest

from nhs_stats.io import weekly_counts
from nhs_stats.stats.changepoint import detect_changepoints
from nhs_stats.stats.trend import stl_decompose, trend_analysis


def test_all_zero_provider_yields_calm_results():
    series = pd.Series(np.zeros(120), index=pd.date_range("2023-01-02", periods=120, freq="W-MON"))
    result = trend_analysis(series)
    assert result["call"] == "no material trend"
    assert detect_changepoints(series.to_numpy()) == []


def test_missing_weeks_are_zero_filled():
    df = pd.DataFrame(
        {
            "week_start": pd.to_datetime(["2023-01-02", "2023-01-16"]),  # week of 01-09 missing
            "provider_code": ["P01", "P01"],
        }
    )
    counts = weekly_counts(df)
    assert len(counts) == 3
    assert counts.loc["2023-01-09"] == 0


def test_short_series_fails_loud_not_wrong():
    series = pd.Series(np.arange(80, dtype=float))
    with pytest.raises(ValueError, match="needs at least"):
        stl_decompose(series, period=52)
