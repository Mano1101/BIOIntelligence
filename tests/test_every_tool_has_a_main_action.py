"""Every tool form shows which button runs it.

Professional analysis tools give each form one clear main action: Galaxy's
Execute button under every tool form, Prism's Analyze, FlowJo's apply. In
this application that is the ``primary`` button style. An audit on
15 December 2026 found 13 tabs whose run button looked like every other
button, so nothing told the user where to press. This keeps it that way.

A tab is checked when it has a button whose label starts with an action
verb ("Run", "Align", "Find", "Dock"...). Two tabs are left out on purpose:
their buttons are equal choices, not one form's action.
"""
import re

import pytest
from PySide6.QtWidgets import QPushButton, QTabWidget

ACTION = re.compile(
    r"^(run|call|compute|calculate|fit|align|predict|simulate|analy[sz]e|build|"
    r"search|find|detect|cluster|score|design|estimate|test|quantify|segment|dock|"
    r"blast|translate|assemble|normali[sz]e|gate|classify|map|generate|plan|start|"
    r"apply|process)\b", re.I)

# Buttons here open another page or are three equal choices.
EQUAL_CHOICES = {
    ("Sequence Analysis", "Primers, PCR && cloning"),
    ("Cell Viewer", "Real images (datasets)"),
}


def _tab_of(button, page):
    widget = button.parentWidget()
    while widget is not None and widget is not page:
        parent = widget.parentWidget()
        if parent is not None and isinstance(parent.parentWidget(), QTabWidget):
            tabs = parent.parentWidget()
            return tabs.tabText(tabs.indexOf(widget))
        widget = parent
    return "(page)"


def test_every_tab_with_an_action_has_a_main_action(qapp):
    from biointel.shell import NAV_ITEMS, Shell
    window = Shell()
    try:
        missing = []
        for index, name in enumerate(NAV_ITEMS):
            page = window.panel(index)
            if page is None:
                continue
            groups = {}
            for button in page.findChildren(QPushButton):
                label = button.text().strip().replace("&", "")
                if not label:
                    continue
                group = groups.setdefault(_tab_of(button, page), [0, []])
                if button.objectName() == "primary":
                    group[0] += 1
                elif ACTION.match(label):
                    group[1].append(label)
            for tab, (primaries, actions) in groups.items():
                if actions and not primaries and (name, tab) not in EQUAL_CHOICES:
                    missing.append(f"{name} / {tab}: {actions[:3]}")
        assert not missing, "tabs with no main action:\n" + "\n".join(missing)
    finally:
        window.close()
