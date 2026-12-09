"""Shared fixtures.

Qt aborts the process rather than raising if a QPixmap or a widget is built
with no QApplication, so any test that touches one asks for `qapp` first.
"""
import os
import sys

import pytest

# Qt WebEngine refuses to start as root on Linux and *aborts the process*
# rather than raising, which takes the whole test run down with it the moment
# any panel builds a 3D view. Containers and CI images commonly run as root;
# a real Windows or desktop install does not, so the flag is set only where
# it is needed and nowhere else.
if sys.platform.startswith("linux") and hasattr(os, "geteuid") \
        and os.geteuid() == 0:
    _flags = os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "")
    if "--no-sandbox" not in _flags:
        os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = (
            _flags + " --no-sandbox --disable-gpu-compositing").strip()


@pytest.fixture(scope="session")
def qapp():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    QtWidgets = pytest.importorskip("PySide6.QtWidgets")
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    return app
