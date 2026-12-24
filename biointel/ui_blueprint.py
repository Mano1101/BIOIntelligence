"""Export every page as a Qt Designer file, and read an edited one back.

The application builds its pages in Python, which is why there were no ``.ui``
files to edit. This module makes the round trip work anyway:

* ``export_page`` walks a built page and writes a ``.ui`` file that Qt
  Designer opens, with every widget named, so the whole interface can be seen
  and changed in the designer.
* ``apply_page`` reads an edited ``.ui`` back and applies it to the live page.

What comes back is deliberately a subset: wording, tooltips, fonts, colours
and per-widget stylesheets, sizes, alignment, whether a control is shown or
enabled, tab titles, and layout spacing and margins. Those are the properties
that change how a page looks and reads, and none of them can leave the
application in a state where a button no longer does anything.

What does not come back is structure: adding, deleting or reparenting
widgets, and signal connections. A control that the Python code needs cannot
be removed from under it by editing a file, and a new control dragged in from
the designer's palette would have nothing wired to it. Anything in the file
that could not be applied is reported rather than passed over, so an edit that
did nothing says so instead of looking like the application ignored it.

Widgets are matched by object name. Names are assigned by walking the page in
a fixed order, so the same walk at export and at load gives the same names and
an edited file keeps matching after the application is updated -- unless that
update changes the page's structure, which the report will then show as
unmatched names.
"""
from __future__ import annotations

import os
import xml.etree.ElementTree as ET
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QAbstractButton, QComboBox, QGroupBox, QLabel,
                               QLayout, QLineEdit, QPlainTextEdit, QTabWidget,
                               QWidget)

#: Where edited pages are read from, relative to this package.
UI_DIRECTORY = "ui"

#: Qt classes Designer knows. Anything else is declared as a custom widget
#: standing on its nearest known base, so the file still opens.
KNOWN_BASES = (
    "QWidget", "QFrame", "QLabel", "QPushButton", "QToolButton", "QCheckBox",
    "QRadioButton", "QLineEdit", "QPlainTextEdit", "QTextEdit", "QTextBrowser",
    "QComboBox", "QSpinBox", "QDoubleSpinBox", "QSlider", "QProgressBar",
    "QTableWidget", "QTableView", "QTreeWidget", "QListWidget", "QTabWidget",
    "QGroupBox", "QScrollArea", "QSplitter", "QStackedWidget", "QToolBar",
)


def ui_directory() -> Path:
    """The folder edited pages are read from.

    ``BIOINTELLIGENCE_UI_DIR`` overrides it, so an edited interface can live
    outside the installation folder and survive an update.
    """
    override = os.environ.get("BIOINTELLIGENCE_UI_DIR", "").strip()
    if override:
        return Path(override).expanduser()
    return Path(__file__).resolve().parent / UI_DIRECTORY


def page_path(page: str) -> Path:
    """The file an edited page is read from: one file per navigation page."""
    return ui_directory() / f"{slug(page)}.ui"


def slug(name: str) -> str:
    """A file name from a page title: lower case, words joined by underscores."""
    kept = [character.lower() if character.isalnum() else " "
            for character in str(name)]
    return "_".join("".join(kept).split()) or "page"


# --------------------------------------------------------------- naming

def _base_class(widget: QWidget) -> str:
    """The nearest class Qt Designer knows, for a custom widget."""
    for klass in type(widget).__mro__:
        if klass.__name__ in KNOWN_BASES:
            return klass.__name__
    return "QWidget"


#: Widgets Qt makes for itself inside other widgets. They are not controls
#: anyone would edit, and a table's header and scroll bars in particular only
#: come into existence once the table has been shown -- so including them made
#: every exported file list names that were not there when it was read back.
PLUMBING = {"QScrollBar", "QHeaderView", "QSizeGrip", "QTabBar",
            "QWidgetLineControl"}

#: Widgets that are exported as themselves and not opened up. A matplotlib
#: canvas builds its own children when it first draws, and a web view builds
#: a whole tree of them; neither is anything to edit, and their appearing
#: later is what made an exported file stop matching the page it came from.
LEAVES = {"Plot", "FigureCanvasQTAgg", "FigureCanvas", "QWebEngineView",
          "NavigationToolbar2QT", "QComboBox"}


def _is_leaf(widget: QWidget) -> bool:
    return any(klass.__name__ in LEAVES for klass in type(widget).__mro__)


def visible_children(widget: QWidget) -> list[QWidget]:
    """The child widgets worth showing, looking through Qt's own containers.

    A scroll area keeps its contents inside a viewport Qt creates and names
    ``qt_scrollarea_viewport``; a tab widget keeps its pages inside
    ``qt_tabwidget_stackedwidget``. Those are Qt's plumbing, not controls
    anyone would want to edit, but everything on the page lives underneath
    them -- so they are passed through rather than skipped, which is what an
    earlier version did, and it pruned all but a handful of widgets out of
    every exported page.
    """
    if _is_leaf(widget):
        return []
    out: list[QWidget] = []
    for child in widget.findChildren(QWidget, options=Qt.FindDirectChildrenOnly):
        if type(child).__name__ in PLUMBING:
            continue
        if child.objectName().startswith("qt_"):
            out.extend(visible_children(child))
        else:
            out.append(child)
    return out


def assign_names(root: QWidget) -> dict[str, QWidget]:
    """Map a stable key to every widget and layout on the page.

    The key is a path: each step is the widget's object name, or its class
    where it has none, plus its position among the siblings of that kind. So a
    button is identified by where it sits, not by a running count over the
    whole page.

    The earlier version numbered widgets sequentially across the page, and
    that was unsafe. One widget appearing anywhere -- a plot building its own
    children on first draw, say -- shifted every number after it, and an edit
    meant for one label landed silently on another. With a path, a change in
    one branch leaves every other branch's keys exactly as they were, and a
    key that no longer matches is reported instead of quietly hitting the
    wrong control.

    Object names are deliberately not used on their own: ``primary``, ``hint``
    and ``h1`` are style classes worn by many widgets at once, which is
    ordinary Qt practice. Nothing on the page is renamed; the live object
    names are left as the stylesheets and the Python code expect them.
    """
    found: dict[str, QWidget] = {}

    def _step(item, taken: dict[str, int]) -> str:
        base = item.objectName()
        if not base or base.startswith("qt_"):
            base = type(item).__name__
        taken[base] = taken.get(base, 0) + 1
        return f"{base}{taken[base]}"

    def _walk_layout(layout: QLayout, prefix: str) -> None:
        taken: dict[str, int] = {}
        for index in range(layout.count()):
            child = layout.itemAt(index).layout()
            if child is None:
                continue
            key = f"{prefix}.{_step(child, taken)}"
            found[key] = child
            _walk_layout(child, key)

    def _walk(widget: QWidget, prefix: str) -> None:
        taken: dict[str, int] = {}
        layout = widget.layout()
        if layout is not None:
            key = f"{prefix}.{_step(layout, taken)}"
            found[key] = layout
            _walk_layout(layout, key)
        for child in visible_children(widget):
            key = f"{prefix}.{_step(child, taken)}"
            found[key] = child
            _walk(child, key)

    root_key = root.objectName() or type(root).__name__
    found[root_key] = root
    _walk(root, root_key)
    return found


# ------------------------------------------------------- what travels

def _text_of(widget: QWidget) -> str | None:
    if isinstance(widget, QGroupBox):
        return widget.title()
    if isinstance(widget, (QLabel, QAbstractButton)):
        return widget.text()
    if isinstance(widget, QLineEdit):
        return widget.text()
    return None


#: A Qt dynamic property marking text the page works out when it runs -- a
#: data directory, a package count, a machine name. Such text belongs to the
#: machine the application is running on, not to the layout, so it is neither
#: written into the .ui file nor read back out of one. Without this, exporting
#: on the build machine froze that machine's own state into a shipped file:
#: Research Hub told every user their data was on /tmp/bio_data_research,
#: which was true of the Linux container that built it and of nowhere else.
#:
#: Set it where the label is created:  label.setProperty(RUNTIME_TEXT, True)
RUNTIME_TEXT = "biointelRuntimeText"


#: Set this to export a page as the code builds it, rather than as an existing
#: .ui file has already rewritten it. Exporting an applied page writes the
#: file's own text straight back into the file, so anything stale in it --
#: a label the code no longer produces, a build machine's path -- survives
#: every re-export. tools/export_ui.py sets this; nothing else should.
_APPLY_DISABLED = False


def disable_apply(disabled: bool = True) -> None:
    """Stop apply_page changing pages, for a run that only exports."""
    global _APPLY_DISABLED
    _APPLY_DISABLED = bool(disabled)


def apply_is_disabled() -> bool:
    return _APPLY_DISABLED


def computed_at_runtime(widget: QWidget) -> bool:
    """Whether this widget's text is the machine's state, not the layout's."""
    try:
        return bool(widget.property(RUNTIME_TEXT))
    except Exception:                        # noqa: BLE001 - a plain false
        return False


def _machine_locations() -> tuple[str, ...]:
    """Directories that belong to the machine this is running on."""
    import tempfile
    found = []
    for place in (Path.home(), Path.cwd(), Path(tempfile.gettempdir())):
        try:
            text = str(place.resolve())
        except Exception:                    # noqa: BLE001 - skip that one
            continue
        if len(text) > 3:                    # not "/" and not "C:\"
            found.append(text)
    # The build runs as root in a container and MM's machine is Windows, so
    # these prefixes are a build machine's and never a user's own.
    found += ["/root/", "/home/", "/mnt/", "/tmp/", "/var/folders/"]
    return tuple(found)


def names_this_machine(value: str) -> str:
    """The build machine's own path or state inside a piece of text, or "".

    A safety net under RUNTIME_TEXT, for the labels nobody remembered to mark.
    Shipped files have carried ``/root/BIOINTELLIGENCE/data``, the old build
    directory ``/home/claude/BIO_V126/biointel/theme``, and -- worst --
    "62 GB free of 271 GB", which measured the container that built the file
    and was shown to the user as their own disk.
    """
    text = str(value)
    for place in _machine_locations():
        if place in text:
            return place
    return ""


def _set_text(widget: QWidget, value: str) -> bool:
    if computed_at_runtime(widget):
        # Refused rather than ignored: a file exported before this guard
        # existed still carries the build machine's path, and applying it
        # would put that path back on screen.
        return False
    if isinstance(widget, QGroupBox):
        widget.setTitle(value)
        return True
    if isinstance(widget, (QLabel, QAbstractButton, QLineEdit)):
        widget.setText(value)
        return True
    return False


def _placeholder_of(widget: QWidget) -> str | None:
    if isinstance(widget, (QLineEdit, QPlainTextEdit)):
        return widget.placeholderText()
    return None


def _set_placeholder(widget: QWidget, value: str) -> bool:
    if isinstance(widget, (QLineEdit, QPlainTextEdit)):
        widget.setPlaceholderText(value)
        return True
    return False


#: name -> (read from the widget, write to the widget, the XML property type)
PROPERTIES = {
    "text": (_text_of, _set_text, "string"),
    "placeholderText": (_placeholder_of, _set_placeholder, "string"),
    "toolTip": (lambda w: w.toolTip(),
                lambda w, v: (w.setToolTip(v), True)[1], "string"),
    "statusTip": (lambda w: w.statusTip(),
                  lambda w, v: (w.setStatusTip(v), True)[1], "string"),
    "styleSheet": (lambda w: w.styleSheet(),
                   lambda w, v: (w.setStyleSheet(v), True)[1], "string"),
    "enabled": (lambda w: w.isEnabled(),
                lambda w, v: (w.setEnabled(v), True)[1], "bool"),
    "visible": (lambda w: not w.isHidden(),
                lambda w, v: (w.setVisible(v), True)[1], "bool"),
    "minimumHeight": (lambda w: w.minimumHeight(),
                      lambda w, v: (w.setMinimumHeight(int(v)), True)[1], "number"),
    "minimumWidth": (lambda w: w.minimumWidth(),
                     lambda w, v: (w.setMinimumWidth(int(v)), True)[1], "number"),
    "maximumHeight": (lambda w: w.maximumHeight(),
                      lambda w, v: (w.setMaximumHeight(int(v)), True)[1], "number"),
    "maximumWidth": (lambda w: w.maximumWidth(),
                     lambda w, v: (w.setMaximumWidth(int(v)), True)[1], "number"),
}

#: Properties that only make sense on a layout.
LAYOUT_PROPERTIES = {
    "spacing": (lambda l: l.spacing(),
                lambda l, v: (l.setSpacing(int(v)), True)[1], "number"),
    "leftMargin": (lambda l: l.contentsMargins().left(),
                   lambda l, v: (_margin(l, left=int(v)), True)[1], "number"),
    "topMargin": (lambda l: l.contentsMargins().top(),
                  lambda l, v: (_margin(l, top=int(v)), True)[1], "number"),
    "rightMargin": (lambda l: l.contentsMargins().right(),
                    lambda l, v: (_margin(l, right=int(v)), True)[1], "number"),
    "bottomMargin": (lambda l: l.contentsMargins().bottom(),
                     lambda l, v: (_margin(l, bottom=int(v)), True)[1], "number"),
}

#: The maximum sizes Qt uses to mean "no maximum". Writing them into the file
#: would fill it with noise, so they are left out.
_UNSET_MAXIMUM = 16777215


def _margin(layout: QLayout, left=None, top=None, right=None, bottom=None) -> None:
    current = layout.contentsMargins()
    layout.setContentsMargins(
        current.left() if left is None else left,
        current.top() if top is None else top,
        current.right() if right is None else right,
        current.bottom() if bottom is None else bottom)


def _font_properties(widget: QWidget) -> dict:
    """The parts of a font worth carrying: family, size, weight, italic."""
    font = widget.font()
    return {"family": font.family(),
            "pointsize": font.pointSize(),
            "bold": font.bold(),
            "italic": font.italic()}


def _apply_font(widget: QWidget, values: dict) -> bool:
    font = QFont(widget.font())
    if values.get("family"):
        font.setFamily(values["family"])
    if values.get("pointsize") and int(values["pointsize"]) > 0:
        font.setPointSize(int(values["pointsize"]))
    if "bold" in values:
        font.setBold(bool(values["bold"]))
    if "italic" in values:
        font.setItalic(bool(values["italic"]))
    widget.setFont(font)
    return True


# ------------------------------------------------------------- export

def _property_element(parent: ET.Element, name: str, kind: str, value) -> None:
    node = ET.SubElement(parent, "property", {"name": name})
    if kind == "string":
        ET.SubElement(node, "string").text = str(value)
    elif kind == "bool":
        ET.SubElement(node, "bool").text = "true" if value else "false"
    else:
        ET.SubElement(node, "number").text = str(int(value))


def _widget_element(widget: QWidget, custom: dict[str, str],
                    key: str) -> ET.Element:
    klass = type(widget).__name__
    if klass not in KNOWN_BASES:
        custom[klass] = _base_class(widget)
    element = ET.Element("widget", {"class": klass, "name": key})
    if widget.objectName() and widget.objectName() != key:
        # The live object name, which stylesheets select on, kept where it can
        # be seen but not used as the key.
        comment = ET.Comment(f" style name: {widget.objectName()} ")
        element.append(comment)
    for name, (read, _, kind) in PROPERTIES.items():
        try:
            value = read(widget)
        except Exception:
            continue
        if value is None:
            continue
        if kind == "string" and not str(value):
            continue
        if kind == "string" and name in ("text", "placeholderText", "toolTip"):
            if computed_at_runtime(widget):
                continue        # the machine's state, not the layout's
            if names_this_machine(value):
                continue        # a build machine's path; see names_this_machine
        if kind == "number":
            if not value:
                continue
            if name.startswith("maximum") and int(value) >= _UNSET_MAXIMUM:
                continue
        if name == "enabled" and value:
            continue            # enabled is the default; only disabling is news
        if name == "visible" and value:
            continue
        _property_element(element, name, kind, value)
    font = ET.SubElement(element, "property", {"name": "font"})
    font_node = ET.SubElement(font, "font")
    for key, value in _font_properties(widget).items():
        # A point size of -1 means the font was set in pixels, not points.
        # Writing it out would put a size of -1 in front of the designer.
        if key == "pointsize" and int(value) <= 0:
            continue
        ET.SubElement(font_node, key).text = (
            "true" if value is True else "false" if value is False else str(value))
    if isinstance(widget, QTabWidget):
        for index in range(widget.count()):
            tab = ET.SubElement(element, "tab", {"index": str(index)})
            attribute = ET.SubElement(tab, "attribute", {"name": "title"})
            ET.SubElement(attribute, "string").text = widget.tabText(index)
    if isinstance(widget, QComboBox):
        for index in range(widget.count()):
            item = ET.SubElement(element, "item")
            prop = ET.SubElement(item, "property", {"name": "text"})
            ET.SubElement(prop, "string").text = widget.itemText(index)
    return element


def _layout_element(layout: QLayout, key: str) -> ET.Element:
    element = ET.Element("layout", {"class": type(layout).__name__,
                                    "name": key})
    for name, (read, _, kind) in LAYOUT_PROPERTIES.items():
        try:
            value = read(layout)
        except Exception:
            continue
        _property_element(element, name, kind, value)
    return element


def export_page(page: QWidget, title: str = "") -> str:
    """Serialise a built page as Qt Designer XML.

    The tree is the real one: every widget the page holds, in the order Qt
    holds them, with the names the application will look for when the file is
    read back.
    """
    custom: dict[str, str] = {}
    root = ET.Element("ui", {"version": "4.0"})
    ET.SubElement(root, "class").text = page.objectName()

    keys = {id(item): key for key, item in assign_names(page).items()}

    def _build_layout(layout: QLayout, placed: set) -> ET.Element:
        """Emit a layout, its nested layouts and the widgets it holds.

        Nested layouts are emitted too. An earlier version only wrote the one
        layout a widget owns, so the spacing and margins of every row built
        with addLayout -- most of them -- could be seen in the application but
        not edited in the file.
        """
        element = _layout_element(layout, keys[id(layout)])
        for index in range(layout.count()):
            item = layout.itemAt(index)
            child_layout = item.layout()
            if child_layout is not None and id(child_layout) in keys:
                node = ET.SubElement(element, "item")
                node.append(_build_layout(child_layout, placed))
                continue
            child_widget = item.widget()
            if child_widget is not None and id(child_widget) in keys:
                placed.add(id(child_widget))
                node = ET.SubElement(element, "item")
                node.append(_build(child_widget))
        return element

    def _build(widget: QWidget) -> ET.Element:
        element = _widget_element(widget, custom, keys[id(widget)])
        layout = widget.layout()
        placed: set = set()
        if layout is not None and id(layout) in keys:
            element.append(_build_layout(layout, placed))
        # Children Qt keeps outside the layout -- the contents of a scroll
        # area, the pages of a tab widget -- are attached to the widget
        # itself, so nothing on the page is left out of the file.
        for child in visible_children(widget):
            if id(child) not in placed:
                element.append(_build(child))
        return element

    root.append(_build(page))
    if custom:
        customs = ET.SubElement(root, "customwidgets")
        for klass, base in sorted(custom.items()):
            node = ET.SubElement(customs, "customwidget")
            ET.SubElement(node, "class").text = klass
            ET.SubElement(node, "extends").text = base
            ET.SubElement(node, "header").text = "biointel"
    ET.SubElement(root, "resources")
    ET.SubElement(root, "connections")
    ET.indent(root, space=" ")
    header = (
        f"<!-- BIOINTELLIGENCE page: {title or page.objectName()}\n"
        "\n"
        "     Open this in Qt Designer, change it, save it, and restart the\n"
        "     application. Wording, tooltips, fonts, colours, per-widget\n"
        "     stylesheets, sizes, tab titles and layout spacing are read back.\n"
        "\n"
        "     Adding, deleting or moving widgets is not read back: the Python\n"
        "     code holds the controls and their connections, so a control\n"
        "     removed here would still exist in the running page, and a new\n"
        "     one dragged in would have nothing wired to it. The application\n"
        "     lists anything it could not apply under Help -> Interface files.\n"
        "\n"
        "     Delete this file to go back to the shipped layout.\n"
        "-->\n")
    return ("<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n" + header
            + ET.tostring(root, encoding="unicode") + "\n")


# -------------------------------------------------------------- apply

def _read_value(node: ET.Element, kind: str):
    child = node.find("string")
    if child is not None:
        return child.text or ""
    child = node.find("bool")
    if child is not None:
        return (child.text or "").strip().lower() == "true"
    for tag in ("number", "int"):
        child = node.find(tag)
        if child is not None:
            try:
                return int((child.text or "0").strip())
            except ValueError:
                return 0
    return None


def _font_values(node: ET.Element) -> dict:
    font = node.find("font")
    if font is None:
        return {}
    values = {}
    for child in font:
        text = (child.text or "").strip()
        if child.tag in ("bold", "italic", "underline"):
            values[child.tag] = text.lower() == "true"
        elif child.tag == "pointsize":
            try:
                values["pointsize"] = int(text)
            except ValueError:
                pass
        elif child.tag == "family":
            values["family"] = text
    return values


def apply_page(page: QWidget, path: str | Path | None = None,
               title: str = "") -> dict:
    """Apply an edited Qt Designer file to a built page.

    Returns a report: what was applied, what in the file matched nothing, and
    what matched but could not be applied to that kind of widget. Nothing is
    raised for a bad file -- a broken interface file should leave the shipped
    page on screen, not stop the application.
    """
    target = Path(path) if path else page_path(title or page.objectName())
    report = {"page": title or page.objectName(), "file": str(target),
              "applied": False, "changes": 0, "widgets_changed": [],
              "unmatched_names": [], "not_applicable": [], "stale_tabs": [],
              "problem": ""}
    if apply_is_disabled():
        report["problem"] = "interface files are not being applied in this run"
        return report
    if not target.is_file():
        report["problem"] = "no interface file for this page"
        return report
    try:
        tree = ET.parse(target)
    except Exception as error:
        report["problem"] = f"the file could not be read as Qt Designer XML: {error}"
        return report

    names = assign_names(page)
    changed: set[str] = set()
    for element in tree.getroot().iter():
        if element.tag not in ("widget", "layout"):
            continue
        name = element.get("name", "")
        if not name:
            continue
        item = names.get(name)
        if item is None:
            report["unmatched_names"].append(name)
            continue
        table = LAYOUT_PROPERTIES if element.tag == "layout" else PROPERTIES
        for node in element.findall("property"):
            key = node.get("name", "")
            if key == "font" and element.tag == "widget":
                values = _font_values(node)
                if values and _apply_font(item, values):
                    changed.add(name)
                    report["changes"] += 1
                continue
            entry = table.get(key)
            if entry is None:
                report["not_applicable"].append(f"{name}.{key}")
                continue
            _, write, kind = entry
            value = _read_value(node, kind)
            if value is None:
                continue
            try:
                if write(item, value):
                    changed.add(name)
                    report["changes"] += 1
                else:
                    report["not_applicable"].append(f"{name}.{key}")
            except Exception:
                report["not_applicable"].append(f"{name}.{key}")
        if element.tag == "widget" and isinstance(item, QTabWidget):
            # Tab titles are the one property matched by POSITION rather than
            # by name, so a file written before a tab was inserted renames
            # every tab after the insertion point -- silently, because each
            # index is still in range and each title is still a valid string.
            # That is how a "Find a protein" tab once came back labelled
            # "Real images (datasets)". If the file does not describe the same
            # number of tabs as the widget has, the titles are not that
            # widget's titles any more: report it and leave them alone.
            tabs = element.findall("tab")
            if tabs and len(tabs) != item.count():
                report["stale_tabs"].append(
                    f"{name}: the file describes {len(tabs)} tab(s) but this "
                    f"build has {item.count()}. Tab titles were not applied, "
                    f"because matching them by position would rename the "
                    f"wrong tabs. Re-export this page to refresh the file.")
                tabs = []
            for tab in tabs:
                try:
                    index = int(tab.get("index", "-1"))
                except ValueError:
                    continue
                attribute = tab.find("attribute[@name='title']/string")
                if attribute is not None and 0 <= index < item.count():
                    item.setTabText(index, attribute.text or "")
                    changed.add(name)
                    report["changes"] += 1

    report["applied"] = True
    report["widgets_changed"] = sorted(changed)
    report["unmatched_names"] = sorted(set(report["unmatched_names"]))
    report["not_applicable"] = sorted(set(report["not_applicable"]))
    report["stale_tabs"] = sorted(set(report["stale_tabs"]))
    report["method"] = (
        "Widgets are matched by object name and the editable properties are "
        "copied onto them. Structure is not: the file cannot add, remove or "
        "move a control, because the Python code owns those and their "
        "connections.")
    report["limitations"] = (
        "A name in the file that matches nothing is listed rather than "
        "ignored, which is usually a control the application has since "
        "renamed or removed. Edits are read once when the page is built, so a "
        "change shows after a restart.")
    return report


def status() -> dict:
    """Which pages have an edited interface file waiting, for the environment report."""
    directory = ui_directory()
    files = sorted(directory.glob("*.ui")) if directory.is_dir() else []
    return {
        "directory": str(directory),
        "overridden_by_environment": bool(
            os.environ.get("BIOINTELLIGENCE_UI_DIR", "").strip()),
        "edited_pages": [path.stem for path in files],
        "file_count": len(files),
        "method": ("Each page looks for its own file when it is built and "
                   "applies the editable properties it finds."),
        "limitations": ("Only wording, appearance, sizes, tab titles and "
                        "layout spacing travel. Adding or removing controls "
                        "needs the Python source."),
    }
