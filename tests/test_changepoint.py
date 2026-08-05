import numpy as np
import pandas as pd

from nhs_stats.io import weekly_counts
from nhs_stats.stats.changepoint import changepoint_analysis, detect_changepoints


def test_detects_known_level_shift_within_tolerance():
    rng = np.random.default_rng(3)
    x = np.concatenate([rng.normal(100, 10, 60), rng.normal(130, 10, 60)])
    found = detect_changepoints(x)
    assert len(found) >= 1
    best = max(found, key=lambda item: item["gain"])
    assert abs(best["index"] - 60) <= 3
    assert best["mean_after"] > best["mean_before"]


def test_flat_noise_yields_no_changepoints():
    rng = np.random.default_rng(4)
    assert detect_changepoints(rng.normal(100, 10, 120)) == []


def test_recovers_injected_changepoint_from_synthetic_set(session_data):
    _, df, truth = session_data
    cp = truth["changepoint"]
    series = weekly_counts(df, provider=cp["provider"])
    result = changepoint_analysis(series)
    assert result["changepoints"], "injected changepoint was not detected"
    best = max(result["changepoints"], key=lambda item: item["gain"])
    assert abs(best["index"] - cp["week_index"]) <= 4


def test_labels_week_start():
    rng = np.random.default_rng(5)
    values = np.concatenate([rng.normal(50, 5, 40), rng.normal(80, 5, 40)])
    idx = pd.date_range("2023-01-02", periods=80, freq="W-MON")
    result = changepoint_analysis(pd.Series(values, index=idx))
    assert result["changepoints"][0]["week_start"].startswith("2023")
