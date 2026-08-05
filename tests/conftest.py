from pathlib import Path

import pytest

from nhs_stats.config import Config
from nhs_stats.generate import generate_admissions


def small_config(tmp_path: Path, **overrides) -> Config:
    defaults = dict(
        seed=42,
        n_providers=8,
        n_weeks=120,
        scale=0.4,
        data_dir=tmp_path / "data",
        reports_dir=tmp_path / "reports",
        kpi_file=Path(__file__).resolve().parents[1] / "kpis" / "definitions.yml",
    )
    defaults.update(overrides)
    return Config(**defaults)


@pytest.fixture(scope="session")
def session_data(tmp_path_factory):
    """One shared synthetic dataset for the whole test session."""
    tmp = tmp_path_factory.mktemp("shared")
    cfg = small_config(tmp)
    df, truth = generate_admissions(cfg)
    return cfg, df, truth
