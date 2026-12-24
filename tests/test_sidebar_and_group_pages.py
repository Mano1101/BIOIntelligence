"""The sidebar holds the group list and nothing else, and group pages tile.

The user asked for the whole lower block of the sidebar to go: the utility
row (Workspace, Build Status, Help), the decorative helix, the active-project
card and the status line. Removing navigation is only safe if the pages stay
reachable, so that is checked here too.

Group pages listed one module per row, which left most of the width empty and
pushed a five-module group off the bottom of the screen. They are a grid now.
"""
import pytest
from PySide6.QtWidgets import QGridLayout

from biointel import ui_chrome
from biointel.shell import GROUP_BY_KEY, MODULE_GROUPS, PAGE_INDEX, Shell, UTILITY_PAGES


@pytest.fixture(scope="module")
def shell(qapp):
    window = Shell()
    window.resize(1400, 860)
    window.show()
    qapp.processEvents()
    yield window
    window.close()


# -- the sidebar -----------------------------------------------------------

def test_sidebar_shows_only_the_group_items(shell):
    keys = [item.key for item in shell.sidebar.items]
    expected = [key for key, _icon, _text in shell.sidebar_groups] \
        if hasattr(shell, "sidebar_groups") else None
    assert all(key.startswith("group:") for key in keys), \
        f"the sidebar still carries non-group entries: {keys}"
    if expected is not None:
        assert keys == expected


def test_sidebar_has_no_utility_row(shell):
    utility_keys = {key for key, _icon, _text in UTILITY_PAGES}
    present = utility_keys & {item.key for item in shell.sidebar.items}
    assert not present, f"the utility row is back in the sidebar: {present}"


def test_sidebar_has_no_project_card_or_status_line(shell):
    for gone in ("project", "status"):
        assert not hasattr(shell.sidebar, gone), \
            f"sidebar.{gone} was removed from the design but still exists"


def test_sidebar_draws_no_decorative_helix(shell):
    """The helix filled the gap the removed block left behind."""
    import inspect
    source = inspect.getsource(type(shell.sidebar).paintEvent)
    assert "side_helix" not in source


def test_removing_the_block_broke_no_page(shell, qapp):
    """Every page the sidebar used to reach must still open."""
    for key, _icon, _text in UTILITY_PAGES:
        name = key.split(":", 1)[1]
        assert name in PAGE_INDEX, f"{name} is no longer a page at all"
        shell.go(PAGE_INDEX[name])
        qapp.processEvents()
        assert shell.pages.currentIndex() == PAGE_INDEX[name]


def test_setting_a_status_message_does_not_raise(shell):
    """set_status used to write into the sidebar line that no longer exists."""
    shell.set_status("a message")
    assert shell.statusBar().currentMessage() == "a message"


# -- group pages -----------------------------------------------------------

def test_group_pages_use_a_grid(shell):
    assert isinstance(shell.group_page.rows_layout, QGridLayout)
    assert shell.group_page.COLUMNS >= 2


@pytest.mark.parametrize("group_key", sorted(GROUP_BY_KEY))
def test_every_module_in_a_group_gets_a_card(shell, qapp, group_key):
    group = GROUP_BY_KEY[group_key]
    shell._group_selected(f"group:{group_key}")
    qapp.processEvents()
    grid = shell.group_page.rows_layout
    cards = [grid.itemAt(i).widget() for i in range(grid.count())
             if grid.itemAt(i).widget() is not None]
    assert len(cards) == len(group["modules"]), (
        f"{group['title']}: {len(cards)} cards for {len(group['modules'])} modules")
    tiles = shell.group_page._tiles
    assert len(tiles) == len(group["modules"])
    assert all(isinstance(t, ui_chrome.ModuleTile) for t in tiles)


@pytest.mark.parametrize("group_key", sorted(GROUP_BY_KEY))
def test_group_cards_fill_the_width_rather_than_stacking(shell, qapp, group_key):
    """One card per row was the bug; a multi-module group must use columns."""
    group = GROUP_BY_KEY[group_key]
    shell._group_selected(f"group:{group_key}")
    qapp.processEvents()
    grid = shell.group_page.rows_layout
    columns_used = {grid.getItemPosition(i)[1] for i in range(grid.count())
                    if grid.itemAt(i).widget() is not None}
    if len(group["modules"]) > 1:
        assert len(columns_used) > 1, \
            f"{group['title']} still puts every module in column 0"


@pytest.mark.parametrize("group_key", sorted(GROUP_BY_KEY))
def test_every_group_card_opens_its_module(shell, qapp, group_key):
    group = GROUP_BY_KEY[group_key]
    shell._group_selected(f"group:{group_key}")
    qapp.processEvents()
    for module, tile in zip(group["modules"], shell.group_page._tiles):
        assert tile.key == f"page:{module['page']}"
        shell._page_selected(tile.key)
        qapp.processEvents()
        assert shell.pages.currentIndex() == PAGE_INDEX[module["page"]], \
            f"{module['page']} did not open from its group card"


def test_reopening_a_group_does_not_duplicate_cards(shell, qapp):
    key = MODULE_GROUPS[0]["key"]
    for _ in range(3):
        shell._group_selected(f"group:{key}")
        qapp.processEvents()
    grid = shell.group_page.rows_layout
    live = [grid.itemAt(i).widget() for i in range(grid.count())
            if grid.itemAt(i).widget() is not None]
    assert len(live) == len(MODULE_GROUPS[0]["modules"])
