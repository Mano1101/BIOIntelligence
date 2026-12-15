"""Shared UI pieces: theming, background jobs, plot canvas, helpers."""
from __future__ import annotations

import os
import re
import sys
import traceback

from PySide6.QtCore import QObject, QPointF, QRectF, QRunnable, Qt, Signal
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QColor, QIcon, QPainter, QPalette, QPen, QPixmap
from PySide6.QtWidgets import QFrame, QLabel, QMessageBox, QVBoxLayout

import matplotlib
matplotlib.use("QtAgg")
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg  # noqa: E402
from matplotlib.backends.backend_qtagg import NavigationToolbar2QT  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402

# Palette taken from the BIOINTELLIGENCE logo
INK = "#07192b"
PANEL = "#0e2538"
ACCENT = "#22d3ee"
ACCENT2 = "#38bdf8"
VIOLET = "#818cf8"
TEXT_DARK = "#e6f3fa"
SERIES = ["#22d3ee", "#38bdf8", "#818cf8", "#34d399", "#fbbf24", "#fb7185", "#a78bfa", "#f472b6"]


def resource_path(*parts) -> str:
    base = os.path.dirname(os.path.abspath(__file__))
    if hasattr(sys, "_MEIPASS"):
        base = os.path.join(sys._MEIPASS, "biointel")
    return os.path.join(base, *parts)


def safe_name(s: str, limit: int = 60) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", s or "").strip("_")[:limit] or "untitled"



# ---------------------------------------------------------------- icons
def nav_icon(kind: str, colour: str = "#51708a", size: int = 20) -> QIcon:
    """Small line icon drawn with QPainter, so no icon font has to ship."""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    pa = QPainter(pm)
    pa.setRenderHint(QPainter.Antialiasing)
    pen = QPen(QColor(colour))
    pen.setWidthF(1.7)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    pa.setPen(pen)
    u = size / 20.0

    def L(x1, y1, x2, y2):
        pa.drawLine(QPointF(x1 * u, y1 * u), QPointF(x2 * u, y2 * u))

    def R(x, y, w, h):
        pa.drawRect(QRectF(x * u, y * u, w * u, h * u))

    def C(x, y, r):
        pa.drawEllipse(QPointF(x * u, y * u), r * u, r * u)

    if kind == "home":
        pa.drawPolyline([QPointF(3 * u, 9 * u), QPointF(10 * u, 3.2 * u), QPointF(17 * u, 9 * u)])
        R(5, 9, 10, 8)
    elif kind == "analysis":                     # bar chart
        L(3, 17, 17, 17)
        R(4.5, 10, 3, 6); R(9, 6.5, 3, 9.5); R(13.5, 12.5, 3, 3.5)
    elif kind == "structure":                    # cube
        pa.drawPolyline([QPointF(10 * u, 2.6 * u), QPointF(17 * u, 6.4 * u),
                         QPointF(17 * u, 13.6 * u), QPointF(10 * u, 17.4 * u),
                         QPointF(3 * u, 13.6 * u), QPointF(3 * u, 6.4 * u),
                         QPointF(10 * u, 2.6 * u)])
        L(3, 6.4, 10, 10.2); L(17, 6.4, 10, 10.2); L(10, 10.2, 10, 17.4)
    elif kind == "omics":                        # stacked layers
        for dy in (0, 3.6, 7.2):
            pa.drawPolygon([QPointF(10 * u, (3 + dy) * u), QPointF(17 * u, (5.6 + dy) * u),
                            QPointF(10 * u, (8.2 + dy) * u), QPointF(3 * u, (5.6 + dy) * u)])
    elif kind == "experimental":                 # flask
        L(8, 2.6, 12, 2.6); L(8.8, 2.6, 8.8, 8); L(11.2, 2.6, 11.2, 8)
        pa.drawPolyline([QPointF(8.8 * u, 8 * u), QPointF(4.2 * u, 15.4 * u),
                         QPointF(5.6 * u, 17.4 * u), QPointF(14.4 * u, 17.4 * u),
                         QPointF(15.8 * u, 15.4 * u), QPointF(11.2 * u, 8 * u)])
    elif kind == "simulation":                   # small network
        C(4.5, 6, 1.7); C(15.5, 5.2, 1.7); C(10, 14.5, 1.7); C(5, 13.5, 1.3)
        L(5.9, 7.1, 9.2, 13.1); L(14.4, 6.5, 10.8, 13.1); L(6.3, 13.8, 8.3, 14.3)
    elif kind == "discovery":                    # target
        C(10, 10, 7.2); C(10, 10, 3.6); C(10, 10, 0.9)
    elif kind == "projects":                     # folder
        pa.drawPolyline([QPointF(3 * u, 15.8 * u), QPointF(3 * u, 5 * u),
                         QPointF(8 * u, 5 * u), QPointF(9.6 * u, 7.2 * u),
                         QPointF(17 * u, 7.2 * u), QPointF(17 * u, 15.8 * u),
                         QPointF(3 * u, 15.8 * u)])
    elif kind == "data":                         # database
        pa.drawEllipse(QRectF(3.6 * u, 3.2 * u, 12.8 * u, 4 * u))
        L(3.6, 5.2, 3.6, 14.8); L(16.4, 5.2, 16.4, 14.8)
        pa.drawArc(QRectF(3.6 * u, 8.2 * u, 12.8 * u, 4 * u), 0, -180 * 16)
        pa.drawArc(QRectF(3.6 * u, 12.8 * u, 12.8 * u, 4 * u), 0, -180 * 16)
    elif kind == "help":
        C(10, 10, 7.4)
        pa.drawArc(QRectF(7.2 * u, 5.4 * u, 5.6 * u, 5.4 * u), 200 * 16, -250 * 16)
        L(10, 10.9, 10, 12.6)
        pa.drawPoint(QPointF(10 * u, 14.6 * u))
    elif kind == "status":                       # tick in a circle
        C(10, 10, 7.4)
        pa.drawPolyline([QPointF(6.4 * u, 10.2 * u), QPointF(9 * u, 12.8 * u),
                         QPointF(13.8 * u, 7.4 * u)])
    elif kind == "bell":
        pa.drawPolyline([QPointF(5 * u, 14 * u), QPointF(6.2 * u, 12.2 * u),
                         QPointF(6.2 * u, 8.6 * u)])
        pa.drawArc(QRectF(6.2 * u, 3.4 * u, 7.6 * u, 7.6 * u), 0, 180 * 16)
        pa.drawPolyline([QPointF(13.8 * u, 8.6 * u), QPointF(13.8 * u, 12.2 * u),
                         QPointF(15 * u, 14 * u), QPointF(5 * u, 14 * u)])
        pa.drawArc(QRectF(8.4 * u, 14 * u, 3.2 * u, 3.2 * u), 0, -180 * 16)
    elif kind == "gear":
        import math
        C(10, 10, 2.6)
        C(10, 10, 5.6)
        for a in range(0, 360, 45):
            dx, dy = math.cos(math.radians(a)), math.sin(math.radians(a))
            L(10 + 5.4 * dx, 10 + 5.4 * dy, 10 + 7.6 * dx, 10 + 7.6 * dy)
    elif kind == "user":
        C(10, 7, 3.3)
        pa.drawArc(QRectF(4 * u, 11.4 * u, 12 * u, 11 * u), 0, 180 * 16)
    elif kind == "atom":
        C(10, 10, 1.5)
        for ang in (0, 60, 120):
            pa.save()
            pa.translate(10 * u, 10 * u)
            pa.rotate(ang)
            pa.drawEllipse(QRectF(-7.6 * u, -3.1 * u, 15.2 * u, 6.2 * u))
            pa.restore()
    pa.end()
    return QIcon(pm)


# ------------------------------------------------------------------ jobs
class JobSignals(QObject):
    done = Signal(object)
    failed = Signal(str)



class ProgressRelay(QObject):
    """Carries progress text from a worker thread back to the UI thread.

    A background job must never touch a widget directly: Qt widgets belong to
    the thread that created them, and the window may be closed while the job
    is still running. Emitting a signal instead hands the message to the UI
    thread's event loop, and the relay dies with the panel it is parented to.
    """

    message = Signal(str)

    def __init__(self, panel):
        super().__init__(panel)
        self.message.connect(self._show)

    def _show(self, msg: str):
        shell = getattr(self.parent(), "shell", None)
        if shell is not None:
            try:
                shell.set_status(msg)
            except RuntimeError:
                pass          # window closed while the job was finishing

    def callback(self, _fraction: float, msg: str):
        """Pass this to a long-running function as its progress callback."""
        try:
            self.message.emit(msg)
        except RuntimeError:
            pass              # relay already destroyed


class Job(QRunnable):
    """Runs a function off the UI thread so long queries never freeze the window."""

    def __init__(self, fn, *args, **kwargs):
        super().__init__()
        self.fn, self.args, self.kwargs = fn, args, kwargs
        self.signals = JobSignals()

    def run(self):
        try:
            self.signals.done.emit(self.fn(*self.args, **self.kwargs))
        except Exception as e:
            name = e.__class__.__name__
            msg = str(e)
            if name not in ("ServiceError",):
                msg += "\n\n" + "".join(traceback.format_exc(limit=2))
            self.signals.failed.emit(msg)


class JobMixin:
    """Gives a module panel .run_job(...) with busy state handled by the shell."""

    shell = None

    def run_job(self, fn, args=(), on_done=None, busy="Working...", buttons=()):
        for b in buttons:
            b.setEnabled(False)
        if self.shell:
            self.shell.set_busy(True, busy)

        def finish():
            for b in buttons:
                b.setEnabled(True)
            if self.shell:
                self.shell.set_busy(False)

        job = Job(fn, *args)
        job.signals.done.connect(lambda res: (finish(), on_done(res) if on_done else None))
        job.signals.failed.connect(lambda m: (finish(), self.show_error(m)))
        self._job_ref = job
        from PySide6.QtCore import QThreadPool
        QThreadPool.globalInstance().start(job)

    def show_error(self, msg: str):
        if self.shell:
            self.shell.set_status("Failed.")
        QMessageBox.warning(self, "BIOINTELLIGENCE", msg)


# ------------------------------------------------------------------ plots
class Plot(FigureCanvasQTAgg):
    """Matplotlib canvas with a fixed DPI so text is the same size on every PC."""

    def __init__(self, width=6.0, height=3.2, toolbar=False):
        self.fig = Figure(figsize=(width, height), dpi=100, tight_layout=True)
        super().__init__(self.fig)
        self.ax = self.fig.add_subplot(111)
        self.setMinimumHeight(220)
        self._toolbar = NavigationToolbar2QT(self, None) if toolbar else None
        self.placeholder()

    def placeholder(self, msg="No data yet"):
        self.fig.clear()
        self.ax = self.fig.add_subplot(111)
        self.ax.text(0.5, 0.5, msg, ha="center", va="center", color="#8899aa",
                     transform=self.ax.transAxes, fontsize=10)
        self.ax.set_axis_off()
        self.draw_idle()

    def fresh(self):
        self.fig.clear()
        self.ax = self.fig.add_subplot(111)
        return self.ax

    def save(self, path, dpi=300):
        self.fig.savefig(path, dpi=dpi, bbox_inches="tight")


class Card(QFrame):
    """A titled panel used on the dashboard."""

    def __init__(self, title: str, body: str = "", parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        t = QLabel(title)
        t.setObjectName("cardTitle")
        lay.addWidget(t)
        self.body = QLabel(body)
        self.body.setWordWrap(True)
        self.body.setObjectName("cardBody")
        self.body.setTextFormat(Qt.RichText)
        lay.addWidget(self.body)
        lay.addStretch(1)

    def set_body(self, html: str):
        self.body.setText(html)


# ------------------------------------------------------------------ theme
UI_POLISH_QSS = """
/* Shared readability layer: consistent spacing, clear controls and tables. */

/* One control height everywhere: a button, a text field, a drop-down and a
   number box are all 34 px tall, so a field and the button beside it sit on
   the same line instead of the button standing 8 px proud of it. */
QPushButton { min-height: 20px; padding: 6px 14px; border-radius: 8px; }
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox { min-height: 22px; max-height: 22px;
                                                 padding: 5px 8px; }
/* The one main action of a panel is a step taller (38 px), never more. */
QPushButton#primary { min-height: 20px; padding: 8px 18px; border-radius: 8px; }

/* Drop-downs and number boxes. Once a stylesheet gives these a border, Qt
   stops drawing the platform arrow and leaves a bare box with a stray edge
   on the right. These rules put a proper arrow back, in a fixed-width slot
   that does not move the text. The arrow pictures themselves are named in
   the light and dark sheets, because their colour belongs to the theme. */
QComboBox { padding-right: 28px; }
QComboBox::drop-down { subcontrol-origin: padding; subcontrol-position: center right;
                       width: 26px; border: none; background: transparent; }
QComboBox::down-arrow { width: 10px; height: 10px; }
QSpinBox, QDoubleSpinBox { padding-right: 26px; }
QSpinBox::up-button, QDoubleSpinBox::up-button {
    subcontrol-origin: border; subcontrol-position: top right;
    width: 24px; border: none; background: transparent;
    margin: 3px 3px 0 0; border-top-right-radius: 6px; }
QSpinBox::down-button, QDoubleSpinBox::down-button {
    subcontrol-origin: border; subcontrol-position: bottom right;
    width: 24px; border: none; background: transparent;
    margin: 0 3px 3px 0; border-bottom-right-radius: 6px; }
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow,
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow { width: 9px; height: 9px; }

/* Group boxes: the title sits on the frame at the same inset as the
   contents below it, on every page. */
QGroupBox { margin-top: 18px; padding: 14px 12px 12px 12px; }
QGroupBox::title { subcontrol-origin: margin; subcontrol-position: top left;
                   left: 12px; padding: 0 4px; }

/* Tabs: the scroll arrows that appear when a page has more tabs than fit get
   their own solid buttons, so they no longer sit on top of the last tab's
   text. */
QTabBar::tab { min-height: 20px; padding: 7px 14px; margin-right: 2px; }
QTabBar::scroller { width: 52px; }
QTabBar QToolButton { border-radius: 6px; margin: 3px 1px; }

QHeaderView::section { padding: 7px 8px; min-height: 24px; }
QTableWidget, QTableView { selection-background-color: #d8effb; }
QScrollArea#moduleScrollArea { border: none; background: transparent; }
QSplitter::handle { margin: 2px; }
QAbstractScrollArea::corner { background: transparent; border: none; }
"""


def apply_theme(app, dark: bool = True):
    """Switch the whole application to the dark or the light theme.

    Qt restyles every widget in the application when the stylesheet
    changes, and calls back into Python for many of them on the way. If
    Python's garbage collector ran during that walk it could delete a widget
    -- a closed dialog, a window nobody holds any more -- that Qt was still
    walking over, and the application crashed inside Qt with no Python error.
    So the garbage is collected first, while nothing is being walked, and
    collection waits until the restyle is over.
    """
    import gc
    gc.collect()
    was_enabled = gc.isenabled()
    gc.disable()
    try:
        _apply_theme(app, dark)
    finally:
        if was_enabled:
            gc.enable()


def _apply_theme(app, dark: bool):
    _register_theme_images()
    # Set the base style once. Replacing it while windows are open deletes
    # the style their stylesheets are still drawn through, and the next
    # setStyleSheet then crashed inside Qt -- which is what switching the
    # theme a second time did. Fusion is already in place after the first
    # call, so changing theme only swaps palette and stylesheet.
    if not app.property("biointelFusionSet"):
        app.setStyle("Fusion")
        app.setProperty("biointelFusionSet", True)
    if dark:
        pal = QPalette()
        pal.setColor(QPalette.Window, QColor(INK))
        pal.setColor(QPalette.WindowText, QColor(TEXT_DARK))
        pal.setColor(QPalette.Base, QColor("#0b2033"))
        pal.setColor(QPalette.AlternateBase, QColor(PANEL))
        pal.setColor(QPalette.Text, QColor(TEXT_DARK))
        pal.setColor(QPalette.Button, QColor(PANEL))
        pal.setColor(QPalette.ButtonText, QColor(TEXT_DARK))
        pal.setColor(QPalette.Highlight, QColor(ACCENT))
        pal.setColor(QPalette.HighlightedText, QColor("#06202e"))
        pal.setColor(QPalette.ToolTipBase, QColor(PANEL))
        pal.setColor(QPalette.ToolTipText, QColor(TEXT_DARK))
        pal.setColor(QPalette.PlaceholderText, QColor("#7d93a6"))
        app.setPalette(pal)
        app.setStyleSheet(_sheet("dark", DARK_QSS)
                          + _sheet("ui_polish", UI_POLISH_QSS))
        _mpl_theme(dark=True)
    else:
        app.setPalette(_light_palette())
        app.setStyleSheet(_sheet("light", LIGHT_QSS)
                          + _sheet("command_center", COMMAND_CENTER_QSS)
                          + _sheet("ui_polish", UI_POLISH_QSS))
        _mpl_theme(dark=False)


def _register_theme_images() -> None:
    """Let the stylesheets name pictures as ``biointel:ui/NAME.png``.

    A url in a stylesheet is otherwise read relative to the working folder,
    which is wherever the application happened to be started from. The
    search path points it at the package's own assets, frozen or not.
    """
    from PySide6.QtCore import QDir
    QDir.setSearchPaths("biointel", [resource_path("assets")])


def _sheet(name: str, fallback: str) -> str:
    """The editable stylesheet file if it is there, otherwise the built-in one."""
    try:
        from . import core_theme_files
        return core_theme_files.load_sheet(name, fallback)[0]
    except Exception:
        # A theme must never be able to stop the application starting.
        return fallback


def _light_palette() -> QPalette:
    """An explicit light palette, not the style's standard one.

    ``style().standardPalette()`` follows the operating system: on a Windows
    machine set to dark mode it comes back dark, so the light theme inherited
    a dark menu bar, dark combo-box popups and dark tooltips while every
    stylesheet-painted surface stayed light. Widgets Qt draws from the palette
    alone -- the menu bar is one -- then became unreadable. Spelling the
    colours out keeps the light theme light wherever the app runs.
    """
    pal = QPalette()
    pal.setColor(QPalette.Window, QColor("#f2f6fa"))
    pal.setColor(QPalette.WindowText, QColor("#0a1230"))
    pal.setColor(QPalette.Base, QColor("#ffffff"))
    pal.setColor(QPalette.AlternateBase, QColor("#eef4f9"))
    pal.setColor(QPalette.Text, QColor("#0a1230"))
    pal.setColor(QPalette.Button, QColor("#ffffff"))
    pal.setColor(QPalette.ButtonText, QColor("#0a1230"))
    pal.setColor(QPalette.BrightText, QColor("#b3261e"))
    pal.setColor(QPalette.Highlight, QColor("#19c6f0"))
    pal.setColor(QPalette.HighlightedText, QColor("#071428"))
    pal.setColor(QPalette.ToolTipBase, QColor("#ffffff"))
    pal.setColor(QPalette.ToolTipText, QColor("#0a1230"))
    pal.setColor(QPalette.PlaceholderText, QColor("#8aa0b2"))
    pal.setColor(QPalette.Link, QColor("#0a6fa8"))
    pal.setColor(QPalette.Disabled, QPalette.Text, QColor("#93a6b6"))
    pal.setColor(QPalette.Disabled, QPalette.ButtonText, QColor("#93a6b6"))
    pal.setColor(QPalette.Disabled, QPalette.WindowText, QColor("#93a6b6"))
    return pal


def code_block_style() -> str:
    """Inline CSS for a <pre> block that follows whichever theme is active.

    Several panels embedded a hard-coded dark background in rich text. That
    was written when the application was dark-only; in the light theme it
    became a black box holding dark text. Asking the live palette at call
    time keeps those blocks readable in both themes.
    """
    app = QApplication.instance()
    base = app.palette().color(QPalette.Base) if app else QColor("#ffffff")
    if base.lightness() < 128:          # dark theme
        return "background:#0b2033;color:#dceaf4;border:1px solid #27506d;"
    return "background:#f1f6fa;color:#0a1230;border:1px solid #d7e4ec;"


def missing_modules(*names: str) -> list[str]:
    """Which of *names* are not importable. Checked without importing them."""
    import importlib.util
    absent = []
    for name in names:
        try:
            if importlib.util.find_spec(name) is None:
                absent.append(name)
        except (ImportError, ValueError):
            absent.append(name)
    return absent


def optional_dependency_message(feature: str, *names: str) -> str:
    """A message naming exactly what to install, or "" when nothing is missing.

    A feature can need more than one package, and missing the second one is
    not always an ImportError: pyteomics imports fine without psims and then
    refuses to parse mzML with a PyteomicsError, which reached the user as a
    raw traceback. Checking every module a feature needs, up front, turns that
    into one sentence they can act on.
    """
    absent = missing_modules(*names)
    if not absent:
        return ""
    return (f"{feature} needs {'a package' if len(absent) == 1 else 'packages'} "
            f"that {'is' if len(absent) == 1 else 'are'} not installed: "
            f"{', '.join(absent)}.\n\nInstall with:\n    pip install "
            + " ".join(absent))


def explain_error(exc: BaseException) -> str:
    """Turn any exception into a sentence the user can act on.

    Panels report failures with ``str(exc)``. That is right for the
    ValueErrors and RuntimeErrors they raise themselves, whose text is written
    for the user. It is wrong for everything else:
    ``str(KeyError("localization_probability"))`` is
    ``"'localization_probability'"`` and ``str(FileNotFoundError(path))`` is
    the bare path -- and each of those reached the user as the whole
    explanation of what went wrong.
    """
    text = str(exc).strip()
    if isinstance(exc, KeyError):
        return (f"The table has no column named {text}. The file that was "
                "loaded is probably not the one this step expects.")
    if isinstance(exc, FileNotFoundError):
        return f"File not found: {getattr(exc, 'filename', None) or text}"
    if isinstance(exc, PermissionError):
        return (f"Permission denied: {getattr(exc, 'filename', None) or text}. "
                "Close the file in any other program, or choose another location.")
    if isinstance(exc, IsADirectoryError):
        return f"That is a folder, not a file: {getattr(exc, 'filename', None) or text}"
    if isinstance(exc, UnicodeDecodeError):
        return ("The file is not text in the expected encoding. It may be a "
                "binary file, or saved in another encoding.")
    if isinstance(exc, MemoryError):
        return "Ran out of memory. Try a smaller input, or close other programs."
    if isinstance(exc, (ValueError, RuntimeError)) and text:
        return text                  # written for the user where it was raised
    if not text:
        return f"{type(exc).__name__} with no message."
    return f"{type(exc).__name__}: {text}"


def _mpl_theme(dark: bool):
    if dark:
        matplotlib.rcParams.update({
            "figure.facecolor": PANEL, "axes.facecolor": "#0b2033",
            "savefig.facecolor": PANEL,
            "text.color": TEXT_DARK, "axes.labelcolor": TEXT_DARK,
            "xtick.color": "#9fb6c7", "ytick.color": "#9fb6c7",
            "axes.edgecolor": "#2a4257", "grid.color": "#1d3348",
            "font.size": 8, "axes.titlesize": 9, "axes.labelsize": 8,
            "legend.facecolor": PANEL, "legend.edgecolor": "#2a4257",
        })
    else:
        matplotlib.rcParams.update({
            "figure.facecolor": "white", "axes.facecolor": "white",
            "savefig.facecolor": "white",
            "text.color": "#102030", "axes.labelcolor": "#102030",
            "xtick.color": "#405060", "ytick.color": "#405060",
            "axes.edgecolor": "#b7c4cf", "grid.color": "#dde5ec",
            "font.size": 8, "axes.titlesize": 9, "axes.labelsize": 8,
            "legend.facecolor": "white", "legend.edgecolor": "#b7c4cf",
        })


DARK_QSS = f"""
QWidget {{ font-family: "Segoe UI Variable Text", "Segoe UI", Inter, "Noto Sans", "DejaVu Sans", system-ui, sans-serif; font-size: 13px; }}
QFrame#card {{ background: {PANEL}; border: 1px solid #1e3a52; border-radius: 10px; }}
QLabel#cardTitle {{ font-size: 14px; font-weight: bold; color: {ACCENT}; }}
QLabel#cardBody {{ color: #b9d0e0; }}
QLabel#h1 {{ font-size: 20px; font-weight: bold; color: {TEXT_DARK}; }}
QLabel#h2 {{ font-size: 15px; font-weight: bold; color: {ACCENT}; }}
QLabel#hint {{ color: #8fa8ba; font-size: 11px; }}
QListWidget#nav {{ background: #081d2e; border: none; outline: 0; font-size: 13px; }}
QListWidget#nav::item {{ padding: 11px 14px; border-left: 3px solid transparent; color: #c6dbe9; }}
QListWidget#nav::item:selected {{ background: {PANEL}; border-left: 3px solid {ACCENT};
                                  color: {ACCENT}; font-weight: bold; }}
QListWidget#nav::item:hover {{ background: #0c2336; }}
QPushButton {{ background: #16364e; border: 1px solid #27506d; border-radius: 6px;
               padding: 7px 14px; color: {TEXT_DARK}; }}
QPushButton:hover {{ background: #1b4260; }}
QPushButton:disabled {{ background: #122b3d; color: #5c7489; border-color: #1c3248; }}
QPushButton#primary {{ background: {ACCENT}; color: #06202e; font-weight: bold; border: none;
                       padding: 9px 16px; }}
QPushButton#primary:hover {{ background: #4fe3f5; }}
QPushButton#primary:disabled {{ background: #27566b; color: #88a6b5; }}
QLineEdit, QPlainTextEdit, QTextBrowser, QSpinBox, QDoubleSpinBox, QComboBox {{
    background: #0b2033; border: 1px solid #27506d; border-radius: 6px; padding: 5px;
    selection-background-color: {ACCENT}; selection-color: #06202e; }}
QTabWidget::pane {{ border: 1px solid #27506d; border-radius: 6px; }}
QTabBar::tab {{ background: #0c2336; padding: 7px 15px; border: 1px solid #27506d;
                border-bottom: none; border-top-left-radius: 6px; border-top-right-radius: 6px; }}
QTabBar::tab:selected {{ background: {PANEL}; color: {ACCENT}; font-weight: bold; }}
QHeaderView::section {{ background: #12314a; padding: 6px; border: none;
                        border-right: 1px solid #27506d; }}
QTableWidget, QTableView {{ gridline-color: #1e3a52; }}
QProgressBar {{ border: 1px solid #27506d; border-radius: 6px; text-align: center; }}
QProgressBar::chunk {{ background: {ACCENT}; }}
QStatusBar {{ color: #9fb6c7; }}
QTextBrowser {{ qproperty-openExternalLinks: true; }}

/* ---- Home page and header (0.6.0 shell) ---------------------------- */
QFrame#header {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                 stop:0 #06182a, stop:0.55 #0b2b47, stop:1 #10405f);
                 border-bottom: 1px solid #14405f; }}
QLabel#headerTag {{ color: #8fc7e8; font-size: 10px; letter-spacing: 2px; }}
QLabel#pill {{ background: {ACCENT}; color: #06202e; font-weight: bold;
               border-radius: 13px; padding: 5px 15px; }}
QPushButton#headerBtn {{ background: rgba(255,255,255,0.10); border: 1px solid rgba(255,255,255,0.18);
                         border-radius: 17px; color: #e6f3fb; font-size: 15px; padding: 0; }}
QPushButton#headerBtn:hover {{ background: rgba(255,255,255,0.20); }}
QWidget#sidebar {{ background: #081d2e; }}
QLabel#navHeader {{ color: #7b93a7; font-size: 10px; font-weight: bold; letter-spacing: 1px;
                    padding: 10px 14px 4px 14px; }}
QListWidget#recent {{ background: #081d2e; border: none; outline: 0; font-size: 13px; }}
QListWidget#recent::item {{ padding: 5px 10px; color: #a8c3d6; }}
QListWidget#recent::item:hover {{ background: #0c2336; color: {ACCENT}; }}
QLabel#hero {{ font-size: 23px; color: {TEXT_DARK}; }}
QFrame#chip {{ background: {PANEL}; border: 1px solid #1e3a52; border-radius: 10px; }}
QFrame#sep {{ color: #27506d; }}
QFrame#group {{ background: #0a2134; border: 1px solid #16324a; border-radius: 10px; }}
QLabel#groupTitle {{ font-size: 14px; font-weight: bold; color: {ACCENT}; }}
QFrame#card:hover {{ border: 1px solid {ACCENT}; background: #12304a; }}
QFrame#card[sel="1"] {{ border: 2px solid {ACCENT}; background: #12304a; }}
QLabel#cardTitle {{ font-size: 12px; font-weight: bold; color: #d7e9f5; }}
QFrame#detail {{ background: #0a2134; border-left: 1px solid #16324a; }}
QLabel#detailTitle {{ font-size: 17px; font-weight: bold; color: {ACCENT}; }}
QLabel#detailSection {{ font-size: 12px; font-weight: bold; color: #9fd8ef;
                        border-top: 1px solid #1b3a52; padding-top: 8px; }}

QFrame#headerDiv {{ color: rgba(255,255,255,0.22); }}
QLabel#headerTag2 {{ color: #6fb8e0; font-size: 9px; letter-spacing: 2.6px; }}
QTreeWidget#nav {{ background: #081d2e; border: none; outline: 0; font-size: 13px; }}
QTreeWidget#nav::item {{ padding: 7px 8px; color: #c6dbe9; border-radius: 8px; }}
QTreeWidget#nav::item:hover {{ background: #0c2336; }}
QTreeWidget#nav::item:selected {{ background: {ACCENT}; color: #06202e; font-weight: bold; }}
QFrame#detailStrip {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                      stop:0 #10405f, stop:1 #1d79c4); border-radius: 9px; }}
QLabel#detailTitle {{ font-size: 15px; font-weight: bold; color: #ffffff; }}
QPushButton#infoBtn {{ background: rgba(255,255,255,0.18); border: none; border-radius: 13px; }}
QPushButton#infoBtn:hover {{ background: rgba(255,255,255,0.32); }}
QLabel#cardPic {{ background: #06182a; border-radius: 7px; }}

/* ---- Menus, popups and tooltips ------------------------------------
   Qt draws these from the palette rather than from the surfaces styled
   above, so without explicit rules they follow the operating system's own
   light/dark setting instead of the app's. */
QMenuBar {{ background: #0a2236; color: #dceaf4;
           border-bottom: 1px solid #1e3a52; padding: 2px 4px; }}
QMenuBar::item {{ background: transparent; color: #dceaf4;
                 padding: 5px 12px; border-radius: 6px; }}
QMenuBar::item:selected {{ background: #16364e; color: #5fe3ff; }}
QMenuBar::item:pressed {{ background: #1b4260; color: #ffffff; }}
QMenu {{ background: #0e2b42; color: #dceaf4;
        border: 1px solid #27506d; border-radius: 8px; padding: 5px; }}
QMenu::item {{ padding: 6px 24px 6px 18px; border-radius: 5px; }}
QMenu::item:selected {{ background: #1b4260; color: #ffffff; }}
QMenu::item:disabled {{ color: #7d93a6; }}
QMenu::separator {{ height: 1px; background: #27506d; margin: 5px 8px; }}
/* Arrows for drop-downs and number boxes (shapes are in the polish sheet). */
QComboBox::down-arrow {{ image: url(biointel:ui/chevron-down_dark.png); }}
QComboBox::down-arrow:disabled {{ image: url(biointel:ui/chevron-down_disabled.png); }}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{ image: url(biointel:ui/chevron-up_dark.png); }}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{ image: url(biointel:ui/chevron-down_dark.png); }}
QSpinBox::up-arrow:disabled, QDoubleSpinBox::up-arrow:disabled {{ image: url(biointel:ui/chevron-up_disabled.png); }}
QSpinBox::down-arrow:disabled, QDoubleSpinBox::down-arrow:disabled {{ image: url(biointel:ui/chevron-down_disabled.png); }}
QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover,
QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover,
QComboBox::drop-down:hover {{ background: #1d4560; }}
QTabBar QToolButton {{ background: #0f2a40; border: 1px solid #27506d; }}
QTabBar QToolButton:hover {{ background: #1d4560; border-color: #3fd0f5; }}
QTabBar QToolButton:disabled {{ background: #0b2033; }}
QComboBox QAbstractItemView {{
    background: #0e2b42; color: #dceaf4;
    border: 1px solid #27506d; border-radius: 8px;
    selection-background-color: #19c6f0; selection-color: #071428;
    outline: 0; padding: 3px; }}
QToolTip {{ background: #0e2b42; color: #dceaf4;
           border: 1px solid #27506d; padding: 5px 8px; }}
QLabel#statusDetail {{ background: #0b2033; color: #dceaf4;
                      border: 1px solid #27506d; border-radius: 8px; padding: 11px; }}

/* Same reasoning as the light sheet: explicit, not palette-derived. */
QStackedWidget {{ background: {INK}; }}
/* QTextEdit and the scrollbars were styled in the light sheet only, so in
   dark mode they fell back to the platform's. */
QTextEdit {{
    border: 1px solid #1e3a52; border-radius: 8px; padding: 5px 8px;
    background: #0b2033; color: {TEXT_DARK};
    selection-background-color: {ACCENT}; selection-color: #06202e;
}}
QTextEdit:focus {{ border: 1px solid {ACCENT}; }}
QScrollBar:vertical {{ background: transparent; width: 11px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #1f4766; border-radius: 5px; min-height: 28px; }}
QScrollBar::handle:vertical:hover {{ background: #2d6286; }}
QScrollBar:horizontal {{ background: transparent; height: 11px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: #1f4766; border-radius: 5px; min-width: 28px; }}
QScrollBar::handle:horizontal:hover {{ background: #2d6286; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QDialog {{ background: {INK}; color: {TEXT_DARK}; }}
QDialog QLabel, QMessageBox QLabel, QWidget QLabel {{ color: {TEXT_DARK}; }}
QLabel:disabled, QCheckBox:disabled, QRadioButton:disabled {{ color: #6d8396; }}
QGroupBox {{
    background: {PANEL}; border: 1px solid #1e3a52; border-radius: 8px;
    margin-top: 14px; padding: 10px 8px 8px 8px; color: {TEXT_DARK};
}}
QGroupBox::title {{
    subcontrol-origin: margin; subcontrol-position: top left;
    left: 10px; padding: 0 5px; color: {ACCENT}; font-weight: bold;
}}
QCheckBox, QRadioButton {{ color: {TEXT_DARK}; spacing: 7px; }}
QCheckBox::indicator, QRadioButton::indicator {{ width: 15px; height: 15px; }}
QCheckBox::indicator:unchecked, QRadioButton::indicator:unchecked {{
    border: 1px solid #456a85; background: #0b2033;
}}
QCheckBox::indicator:checked, QRadioButton::indicator:checked {{
    border: 1px solid {ACCENT}; background: {ACCENT};
}}
QRadioButton::indicator {{ border-radius: 8px; }}
QDialogButtonBox QPushButton {{ min-width: 88px; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; }}
QSplitter::handle {{ background: #12314a; }}
QTabWidget::pane {{ border: 1px solid #1e3a52; background: {PANEL}; }}
QTabBar::tab {{ background: #0b2033; color: {TEXT_DARK}; padding: 6px 12px;
                border: 1px solid #1e3a52; border-bottom: none; }}
QTabBar::tab:selected {{ background: {PANEL}; color: {ACCENT}; font-weight: bold; }}
"""

LIGHT_QSS = """
QWidget { font-family: "Segoe UI Variable Text", "Segoe UI", Inter, "Noto Sans", "DejaVu Sans", system-ui, sans-serif; font-size: 13px; }
QFrame#card { background: #f5f9fc; border: 1px solid #ccd9e4; border-radius: 10px; }
QLabel#cardTitle { font-size: 14px; font-weight: bold; color: #0b6e8a; }
QLabel#cardBody { color: #35505f; }
QLabel#h1 { font-size: 20px; font-weight: bold; }
QLabel#h2 { font-size: 15px; font-weight: bold; color: #0b6e8a; }
QLabel#hint { color: #5d7385; font-size: 11px; }
QListWidget#nav { background: #eef4f9; border: none; outline: 0; font-size: 13px; }
QListWidget#nav::item { padding: 11px 14px; border-left: 3px solid transparent; }
QListWidget#nav::item:selected { background: white; border-left: 3px solid #0b9fc4;
                                 color: #0b6e8a; font-weight: bold; }
QPushButton { border: 1px solid #b9c9d6; border-radius: 6px; padding: 7px 14px; }
QPushButton#primary { background: #0b9fc4; color: white; font-weight: bold; border: none;
                      padding: 9px 16px; }
QPushButton#primary:hover { background: #0ab2da; }
QPushButton#primary:disabled { background: #a8c6d1; }
QTabBar::tab { padding: 7px 15px; }

/* ---- Home page and header (0.6.0 shell) ---------------------------- */
QFrame#header { background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                stop:0 #072033, stop:0.55 #0d3d5e, stop:1 #12506f);
                border-bottom: 1px solid #c9d8e4; }
QLabel#headerTag { color: #a9d4ee; font-size: 10px; letter-spacing: 2px; }
QLabel#pill { background: #1d79c4; color: #ffffff; font-weight: bold;
              border-radius: 13px; padding: 5px 15px; }
QPushButton#headerBtn { background: rgba(255,255,255,0.14); border: 1px solid rgba(255,255,255,0.25);
                        border-radius: 17px; color: #ffffff; font-size: 15px; padding: 0; }
QPushButton#headerBtn:hover { background: rgba(255,255,255,0.26); }
QWidget#sidebar { background: #ffffff; border-right: 1px solid #dde6ee; }
QLabel#navHeader { color: #7b8ea0; font-size: 10px; font-weight: bold; letter-spacing: 1px;
                   padding: 10px 14px 4px 14px; }
QListWidget#recent { background: #ffffff; border: none; outline: 0; font-size: 13px; }
QListWidget#recent::item { padding: 5px 10px; color: #4a5c6c; }
QListWidget#recent::item:hover { background: #eef5fb; color: #1d79c4; }
QLabel#hero { font-size: 23px; color: #12324a; }
QFrame#chip { background: #ffffff; border: 1px solid #dbe5ee; border-radius: 10px; }
QFrame#sep { color: #dbe5ee; }
QFrame#group { background: #ffffff; border: 1px solid #e0e8ef; border-radius: 10px; }
QLabel#groupTitle { font-size: 14px; font-weight: bold; color: #15567f; }
QFrame#card { background: #f7fafd; border: 1px solid #e3eaf1; border-radius: 10px; }
QFrame#card:hover { border: 1px solid #1d79c4; background: #eef6fd; }
QFrame#card[sel="1"] { border: 2px solid #1d79c4; background: #eaf4fd; }
QLabel#cardTitle { font-size: 12px; font-weight: bold; color: #244057; }
QFrame#detail { background: #ffffff; border-left: 1px solid #e0e8ef; }
QLabel#detailTitle { font-size: 17px; font-weight: bold; color: #15567f; }
QLabel#detailSection { font-size: 12px; font-weight: bold; color: #2b6c97;
                       border-top: 1px solid #e3eaf1; padding-top: 8px; }

QFrame#header { background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                stop:0 #05182a, stop:0.42 #0b3351, stop:1 #10567c); }
QLabel#headerTag { color: #a9d4ee; font-size: 10px; letter-spacing: 2.4px; font-weight: bold; }
QLabel#headerTag2 { color: #6fb8e0; font-size: 9px; letter-spacing: 2.6px; }
QFrame#headerDiv { color: rgba(255,255,255,0.28); }
QTreeWidget#nav { background: #ffffff; border: none; outline: 0; font-size: 13px; }
QTreeWidget#nav::item { padding: 7px 8px; color: #3c5468; border-radius: 8px; }
QTreeWidget#nav::item:hover { background: #eef5fb; }
QTreeWidget#nav::item:selected { background: #1d79c4; color: #ffffff; font-weight: bold; }
QFrame#detailStrip { background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                     stop:0 #0d3d5e, stop:1 #1d79c4); border-radius: 9px; }
QLabel#detailTitle { font-size: 15px; font-weight: bold; color: #ffffff; }
QPushButton#infoBtn { background: rgba(255,255,255,0.18); border: none; border-radius: 13px; }
QPushButton#infoBtn:hover { background: rgba(255,255,255,0.32); }
QLabel#cardPic { background: #0e2235; border-radius: 7px; }
QWidget { background-color: transparent; }
QScrollArea { background: #f1f5f9; }
QStackedWidget { background: #f1f5f9; }
/* Styled in the dark sheet only until the parity test caught it. */
QStatusBar { background: #eef4f8; color: #44606f; }

/* Nothing below may be left to the palette. A new top-level window on a
   system in dark mode is handed the platform's dark palette, and any
   widget this sheet does not colour explicitly paints with it -- which is
   how the database dialog came out black inside a light application. */
QDialog { background: #ffffff; color: #12232e; }
QDialog QLabel, QMessageBox QLabel, QWidget QLabel { color: #12232e; }
QLabel:disabled, QCheckBox:disabled, QRadioButton:disabled { color: #8a9ba6; }
QGroupBox {
    background: #f7fafc; border: 1px solid #ccd9e4; border-radius: 8px;
    margin-top: 14px; padding: 10px 8px 8px 8px; color: #12232e;
}
QGroupBox::title {
    subcontrol-origin: margin; subcontrol-position: top left;
    left: 10px; padding: 0 5px; color: #0f6f8c; font-weight: bold;
}
QCheckBox, QRadioButton { color: #12232e; spacing: 7px; }
QCheckBox::indicator, QRadioButton::indicator { width: 15px; height: 15px; }
QCheckBox::indicator:unchecked, QRadioButton::indicator:unchecked {
    border: 1px solid #9bb0c0; background: #ffffff;
}
QCheckBox::indicator:checked, QRadioButton::indicator:checked {
    border: 1px solid #0f6f8c; background: #0f6f8c;
}
QRadioButton::indicator { border-radius: 8px; }
QDialogButtonBox QPushButton { min-width: 88px; }
QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }
QSplitter::handle { background: #dbe6ee; }
QTabWidget::pane { border: 1px solid #ccd9e4; background: #ffffff; }
QTabBar::tab { background: #eef4f8; color: #12232e; padding: 6px 12px;
               border: 1px solid #ccd9e4; border-bottom: none; }
QTabBar::tab:selected { background: #ffffff; color: #0f6f8c; font-weight: bold; }
"""

# ---------------------------------------------------------------------------
# Research Command Center skin: applied over LIGHT_QSS so the working panels
# share the header and sidebar's palette instead of reading as a second
# application bolted on beneath them.
# ---------------------------------------------------------------------------
COMMAND_CENTER_QSS = """
QWidget#moduleSurface { background: transparent; }
QFrame#moduleCard { background: rgba(255,255,255,0.94);
                    border: 1px solid rgba(255,255,255,0.9);
                    border-radius: 16px; }
QLabel#crumb { background: transparent; font-size: 13px; font-weight: 600; }
QLabel#moduleTitle { background: transparent; color: #0a1230;
                     font-size: 27px; font-weight: 700; }
QPushButton#backChip { background: rgba(255,255,255,0.86); border: 1px solid #bcd6e8;
                       border-radius: 15px; padding: 6px 16px; color: #0a4a7a;
                       font-weight: 600; }
QPushButton#backChip:hover { background: #ffffff; border-color: #2ccdf6; color: #0a1230; }

QPushButton { border: 1px solid #c3d4e1; border-radius: 8px; padding: 7px 14px;
              background: #ffffff; color: #0a1230; }
QPushButton:hover { border-color: #2ccdf6; }
QPushButton:disabled { color: #93a6b6; background: #f1f5f8; }
QPushButton#primary { background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                      stop:0 #0ff3fd, stop:1 #2ccdf6);
                      color: #071428; font-weight: 700; border: 1px solid #9fe9f6;
                      border-radius: 13px; padding: 9px 18px; }
QPushButton#primary:hover { background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                            stop:0 #5ff8ff, stop:1 #58dcf9); }
QPushButton#primary:disabled { background: #cfe3ea; color: #6d8595; border-color: #cfe3ea; }

QTabWidget::pane { border: 1px solid #d7e4ec; border-radius: 10px; background: #ffffff; top: -1px; }
QTabBar::tab { padding: 8px 16px; margin-right: 3px; color: #3c5468;
               background: rgba(255,255,255,0.55);
               border: 1px solid #d7e4ec; border-bottom: none;
               border-top-left-radius: 9px; border-top-right-radius: 9px; }
QTabBar::tab:selected { background: #ffffff; color: #0a1230; font-weight: 700;
                        border-bottom: 2px solid #19c6f0; }
QTabBar::tab:hover:!selected { color: #0a1230; }

QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QDoubleSpinBox, QComboBox {
    border: 1px solid #c8d8e4; border-radius: 8px; padding: 5px 8px;
    background: #ffffff; selection-background-color: #9fe9f6;
    selection-color: #071428; }
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QSpinBox:focus,
QDoubleSpinBox:focus, QComboBox:focus { border: 1px solid #19c6f0; }

QHeaderView::section { background: #eef6fb; color: #0a1230; font-weight: 600;
                       border: none; border-right: 1px solid #dde8f0;
                       border-bottom: 1px solid #cfdfea; padding: 6px 8px; }
QTableWidget, QTableView, QTreeWidget, QListWidget { background: #ffffff;
    alternate-background-color: #f6fafd; gridline-color: #e3edf4;
    border: 1px solid #d7e4ec; border-radius: 10px; }
QTableWidget::item:selected, QTableView::item:selected { background: #d8f4fb; color: #0a1230; }
QTextBrowser { background: #ffffff; border: 1px solid #d7e4ec; border-radius: 10px; }
QLabel#hint { color: #5d7385; font-size: 11px; background: transparent; }
QProgressBar { border: 1px solid #c8d8e4; border-radius: 7px; background: #ffffff;
               text-align: center; }
QProgressBar::chunk { background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                      stop:0 #0ff3fd, stop:1 #2ccdf6); border-radius: 6px; }
QScrollBar:vertical { background: transparent; width: 11px; margin: 2px; }
QScrollBar::handle:vertical { background: #b9d3e3; border-radius: 5px; min-height: 28px; }
QScrollBar::handle:vertical:hover { background: #8fc3dc; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
QScrollBar:horizontal { background: transparent; height: 11px; margin: 2px; }
QScrollBar::handle:horizontal { background: #b9d3e3; border-radius: 5px; min-width: 28px; }
QSplitter::handle { background: transparent; }

/* ---- Menus, popups and tooltips ------------------------------------
   See the matching block in DARK_QSS. Without these the menu bar and the
   combo-box popups followed Windows' own dark mode and rendered black
   inside an otherwise light window. */
QMenuBar { background: #ffffff; color: #0a1230;
           border-bottom: 1px solid #d7e4ec; padding: 2px 4px; }
QMenuBar::item { background: transparent; color: #0a1230;
                 padding: 5px 12px; border-radius: 6px; }
QMenuBar::item:selected { background: #e3f4fb; color: #0a4a7a; }
QMenuBar::item:pressed { background: #cfeefa; color: #0a1230; }
QMenu { background: #ffffff; color: #0a1230;
        border: 1px solid #c8d8e4; border-radius: 8px; padding: 5px; }
QMenu::item { padding: 6px 24px 6px 18px; border-radius: 5px; }
QMenu::item:selected { background: #e3f4fb; color: #0a1230; }
QMenu::item:disabled { color: #93a6b6; }
QMenu::separator { height: 1px; background: #dde8f0; margin: 5px 8px; }
/* Arrows for drop-downs and number boxes (shapes are in the polish sheet). */
QComboBox::down-arrow { image: url(biointel:ui/chevron-down.png); }
QComboBox::down-arrow:disabled { image: url(biointel:ui/chevron-down_disabled.png); }
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow { image: url(biointel:ui/chevron-up.png); }
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow { image: url(biointel:ui/chevron-down.png); }
QSpinBox::up-arrow:disabled, QDoubleSpinBox::up-arrow:disabled { image: url(biointel:ui/chevron-up_disabled.png); }
QSpinBox::down-arrow:disabled, QDoubleSpinBox::down-arrow:disabled { image: url(biointel:ui/chevron-down_disabled.png); }
QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover,
QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover,
QComboBox::drop-down:hover { background: #e3f4fb; }
QTabBar QToolButton { background: #ffffff; border: 1px solid #d7e4ec; }
QTabBar QToolButton:hover { background: #e3f4fb; border-color: #19c6f0; }
QTabBar QToolButton:disabled { background: #f1f5f8; }
QComboBox QAbstractItemView {
    background: #ffffff; color: #0a1230;
    border: 1px solid #c8d8e4; border-radius: 8px;
    selection-background-color: #19c6f0; selection-color: #071428;
    outline: 0; padding: 3px; }
QToolTip { background: #ffffff; color: #0a1230;
           border: 1px solid #c8d8e4; padding: 5px 8px; }
QLabel#statusDetail { background: #f1f6fa; color: #0a1230;
                      border: 1px solid #d7e4ec; border-radius: 8px; padding: 11px; }
"""


def moved_notice(shell, page_name: str, what: str, why: str = "",
                 carry=None, button_text: str = ""):
    """A tab that used to hold a duplicate, pointing at the one place it lives.

    The option is not deleted from the application; it is deleted from *here*,
    and this says where it went and takes you there, carrying whatever you had
    typed. Leaving a dead tab, or silently dropping the tab, would both be
    worse than saying what happened.
    """
    from PySide6.QtWidgets import (QWidget, QVBoxLayout, QLabel, QPushButton,
                                   QHBoxLayout)
    page = QWidget()
    lay = QVBoxLayout(page)
    lay.setContentsMargins(18, 16, 18, 16)
    head = QLabel(f"{what} lives on the {page_name} page")
    head.setObjectName("h2")
    head.setWordWrap(True)
    lay.addWidget(head)
    lead = (why + " ") if why else ""
    body = QLabel(
        lead + "It used to be here as well, which meant two places to look "
               "and two sets of numbers to reconcile. There is now one.")
    body.setWordWrap(True)
    body.setObjectName("hint")
    lay.addWidget(body)
    row = QHBoxLayout()
    button = QPushButton(button_text or f"Open {page_name}")

    def open_it():
        if shell is None:
            return
        from .shell import PAGE_INDEX
        index = PAGE_INDEX.get(page_name)
        if index is None:
            return
        if carry:
            try:
                carry()
            except Exception:
                pass                       # the move matters more than the carry
        shell.go(index)

    button.clicked.connect(open_it)
    row.addWidget(button)
    row.addStretch(1)
    lay.addLayout(row)
    lay.addStretch(1)
    return page
