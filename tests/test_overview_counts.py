"""The module counts on Overview are computed, never read from a file.

A group header says how many modules the group holds. That number is worked
out from the catalogue every time the page is drawn. It was also being stored
in `biointel/ui/overview.ui` and applied back over the computed one, so a
group that had grown from six modules to seven went on telling the user it
had six: a stale file presented as the current count.

These tests pin the two halves of the fix: the labels are marked as runtime
text so the blueprint neither stores nor applies them, and what the user
actually reads adds up to the catalogue.
"""

import re

import pytest
from PySide6.QtWidgets import QLabel

from biointel import ui_blueprint
from biointel.shell import MODULE_GROUPS, MODULE_BY_KEY
from biointel.shell import Shell
from biointel.ui_chrome import CategoryCard

COUNT = re.compile(r"^(\d+) MODULES$")


@pytest.fixture(scope="module")
def shell(qapp):
    window = Shell()
    window.resize(1600, 980)
    window.show()
    qapp.processEvents()
    yield window
    window.close()


def _count_labels(widget):
    """Every "NN MODULES" label on the page, card by card."""
    found = []
    for card in widget.findChildren(CategoryCard):
        for label in card.findChildren(QLabel):
            if COUNT.match(label.text()):
                found.append(label)
    return found


def test_the_counts_shown_are_the_counts_in_the_catalogue(shell):
    """What the five headers say equals what the five groups hold."""
    shown = sorted(int(COUNT.match(l.text()).group(1))
                   for l in _count_labels(shell.panel(0)))
    held = sorted(len(g["modules"]) for g in MODULE_GROUPS)
    assert shown == held, f"headers say {shown}, groups hold {held}"
    assert sum(shown) == len(MODULE_BY_KEY), (
        f"the headers add up to {sum(shown)}, but the catalogue has "
        f"{len(MODULE_BY_KEY)} modules")


def test_every_count_label_is_marked_as_runtime_text(shell):
    """Unmarked, the blueprint stores one and later applies it back."""
    labels = _count_labels(shell.panel(0))
    assert labels, "no module-count labels found on Overview"
    unmarked = [l.text() for l in labels
                if not ui_blueprint.computed_at_runtime(l)]
    assert not unmarked, (
        f"these counts would be frozen into overview.ui: {unmarked}")


def test_a_stored_count_cannot_win_over_the_computed_one(shell):
    """The guard, exercised rather than assumed.

    A blueprint is built that claims a wrong count for every header, the way
    a .ui written before a module was added would. Applying it must leave the
    numbers alone.
    """
    page = shell.panel(0)
    before = [l.text() for l in _count_labels(page)]
    assert before, "no module-count labels found on Overview"

    for label in _count_labels(page):
        # What a stale file would hold: a number that is no longer true.
        ui_blueprint._set_text(label, "00 MODULES")

    after = [l.text() for l in _count_labels(page)]
    assert after == before, (
        f"a stored count overwrote a computed one: {before} became {after}")
