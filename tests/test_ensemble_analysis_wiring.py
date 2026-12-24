"""The Ensemble analysis button has to reach the new work, end to end.

AutoDock Vina is not installed in this environment, so its output is written
out here instead: pose files in Vina's own multi-model PDBQT layout and a
result dict in the shape `run_ensemble` returns. That exercises the plumbing
from the button to the clustering, the occupancy and the typed fingerprints.

It is a test of the wiring, not a scientific result. Nothing here establishes
that the ligand binds, and no number produced from these files means anything
beyond "the code carried it through".
"""
import os

import pytest

import interaction_fixture as fixture


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    pytest.importorskip("rdkit")
    return fixture.write(tmp_path_factory.mktemp("wiring_fixture"))


def _pose_file(path, ligand_pdb, offsets):
    """Write poses the way Vina does: one MODEL per pose, in one file."""
    lines = []
    for index, offset in enumerate(offsets, start=1):
        lines.append(f"MODEL {index}")
        lines.append(f"REMARK VINA RESULT:   {-8.5 + index * 0.4:.1f}  0.000  0.000")
        for raw in ligand_pdb.splitlines():
            if not raw.startswith("HETATM"):
                continue
            x = float(raw[30:38]) + offset
            element = raw[76:78].strip()
            autodock = "NA" if element == "N" else element
            lines.append(raw[:30] + f"{x:8.3f}" + raw[38:70] + f"    {autodock:<2s}")
        lines.append("ENDMDL")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(path)


@pytest.fixture
def staged(built, tmp_path, qapp):
    import shutil
    from biointel.mod_docking import DockingPanel

    ligand_pdb = open(built["ligand"], encoding="utf-8").read()
    receptors, rows, best = [], [], []
    for name, offsets in (("modelA.pdb", [0.0, 0.5]), ("modelB.pdb", [0.3, 6.0])):
        receptor = tmp_path / name
        shutil.copy2(built["protein"], receptor)
        receptors.append(str(receptor))
        pose_file = _pose_file(tmp_path / f"{receptor.stem}_poses.pdbqt",
                               ligand_pdb, offsets)
        for rank, offset in enumerate(offsets, start=1):
            rows.append({"conformation": name, "pose_rank": rank,
                         "vina_score_kcal_mol": -8.5 + rank * 0.4,
                         "pose_file": pose_file})
        best.append({"conformation": name, "pose_file": pose_file,
                     "vina_score_kcal_mol": -8.1})

    panel = DockingPanel()
    panel._ensemble_receptors = receptors
    panel._ensemble_result = {"all_scores": rows, "best_by_conformation": best,
                              "summary_csv": str(tmp_path / "summary.csv")}
    panel.ensemble_smiles.setText(built["smiles"])
    panel.analysis_active.setText("A:21")
    return panel, tmp_path


def test_the_analysis_reaches_the_clustering_and_the_occupancy(staged, qapp):
    panel, _ = staged
    done = {}
    panel.run_job = lambda work, args, on_done, **kw: done.update(
        payload=work())
    panel._run_ensemble_analysis()
    payload = done["payload"]

    report = payload["intelligence"]
    assert report is not None and "clustering" in report
    assert report["pose_count"] == 4
    assert report["model_count"] == 2
    assert report["clustering"]["cluster_count"] >= 2
    assert report["consistency"]["reproduced_mode_count"] >= 1
    assert report["interaction_occupancy"]["available"]
    assert report["scores"]["available"]
    assert report["summary"]


def test_the_report_file_carries_the_new_section(staged, qapp):
    import json
    panel, _ = staged
    done = {}
    panel.run_job = lambda work, args, on_done, **kw: done.update(payload=work())
    panel._run_ensemble_analysis()
    saved = json.load(open(done["payload"]["report_path"], encoding="utf-8"))
    assert saved["ensemble_intelligence"]["clustering"]["cluster_count"] >= 2
    assert saved["ensemble_intelligence"]["interaction_occupancy"]["residues"]


def test_the_table_says_confirmed_where_the_chemistry_confirmed_it(staged, qapp):
    panel, _ = staged
    done = {}
    panel.run_job = lambda work, args, on_done, **kw: done.update(
        payload=work(), on_done=on_done)
    panel._run_ensemble_analysis()
    done["on_done"](done["payload"])
    assert panel.analysis_table.rowCount() > 0
    headers = [panel.analysis_table.horizontalHeaderItem(c).text()
               for c in range(panel.analysis_table.columnCount())]
    shown = set()
    for row in range(panel.analysis_table.rowCount()):
        for column, header in enumerate(headers):
            item = panel.analysis_table.item(row, column)
            if item and item.text() in {"Confirmed", "Candidate"}:
                shown.add((header, item.text()))
    assert any(text == "Confirmed" for _, text in shown), shown
    assert "ensemble" in panel.analysis_status.text().lower() \
        or "binding mode" in panel.analysis_status.text().lower()


def test_the_chemistry_reports_are_kept_for_every_model(staged, qapp):
    panel, _ = staged
    done = {}
    panel.run_job = lambda work, args, on_done, **kw: done.update(payload=work())
    panel._run_ensemble_analysis()
    models = {entry["model"] for entry in done["payload"]["chemistry_reports"]}
    assert models == {"modelA.pdb", "modelB.pdb"}
