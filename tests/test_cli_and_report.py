import json
from pathlib import Path

import pytest

from nhs_stats.cli import main
from nhs_stats.report import format_value, md_table, suppress_count


@pytest.fixture(scope="module")
def project(tmp_path_factory):
    """A tmp project rooted via env vars, with data generated once."""
    tmp = tmp_path_factory.mktemp("cliproj")
    return tmp


@pytest.fixture(autouse=True)
def _env(project, monkeypatch):
    monkeypatch.setenv("NHS_STATS_ROOT", str(project))
    monkeypatch.setenv("NHS_STATS_WEEKS", "120")
    monkeypatch.setenv("NHS_STATS_SCALE", "0.4")
    repo_root = Path(__file__).resolve().parents[1]
    monkeypatch.setenv("NHS_STATS_KPI_FILE", str(repo_root / "kpis" / "definitions.yml"))


def test_01_generate(project):
    assert main(["generate"]) == 0
    assert (project / "data" / "admissions.csv").exists()
    assert json.loads((project / "data" / "truth.json").read_text())["simulation"] is True


def test_02_kpi_lint_clean():
    assert main(["kpi", "lint"]) == 0


def test_03_kpi_compute_to_csv(project, capsys):
    out = project / "kpi.csv"
    assert main(["kpi", "compute", "--name", "emergency_admission_rate",
                 "--grain", "overall", "--out", str(out)]) == 0
    assert out.exists()
    payload = json.loads(capsys.readouterr().out)
    assert payload["rows"] == 1


def test_04_analyze_trend_prints_assumptions(capsys):
    assert main(["analyze", "trend", "--provider", "P03"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["assumptions"]
    assert payload["providers"]["P03"]["call"] in {"increasing", "no material trend"}


def test_05_report_builds_with_figures(project):
    assert main(["report"]) == 0
    report = (project / "reports" / "report.md").read_text()
    assert "Assumptions and caveats" in report
    assert "SIMULATION" in report
    assert (project / "reports" / "figures" / "funnel_readmission.png").exists()


def test_06_validate_all_checks_pass(project):
    assert main(["validate"]) == 0
    payload = json.loads((project / "reports" / "validation.json").read_text())
    assert payload["all_passed"] is True
    assert payload["total"] >= 6


def test_07_missing_data_is_friendly(monkeypatch, tmp_path):
    monkeypatch.setenv("NHS_STATS_ROOT", str(tmp_path))
    assert main(["report"]) == 2


def test_suppress_count_masks_small_numbers():
    assert suppress_count(3) == "<5"
    assert suppress_count(0) == "0"
    assert suppress_count(5) == "5"
    assert format_value(4, "count") == "<5"


def test_md_table_renders_pipe_table():
    import pandas as pd

    table = md_table(pd.DataFrame({"a": [1], "b": ["x"]}))
    assert table.splitlines()[0] == "| a | b |"
    assert "| 1 | x |" in table
