"""No two modules may wear the same icon, and no icon may exist twice.

Measured before the fix: 28 modules wore 10 icons between them. Six pages
carried the same atom -- Molecular Docking, Chemistry, Structure, Dynamics,
Simulation and BiOmni AI -- three the same flask, four the same network. The
sidebar and the overview tiles told the user nothing about which module they
were looking at.

The painter itself was duplicated too: draw_icon and the Icon widget were
written out in full in both catalogue_ui and ui_chrome, 8,880 characters and
96.4% the same, and the two had already drifted so that only one of them
could draw a cell.
"""
import itertools

import pytest
from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QPainter, QPixmap

from biointel import catalogue_ui, shell, ui_chrome, ui_icons


def _bitmap(name: str, size: int = 40) -> list[bool]:
    picture = QPixmap(size, size)
    picture.fill(QColor("white"))
    painter = QPainter(picture)
    ui_icons.draw_icon(painter, name, QRectF(4, 4, size - 8, size - 8),
                       QColor("black"), 2.0)
    painter.end()
    image = picture.toImage()
    white = QColor("white")
    return [image.pixelColor(x, y) != white
            for y in range(size) for x in range(size)]


def _module_icons() -> dict[str, str]:
    return {module["page"]: module["icon"]
            for group in shell.MODULE_GROUPS for module in group["modules"]}


def test_every_module_has_an_icon_of_its_own():
    icons = _module_icons()
    seen: dict[str, list[str]] = {}
    for page, icon in icons.items():
        seen.setdefault(icon, []).append(page)
    shared = {icon: pages for icon, pages in seen.items() if len(pages) > 1}
    assert not shared, f"modules wearing the same icon: {shared}"


def test_no_two_module_icons_are_drawn_the_same(qapp):
    """Distinct names are not enough: two names can paint one picture."""
    icons = sorted(set(_module_icons().values()))
    drawn = {name: _bitmap(name) for name in icons}
    identical = [(a, b) for a, b in itertools.combinations(icons, 2)
                 if drawn[a] == drawn[b]]
    assert not identical, f"different names, same picture: {identical}"


def test_every_module_icon_actually_paints(qapp):
    """An unhandled name paints nothing, which is how a missing icon looks."""
    assert not any(_bitmap("definitely_not_an_icon")), \
        "an unknown name must paint nothing, or this test proves nothing"
    blank = sorted(name for name in set(_module_icons().values())
                   if not any(_bitmap(name)))
    assert not blank, f"named by a module but nothing is drawn: {blank}"


def test_the_painter_exists_once():
    assert catalogue_ui.draw_icon is ui_icons.draw_icon
    assert ui_chrome.draw_icon is ui_icons.draw_icon
    assert catalogue_ui.Icon is ui_icons.Icon
    assert ui_chrome.Icon is ui_icons.Icon


def test_the_painter_is_not_written_out_again_anywhere():
    import pathlib
    package = pathlib.Path(ui_icons.__file__).resolve().parent
    defined = [path.name for path in sorted(package.glob("*.py"))
               if "\ndef draw_icon(" in path.read_text(encoding="utf-8")]
    assert defined == ["ui_icons.py"], f"draw_icon is defined in {defined}"


def test_looks_like_path_exists_once():
    from biointel import core_ensemble_intelligence as ensemble
    from biointel import core_interaction_chemistry as chemistry
    from biointel import core_inputs
    assert ensemble._looks_like_path is core_inputs.looks_like_path
    assert chemistry._looks_like_path is core_inputs.looks_like_path
