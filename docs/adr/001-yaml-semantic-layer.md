# ADR-001: KPI definitions live in YAML and compile to code

Date: 2026-08-05. Status: accepted.

## Context

Hospital reporting suffers a specific failure mode: the same KPI is computed
slightly differently in every report. One analyst divides emergency
admissions by all admissions, another excludes day cases, a third copies last
quarter's spreadsheet formula and edits the wrong cell. The numbers drift,
meetings are spent reconciling reports instead of acting on them, and nobody
can say which figure is right because there is no definition to be right
against.

The usual home for KPI formulas is inside notebooks, SQL files and BI
reports, duplicated at each point of use.

## Decision

Every KPI is declared exactly once in kpis/definitions.yml: name, formula
over base columns, grain, allowed dimensions, format, owner and mandatory
caveats. A compiler (src/nhs_stats/semantic.py) turns each definition into a
DuckDB SELECT executed over the pandas frame. Reports, tests, benchmarks and
the CLI all call the compiler; none of them contains a KPI formula.

A lint command (nhs-stats kpi lint) rejects registries with undefined
columns, disallowed functions, duplicate names, unknown dimensions or grains,
and missing caveats. Missing caveats are an error, not a warning, because an
unqualified KPI is how league-table thinking starts.

## Lineage

This is the same idea as dbt metrics (now the dbt semantic layer) and the
semantic models behind Power BI: definitions as governed data, compiled to
queries, rather than formulas as code scattered across reports. This repo
implements a deliberately small version of that pattern in about 200 lines,
which makes the mechanism inspectable and testable.

## Consequences

* One place to review when a definition changes; the change propagates to
  every consumer on the next run.
* Definitions are lintable and diffable in pull requests, so governance is a
  code review activity instead of a committee document.
* The formula language is restricted to a whitelist of aggregate functions.
  Anything fancier (case mix adjustment, windowed rates) needs a code change
  by design: complex logic belongs in reviewed Python, not in YAML strings.
* KPIs that are only valid at a specific grain declare pointwise_only, and
  the report respects it; this fixed a real bug where a provider-level
  occupancy ratio was aggregated across providers into a meaningless number.
