import pandas as pd
from conftest import small_config

from nhs_stats.generate import generate_admissions


def test_deterministic_for_same_seed(tmp_path):
    cfg = small_config(tmp_path, n_weeks=40, scale=0.2)
    df1, t1 = generate_admissions(cfg)
    df2, t2 = generate_admissions(cfg)
    pd.testing.assert_frame_equal(df1, df2)
    assert t1 == t2


def test_seed_changes_output(tmp_path):
    a, _ = generate_admissions(small_config(tmp_path, n_weeks=40, scale=0.2))
    b, _ = generate_admissions(small_config(tmp_path, n_weeks=40, scale=0.2, seed=7))
    assert len(a) != len(b) or not a.equals(b)


def test_schema_and_ranges(session_data):
    _, df, truth = session_data
    expected = {
        "admission_id", "admission_date", "week_start", "provider_code",
        "specialty", "is_emergency", "is_weekend", "los_days",
        "readmitted_28d", "beds",
    }
    assert set(df.columns) == expected
    assert df.notna().all().all()
    assert (df["los_days"] > 0).all()
    assert df["is_emergency"].isin([0, 1]).all()
    assert truth["simulation"] is True


def test_weekend_deficit_is_injected(session_data):
    _, df, truth = session_data
    share = df["is_weekend"].mean()
    assert share < 2 / 7
    assert abs(share - truth["weekend_share_target"]) < 0.02


def test_changepoint_uplift_visible(session_data):
    _, df, truth = session_data
    cp = truth["changepoint"]
    prov = df[df["provider_code"] == cp["provider"]]
    weekly = prov.groupby("week_start").size().sort_index()
    before = weekly.iloc[: cp["week_index"]].mean()
    after = weekly.iloc[cp["week_index"] :].mean()
    assert after / before > 1.2
