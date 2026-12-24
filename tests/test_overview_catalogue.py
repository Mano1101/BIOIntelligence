"""The Overview catalogue and the navigation must describe the real application.

These are the checks that would have caught the faults found while wiring the
design in: a module listed on the Overview that opens nothing, a page reachable
from nowhere, a count printed on screen that no longer matches the code, and an
ampersand in a label that Qt renders as a mnemonic underscore.
"""
import pathlib
import re

import pytest

from biointel import shell


def test_every_catalogue_module_names_a_real_page():
    for group in shell.MODULE_GROUPS:
        for module in group["modules"]:
            assert module["page"] in shell.PAGE_INDEX, \
                f"{group['title']} lists {module['page']}, which is not a page"


def test_every_page_is_reachable():
    """From a group, or from the compact utility row — nothing is orphaned."""
    in_groups = {m["page"] for g in shell.MODULE_GROUPS for m in g["modules"]}
    utilities = {key.split(":", 1)[1] for key, _, _ in shell.UTILITY_PAGES}
    chrome = {"Overview", "Modules"}
    unreachable = set(shell.NAV_ITEMS) - in_groups - utilities - chrome
    assert not unreachable, f"no way to open: {sorted(unreachable)}"


def test_no_module_is_listed_in_two_groups():
    seen = []
    for group in shell.MODULE_GROUPS:
        seen += [m["page"] for m in group["modules"]]
    duplicates = {p for p in seen if seen.count(p) > 1}
    assert not duplicates, f"listed twice: {sorted(duplicates)}"


def test_the_module_count_on_screen_matches_the_catalogue():
    assert len(shell.MODULE_BY_KEY) == sum(len(g["modules"]) for g in shell.MODULE_GROUPS)


def test_the_overview_counters_come_from_real_data():
    """Nothing on the Overview is a decorative number.

    The counters are the module count from the catalogue and two figures read
    out of the open project, so none of them can drift away from the truth or
    need hand-updating.
    """
    import inspect
    source = inspect.getsource(shell.Shell._build_ui)
    stats = re.search(r"stats=\[(.*?)\]", source, re.S).group(1)
    keys = re.findall(r'\("([a-z]+)"', stats)
    assert keys == ["modules", "analyses", "sequences"]
    assert "len(MODULE_BY_KEY)" in stats, "the module count must be counted, not typed"
    refresh = inspect.getsource(shell.Shell.refresh_history)
    assert 'set_stat("analyses"' in refresh and 'set_stat("sequences"' in refresh, \
        "the project counters must be refreshed when the history changes"


def test_every_group_has_an_icon_that_actually_draws(qapp):
    """Draw each one and look, rather than reading the painter's source.

    This used to scrape `def draw_icon` out of ui_chrome for the names it
    handled. That broke the moment the painter moved: it had been written
    out in full in both ui_chrome and catalogue_ui, 96% the same, and the
    two had drifted so that only one of them could draw a cell. Drawing the
    icon says what the source cannot: an unhandled name paints nothing at
    all, so a blank result is a missing icon however the painter is built.
    """
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QColor, QPainter, QPixmap

    from biointel import ui_icons

    def paints_something(name: str) -> bool:
        picture = QPixmap(40, 40)
        picture.fill(QColor("white"))
        painter = QPainter(picture)
        ui_icons.draw_icon(painter, name, QRectF(4, 4, 32, 32),
                           QColor("black"), 2.0)
        painter.end()
        image = picture.toImage()
        white = QColor("white")
        return any(image.pixelColor(x, y) != white
                   for y in range(40) for x in range(40))

    assert not paints_something("definitely_not_an_icon"), \
        "an unknown name must paint nothing, or this test proves nothing"

    wanted = {group["icon"] for group in shell.MODULE_GROUPS}
    wanted |= {module["icon"] for group in shell.MODULE_GROUPS
               for module in group["modules"]}
    wanted |= {icon for _key, icon, _text in shell.UTILITY_PAGES}
    missing = sorted(name for name in wanted if not paints_something(name))
    assert not missing, f"asked for, but nothing is drawn: {missing}"



def test_tile_images_either_exist_or_fall_back_to_an_icon():
    from biointel import ui_chrome
    for group in shell.MODULE_GROUPS:
        for module in group["modules"]:
            image = module["image"]
            assert image == "" or image in ui_chrome.ASSETS_B64, \
                f"{module['page']} names a missing image {image!r}"


def test_unknown_image_keys_return_none_rather_than_raising(qapp):
    """A missing key must come back as None, not abort on a QPixmap."""
    from biointel import ui_chrome
    assert ui_chrome.pix("no-such-image") is None
    assert ui_chrome.pix("logo") is not None


def test_no_two_modules_in_a_group_share_a_photograph():
    """Two identical thumbnails side by side read as a mistake."""
    for group in shell.MODULE_GROUPS:
        images = [m["image"] for m in group["modules"][:3] if m["image"]]
        assert len(images) == len(set(images)), \
            f"{group['title']} shows the same picture twice: {images}"


def test_every_module_has_a_summary_and_a_tile_label():
    for group in shell.MODULE_GROUPS:
        for module in group["modules"]:
            assert module["summary"].strip(), f"{module['page']} has no summary"
            assert module["tile_label"].strip(), f"{module['page']} has no tile label"
            assert len(module["summary"]) < 300, \
                f"{module['page']} summary is too long for the row"


def test_group_keys_are_unique_and_resolvable():
    keys = [g["key"] for g in shell.MODULE_GROUPS]
    assert len(keys) == len(set(keys))
    for key in keys:
        assert shell.GROUP_BY_KEY[key]["key"] == key


def test_the_group_of_helper_finds_every_module():
    for group in shell.MODULE_GROUPS:
        for module in group["modules"]:
            assert shell.Shell._group_of(module["page"]) == group["key"]
    assert shell.Shell._group_of("Help") == ""


# --------------------------------------------------------------- mnemonics
UI_FILES = sorted(pathlib.Path(shell.__file__).parent.glob("mod_*.py")) + \
           [pathlib.Path(shell.__file__)]
LABEL_CALLS = re.compile(
    r'(?:addTab|setTabText)\([^,]*,\s*"([^"]*)"|'
    r'Q(?:PushButton|CheckBox|RadioButton|GroupBox)\("([^"]*)"')


@pytest.mark.parametrize("path", UI_FILES, ids=lambda p: p.name)
def test_no_label_contains_a_stray_mnemonic_ampersand(path):
    """Qt reads '&' in a label as a mnemonic marker.

    "Single-cell & spatial" renders as "Single-cell _spatial", which looks like
    a typo in the shipped application. A literal ampersand has to be doubled.
    """
    bad = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        for tab_label, widget_label in LABEL_CALLS.findall(line):
            text = tab_label or widget_label
            if not text:
                continue
            # strip the escaped pairs, then see if a lone '&' is left
            if "&" in text.replace("&&", ""):
                bad.append(f"{path.name}:{line_number} {text!r}")
    assert not bad, "a lone '&' will render as an underscore:\n  " + "\n  ".join(bad)
