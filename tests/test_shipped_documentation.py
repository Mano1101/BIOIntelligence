"""The documents that ship with the application must describe what shipped.

START_HERE.txt opened automatically at the end of every install and described
a build process that no longer existed: PyInstaller and Inno Setup, 635 tests,
`dist\\` folders absent from an installed copy, and instructions to build the
application the user had just finished installing. README.md's install section
named a Setup .exe two versions out of date.

Stale documentation is worse than none: the reader cannot tell which half is
true. These tests fail when a shipped document drifts from the build.
"""
import pathlib
import re

import pytest

from biointel.shell import APP_VERSION

ROOT = pathlib.Path(__file__).resolve().parent.parent
NSI = pathlib.Path("/home/claude/nsis/BIOINTELLIGENCE.nsi")
SHIPPED_DOCS = ["START_HERE.txt", "README.md"]


def _read(name):
    path = ROOT / name
    if not path.is_file():
        pytest.skip(f"{name} is not in this checkout")
    return path.read_text(encoding="utf-8", errors="replace")


@pytest.mark.parametrize("name", SHIPPED_DOCS)
def test_a_named_setup_exe_carries_the_shipped_version(name):
    """Readers copy these filenames; a stale one sends them looking for a file
    that was never built."""
    # Three editions ship, so a name may carry an edition suffix. Both
    # shapes are checked: the version in front of it has to be this build's.
    found = re.findall(
        r"BIOINTELLIGENCE_Setup_([0-9.]+?)(?:_(?:Essential|Research|Complete))?\.exe",
        _read(name))
    wrong = {v for v in found if v != APP_VERSION}
    assert not wrong, (
        f"{name} names BIOINTELLIGENCE_Setup_{sorted(wrong)}.exe, "
        f"but this build is {APP_VERSION}")


@pytest.mark.parametrize("name", SHIPPED_DOCS)
def test_no_shipped_doc_states_a_test_count(name):
    """A hard-coded count is wrong the moment a test is added, and it was."""
    stale = re.findall(r"\b(\d{3,5})\s+tests\b", _read(name))
    assert not stale, (
        f"{name} states a fixed test count {stale}. Counts go stale; describe "
        "the suite without numbering it, or let the changelog carry the number.")


@pytest.mark.parametrize("name", SHIPPED_DOCS)
def test_every_file_a_doc_tells_you_to_run_exists(name):
    """It told users to double-click files; they have to be there."""
    text = _read(name)
    # Any folder the doc writes in front of the name counts: the build
    # script moved into packaging/ and a bare-name search then reported it
    # missing from the root, where it is not meant to be.
    named = set(re.findall(
        r"`?((?:[A-Za-z_][A-Za-z0-9_.-]*[\\/])*[A-Za-z_][A-Za-z0-9_]*\.bat)\b`?",
        text))
    missing = sorted(n for n in named
                     if not (ROOT / n.replace("\\", "/")).is_file())
    assert not missing, f"{name} points at scripts that are not shipped: {missing}"


def test_start_here_describes_an_installed_copy_not_a_build():
    """It is opened from the install folder, where there is nothing to build."""
    text = _read("START_HERE.txt")
    for stale in ("PyInstaller", "Inno Setup", "MAKE_WINDOWS_APP",
                  "build_windows.bat", "GitHub will build", "dist\\"):
        assert stale not in text, (
            f"START_HERE.txt still mentions {stale!r}; it is read after "
            "installation, where that does not apply")


def test_start_here_tells_the_reader_how_to_start_the_application():
    text = _read("START_HERE.txt")
    assert "Start menu" in text and "desktop shortcut" in text


def test_start_here_names_the_pages_that_need_extra_packages():
    """Those pages say so themselves; the note should not contradict them."""
    text = _read("START_HERE.txt")
    for dependency in ("pysam", "OpenMM", "pyteomics"):
        assert dependency in text, f"START_HERE.txt does not mention {dependency}"


def test_start_here_points_at_the_error_dialog():
    """It is how a fault gets reported accurately."""
    assert "details box" in _read("START_HERE.txt")


def test_start_here_uses_windows_line_endings():
    """Notepad is what opens it, and it shows LF-only text as one long line."""
    raw = (ROOT / "START_HERE.txt").read_bytes()
    lone_lf = len(re.findall(rb"(?<!\r)\n", raw))
    assert lone_lf == 0, f"{lone_lf} lines are LF-only; Notepad will run them together"


@pytest.mark.skipif(not NSI.is_file(), reason="the installer script is not in this checkout")
def test_the_installer_does_not_open_the_notes_uninvited():
    """It was ticked by default, so a text file opened over the application
    every time anyone installed it."""
    text = NSI.read_text(encoding="utf-8")
    assert "MUI_FINISHPAGE_SHOWREADME" in text, "the finish page no longer offers the notes"
    assert "MUI_FINISHPAGE_SHOWREADME_NOTCHECKED" in text, (
        "the notes checkbox is ticked by default again; it must be offered, "
        "not forced")


@pytest.mark.skipif(not NSI.is_file(), reason="the installer script is not in this checkout")
def test_the_file_the_installer_offers_is_actually_installed():
    found = re.search(r'MUI_FINISHPAGE_SHOWREADME\s+"\$INSTDIR\\\\?([^"]+)"', NSI.read_text(encoding="utf-8"))
    assert found, "the finish page names no readme file"
    assert (ROOT / found.group(1)).is_file(), \
        f"the installer offers {found.group(1)}, which is not in the payload"
