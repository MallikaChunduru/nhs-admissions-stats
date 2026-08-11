"""Render a terminal capture of real CLI output for the README.

The image shows verbatim stdout of `nhs-stats kpi lint` followed by
`nhs-stats validate`, so the governance checks and the known-answer results are
the tool's own output, not a transcript written by hand. The statistical figures
in the README (funnel plot, STL decomposition) are produced by `nhs-stats report`
and committed under reports/figures.

Usage: python scripts/make_readme_images.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _termshot import render, run  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
OUT = REPO / "docs" / "images"
GREEN = "#7ee787"
RED = "#ff7b72"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    run([sys.executable, "-m", "nhs_stats.cli", "generate"], REPO, timeout=300)
    lint = run([sys.executable, "-m", "nhs_stats.cli", "kpi", "lint"], REPO, timeout=180)
    validate = run([sys.executable, "-m", "nhs_stats.cli", "validate"], REPO, timeout=600)
    render(
        [("$ nhs-stats generate   # seeded synthetic dataset, output omitted here", []),
         ("$ nhs-stats kpi lint", lint),
         ("$ nhs-stats validate", validate)],
        OUT / "cli_lint_validate.png",
        width=104,
        max_lines=30,
        highlight=[("PASS", GREEN), ("FAIL", RED), ("passed", GREEN)],
    )
    for f in sorted(OUT.glob("*.png")):
        print(f"{f.relative_to(REPO)}  {f.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
