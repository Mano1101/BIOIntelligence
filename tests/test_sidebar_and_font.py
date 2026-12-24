"""The sidebar reads at one size, and the application sets a font."""
import re

import pytest

pytest.importorskip("PySide6.QtWidgets")

from biointel import widgets


def _sheets():
    dark = widgets.DARK_QSS if isinstance(widgets.DARK_QSS, str) else str(widgets.DARK_QSS)
    light = widgets.LIGHT_QSS if isinstance(widgets.LIGHT_QSS, str) else str(widgets.LIGHT_QSS)
    return {"dark": dark, "light": light}


def test_both_themes_set_a_font_family():
    """Without one, Qt falls back to the platform default, which on Windows
    is an old-looking face -- which is exactly what it looked like."""
    for name, sheet in _sheets().items():
        assert "font-family" in sheet, name
        assert "Segoe UI" in sheet, name


def test_every_sidebar_widget_reads_at_the_same_size():
    for name, sheet in _sheets().items():
        sizes = set()
        for selector in ("QListWidget#nav", "QTreeWidget#nav",
                         "QListWidget#recent"):
            match = re.search(
                re.escape(selector) + r"\s*\{+[^}]*font-size:\s*([0-9.]+)px",
                sheet)
            if match:
                sizes.add(match.group(1))
        assert len(sizes) <= 1, f"{name} sidebar font sizes: {sorted(sizes)}"
