"""Load and save helpers plus the DuckDB bridge used by the semantic layer."""

from __future__ import annotations

import json
from pathlib import Path

import duckdb
import pandas as pd

from .logging_conf import get_logger, log_event

logger = get_logger(__name__)

DATE_COLUMNS = ["admission_date", "week_start"]


def save_admissions(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False)
    log_event(logger, "saved_admissions", path=str(path), rows=len(df))


def load_admissions(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path, parse_dates=DATE_COLUMNS)
    log_event(logger, "loaded_admissions", path=str(path), rows=len(df))
    return df


def duckdb_conn(df: pd.DataFrame, table: str = "admissions") -> duckdb.DuckDBPyConnection:
    """Register a pandas frame as a DuckDB view so compiled KPI SQL can run on it."""
    con = duckdb.connect()
    con.register(table, df)
    return con


def weekly_counts(df: pd.DataFrame, provider: str | None = None) -> pd.Series:
    """Weekly admission counts, optionally for a single provider.

    Missing weeks are reindexed to zero so time series methods see a regular grid.
    """
    sub = df if provider is None else df[df["provider_code"] == provider]
    counts = sub.groupby("week_start").size().sort_index()
    if len(counts) > 1:
        full = pd.date_range(counts.index.min(), counts.index.max(), freq="W-MON")
        counts = counts.reindex(full, fill_value=0)
    counts.name = "admissions"
    return counts


def write_json(obj: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, default=str) + "\n")


def read_json(path: Path) -> dict:
    return json.loads(path.read_text())
