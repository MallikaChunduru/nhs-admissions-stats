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
