"""The project report: everything recorded, rendered, with provenance kept."""
from __future__ import annotations

import pytest

from biointel import core_report
from biointel.project import Project


@pytest.fixture
def filled_project(tmp_path):
    p = Project(str(tmp_path / "study.bioproj"), "Ubiquitin study")
    p.add_sequence("TP53_CDS", "dna", "ATGGAGGAGCCGCAGTCA", "pasted by hand")
    p.log_analysis("Transcriptomics", "qPCR ΔΔCt", subject="TP53 vs ACTB",
                   params={"reference": "ACTB"},
                   result={"fold_change": 4.0,
                           "method": "Livak, stats on ΔCt",
                           "limitations": "Needs a validated reference gene."},
                   provenance="computed locally, 2026-11-23")
    p.log_analysis("Expression", "GTEx lookup", subject="TP53",
                   result={"method": "GTEx median TPM"},
                   provenance="GTEx v8, retrieved 2026-11-23")
    p.add_file(str(tmp_path / "curve.png"), "standard curve")
    yield p
    p.close()


def test_report_counts_everything_the_project_holds(filled_project):
    r = core_report.build_project_report(filled_project)
    assert r["counts"]["sequences"] == 1
    assert r["counts"]["analyses"] == 2
    assert r["counts"]["files"] == 1
    assert r["project"]["name"] == "Ubiquitin study"


def test_report_keeps_the_provenance_recorded_with_each_analysis(filled_project):
    r = core_report.build_project_report(filled_project)
    provenances = {a["provenance"] for a in r["analyses"]}
    assert "GTEx v8, retrieved 2026-11-23" in provenances
    assert "computed locally, 2026-11-23" in provenances


def test_report_states_that_it_draws_no_conclusions(filled_project):
    r = core_report.build_project_report(filled_project)
    assert "no new analysis" in r["interpretation"]
    assert r["limitations"]


def test_markdown_renders_the_sections_and_the_limits(filled_project):
    md = core_report.report_markdown(core_report.build_project_report(filled_project))
    assert md.startswith("# Ubiquitin study")
    assert "## Sequences" in md and "## Analyses" in md and "## Saved files" in md
    assert "TP53_CDS" in md
    assert "qPCR" in md
    # each module's own stated limits must survive into the report
    assert "validated reference gene" in md
    assert "## Limitations of this report" in md


def test_markdown_handles_an_empty_project(tmp_path):
    p = Project(str(tmp_path / "empty.bioproj"), "Nothing yet")
    try:
        md = core_report.report_markdown(core_report.build_project_report(p))
        assert md.startswith("# Nothing yet")
        assert "0 sequences" in md
    finally:
        p.close()


def test_every_panel_imports_cleanly():
    """A missing import only shows when a button is pressed; catch it here."""
    import importlib
    import pathlib
    import pytest as _pytest
    _pytest.importorskip("PySide6")
    for path in sorted((pathlib.Path(__file__).resolve().parents[1]
                        / "biointel").glob("mod_*.py")):
        importlib.import_module(f"biointel.{path.stem}")


def test_the_package_has_no_undefined_names():
    """pyflakes over the package. An undefined name is a crash waiting for a click."""
    import pathlib
    import subprocess
    import sys
    root = pathlib.Path(__file__).resolve().parents[1]
    out = subprocess.run([sys.executable, "-m", "pyflakes", str(root / "biointel")],
                         capture_output=True, text=True).stdout
    undefined = [line for line in out.splitlines() if "undefined name" in line]
    assert not undefined, "\n".join(undefined)
