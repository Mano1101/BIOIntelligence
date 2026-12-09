"""Pages are built when they are opened, not when the window is made.

All thirty-four used to be built up front: about fifteen seconds before
anything could be clicked, for pages a session may never open, and the same
cost paid again by every test that makes a window.
"""
import pytest


def test_a_new_shell_has_built_almost_nothing(qapp):
    from biointel.shell import Shell, NAV_ITEMS
    shell = Shell()
    built = [name for name, panel in zip(NAV_ITEMS, shell._panels)
             if panel is not None]
    # The navigation pages and the Home page only.
    assert len(built) <= 3, f"built at start-up: {built}"


def test_opening_a_page_builds_it(qapp):
    from biointel.shell import Shell, PAGE_INDEX
    shell = Shell()
    index = PAGE_INDEX["Chemistry"]
    assert shell._panels[index] is None
    shell.go(index)
    assert shell._panels[index] is not None
    assert shell.module_frames.get(index) is not None


def test_a_page_is_built_only_once(qapp):
    from biointel.shell import Shell, PAGE_INDEX
    shell = Shell()
    index = PAGE_INDEX["Chemistry"]
    first = shell.panel(index)
    assert shell.panel(index) is first
    shell.go(index)
    assert shell.panel(index) is first


def test_reaching_a_page_by_attribute_builds_it(qapp):
    """mod_md reads self.shell.struct_panel to show what it prepared."""
    from biointel.shell import Shell, PAGE_INDEX
    shell = Shell()
    assert shell._panels[PAGE_INDEX["Structure"]] is None
    panel = shell.struct_panel
    assert type(panel).__name__ == "StructurePanel"
    assert shell._panels[PAGE_INDEX["Structure"]] is panel


def test_an_attribute_that_is_not_a_page_still_raises(qapp):
    from biointel.shell import Shell
    shell = Shell()
    with pytest.raises(AttributeError):
        shell.no_such_thing


def test_every_page_can_be_built(qapp):
    """The factory list has to stay in step with NAV_ITEMS."""
    from biointel.shell import Shell, NAV_ITEMS
    shell = Shell()
    assert len(shell._builders) == len(NAV_ITEMS)
    for index in range(len(NAV_ITEMS)):
        assert shell.panel(index) is not None, NAV_ITEMS[index]


def test_the_page_classes_are_not_imported_until_a_page_is_opened():
    """Importing the shell used to import RDKit and the rest with it."""
    import subprocess
    import sys
    code = (
        "import sys; import biointel.shell as s; "
        "print('mod_chem' in ' '.join(sys.modules))")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True,
                         text=True, env={"QT_QPA_PLATFORM": "offscreen",
                                         "PATH": "/usr/bin:/bin"})
    assert "False" in out.stdout, out.stdout + out.stderr


def test_the_shell_still_shows_the_page_it_was_asked_for(qapp):
    """Positions and page indices stop matching once a page is built later."""
    from biointel.shell import Shell, PAGE_INDEX
    shell = Shell()
    for name in ("Chemistry", "Literature", "Packages"):
        index = PAGE_INDEX[name]
        shell.go(index)
        assert shell.pages.currentWidget() is shell.module_frames[index]
