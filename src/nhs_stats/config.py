"""Runtime configuration.

Nothing is hardcoded: paths, seeds and scales come from NHS_STATS_* environment
variables, with documented defaults suitable for the committed quickstart.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

_PREFIX = "NHS_STATS_"


def _env(name: str, default: str) -> str:
    return os.environ.get(_PREFIX + name, default)


@dataclass(frozen=True)
class Config:
    """All knobs for data generation, analysis and reporting."""

    seed: int
    n_providers: int
    n_weeks: int
    scale: float
    data_dir: Path
    reports_dir: Path
    kpi_file: Path

    @classmethod
    def from_env(cls, root: Path | None = None) -> Config:
        root = root or Path(_env("ROOT", "."))
        return cls(
            seed=int(_env("SEED", "42")),
            n_providers=int(_env("PROVIDERS", "8")),
            n_weeks=int(_env("WEEKS", "156")),
            scale=float(_env("SCALE", "1.0")),
            data_dir=root / _env("DATA_DIR", "data"),
            reports_dir=root / _env("REPORTS_DIR", "reports"),
            kpi_file=root / _env("KPI_FILE", "kpis/definitions.yml"),
        )

    @property
    def admissions_path(self) -> Path:
        return self.data_dir / "admissions.csv"

    @property
    def truth_path(self) -> Path:
        return self.data_dir / "truth.json"

    @property
    def figures_dir(self) -> Path:
        return self.reports_dir / "figures"
