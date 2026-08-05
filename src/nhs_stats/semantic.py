"""Compile governed KPI definitions into executable DuckDB SQL.

Each KPI is declared once in kpis/definitions.yml. This module validates the
registry (lint) and compiles each formula into a SELECT over the registered
pandas frame, so every report, test and benchmark computes a KPI from the same
single definition. No formula is ever copy-pasted into a report.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import yaml

from .io import duckdb_conn
from .logging_conf import get_logger, log_event

logger = get_logger(__name__)

ALLOWED_FUNCTIONS = {"SUM", "COUNT", "AVG", "MEDIAN", "MIN", "MAX", "STDDEV", "COALESCE", "NULLIF"}
SQL_WORDS = {"CASE", "WHEN", "THEN", "ELSE", "END", "AND", "OR", "NOT", "NULL", "IS", "IN", "AS"}
ALLOWED_FORMATS = {"percent", "days", "count", "ratio", "rate"}
TIME_GRAINS: dict[str, str | None] = {
    "week": "week_start",
    "month": "DATE_TRUNC('month', admission_date)",
    "overall": None,
}
_IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


@dataclass(frozen=True)
class Kpi:
    name: str
    label: str
    description: str
    formula: str
    grain: str
    dimensions: tuple[str, ...]
    format: str
    owner: str
    caveats: tuple[str, ...]
    pointwise_only: bool = False
    """True when the formula is only valid at its declared grain and
    dimensions, for example a ratio built on a group-level attribute."""


@dataclass(frozen=True)
class Registry:
    table: str
    base_columns: tuple[str, ...]
    kpis: tuple[Kpi, ...]

    def get(self, name: str) -> Kpi:
        for kpi in self.kpis:
            if kpi.name == name:
                return kpi
        raise KeyError(f"KPI not defined: {name!r}")

    @property
    def names(self) -> list[str]:
        return [k.name for k in self.kpis]


def registry_from_dict(data: dict) -> Registry:
    kpis = tuple(
        Kpi(
            name=str(item.get("name", "")),
            label=str(item.get("label", item.get("name", ""))),
            description=str(item.get("description", "")),
            formula=str(item.get("formula", "")),
            grain=str(item.get("grain", "week")),
            dimensions=tuple(item.get("dimensions", []) or []),
            format=str(item.get("format", "")),
            owner=str(item.get("owner", "")),
            caveats=tuple(item.get("caveats", []) or []),
            pointwise_only=bool(item.get("pointwise_only", False)),
        )
        for item in data.get("kpis", [])
    )
    return Registry(
        table=str(data.get("table", "admissions")),
        base_columns=tuple(data.get("base_columns", [])),
        kpis=kpis,
    )


def load_registry(path: Path) -> Registry:
    registry = registry_from_dict(yaml.safe_load(Path(path).read_text()))
    log_event(logger, "loaded_kpi_registry", path=str(path), kpis=len(registry.kpis))
    return registry


def formula_identifiers(formula: str) -> tuple[set[str], set[str]]:
    """Split formula tokens into (column references, function calls)."""
    columns: set[str] = set()
    functions: set[str] = set()
    for match in _IDENT.finditer(formula):
        token = match.group(0)
        rest = formula[match.end():].lstrip()
        if rest.startswith("("):
            functions.add(token.upper())
        elif token.upper() not in SQL_WORDS:
            columns.add(token)
    return columns, functions


def lint(registry: Registry) -> list[dict]:
    """Return governance issues. Empty list means the registry is clean."""
    issues: list[dict] = []

    def add(kpi_name: str, severity: str, message: str) -> None:
        issues.append({"kpi": kpi_name, "severity": severity, "message": message})

    seen: set[str] = set()
    for kpi in registry.kpis:
        if kpi.name in seen:
            add(kpi.name, "error", "duplicate KPI name")
        seen.add(kpi.name)
        if not kpi.name:
            add(kpi.name, "error", "missing name")
        if ";" in kpi.formula or "--" in kpi.formula:
            add(kpi.name, "error", "formula must be a single SQL expression")
        columns, functions = formula_identifiers(kpi.formula)
        for col in sorted(columns - set(registry.base_columns)):
            add(kpi.name, "error", f"undefined column in formula: {col}")
        for fn in sorted(functions - ALLOWED_FUNCTIONS):
            add(kpi.name, "error", f"function not allowed: {fn}")
        for dim in kpi.dimensions:
            if dim not in registry.base_columns:
                add(kpi.name, "error", f"unknown dimension: {dim}")
        if kpi.grain not in TIME_GRAINS:
            add(kpi.name, "error", f"unknown grain: {kpi.grain}")
        if not kpi.caveats:
            add(kpi.name, "error", "missing caveats: every KPI must state its limits")
        if not kpi.owner:
            add(kpi.name, "warning", "missing owner")
        if kpi.format not in ALLOWED_FORMATS:
            add(kpi.name, "warning", f"unknown format: {kpi.format}")
    log_event(logger, "kpi_lint", issues=len(issues))
    return issues


def compile_sql(
    registry: Registry,
    name: str,
    grain: str | None = None,
    dimensions: list[str] | None = None,
) -> str:
    """Compile one KPI definition into a DuckDB SELECT statement."""
    kpi = registry.get(name)
    grain = grain or kpi.grain
    if grain not in TIME_GRAINS:
        raise ValueError(f"unknown grain {grain!r}, expected one of {sorted(TIME_GRAINS)}")
    dims = list(kpi.dimensions) if dimensions is None else list(dimensions)
    for dim in dims:
        if dim not in kpi.dimensions:
            raise ValueError(f"dimension {dim!r} is not declared for KPI {name!r}")
    select: list[str] = []
    group: list[str] = []
    time_expr = TIME_GRAINS[grain]
    if time_expr is not None:
        select.append(f"{time_expr} AS period")
        group.append(time_expr)
    select.extend(dims)
    group.extend(dims)
    select.append(f"{kpi.formula} AS value")
    select.append("COUNT(*) AS n_admissions")
    sql = f"SELECT {', '.join(select)} FROM {registry.table}"
    if group:
        sql += f" GROUP BY {', '.join(group)} ORDER BY {', '.join(group)}"
    return sql


def compute(
    df: pd.DataFrame,
    registry: Registry,
    name: str,
    grain: str | None = None,
    dimensions: list[str] | None = None,
) -> pd.DataFrame:
    """Execute one compiled KPI over a pandas frame via DuckDB."""
    sql = compile_sql(registry, name, grain=grain, dimensions=dimensions)
    con = duckdb_conn(df, table=registry.table)
    try:
        out = con.execute(sql).df()
    finally:
        con.close()
    log_event(logger, "computed_kpi", kpi=name, rows=len(out), grain=grain or "default")
    return out


def compute_all(df: pd.DataFrame, registry: Registry, grain: str | None = None) -> dict:
    """Compute every registered KPI, keyed by name."""
    return {k.name: compute(df, registry, k.name, grain=grain) for k in registry.kpis}
