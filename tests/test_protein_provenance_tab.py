"""The provenance check has to be usable from the Protein Analysis page."""
from pathlib import Path

import pytest

DATA = Path(__file__).resolve().parent / "data" / "synthid_bio_test_sequences.fa"


@pytest.fixture
def panel(qapp):
    from biointel.mod_protein import ProteinPanel
    return ProteinPanel(None)


def test_the_tab_exists(panel):
    labels = [panel.tabs.tabText(i) for i in range(panel.tabs.count())]
    assert "Design provenance" in labels


def test_the_controls_are_connected(panel):
    for button in (panel.btn_wm_run, panel.btn_wm_file, panel.btn_wm_export):
        assert button.receivers("2clicked()") > 0, button.text()
    assert panel.wm_ngram.value() == 4
    assert not panel.wm_keys.text(), "there is no safe default for the keys"


def test_checking_the_box_fills_the_table(panel):
    panel.seq.setPlainText(DATA.read_text(encoding="utf-8"))
    panel.wm_keys.setText(",".join(["0"] * 25))
    panel.wm_ngram.setValue(4)
    panel.check_watermark()
    assert panel.wm_table.rowCount() == 3
    means = {panel.wm_table.item(row, 0).text():
             float(panel.wm_table.item(row, 1).text())
             for row in range(panel.wm_table.rowCount())}
    assert means["test_seq_1"] == pytest.approx(0.7286, abs=5e-5)
    assert "test_seq_1" in panel.wm_status.text()


def test_the_status_line_does_not_turn_a_null_into_innocence(panel):
    panel.seq.setPlainText(DATA.read_text(encoding="utf-8"))
    panel.wm_keys.setText(",".join(["9"] * 25))
    panel.check_watermark()
    text = panel.wm_status.text().lower()
    assert "no sequence shows strong evidence" in text
    assert "not that the sequence is natural" in text


def test_missing_keys_are_explained_rather_than_guessed(panel, monkeypatch):
    shown = {}
    from PySide6.QtWidgets import QMessageBox
    monkeypatch.setattr(QMessageBox, "information",
                        lambda *args, **kwargs: shown.update(message=args[2]))
    panel.seq.setPlainText(">one\nMKVLAMKVLAMKVLA")
    panel.wm_keys.setText("")
    panel.check_watermark()
    assert "keys" in shown["message"].lower()
    assert panel.wm_table.rowCount() == 0


def test_export_without_a_result_says_so(panel, monkeypatch):
    shown = {}
    from PySide6.QtWidgets import QMessageBox
    monkeypatch.setattr(QMessageBox, "information",
                        lambda *args, **kwargs: shown.update(message=args[2]))
    panel.export_watermark()
    assert "check" in shown["message"].lower()


def test_the_results_export_as_a_csv(panel, tmp_path, monkeypatch):
    panel.seq.setPlainText(DATA.read_text(encoding="utf-8"))
    panel.wm_keys.setText(",".join(["0"] * 25))
    panel.check_watermark()
    target = tmp_path / "scores.csv"
    from PySide6.QtWidgets import QFileDialog
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        lambda *args, **kwargs: (str(target), ""))
    panel.export_watermark()
    text = target.read_text(encoding="utf-8")
    assert "mean_g_value" in text and "test_seq_1" in text
    assert "shift_from_chance" in text or "z_score" in text


def test_the_official_script_row_exists_and_is_wired(panel):
    assert panel.wm_checkout.placeholderText()
    assert panel.wm_python.placeholderText()
    assert panel.btn_wm_official.receivers("2clicked()") > 0


def test_the_cross_check_asks_for_a_checkout_rather_than_guessing(panel, monkeypatch):
    shown = {}
    from PySide6.QtWidgets import QMessageBox
    monkeypatch.setattr(QMessageBox, "information",
                        lambda *args, **kwargs: shown.update(message=args[2]))
    panel.seq.setPlainText(DATA.read_text(encoding="utf-8"))
    panel.wm_keys.setText(",".join(["0"] * 25))
    panel.check_watermark()
    panel.wm_checkout.setText("")
    panel.cross_check_watermark()
    assert "synthidbio" in shown["message"]


def test_the_cross_check_needs_a_file_on_disk(panel, monkeypatch, tmp_path):
    shown = {}
    from PySide6.QtWidgets import QMessageBox
    monkeypatch.setattr(QMessageBox, "information",
                        lambda *args, **kwargs: shown.update(message=args[2]))
    panel.seq.setPlainText(DATA.read_text(encoding="utf-8"))
    panel.wm_keys.setText(",".join(["0"] * 25))
    panel.check_watermark()                      # scored from the box, no file
    panel.wm_checkout.setText(str(tmp_path))
    panel.cross_check_watermark()
    assert "file" in shown["message"].lower()


def test_a_missing_checkout_is_reported_not_guessed_at(panel, tmp_path):
    panel.wm_keys.setText(",".join(["0"] * 25))
    panel._watermark_source_file = str(DATA)
    panel._run_watermark(str(DATA), str(DATA))
    panel.wm_checkout.setText(str(tmp_path))
    panel.cross_check_watermark()
    result = panel._watermark_cross_check["official"]
    assert result["available"] is False
    assert "compute_g_values.py" in result["reason"]
    assert "did not run" in panel.wm_status.text()


def test_the_run_is_recorded_in_the_project_history(qapp, tmp_path, monkeypatch):
    from biointel.mod_protein import ProteinPanel
    from biointel import project as project_module

    class Shell:
        def __init__(self, project):
            self.project = project
            self.statuses = []
            self.refreshed = 0

        def set_status(self, text):
            self.statuses.append(text)

        def refresh_history(self):
            self.refreshed += 1

    opened = project_module.Project(str(tmp_path / "p.biodb"), "Test")
    shell = Shell(opened)
    panel = ProteinPanel(shell)
    panel.seq.setPlainText(DATA.read_text(encoding="utf-8"))
    panel.wm_keys.setText(",".join(["0"] * 25))
    panel.check_watermark()
    rows = opened.analyses()
    assert rows, "the watermark check was not recorded"
    assert rows[0]["module"] == "Design provenance"
    assert "SynthID Bio watermark check" in rows[0]["title"]
    assert shell.refreshed == 1
