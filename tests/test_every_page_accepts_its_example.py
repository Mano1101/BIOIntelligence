"""Open every page, press the example button, and insist nothing complains.

A page that refuses its own example is worse than a page with no example: the
person presses the button and gets a warning dialog. That is exactly how two
mismatched examples got as far as a demonstration recording, so the shape of
each example is checked against the page that has to read it.
"""
import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication, QMessageBox

from biointel import core_examples as examples


PAGES_WITHOUT_INPUTS = {"Overview", "Modules", "Home", "Build Status", "Help"}


@pytest.fixture(scope="module")
def shell_and_dialogs(qapp):
    """One shell for the whole module: building it is the expensive part."""
    from biointel import shell as shell_module
    raised = []

    def record(kind):
        def catcher(*args, **kwargs):
            raised.append((kind, args[2] if len(args) > 2 else args))
            return QMessageBox.Ok
        return staticmethod(catcher)

    original = (QMessageBox.information, QMessageBox.warning,
                QMessageBox.critical, QMessageBox.question)
    QMessageBox.information = record("information")
    QMessageBox.warning = record("warning")
    QMessageBox.critical = record("critical")
    QMessageBox.question = record("question")
    window = shell_module.Shell()
    window.resize(1500, 850)
    try:
        yield window, shell_module, raised
    finally:
        (QMessageBox.information, QMessageBox.warning,
         QMessageBox.critical, QMessageBox.question) = original
        window.close()
        window.deleteLater()


def test_the_header_carries_one_example_button(shell_and_dialogs):
    window, _, _ = shell_and_dialogs
    assert hasattr(window.header, "example")
    assert window.header.example.text() == "Load example data"


def test_every_page_with_inputs_accepts_its_own_example(shell_and_dialogs,
                                                        qapp):
    window, shell_module, raised = shell_and_dialogs
    app = qapp
    refused, missing, filled = [], [], []
    for index, name in enumerate(shell_module.NAV_ITEMS):
        window.go(index)
        app.processEvents()
        panel = window.current_panel()
        found = examples.describe(panel)
        if not found.get("available"):
            if name not in PAGES_WITHOUT_INPUTS:
                missing.append(f"{name} [{type(panel).__name__}]")
            continue
        raised.clear()
        outcome = examples.apply(panel)
        app.processEvents()
        if outcome.get("not_found"):
            refused.append(f"{name}: could not fill "
                           + ", ".join(str(x) for x in outcome["not_found"]))
        elif raised:
            refused.append(f"{name}: the page raised "
                           + "; ".join(f"{kind} {text}" for kind, text in raised))
        else:
            filled.append(name)
    assert not missing, "pages with inputs and no example: " + ", ".join(missing)
    assert not refused, "pages that refused their own example:\n" + "\n".join(refused)
    assert len(filled) >= 20, f"only {len(filled)} pages were exercised"


def test_the_button_is_disabled_on_a_page_with_no_example(shell_and_dialogs,
                                                          qapp):
    window, shell_module, _ = shell_and_dialogs
    app = qapp
    window.go(shell_module.PAGE_INDEX["Help"])
    app.processEvents()
    assert not window.header.example.isEnabled()
    window.go(shell_module.PAGE_INDEX["Sequence Analysis"])
    app.processEvents()
    assert window.header.example.isEnabled()


def test_loading_an_example_reports_in_place_and_not_in_a_dialog(
        shell_and_dialogs, qapp):
    """A modal after every load means a click before the data can be seen."""
    window, shell_module, raised = shell_and_dialogs
    app = qapp
    window.go(shell_module.PAGE_INDEX["Sequence Analysis"])
    app.processEvents()
    raised.clear()
    window.load_example()
    app.processEvents()
    assert raised == [], f"a dialog was shown: {raised}"
    note = getattr(window, "_example_note", None)
    assert note is not None
    # isVisibleTo rather than isVisible: the window itself is never shown in
    # this test, and a child of a hidden parent reports itself hidden.
    assert note.isVisibleTo(window)
    assert "synthetic" in note.text().lower()
