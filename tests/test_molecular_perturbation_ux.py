"""The molecular perturbation tab should not open with a dialog on it.

It used to: the mapped-element list was filled only by a 'Load model
elements' button, so pressing Run before finding that button produced a
warning telling you to press it. The list now fills itself from the model
that is already written.
"""
import pytest

from PySide6.QtWidgets import QMessageBox


@pytest.fixture
def panel(qapp, monkeypatch):
    """A panel whose jobs run nowhere.

    `run_molecular_perturbation` ends by queueing the simulation on the
    thread pool. Letting that run would leave a worker holding a reference
    to a widget this fixture then deletes, and a failure signal arriving
    after deletion aborts the process rather than raising. These tests are
    about what happens before the job is queued, so the queueing is stubbed
    out and recorded instead.
    """
    from biointel.mod_simulation import SimulationPanel
    from biointel.widgets import JobMixin

    queued = []
    monkeypatch.setattr(JobMixin, "run_job",
                        lambda self, fn, *a, **kw: queued.append((fn, a, kw)))
    widget = SimulationPanel(shell=None)
    widget._queued_jobs = queued
    yield widget
    widget.deleteLater()


def test_the_element_list_fills_from_the_default_model(panel):
    """Whatever model the tab opens with, its elements are selectable."""
    panel.mol_mapping.setCurrentText("reaction_block")
    values = panel._refresh_molecular_elements(quiet=True)
    assert values, "the shipped default model has reactions to map"
    assert panel.mol_element.count() == len(values)


def test_changing_the_mapping_kind_refills_the_list(panel):
    panel.mol_mapping.setCurrentText("reaction_block")
    reactions = [panel.mol_element.itemText(i)
                 for i in range(panel.mol_element.count())]
    panel.mol_mapping.setCurrentText("species_initial_scale")
    species = [panel.mol_element.itemText(i)
               for i in range(panel.mol_element.count())]
    assert species and species != reactions


def test_a_chosen_element_survives_a_refresh(panel):
    panel.mol_mapping.setCurrentText("reaction_block")
    values = panel._refresh_molecular_elements(quiet=True)
    panel.mol_element.setCurrentText(values[-1])
    panel._refresh_molecular_elements(quiet=True)
    assert panel.mol_element.currentText() == values[-1]


def test_an_unparsable_model_does_not_interrupt_typing(panel, monkeypatch):
    """Half-typed models are the normal state; a dialog for each keystroke
    would be unusable."""
    shown = []
    monkeypatch.setattr(QMessageBox, "warning",
                        lambda *a, **k: shown.append(a))
    panel.model_text.setPlainText("this is not a model yet")
    assert panel._refresh_molecular_elements(quiet=True) == []
    assert shown == []


def test_asking_explicitly_for_a_bad_model_does_report_it(panel, monkeypatch):
    shown = []
    monkeypatch.setattr(QMessageBox, "warning",
                        lambda *a, **k: shown.append(a))
    panel.model_text.setPlainText("this is not a model yet")
    panel._refresh_molecular_elements(quiet=False)
    assert shown, "the button must still say why it could not load anything"


def test_running_with_an_empty_box_no_longer_tells_you_to_press_a_button(
        panel, monkeypatch):
    warnings = []
    monkeypatch.setattr(QMessageBox, "warning",
                        lambda *a, **k: warnings.append(a[-1]))
    panel.mol_mapping.setCurrentText("reaction_block")
    panel.mol_element.clear()
    panel.mol_element.setCurrentText("")
    panel.run_molecular_perturbation()
    assert not any("Load model elements" in str(w) for w in warnings), \
        "the dialog that started this is gone"
    assert panel.mol_element.currentText(), \
        "running picks an element instead of refusing"
    assert panel._queued_jobs, "the run actually went ahead"


def test_a_model_with_no_matching_element_says_what_is_missing(panel,
                                                               monkeypatch):
    warnings = []
    monkeypatch.setattr(QMessageBox, "warning",
                        lambda *a, **k: warnings.append(str(a[-1])))
    monkeypatch.setattr(panel, "_refresh_molecular_elements",
                        lambda quiet=False: [])
    panel.mol_element.clear()
    panel.mol_element.setCurrentText("")
    panel.run_molecular_perturbation()
    assert warnings
    assert "nothing that can be mapped" in warnings[0]
    assert "ODE model tab" in warnings[0]
    assert not panel._queued_jobs, "nothing should have been run"


def test_the_button_is_named_for_what_it_now_does(panel):
    """Scoped to this tab: the validation tab has a button of its own."""
    from PySide6.QtWidgets import QPushButton
    row = panel.mol_element.parentWidget()
    labels = [b.text() for b in row.findChildren(QPushButton)]
    assert "Reload from model" in labels
    assert "Load model elements" not in labels
