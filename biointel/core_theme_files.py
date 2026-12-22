"""Load the application's stylesheets from files the user can edit.

The stylesheets used to live only as Python strings in ``widgets.py``, which
meant changing a colour meant editing source and rebuilding. They now ship as
``biointel/theme/*.qss`` as well: ordinary Qt Style Sheet text, which is CSS
with Qt's widget names, so a text editor or Qt Designer's stylesheet editor
will open them.

The strings in ``widgets.py`` remain as the fallback. If a file is missing,
unreadable or empty, the built-in version is used and the application starts
as it always did -- a mistake in a stylesheet should change how the program
looks, never whether it runs.
"""
from __future__ import annotations

import os
from pathlib import Path

#: Where the editable stylesheets live, relative to this package.
THEME_DIRECTORY = "theme"

#: Which file backs which built-in constant.
SHEETS = {
    "dark": "DARK_QSS",
    "light": "LIGHT_QSS",
    "command_center": "COMMAND_CENTER_QSS",
    "ui_polish": "UI_POLISH_QSS",
}


def theme_directory() -> Path:
    """The folder the stylesheets are read from.

    ``BIOINTELLIGENCE_THEME_DIR`` overrides it, so a user can keep an edited
    theme outside the installation folder and not lose it on the next update.
    """
    override = os.environ.get("BIOINTELLIGENCE_THEME_DIR", "").strip()
    if override:
        return Path(override).expanduser()
    return Path(__file__).resolve().parent / THEME_DIRECTORY


def sheet_path(name: str) -> Path:
    return theme_directory() / f"{name}.qss"


#: Written in a stylesheet wherever a path to a shipped image is needed, and
#: replaced with the real folder when the sheet is read. A relative url() in
#: a Qt stylesheet is resolved against the working directory, which is
#: whatever folder the user happened to start the application from and is
#: never the assets folder in a frozen build. Spelling an absolute path into
#: the file instead would make it that machine's file, which is the defect
#: this project has already had once in the .ui files.
ASSETS_TOKEN = "__ASSETS__"


def assets_directory() -> Path:
    return Path(__file__).resolve().parent / "assets"


def _with_assets(text: str) -> str:
    if ASSETS_TOKEN not in text:
        return text
    folder = assets_directory().as_posix()      # Qt wants forward slashes
    return text.replace(ASSETS_TOKEN, folder)


def load_sheet(name: str, fallback: str = "") -> tuple[str, str]:
    """Return the stylesheet text and where it came from.

    The second value is "file" or "built in", so the caller can say which one
    is on screen rather than leaving the user guessing why an edit did
    nothing.
    """
    if name not in SHEETS:
        raise KeyError(f"{name!r} is not one of the application's stylesheets: "
                       + ", ".join(sorted(SHEETS)))
    path = sheet_path(name)
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return _with_assets(fallback), "built in"
    if not text.strip():
        return _with_assets(fallback), "built in"
    return _with_assets(text), "file"


def status() -> dict:
    """Which stylesheets are being read from file, for the environment report."""
    directory = theme_directory()
    sheets = {}
    for name in sorted(SHEETS):
        path = sheet_path(name)
        sheets[name] = {
            "path": str(path),
            "present": path.is_file(),
            "bytes": path.stat().st_size if path.is_file() else 0,
        }
    return {
        "directory": str(directory),
        "overridden_by_environment": bool(
            os.environ.get("BIOINTELLIGENCE_THEME_DIR", "").strip()),
        "sheets": sheets,
        "method": ("Each stylesheet is read from its file when the file is "
                   "there and has content; otherwise the copy built into "
                   "widgets.py is used."),
        "limitations": ("Stylesheets are read once at startup, so an edit "
                        "shows after a restart. Qt ignores a rule it cannot "
                        "parse rather than reporting it, so a typo in a "
                        "selector silently does nothing."),
    }
