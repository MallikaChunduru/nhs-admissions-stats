from nhs_stats.stats.seasonality import month_effects, weekday_effects


def test_weekend_deficit_detected_with_ci(session_data):
    _, df, _ = session_data
    result = weekday_effects(df)
    effects = result["effects"].set_index("level")
    for day in ("Sat", "Sun"):
        assert effects.loc[day, "rate_ratio"] < 1.0
        assert effects.loc[day, "ci_high"] < 1.0, "CI should exclude 1 for weekend deficit"
    assert result["reference"] == "Mon"
    assert "Mon" not in effects.index


def test_weekday_ratio_close_to_injected(session_data):
    _, df, _ = session_data
    effects = weekday_effects(df)["effects"].set_index("level")
    # injected Saturday weight 0.115 vs Monday 0.165
    assert abs(effects.loc["Sat", "rate_ratio"] - 0.115 / 0.165) < 0.05


def test_winter_peak_shows_in_month_effects(session_data):
    _, df, _ = session_data
    effects = month_effects(df)["effects"].set_index("level")
    # January is the reference and the injected peak, so July should sit well below 1
    assert effects.loc["7", "rate_ratio"] < 0.9
    assert effects.loc["7", "ci_high"] < 1.0


def test_dispersion_reported(session_data):
    _, df, _ = session_data
    result = weekday_effects(df)
    assert result["dispersion"] > 0
    assert isinstance(result["overdispersed"], bool)
    assert result["assumptions"]
