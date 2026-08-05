import pandas as pd
import pytest

from nhs_stats.stats.variance import decompose


def _frame(rows):
    return pd.DataFrame(rows, columns=["segment", "volume", "rate"])


def test_pure_rate_change_lands_entirely_in_rate_effect():
    plan = _frame([("med", 100, 4.0), ("surg", 50, 6.0)])
    actual = _frame([("med", 100, 5.0), ("surg", 50, 6.0)])
    result = decompose(plan, actual)
    assert result["volume_effect"] == pytest.approx(0.0)
    assert result["mix_effect"] == pytest.approx(0.0)
    assert result["rate_effect"] == pytest.approx(100.0)
    assert result["total_variance"] == pytest.approx(100.0)


def test_volume_growth_has_positive_volume_effect():
    plan = _frame([("med", 100, 4.0), ("surg", 50, 6.0)])
    actual = _frame([("med", 110, 4.0), ("surg", 55, 6.0)])
    result = decompose(plan, actual)
    assert result["volume_effect"] > 0
    assert result["total_variance"] == pytest.approx(70.0)


def test_new_segment_enters_with_zero_plan_volume():
    plan = _frame([("med", 100, 4.0)])
    actual = _frame([("med", 100, 4.0), ("paeds", 20, 2.0)])
    result = decompose(plan, actual)
    seg = result["by_segment"].set_index("segment")
    assert seg.loc["paeds", "volume_plan"] == 0.0
    assert result["total_variance"] == pytest.approx(40.0)


def test_missing_columns_rejected():
    with pytest.raises(ValueError, match="missing columns"):
        decompose(pd.DataFrame({"segment": [], "volume": []}), _frame([]))


def test_components_reconcile_exactly_to_total():
    # volume, mix and rate all move at once: the acid test
    plan = _frame([("med", 100, 4.0), ("surg", 50, 6.0), ("cardio", 30, 5.0)])
    actual = _frame([("med", 130, 4.4), ("surg", 45, 5.5), ("cardio", 40, 5.2)])
    result = decompose(plan, actual)
    total = result["volume_effect"] + result["mix_effect"] + result["rate_effect"]
    assert total == pytest.approx(result["total_variance"], abs=1e-9)
    assert abs(result["reconciliation_residual"]) < 1e-9


def test_pure_volume_scenario_is_not_double_counted():
    # 10 percent more of everything at plan rates: all volume, zero mix
    plan = _frame([("med", 100, 4.0), ("surg", 50, 6.0)])
    actual = _frame([("med", 110, 4.0), ("surg", 55, 6.0)])
    result = decompose(plan, actual)
    assert result["volume_effect"] == pytest.approx(70.0)
    assert result["mix_effect"] == pytest.approx(0.0)
    assert result["rate_effect"] == pytest.approx(0.0)
