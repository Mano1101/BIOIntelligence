from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_shared_ui_polish_is_wired_into_all_module_frames():
    shell = (ROOT / "biointel" / "shell.py").read_text(encoding="utf-8")
    polish = (ROOT / "biointel" / "ui_polish.py").read_text(encoding="utf-8")
    # The version lives in biointel/version.py so the shell and the network
    # user agents cannot drift apart; the shell imports it from there.
    version = (ROOT / "biointel" / "version.py").read_text(encoding="utf-8")
    assert 'APP_VERSION = "1.0.0"' in version
    assert "from .version import APP_VERSION" in shell
    assert "polish_module(panel)" in shell
    assert "make_module_scroll_area(panel, card)" in shell
    assert "child.setWordWrap(True)" in polish
    assert "QFormLayout.WrapLongRows" in polish
    assert "QTabWidget" in polish and "setUsesScrollButtons(True)" in polish


def test_both_themes_receive_the_shared_readability_stylesheet(qapp):
    """Checked by applying the themes rather than by reading the source.

    The stylesheets now come from editable files with the Python strings as
    the fallback, so a test that looked for one concatenation in the source
    was testing yesterday's implementation of a rule that still holds: every
    theme gets the shared readability rules.
    """
    from biointel import widgets as widget_module

    marker = "Shared readability layer"   # the polish sheet names itself
    assert marker in widget_module.UI_POLISH_QSS
    for dark in (True, False):
        widget_module.apply_theme(qapp, dark=dark)
        applied = qapp.styleSheet()
        assert marker in applied, f"the polish sheet is missing (dark={dark})"
        assert len(applied) > len(widget_module.UI_POLISH_QSS)
