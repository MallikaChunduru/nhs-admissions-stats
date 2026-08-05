import numpy as np
import pytest

from nhs_stats.semantic import (
    compile_sql,
    compute,
    formula_identifiers,
    lint,
    load_registry,
    registry_from_dict,
)


def _bad_registry(**kpi_overrides):
    kpi = dict(
        name="demo",
        formula="AVG(los_days)",
        grain="week",
        dimensions=["provider_code"],
        format="days",
        owner="someone",
        caveats=["a caveat"],
    )
    kpi.update(kpi_overrides)
    return registry_from_dict(
        {"table": "admissions", "base_columns": ["los_days", "provider_code"], "kpis": [kpi]}
    )


def test_shipped_registry_lints_clean(session_data):
    cfg, _, _ = session_data
    assert lint(load_registry(cfg.kpi_file)) == []


def test_formula_identifiers_separates_functions():
    cols, funcs = formula_identifiers("SUM(is_emergency) * 1.0 / COUNT(*)")
    assert cols == {"is_emergency"}
    assert funcs == {"SUM", "COUNT"}


def test_lint_flags_undefined_column():
    issues = lint(_bad_registry(formula="AVG(mystery_column)"))
    assert any("undefined column" in i["message"] for i in issues)


def test_lint_flags_duplicates_and_missing_caveats():
    reg = registry_from_dict(
        {
            "base_columns": ["los_days"],
            "kpis": [
                {"name": "x", "formula": "AVG(los_days)", "caveats": ["c"], "owner": "o",
                 "format": "days"},
                {"name": "x", "formula": "AVG(los_days)", "caveats": [], "owner": "o",
                 "format": "days"},
            ],
        }
    )
    messages = [i["message"] for i in lint(reg)]
    assert any("duplicate" in m for m in messages)
    assert any("missing caveats" in m for m in messages)


def test_lint_flags_disallowed_function():
    issues = lint(_bad_registry(formula="EXP(los_days)"))
    assert any("function not allowed" in i["message"] for i in issues)


def test_compiled_kpi_matches_pandas(session_data):
    cfg, df, _ = session_data
    reg = load_registry(cfg.kpi_file)
    out = compute(df, reg, "emergency_admission_rate", grain="overall", dimensions=[])
    assert len(out) == 1
    assert out.loc[0, "value"] == pytest.approx(df["is_emergency"].mean(), abs=1e-12)
    assert out.loc[0, "n_admissions"] == len(df)


def test_median_matches_numpy(session_data):
    cfg, df, _ = session_data
    reg = load_registry(cfg.kpi_file)
    out = compute(df, reg, "median_length_of_stay", grain="overall", dimensions=[])
    assert out.loc[0, "value"] == pytest.approx(float(np.median(df["los_days"])), abs=1e-9)


def test_week_grain_row_count(session_data):
    cfg, df, _ = session_data
    reg = load_registry(cfg.kpi_file)
    out = compute(df, reg, "mean_length_of_stay", dimensions=[])
    assert len(out) == df["week_start"].nunique()
    assert set(out.columns) == {"period", "value", "n_admissions"}


def test_undeclared_dimension_rejected(session_data):
    cfg, df, _ = session_data
    reg = load_registry(cfg.kpi_file)
    with pytest.raises(ValueError, match="not declared"):
        compile_sql(reg, "bed_occupancy_proxy", dimensions=["specialty"])


def test_occupancy_proxy_plausible(session_data):
    cfg, df, _ = session_data
    reg = load_registry(cfg.kpi_file)
    out = compute(df, reg, "bed_occupancy_proxy")
    assert out["value"].between(0.2, 2.5).all()
    assert 0.7 < out["value"].median() < 1.3


def test_pointwise_only_flag_is_parsed(session_data):
    cfg, _, _ = session_data
    reg = load_registry(cfg.kpi_file)
    assert reg.get("bed_occupancy_proxy").pointwise_only is True
    assert reg.get("mean_length_of_stay").pointwise_only is False
