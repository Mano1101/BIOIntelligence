"""BIOINTELLIGENCE Workspace v3 — the three-column shell, in Qt.

A port of the HTML prototype into PySide6, driven by the method master rather
than by anything hand-typed here: `biointel/data/methods_master.json` carries
12 categories, 52 subcategories and 298 methods, extracted from
BIOINTELLIGENCE_Methods_Master_V7_Guided.xlsx. Change the spreadsheet, re-run
the extractor, and this follows.

    python tools/workspace_v3.py            # open it
    python tools/workspace_v3.py --shots    # write screenshots and the .ui

Two things kept from the HTML deliberately:

* **The thumbnail is drawn from the method's own protocol** — its first steps,
  numbered. It is a schematic of what the method does, never a picture of
  anybody's result, so there is nothing to mistake for data.
* **Counts come from the data.** The number beside a category is the length of
  its list. A hand-typed count is wrong the first time the list changes.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (QColor, QFont, QFontMetrics, QLinearGradient,
                           QPainter, QPainterPath, QPen)
from PySide6.QtWidgets import (QApplication, QFrame, QGridLayout, QHBoxLayout,
                               QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QScrollArea, QSizePolicy,
                               QStyledItemDelegate, QVBoxLayout, QWidget)

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "biointel" / "data" / "methods_master.json"
sys.path.insert(0, str(ROOT))
from biointel import ui_method_art as art            # noqa: E402
from biointel import ui_reference_images as refs     # noqa: E402
from biointel import ui_live_pictures as pics        # noqa: E402

# ---------------------------------------------------------------------------
# design tokens, taken from the HTML prototype so the two cannot drift
# ---------------------------------------------------------------------------
BG = "#eef4fb"
PANEL = "#ffffff"
LINE = "#d3e0ef"
TEXT = "#0f2742"
MUTED = "#5b7390"
ACCENT = "#0b5fd1"
ACCENT_SOFT = "#e3efff"
SIDEBAR = "#0d2a4d"
SIDEBAR_TEXT = "#bcd3ee"
OK = "#1c8a4f"
WARN = "#b86a00"
PURPLE = "#6b3fc4"
CHIP_OK = "#dff4e9"
CHIP_WARN = "#fdf0dc"
CHIP_PURPLE = "#efe6fd"

#: IBM Plex Sans is the prototype's face and is not installed on a stock
#: Windows machine, so it has to ship with the application (it is OFL, which
#: permits that). Noto Sans Tamil is listed for the same reason: Tamil text in
#: the interface falls back to a system face without it, and the fallback is
#: not always present either. The rest of the stack is what to expect if
#: neither is bundled.
FAMILY = ("IBM Plex Sans", "Noto Sans Tamil", "Segoe UI Variable Text",
          "Segoe UI", "Inter", "DejaVu Sans", "sans-serif")

SIZE = {"h1": 23, "h2": 14, "title": 13, "body": 12, "label": 11, "small": 10}


def font(size_key="body", weight=QFont.Normal) -> QFont:
    f = QFont()
    f.setFamilies(list(FAMILY))
    f.setPixelSize(SIZE[size_key])
    f.setWeight(weight)
    return f


def load_master() -> dict:
    if not DATA.is_file():
        raise SystemExit(
            f"{DATA} is missing. Extract it from the methods workbook first.")
    return json.loads(DATA.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# small pieces
# ---------------------------------------------------------------------------
def steps_of(protocol: str, limit: int = 4) -> list[str]:
    """The first numbered steps of a protocol, without their numbers."""
    found = []
    for raw in (protocol or "").splitlines():
        line = re.sub(r"^\s*\d+[).]\s*", "", raw).strip()
        if line:
            found.append(line)
        if len(found) >= limit:
            break
    return found


def chip(painter: QPainter, text: str, origin: QPointF, fill: str,
         ink: str) -> float:
    """Draw a pill and return its width, so the caller can place the next."""
    f = font("small", QFont.DemiBold)
    width = QFontMetrics(f).horizontalAdvance(text) + 16
    box = QRectF(origin.x(), origin.y(), width, 17)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(fill))
    painter.drawRoundedRect(box, 8.5, 8.5)
    painter.setPen(QColor(ink))
    painter.setFont(f)
    painter.drawText(box, Qt.AlignCenter, text)
    return width + 6


class MethodTile(QFrame):
    """One method: a schematic of its protocol, its id, and its status.

    The schematic is generated from the protocol text the audit sheet already
    holds. That is the point: the picture cannot drift from the method,
    because it is made of the method.
    """

    chosen = Signal(dict)

    def __init__(self, method: dict, parent=None):
        super().__init__(parent)
        self.method = method
        self.steps = steps_of(method.get("protocol", ""))
        # A published image where a record names one, the drawn schematic
        # everywhere else. `note` carries the reason when the image is not
        # shown, so a fallback is never silent.
        # Three sources, most specific first: the curated record where a
        # method has one, then a photograph resolved live from Commons for
        # the method's subject, then the drawn schematic. `note` always
        # carries the reason when a picture is not shown, so a fallback is
        # never silent.
        self.reference = refs.match(method)
        self.picture = None
        self.credit = ""
        self.note = ""
        #: Which source actually supplied the picture on screen: "figure",
        #: "subject", or "" for none. Tested instead of `self.reference`,
        #: because a method can have a curated record whose licence is
        #: unconfirmed -- the record exists, the picture came from the
        #: subject search, and labelling that a published figure would
        #: credit it to a provenance it does not have.
        self.picture_source = ""
        if self.reference is not None:
            self.picture, self.note = refs.load(self.reference, offline=True)
            if self.picture is not None:
                self.credit = self.reference.credit()
                self.picture_source = "figure"
        if self.picture is None:
            found = pics.for_method(method, offline=True)
            if found.ok:
                self.picture, self.credit = found.pixmap, found.credit
                self.picture_source = "subject"
            elif not self.note:
                self.note = found.note
        self.hovered = False
        self.setFixedHeight(228)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover, True)
        self.setStyleSheet("QFrame { background: transparent; border: none; }")

        lay = QVBoxLayout(self)
        # The bottom margin reserves the chip strip. Without it a long
        # principle ran underneath the P1 / To audit pills and both became
        # unreadable.
        lay.setContentsMargins(12, 112, 12, 34)
        lay.setSpacing(3)

        name = QLabel(method.get("name", ""))
        name.setWordWrap(True)
        name.setFont(font("h2", QFont.DemiBold))
        name.setMaximumHeight(38)          # two lines, then it gives way
        name.setStyleSheet(f"color:{TEXT}; background:transparent;")
        lay.addWidget(name)

        principle = (method.get("principle", "") or "").strip()
        if len(principle) > 110:
            principle = principle[:110].rstrip() + "…"
        blurb = QLabel(principle)
        blurb.setWordWrap(True)
        blurb.setFont(font("label"))
        blurb.setAlignment(Qt.AlignTop)
        blurb.setStyleSheet(f"color:{MUTED}; background:transparent;")
        blurb.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)
        lay.addWidget(blurb, 1)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.chosen.emit(self.method)

    def enterEvent(self, _):
        self.hovered = True
        self.update()

    def leaveEvent(self, _):
        self.hovered = False
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        box = QRectF(self.rect()).adjusted(1, 1, -2, -3)

        p.setPen(Qt.NoPen)
        p.setBrush(QColor(20, 50, 95, 14 if self.hovered else 8))
        p.drawRoundedRect(box.adjusted(-1, 2, 1, 3), 11, 11)
        p.setBrush(QColor(PANEL))
        p.drawRoundedRect(box, 10, 10)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(ACCENT if self.hovered else LINE),
                      1.4 if self.hovered else 1.0))
        p.drawRoundedRect(box, 10, 10)

        art_box = QRectF(box.x() + 9, box.y() + 9, box.width() - 18, 94)
        if self.picture is not None:
            self._paint_photo(p, art_box)
        else:
            art.draw(p, art_box, self.method)
        self._paint_id(p, art_box)
        self._paint_chips(p, box)

    def _paint_photo(self, p: QPainter, box: QRectF):
        """A published reference, cropped to fill and credited on the image."""
        p.save()
        path = QPainterPath()
        path.addRoundedRect(box, 7, 7)
        p.setClipPath(path)
        scaled = self.picture.scaled(
            int(box.width()), int(box.height()),
            Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        p.drawPixmap(box, scaled,
                     QRectF((scaled.width() - box.width()) / 2,
                            (scaled.height() - box.height()) / 2,
                            box.width(), box.height()))
        strip = QRectF(box.x(), box.bottom() - 15, box.width(), 15)
        p.fillRect(strip, QColor(10, 20, 35, 180))
        f = font("small")
        p.setFont(f)
        p.setPen(QColor("#dce8f6"))
        p.drawText(strip.adjusted(6, 0, -6, 0),
                   Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetrics(f).elidedText(self.credit, Qt.ElideRight,
                                              int(strip.width() - 12)))
        p.restore()

    def _paint_id(self, p: QPainter, box: QRectF):
        """The canonical ID, on a small plate so it reads over any picture."""
        label = self.method.get("id", "")
        if not label:
            return
        f = font("small", QFont.DemiBold)
        width = QFontMetrics(f).horizontalAdvance(label) + 12
        plate = QRectF(box.x() + 5, box.y() + 5, width, 15)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 215))
        p.drawRoundedRect(plate, 7, 7)
        p.setFont(f)
        p.setPen(QColor(ACCENT))
        p.drawText(plate, Qt.AlignCenter, label)

    def _unused_schematic(self, p: QPainter, art: QRectF):
        """The protocol, drawn. Numbered steps down the left of a tinted panel."""
        p.save()
        path = QPainterPath()
        path.addRoundedRect(art, 7, 7)
        p.setClipPath(path)
        wash = QLinearGradient(art.topLeft(), art.bottomRight())
        wash.setColorAt(0.0, QColor("#f3f8fe"))
        wash.setColorAt(1.0, QColor("#e6effa"))
        p.fillRect(art, wash)

        p.setFont(font("small", QFont.DemiBold))
        p.setPen(QColor(ACCENT))
        p.drawText(QRectF(art.x() + 9, art.y() + 5, art.width() - 18, 13),
                   Qt.AlignLeft | Qt.AlignVCenter,
                   self.method.get("id", ""))

        step_font = font("small")
        metrics = QFontMetrics(step_font)
        top = art.y() + 23
        for index, text in enumerate(self.steps[:3]):
            y = top + index * 22
            if index:
                p.setPen(QPen(QColor(ACCENT), 1.0, Qt.DashLine))
                p.drawLine(QPointF(art.x() + 18, y - 13),
                           QPointF(art.x() + 18, y - 3))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(ACCENT))
            p.drawEllipse(QRectF(art.x() + 11, y - 1, 14, 14))
            p.setPen(QColor("#ffffff"))
            p.setFont(font("small", QFont.DemiBold))
            p.drawText(QRectF(art.x() + 11, y - 1, 14, 14), Qt.AlignCenter,
                       str(index + 1))
            p.setPen(QColor(TEXT))
            p.setFont(step_font)
            room = art.width() - 44
            p.drawText(QRectF(art.x() + 31, y - 1, room, 15),
                       Qt.AlignLeft | Qt.AlignVCenter,
                       metrics.elidedText(text, Qt.ElideRight, int(room)))

        if not self.steps:
            p.setPen(QColor(MUTED))
            p.setFont(step_font)
            p.drawText(art, Qt.AlignCenter, "No protocol recorded yet")
        p.restore()

    def _paint_chips(self, p: QPainter, box: QRectF):
        y = box.bottom() - 25
        x = box.x() + 12
        priority = (self.method.get("priority", "") or "").split(" - ")[0]
        if priority:
            x += chip(p, priority, QPointF(x, y), ACCENT_SOFT, ACCENT)
        origin = self.method.get("origin", "")
        if origin.startswith("V7"):
            x += chip(p, "V7", QPointF(x, y), CHIP_WARN, WARN)
        if self.picture_source:
            # A curated record is a figure published about this method; a
            # resolved photograph only shows the subject the method works
            # on. The chip names whichever one is actually on screen.
            label = ("Published figure" if self.picture_source == "figure"
                     else "Subject photo")
            x += chip(p, label, QPointF(x, y), CHIP_OK, OK)
        status = (self.method.get("audit", "") or "").strip()
        if status:
            done = status.lower().startswith("audited")
            chip(p, "Audited" if done else "To audit", QPointF(x, y),
                 CHIP_OK if done else CHIP_PURPLE, OK if done else PURPLE)


class CountRow(QStyledItemDelegate):
    """Name on the left, count pinned to the right.

    Putting the count in the item's text let a long category name push it off
    the edge, which is how "02 Molecular & Genomic Intelligence" lost its 47.
    The count is the thing most worth seeing, so it is drawn last and never
    elided; the name gives way instead.
    """

    PAD = 10
    COUNT_WIDTH = 34
    THUMB = 28

    def paint(self, painter, option, index):
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        box = QRectF(option.rect).adjusted(1, 1, -1, -1)
        selected = bool(option.state & option.state.__class__.State_Selected)
        hovered = bool(option.state & option.state.__class__.State_MouseOver)
        if selected or hovered:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(ACCENT_SOFT if selected else "#f2f7fd"))
            painter.drawRoundedRect(box, 7, 7)

        name = index.data(Qt.UserRole) or ""
        count = index.data(Qt.UserRole + 1)
        picture = index.data(Qt.UserRole + 2)
        ink = QColor(ACCENT if selected else TEXT)

        left = box.x() + self.PAD
        if picture is not None and picture.ok:
            thumb = QRectF(left, box.y() + (box.height() - self.THUMB) / 2,
                           self.THUMB, self.THUMB)
            self._paint_thumb(painter, thumb, picture.pixmap)
            left = thumb.right() + 9

        count_box = QRectF(box.right() - self.COUNT_WIDTH - self.PAD,
                           box.y(), self.COUNT_WIDTH, box.height())
        name_box = QRectF(left, box.y(),
                          box.right() - left - self.COUNT_WIDTH - self.PAD * 2,
                          box.height())

        f = font("body", QFont.DemiBold if selected else QFont.Normal)
        painter.setFont(f)
        painter.setPen(ink)
        painter.drawText(
            name_box, Qt.AlignLeft | Qt.AlignVCenter,
            QFontMetrics(f).elidedText(str(name), Qt.ElideRight,
                                       int(name_box.width())))
        if count is not None:
            painter.setFont(font("label", QFont.DemiBold))
            painter.setPen(QColor(ACCENT if selected else MUTED))
            painter.drawText(count_box, Qt.AlignRight | Qt.AlignVCenter,
                             str(count))
        painter.restore()

    @staticmethod
    def _paint_thumb(painter, box: QRectF, pixmap):
        """A row's photograph, cropped square and rounded."""
        painter.save()
        path = QPainterPath()
        path.addRoundedRect(box, 6, 6)
        painter.setClipPath(path)
        side = int(max(box.width(), box.height()))
        scaled = pixmap.scaled(side, side, Qt.KeepAspectRatioByExpanding,
                               Qt.SmoothTransformation)
        painter.drawPixmap(box, scaled,
                           QRectF((scaled.width() - box.width()) / 2,
                                  (scaled.height() - box.height()) / 2,
                                  box.width(), box.height()))
        painter.restore()
        painter.save()
        painter.setPen(QColor(0, 0, 0, 28))
        painter.setBrush(Qt.NoBrush)
        painter.drawRoundedRect(box.adjusted(0.5, 0.5, -0.5, -0.5), 6, 6)
        painter.restore()

    def sizeHint(self, option, index):
        size = super().sizeHint(option, index)
        size.setHeight(44)
        return size


class Column(QWidget):
    """One of the two navigation columns: a heading and a list with counts."""

    picked = Signal(int)

    def __init__(self, title: str, width: int, parent=None):
        super().__init__(parent)
        self.setFixedWidth(width)
        self.setStyleSheet(f"background:{PANEL};")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        head = QLabel("  " + title)
        head.setFixedHeight(44)
        head.setFont(font("title", QFont.DemiBold))
        head.setStyleSheet(
            f"color:{TEXT}; background:{PANEL}; padding-left:12px;"
            f" border-bottom:1px solid {LINE};")
        lay.addWidget(head)

        self.list = QListWidget()
        self.list.setFrameShape(QFrame.NoFrame)
        self.list.setFont(font("body"))
        self.list.setItemDelegate(CountRow(self.list))
        self.list.setMouseTracking(True)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setStyleSheet(
            f"QListWidget {{ background:{PANEL}; border:none; outline:none;"
            " padding:6px 8px; }")
        self.list.currentRowChanged.connect(self.picked)
        lay.addWidget(self.list, 1)

        edge = QFrame()
        edge.setFixedWidth(1)
        edge.setStyleSheet(f"background:{LINE};")
        outer = QHBoxLayout()
        outer.setContentsMargins(0, 0, 0, 0)

    def fill(self, entries):
        """entries are (label, count) or (label, count, picture).

        The count is never typed by hand, and the picture is whatever the
        resolver could show for that row -- ``None`` where it could not,
        which simply means the row has no thumbnail, never a broken one.
        """
        self.list.clear()
        for entry in entries:
            label, count = entry[0], entry[1]
            picture = entry[2] if len(entry) > 2 else None
            item = QListWidgetItem()
            item.setData(Qt.UserRole, label)
            item.setData(Qt.UserRole + 1, count)
            item.setData(Qt.UserRole + 2, picture)
            tip = f"{label} — {count} methods"
            if picture is not None and picture.note:
                tip = f"{tip}\n{picture.note}"
            item.setToolTip(tip)
            self.list.addItem(item)
        if entries:
            self.list.setCurrentRow(0)


class Rail(QWidget):
    """The dark icon strip. One mark per category, in order."""

    picked = Signal(int)

    def __init__(self, count: int, pictures=(), parent=None):
        super().__init__(parent)
        self.setFixedWidth(56)
        self.count = count
        #: One picture per category, in order. Short or empty is fine: a
        #: category with none simply keeps its number.
        self.pictures = list(pictures)
        self.active = 0
        self.setStyleSheet(f"background:{SIDEBAR};")
        self.setCursor(Qt.PointingHandCursor)

    def mousePressEvent(self, event):
        index = int((event.position().y() - 56) // 44)
        if 0 <= index < self.count:
            self.active = index
            self.picked.emit(index)
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(SIDEBAR))
        for index in range(self.count):
            y = 56 + index * 44
            box = QRectF(8, y, 40, 38)
            if index == self.active:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(255, 255, 255, 36))
                p.drawRoundedRect(box, 9, 9)
                p.setBrush(QColor("#5aa2ff"))
                p.drawRoundedRect(QRectF(2, y + 7, 3, 24), 1.5, 1.5)
            centre = box.center()
            face = QRectF(centre.x() - 13, centre.y() - 13, 26, 26)
            picture = (self.pictures[index]
                       if index < len(self.pictures) else None)

            if picture is not None and picture.ok:
                # The photograph is the icon. The number moves to a corner
                # plate so the category is still identifiable at a glance.
                p.save()
                path = QPainterPath()
                path.addRoundedRect(face, 7, 7)
                p.setClipPath(path)
                scaled = picture.pixmap.scaled(
                    26, 26, Qt.KeepAspectRatioByExpanding,
                    Qt.SmoothTransformation)
                p.drawPixmap(face, scaled,
                             QRectF((scaled.width() - 26) / 2,
                                    (scaled.height() - 26) / 2, 26, 26))
                p.restore()
                if index != self.active:
                    p.fillRect(face, QColor(13, 42, 77, 90))
                p.setPen(QPen(QColor(255, 255, 255,
                                     200 if index == self.active else 90), 1))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(face.adjusted(0.5, 0.5, -0.5, -0.5), 7, 7)
                plate = QRectF(face.x(), face.bottom() - 10,
                               face.width(), 10)
                p.save()
                clip = QPainterPath()
                clip.addRoundedRect(face, 7, 7)
                p.setClipPath(clip)
                p.fillRect(plate, QColor(5, 16, 30, 190))
                p.setPen(QColor("#e8f1fb"))
                p.setFont(font("small", QFont.DemiBold))
                p.drawText(plate, Qt.AlignCenter, f"{index + 1:02d}")
                p.restore()
            else:
                # No photograph for this category: the numbered square the
                # rail has always had. Never an empty slot.
                p.setPen(QPen(QColor("#ffffff" if index == self.active
                                     else SIDEBAR_TEXT), 1.7))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(
                    QRectF(centre.x() - 11, centre.y() - 9, 22, 18), 4, 4)
                p.setFont(font("small", QFont.DemiBold))
                p.drawText(QRectF(centre.x() - 11, centre.y() - 9, 22, 18),
                           Qt.AlignCenter, f"{index + 1:02d}")


class Workspace(QWidget):
    def __init__(self):
        super().__init__()
        self.master = load_master()
        self.categories = self.master["categories"]
        self.by_id = {m["id"]: m for m in self.master["methods"]}
        self.category_index = 0
        self.sub_index = 0

        counts = self.master["counts"]
        self.setWindowTitle("BIOINTELLIGENCE Workspace v3")
        self.resize(1560, 980)
        self.setStyleSheet(f"background:{BG};")

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._header(counts))

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)

        self.category_pictures = [
            pics.for_category(c["name"], offline=True)
            for c in self.categories]
        self.rail = Rail(len(self.categories), self.category_pictures)
        self.rail.picked.connect(self.choose_category)
        body.addWidget(self.rail)

        self.cat_column = Column("Categories", 288)
        self.cat_column.picked.connect(self.choose_category)
        body.addWidget(self.cat_column)
        body.addWidget(self._divider())

        self.sub_column = Column("Subcategories", 268)
        self.sub_column.picked.connect(self.choose_sub)
        body.addWidget(self.sub_column)
        body.addWidget(self._divider())

        body.addWidget(self._methods_pane(), 1)
        root.addLayout(body, 1)

        self.cat_column.fill([
            (c["name"],
             sum(len(s["method_ids"]) for s in c["subcategories"]),
             self.category_pictures[i])
            for i, c in enumerate(self.categories)])

    # -- chrome -------------------------------------------------------
    def _divider(self):
        line = QFrame()
        line.setFixedWidth(1)
        line.setStyleSheet(f"background:{LINE};")
        return line

    def _header(self, counts):
        bar = QWidget()
        bar.setFixedHeight(52)
        bar.setStyleSheet(f"background:{SIDEBAR};")
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(14, 0, 14, 0)
        lay.setSpacing(12)

        mark = QLabel("BIOINTELLIGENCE")
        mark.setFont(font("h2", QFont.Bold))
        mark.setStyleSheet("color:#ffffff; background:transparent;"
                           " letter-spacing:0.5px;")
        lay.addWidget(mark)

        tag = QLabel("Workspace v3  ·  "
                     f"{counts['categories']} categories  ·  "
                     f"{counts['subcategories']} subcategories  ·  "
                     f"{counts['methods']} methods")
        tag.setFont(font("label"))
        tag.setStyleSheet(f"color:{SIDEBAR_TEXT}; background:transparent;")
        lay.addWidget(tag)
        lay.addStretch(1)

        self.search = QLineEdit()
        self.search.setPlaceholderText("Filter methods…")
        self.search.setFixedSize(280, 30)
        self.search.setFont(font("label"))
        self.search.textChanged.connect(lambda _: self.show_methods())
        self.search.setStyleSheet(
            "QLineEdit { color:#eaf3ff; background: rgba(255,255,255,0.10);"
            " border:1px solid rgba(255,255,255,0.20); border-radius:15px;"
            " padding:0 12px; }")
        lay.addWidget(self.search)
        return bar

    def _methods_pane(self):
        pane = QWidget()
        lay = QVBoxLayout(pane)
        lay.setContentsMargins(20, 16, 20, 12)
        lay.setSpacing(2)

        self.eyebrow = QLabel("CATEGORY / SUBCATEGORY")
        self.eyebrow.setFont(font("small", QFont.DemiBold))
        self.eyebrow.setStyleSheet(f"color:{MUTED}; letter-spacing:1px;")
        lay.addWidget(self.eyebrow)

        self.heading = QLabel("")
        self.heading.setFont(font("h1", QFont.DemiBold))
        self.heading.setStyleSheet(f"color:{TEXT};")
        lay.addWidget(self.heading)

        self.sub_note = QLabel(
            "Select a method to open its dedicated research workspace.")
        self.sub_note.setFont(font("body"))
        self.sub_note.setStyleSheet(f"color:{MUTED};")
        lay.addWidget(self.sub_note)
        lay.addSpacing(12)

        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        self.area.setFrameShape(QFrame.NoFrame)
        self.area.setStyleSheet("background:transparent;")
        lay.addWidget(self.area, 1)

        self.footnote = QLabel(
            "Photographs are illustrations of the subject or instrument, "
            "credited to their source and shown only where that source "
            "states a licence this build may redistribute. They are never "
            "this method's output and never your data. " + art.CAPTION)
        self.footnote.setFont(font("small"))
        self.footnote.setWordWrap(True)
        self.footnote.setStyleSheet(f"color:{MUTED}; padding-top:6px;")
        lay.addWidget(self.footnote)
        return pane

    # -- navigation ---------------------------------------------------
    def choose_category(self, index: int):
        if not 0 <= index < len(self.categories):
            return
        self.category_index = index
        self.rail.active = index
        self.rail.update()
        if self.cat_column.list.currentRow() != index:
            self.cat_column.list.setCurrentRow(index)
        category = self.categories[index]
        subs = category["subcategories"]
        self.sub_column.fill([
            (s["name"], len(s["method_ids"]),
             pics.for_subcategory(s["name"], category["name"], offline=True))
            for s in subs])
        self.choose_sub(0)

    def choose_sub(self, index: int):
        subs = self.categories[self.category_index]["subcategories"]
        if not 0 <= index < len(subs):
            return
        self.sub_index = index
        if self.sub_column.list.currentRow() != index:
            # setCurrentRow re-enters choose_sub; guard so the highlight and
            # the heading cannot disagree, which they did when a shot script
            # drove the page directly.
            self.sub_column.list.blockSignals(True)
            self.sub_column.list.setCurrentRow(index)
            self.sub_column.list.blockSignals(False)
        self.show_methods()

    def show_methods(self):
        category = self.categories[self.category_index]
        sub = category["subcategories"][self.sub_index]
        query = self.search.text().strip().lower()
        methods = [self.by_id[i] for i in sub["method_ids"] if i in self.by_id]
        if query:
            methods = [m for m in methods
                       if query in (m["name"] + m["id"]
                                    + m.get("priority", "")).lower()]

        self.eyebrow.setText(category["name"].upper())
        self.heading.setText(sub["name"])
        self.sub_note.setText(
            f"{len(methods)} method(s)."
            + ("" if not query else f"  Filtered by “{self.search.text()}”.")
            + "  Select one to open its research workspace.")

        holder = QWidget()
        grid = QGridLayout(holder)
        grid.setContentsMargins(0, 0, 6, 0)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(14)
        for position, method in enumerate(methods):
            tile = MethodTile(method)
            grid.addWidget(tile, position // 3, position % 3)
        if not methods:
            empty = QLabel("No method matches this filter.")
            empty.setFont(font("body"))
            empty.setStyleSheet(f"color:{MUTED}; padding:28px;")
            grid.addWidget(empty, 0, 0)
        for column in range(3):
            grid.setColumnStretch(column, 1)
        grid.setRowStretch(grid.rowCount(), 1)
        self.area.setWidget(holder)


def main():
    app = QApplication(sys.argv)
    app.setFont(font("body"))
    window = Workspace()
    window.show()
    window.choose_category(0)
    app.processEvents()

    if "--shots" in sys.argv:
        out = Path("/tmp/v3")
        out.mkdir(parents=True, exist_ok=True)
        wanted = [(5, 1), (1, 0), (3, 0), (4, 1), (6, 0), (5, 0)]
        for cat, sub in wanted:
            window.choose_category(cat)
            window.choose_sub(sub)
            for _ in range(5):
                app.processEvents()
            name = f"{cat:02d}_{sub}"
            window.grab().save(str(out / f"{name}.png"))
            print("shot:", window.categories[cat]["name"], "/",
                  window.categories[cat]["subcategories"][sub]["name"])

        sys.path.insert(0, str(ROOT))
        from biointel import ui_blueprint
        text = ui_blueprint.export_page(window, "Workspace v3")
        target = ROOT / "biointel" / "ui" / "workspace_v3.ui"
        target.write_text(text, encoding="utf-8")
        print("wrote", target)
        return 0
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
