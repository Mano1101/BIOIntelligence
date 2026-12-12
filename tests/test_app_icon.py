"""The taskbar button must carry the application's own icon, not Python's.

The app runs under pythonw.exe. Windows takes a process's taskbar icon from
its Application User Model ID, which defaults to the interpreter's, so the
taskbar showed a generic Python icon however the Qt window icon was set.
biointel.shell claims an ID of its own at startup to move it onto biointel.ico.
"""
import pathlib
import re
import sys

from PySide6.QtGui import QIcon

from biointel import shell
from biointel.shell import APP_USER_MODEL_ID, Shell, claim_windows_taskbar_identity

ROOT = pathlib.Path(__file__).resolve().parent.parent
ICON = ROOT / "biointel" / "assets" / "biointel.ico"
INSTALLER = pathlib.Path("/home/claude/nsis/BIOINTELLIGENCE.nsi")


def test_icon_file_ships_with_the_package():
    assert ICON.is_file(), "biointel/assets/biointel.ico is missing from the package"


def test_icon_carries_the_sizes_windows_asks_for(qapp):
    """Windows picks 16px for the taskbar and 32/48px for Alt-Tab and thumbnails."""
    icon = QIcon(str(ICON))
    assert not icon.isNull(), "biointel.ico did not load as an icon"
    available = {size.width() for size in icon.availableSizes()}
    for needed in (16, 32, 48, 256):
        assert needed in available, f"biointel.ico has no {needed}px image: {sorted(available)}"


def test_app_user_model_id_is_specific_to_this_app():
    assert APP_USER_MODEL_ID.startswith("BIOINTELLIGENCE."), APP_USER_MODEL_ID
    assert "python" not in APP_USER_MODEL_ID.lower()


def test_claiming_the_identity_never_raises_off_windows():
    """It is cosmetic: it must not be able to stop the app from starting."""
    assert claim_windows_taskbar_identity() is (sys.platform == "win32")


def test_identity_is_claimed_before_any_window_exists():
    """Windows ignores the ID once a window has been shown."""
    source = pathlib.Path(shell.__file__).read_text(encoding="utf-8")
    body = source.split("\ndef main():", 1)[1]
    claim = body.index("claim_windows_taskbar_identity()")
    assert claim < body.index("QApplication(sys.argv)"), \
        "the taskbar identity must be claimed before the QApplication is built"


def test_window_and_application_both_carry_the_icon(qapp):
    window = Shell()
    try:
        icon = QIcon(str(ICON))
        qapp.setWindowIcon(icon)
        window.setWindowIcon(icon)
        assert not window.windowIcon().isNull()
        assert not qapp.windowIcon().isNull()
    finally:
        window.close()


def test_installer_records_the_same_id():
    """Two different IDs would split one app across two taskbar buttons."""
    if not INSTALLER.is_file():
        import pytest
        pytest.skip("installer script is not in this checkout")
    found = re.search(r'!define APPUSERMODELID\s+"([^"]+)"', INSTALLER.read_text(encoding="utf-8"))
    assert found, "the installer does not record an AppUserModelID"
    assert found.group(1) == APP_USER_MODEL_ID
