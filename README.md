# nhs-admissions-stats

**A governed KPI semantic layer plus a validated statistical engine for hospital admissions: on a labeled 156 week simulation it recovers the injected changepoint to within 1 week, flags exactly the one injected outlier provider, and passes 6 of 6 known-answer validation checks.**

[![CI](https://github.com/MallikaChunduru/nhs-admissions-stats/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/MallikaChunduru/nhs-admissions-stats/actions/workflows/ci.yml)
[![coverage](https://img.shields.io/badge/coverage-96%25-brightgreen)](#quickstart)
[![license](https://img.shields.io/badge/license-MIT-blue)](LICENSE)
[![validation](https://img.shields.io/badge/known--answer_checks-6%2F6_passed-brightgreen)](reports/validation.json)
[![changepoint](https://img.shields.io/badge/changepoint_error-1_week-brightgreen)](reports/validation.json)

## What this solves

* **KPI drift.** Every KPI (emergency admission rate, length of stay, 28 day readmissions, occupancy proxy, weekend share) is defined once in [kpis/definitions.yml](kpis/definitions.yml) and compiled to DuckDB SQL, so every report, test and benchmark computes from the same definition. `nhs-stats kpi lint` rejects undefined columns, duplicate names and missing caveats.
* **League table injustice.** Provider comparison uses funnel plots with overdispersion-adjusted control limits instead of rankings, so small providers are not punished for noise.
* **Unverifiable methods.** Every statistical method is validated against a labeled synthetic dataset with injected trend, seasonality, changepoint and outlier providers; detection accuracy is committed in [reports/validation.json](reports/validation.json).

## Executive summary

NHS-style reporting has a quiet integrity problem. The same KPI is computed slightly differently in every report: one analyst's readmission rate excludes day cases, another's does not, and the numbers disagree in front of a board that needs to make a staffing decision. Meanwhile provider comparisons get published as league tables, where a 40 bed community provider swings between "best" and "worst" quartile on a handful of cases while a large acute trust sits comfortably mid-table on volume alone. Neither failure is malicious; both come from formulas living in individual reports and from rankings that ignore denominators.

This repo attacks the mechanism rather than the symptom. Each KPI is declared exactly once in YAML with its formula, grain, owner and mandatory caveats, and a small compiler (about 200 lines in [src/nhs_stats/semantic.py](src/nhs_stats/semantic.py)) turns that declaration into DuckDB SQL executed over the admissions data. No report in this project contains a KPI formula. On top of that sits a statistical engine that prints its assumptions with every result: STL plus Mann-Kendall trend calls that separate statistical from practical significance, binary-segmentation changepoint detection, plan versus actual variance decomposed into volume, mix and rate, weekday and month effects with confidence intervals, and funnel plots for provider comparison with an explicit overdispersion factor.

The claims are measured, not asserted. On the committed validation run (155,878 simulated admissions, 8 providers, 156 weeks, seed 42), the engine recovered the injected changepoint 1 week from its true position (tolerance 4), called the injected upward trend correctly with zero false trend calls across 6 stable providers, reconciled the variance decomposition to a residual of -3.6e-11 bed days, recovered the injected Saturday admission deficit as a rate ratio of 0.6991 against a true 0.697 with a CI of [0.6859, 0.7126], and flagged exactly the one injected readmission outlier (P07) outside the 99.8 percent funnel limits. Data note: a real NHS England extract was attempted first but could not be retrieved in this build environment (details in [Security and compliance](#security-and-compliance)), so all data here is a clearly labeled, seeded simulation.

## Architecture

```mermaid
flowchart LR
    defs["kpis/definitions.yml\n(one definition per KPI)"] --> lintcmd["nhs-stats kpi lint"]
    defs --> compiler["semantic.py\ncompiles YAML to DuckDB SQL"]
    gen["generate.py\nseeded simulation + truth labels"] --> data[("admissions.csv")]
    data --> compiler
    compiler --> engine["stats engine\ntrend | changepoint | variance\nseasonality | funnel"]
    truth["truth.json\ninjected effects"] --> gate{"VALIDATION GATE\n6 known-answer checks\nreports/validation.json"}
    engine --> gate
    gate -->|all pass| report["report.md + figures\n(assumptions printed)"]
    compiler --> gold["gold KPI outputs (csv)"]
```

## Tech stack

| Layer | Choice | Why |
| --- | --- | --- |
| Language | Python 3.10+ | standard for health analytics teams |
| Data frames | pandas + NumPy | record-level simulation and wrangling |
| KPI execution | DuckDB over registered frames | compiled SQL, zero infrastructure |
| Definitions | YAML + PyYAML | diffable, lintable governance |
| Statistics | statsmodels (STL, Poisson GLM) + author-built tests | see provenance below |
| Charts | matplotlib | labeled PNGs committed with the report |
| Quality | pytest + coverage, ruff, GitHub Actions | 55 tests, 96 percent coverage |

Provenance of the statistics, so credit lands where it belongs:

* **statsmodels provides** STL decomposition and the Poisson GLM fitting.
* **Author-built in this repo:** the Mann-Kendall test with tie correction, Sen's slope, the practical-significance trend call, binary segmentation changepoint detection, the volume/mix/rate variance decomposition, funnel control limits with winsorized overdispersion adjustment, the KPI compiler and lint, and all validation logic.

## Quickstart

```bash
git clone https://github.com/MallikaChunduru/nhs-admissions-stats.git
cd nhs-admissions-stats
python -m venv .venv && source .venv/bin/activate
pip install --upgrade pip && pip install -e .

nhs-stats generate                 # seeded synthetic dataset + truth labels
nhs-stats kpi lint                 # governance checks on definitions.yml
nhs-stats kpi compute --name emergency_admission_rate --grain month --by provider_code
nhs-stats analyze trend --provider P03
nhs-stats report                   # reports/report.md + figures
nhs-stats validate                 # known-answer checks -> reports/validation.json
```

Everything is configurable through environment variables (`NHS_STATS_SEED`, `NHS_STATS_WEEKS`, `NHS_STATS_PROVIDERS`, `NHS_STATS_SCALE`, `NHS_STATS_ROOT`, ...); defaults reproduce the committed artifacts exactly. Tests: `pytest --cov=nhs_stats --cov-report=term`.

## Sample output

![Terminal capture of nhs-stats kpi lint and nhs-stats validate, ending with 6 of 6 known-answer checks passed](docs/images/cli_lint_validate.png)

Verbatim output of the governance lint (6 KPIs, 0 issues) and the known-answer validation suite on the committed seeded dataset (155,878 rows), ending with `"passed": 6, "total": 6`. The middle of the validate output is elided in the image; the full JSON is committed at [reports/validation.json](reports/validation.json). Regenerate with `python scripts/make_readme_images.py`.

![28 day readmission funnel by provider](reports/figures/funnel_readmission.png)

The committed funnel plot above shows the injected outlier P07 as the only provider outside the widened 99.8 percent limits, with the overdispersion factor printed in the title. The STL decomposition for the injected-trend provider is below.

![STL decomposition of weekly admissions for provider P03, showing trend, seasonal and residual components](reports/figures/stl_P03.png)

Both figures are produced by `nhs-stats report` from the committed seeded dataset, not drawn by hand.

## Performance under load

Methodology: `python benchmark/run_benchmarks.py` runs the complete pipeline (generate, save, load, compute all six KPIs weekly, all five statistical methods, full report, validation) in a temporary directory at 1x and 10x scale, single process, seed 42, on 2 vCPUs. Raw JSON: [benchmark/results/results.json](benchmark/results/results.json).

| Scale | Rows | CSV size | Full pipeline | Validation |
| --- | --- | --- | --- | --- |
| 1x | 155,878 | 9.6 MB | 5.80 s | 6/6 passed |
| 10x | 1,557,804 | 98.5 MB | 27.59 s | 6/6 passed |

Honest degradation note: 10x the rows costs 4.8x the wall time, not 10x, because the weekly series length is fixed so STL, changepoint and funnel barely grow, while generation, CSV IO and the record-level GLM aggregation scale roughly linearly; at 100x scale the CSV format itself would dominate and moving io.py to Parquet is the named fix.

## Architecture decisions

* [ADR-001: KPI definitions live in YAML and compile to code](docs/adr/001-yaml-semantic-layer.md) (the dbt-metrics / Power BI semantic model idea, implemented small)
* [ADR-002: funnel plots with overdispersion adjustment, not league tables](docs/adr/002-funnel-plots-over-league-tables.md)

## Intentionally out of scope

* No interactive dashboard in this repo (the resume already has one); trigger: when the KPI layer stabilizes, point Power BI at the gold outputs.
* No case mix or risk adjustment: it needs clinical covariates the simulation does not model, and pretending otherwise would be worse than the caveat.
* No forecasting: this is a measurement and monitoring engine, not a prediction service.
* No real patient data, by design (see below).

## Security and compliance

* **Data provenance, stated plainly:** a real NHS England open-data extract was attempted first, using the only network tool permitted in the build environment, on 2026-08-05: the A&E statistics landing page (`https://www.england.nhs.uk/statistics/statistical-work-areas/ae-waiting-times-and-activity/ae-attendances-and-emergency-admissions-2025-26/`) timed out, and the direct monthly CSV (`https://www.england.nhs.uk/statistics/wp-content/uploads/sites/2/2025/05/Monthly-AE-April-2025.csv`) returned as an undecodable binary stream. The committed fallback is the seeded synthetic generator; every output labels the data as SIMULATION and `data/truth.json` records the injected effects. No real patients, no real organisations, no identifiers.
* **Small-number suppression:** counts from 1 to 4 are rendered as `<5` in report tables (see `suppress_count` in [src/nhs_stats/report.py](src/nhs_stats/report.py)), the standard disclosure-control practice for health data, applied here even though the data is synthetic so the habit survives contact with real data.
* No credentials, no network calls at runtime or in CI, structured JSON logs contain aggregates only.

## Failure modes

| Failure | Detection | Behavior | Recovery |
| --- | --- | --- | --- |
| Series shorter than two seasonal cycles | length check in `stl_decompose` | raises ValueError naming the minimum (105 weeks); CLI exits 2 with a JSON error | extend the window or analyse monthly |
| All-zero provider | tie-corrected MK variance collapses to 0; changepoint penalty floors | "no material trend", no changepoints, no crash (pinned in tests/test_failure_modes.py) | none needed |
| Missing weeks in the data | `weekly_counts` reindexes to the full Monday grid | gaps become explicit zeros so series methods see a regular grid | investigate upstream extract |
| KPI formula references a missing column | `nhs-stats kpi lint` before any execution | exit code 1 listing the undefined column; CI runs the lint | fix definitions.yml |
| Provider rates more variable than binomial | winsorized phi estimate in funnel | limits widened by sqrt(phi), widening printed on the chart | investigate flagged providers only |

## Hardest problem solved

The variance decomposition bug. First implementation computed the mix effect as `(actual_volume_i - plan_volume_i) * plan_rate_i`, which looks obviously right and is wrong. Symptom: in a pure volume scenario (10 percent more activity at plan rates) the reconciliation test failed with components overshooting the total variance by exactly the volume effect; the JSON log read `"total": 70.0, "volume": 70.0, "mix": 70.0, "residual": -70.0`. Root cause: overall growth is embedded in every segment, so comparing actual volumes against raw plan volumes counts the volume shift once in the volume term and again in mix. The fix scales plan volumes to the actual total (`plan_volume_i * sum_actual / sum_plan`) so mix isolates composition change only. The failing run is preserved in [reports/evidence/variance_bug_pytest.txt](reports/evidence/variance_bug_pytest.txt), the fix is commit `1d89daa` with the full symptom and root cause in the message, and two tests now enforce exact reconciliation (residual below 1e-9) forever.

Runner-up, worth a sentence because it changed the API: Mann-Kendall on STL-smoothed series declares 4 percent drifts significant at p < 1e-19 (autocorrelation makes the p value meaningless), so trend calls in this repo require both significance and a material effect size, and the raw p value is reported next to the call rather than hidden.

## Future work

* Parquet in io.py once datasets pass roughly 10x scale; CSV is the current honest bottleneck.
* Hamed-Rao autocorrelation correction for Mann-Kendall, replacing the effect-size guard with a principled variance fix.
* Additive random-effects overdispersion for the funnel as an alternative to multiplicative phi.
* A `kpi diff` command that recomputes every KPI on both sides of a definitions.yml change and prints the blast radius.
* Point Power BI at the gold KPI outputs once the layer stabilizes (see out of scope).
