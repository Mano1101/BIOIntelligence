"""A realistic picture for every method, drawn rather than photographed.

Each of the 298 methods gets a small rendering that looks like the thing that
method actually produces: a Sanger trace for basecalling, a gel with a ladder
for electrophoresis, an FSC/SSC density plot for flow cytometry, a volcano for
differential expression. Somebody scanning a grid of tiles should recognise
the output before they read the name.

Why drawn and not photographed. A real gel, micrograph or structure figure
belongs to whoever made it; bundling 298 of them means 298 licences to check
and keep current, and hotlinking them means the interface is blank without a
network. These cost nothing, work offline, stay sharp on any display, and —
the part that matters most here — **cannot be mistaken for somebody's
result**, because they are not anybody's result. `CAPTION` says so, and the
interface shows it under the grid.

Each picture is seeded from the method's canonical ID, so the same method
always looks the same and no two look alike, without anyone drawing 298
pictures by hand.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QFont, QLinearGradient, QPainter,
                           QPainterPath, QPen, QRadialGradient)

CAPTION = ("Tiles show a schematic of what each method produces — drawn by "
           "this application, not experimental data and not anybody's "
           "results.")

# A restrained scientific palette: the same hues the plots in this
# application use, so a tile and the real output look related.
BLUE = "#2f6fb8"
DEEP = "#1b3f6b"
TEAL = "#2a9d8f"
GREEN = "#3d9970"
RED = "#c4553d"
ORANGE = "#e08a3c"
PURPLE = "#7b6bb0"
PINK = "#c86b9a"
GREY = "#8296ad"
INK = "#20364f"
PAPER = "#f7fafd"
DARK = "#111a26"


def _rng(seed: str):
    """A small deterministic generator, so one method always draws the same."""
    h = 2166136261
    for ch in seed or "x":
        h = ((h ^ ord(ch)) * 16777619) & 0xFFFFFFFF
    state = [h or 1]

    def nxt() -> float:
        x = state[0]
        x ^= (x << 13) & 0xFFFFFFFF
        x ^= x >> 17
        x ^= (x << 5) & 0xFFFFFFFF
        state[0] = x & 0xFFFFFFFF
        return state[0] / 4294967296.0
    return nxt


def _panel(p: QPainter, r: QRectF, dark: bool = False) -> QRectF:
    """The tile's background, clipped, with a little depth."""
    path = QPainterPath()
    path.addRoundedRect(r, 7, 7)
    p.setClipPath(path)
    g = QLinearGradient(r.topLeft(), r.bottomRight())
    if dark:
        g.setColorAt(0.0, QColor("#16222f"))
        g.setColorAt(1.0, QColor("#0b1219"))
    else:
        g.setColorAt(0.0, QColor("#ffffff"))
        g.setColorAt(1.0, QColor("#e9f0f9"))
    p.fillRect(r, g)
    return r


def _axes(p: QPainter, r: QRectF, pad: float = 0.12, ink: str = GREY):
    p.setPen(QPen(QColor(ink), 1.0))
    p.drawLine(QPointF(r.x() + r.width() * pad, r.bottom() - r.height() * pad),
               QPointF(r.right() - r.width() * 0.04,
                       r.bottom() - r.height() * pad))
    p.drawLine(QPointF(r.x() + r.width() * pad, r.y() + r.height() * 0.06),
               QPointF(r.x() + r.width() * pad,
                       r.bottom() - r.height() * pad))


def _tiny(p: QPainter, text: str, box: QRectF, colour: str = GREY,
          size: int = 7, align=Qt.AlignLeft | Qt.AlignVCenter):
    f = QFont()
    f.setPixelSize(size)
    p.setFont(f)
    p.setPen(QColor(colour))
    p.drawText(box, align, text)


def _plot_area(r: QRectF) -> QRectF:
    return QRectF(r.x() + r.width() * 0.12, r.y() + r.height() * 0.06,
                  r.width() * 0.84, r.height() * 0.82)


# ---------------------------------------------------------------------------
# the renderers
# ---------------------------------------------------------------------------

def chromatogram(p, r, rnd):
    """A Sanger trace: four smooth channels over the called bases."""
    _panel(p, r)
    base_y = r.bottom() - r.height() * 0.24
    colours = (QColor("#111111"), QColor("#c0392b"),
               QColor("#1f6fb4"), QColor("#1e8449"))
    letters = "ACGT"
    n = 14
    step = (r.width() - 10) / n
    p.setPen(QPen(QColor("#cbd7e4"), 0.8))
    p.drawLine(QPointF(r.x() + 4, base_y), QPointF(r.right() - 4, base_y))
    for i in range(n):
        channel = int(rnd() * 4)
        x = r.x() + 5 + step * (i + 0.5)
        height = r.height() * (0.30 + rnd() * 0.34)
        peak = QPainterPath()
        peak.moveTo(x - step * 0.52, base_y)
        peak.cubicTo(x - step * 0.22, base_y - height * 0.15,
                     x - step * 0.16, base_y - height,
                     x, base_y - height)
        peak.cubicTo(x + step * 0.16, base_y - height,
                     x + step * 0.22, base_y - height * 0.15,
                     x + step * 0.52, base_y)
        tint = QColor(colours[channel])
        soft = QColor(tint)
        soft.setAlpha(45)
        p.setPen(Qt.NoPen)
        p.setBrush(soft)
        p.drawPath(peak)
        p.setPen(QPen(tint, 1.5))
        p.setBrush(Qt.NoBrush)
        p.drawPath(peak)
        _tiny(p, letters[channel],
              QRectF(x - step / 2, base_y + 2, step, 11),
              tint.name(), 8, Qt.AlignCenter)

def sequence_blocks(p, r, rnd):
    """Bases as coloured cells, the way a sequence viewer shows them."""
    _panel(p, r)
    cols, rows = 16, 5
    cw = r.width() / cols
    ch = (r.height() - 6) / rows
    palette = (QColor("#3d9970"), QColor(BLUE), QColor(ORANGE), QColor(RED))
    for row in range(rows):
        for col in range(cols):
            colour = palette[int(rnd() * 4)]
            colour.setAlpha(205)
            p.fillRect(QRectF(r.x() + col * cw + 0.8, r.y() + 3 + row * ch + 0.8,
                              cw - 1.6, ch - 1.6), colour)


def alignment(p, r, rnd):
    """Rows of aligned sequence with conserved columns darker."""
    _panel(p, r)
    rows, cols = 5, 24
    cw = r.width() * 0.94 / cols
    ch = (r.height() - 10) / rows
    conserved = {i for i in range(cols) if rnd() < 0.35}
    for row in range(rows):
        for col in range(cols):
            if col in conserved:
                colour = QColor(DEEP)
                colour.setAlpha(230)
            else:
                colour = QColor(BLUE if rnd() > .5 else TEAL)
                colour.setAlpha(70 + int(rnd() * 70))
            p.fillRect(QRectF(r.x() + r.width() * .03 + col * cw,
                              r.y() + 5 + row * ch, cw - 0.7, ch - 1.4),
                       colour)


def phylotree(p, r, rnd):
    """A rooted tree with coloured tips."""
    _panel(p, r)
    tips = 6
    left = r.x() + r.width() * 0.08
    span = r.height() * 0.84
    top = r.y() + r.height() * 0.08
    p.setPen(QPen(QColor(DEEP), 1.3))
    ys = [top + span * (i + 0.5) / tips for i in range(tips)]
    p.drawLine(QPointF(left, ys[0]), QPointF(left, ys[-1]))
    tints = (BLUE, TEAL, GREEN, ORANGE, PURPLE, RED)
    for i, y in enumerate(ys):
        length = r.width() * (0.34 + rnd() * 0.46)
        p.setPen(QPen(QColor(DEEP), 1.3))
        p.drawLine(QPointF(left, y), QPointF(left + length, y))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(tints[i % len(tints)]))
        p.drawEllipse(QRectF(left + length - 2.5, y - 2.5, 5, 5))
    p.setPen(QPen(QColor(DEEP), 1.3))
    p.drawLine(QPointF(left - r.width() * 0.05, (ys[0] + ys[-1]) / 2),
               QPointF(left, (ys[0] + ys[-1]) / 2))


def gel(p, r, rnd):
    """An agarose gel: ladder with sizes, then sample lanes."""
    _panel(p, r, dark=True)
    lanes = 4
    margin = r.width() * 0.22
    lane_w = (r.width() - margin - 8) / lanes
    sizes = ("3000", "1500", "1000", "500", "250")
    for i, label in enumerate(sizes):
        y = r.y() + r.height() * (0.16 + i * 0.165)
        _tiny(p, label + " bp", QRectF(r.x() + 4, y - 5, margin - 8, 10),
              "#9fb6cc", 7, Qt.AlignRight | Qt.AlignVCenter)
        glow = QColor(214, 255, 228, 40)
        p.fillRect(QRectF(r.x() + margin, y - 3.4, lane_w - 4, 6.8), glow)
        p.fillRect(QRectF(r.x() + margin + 1, y - 1.9, lane_w - 6, 3.8),
                   QColor(226, 255, 236, 225))
    for lane in range(1, lanes):
        x = r.x() + margin + lane * lane_w
        for _ in range(2 + int(rnd() * 2)):
            y = r.y() + r.height() * (0.18 + rnd() * 0.66)
            strength = 150 + int(rnd() * 90)
            p.fillRect(QRectF(x, y - 3.2, lane_w - 5, 6.4),
                       QColor(214, 255, 228, 38))
            p.fillRect(QRectF(x + 1, y - 1.8, lane_w - 7, 3.6),
                       QColor(226, 255, 236, strength))


def rna_structure(p, r, rnd):
    """A multiloop fold: beads on a backbone, base pairs across the stems."""
    _panel(p, r)
    cx, cy = r.center().x(), r.center().y() + 3
    unit = min(r.width(), r.height())
    tints = ("#2f6fb8", "#2a9d8f", "#e08a3c", "#c4553d")

    def loop(centre: QPointF, radius: float, count: int, start: float):
        pts = []
        for i in range(count):
            a = start + i * math.tau / count
            pts.append(QPointF(centre.x() + math.cos(a) * radius,
                               centre.y() + math.sin(a) * radius * 0.92))
        return pts

    hub = loop(QPointF(cx, cy), unit * 0.17, 9, -math.pi / 2)
    arms = [
        loop(QPointF(cx - unit * 0.30, cy - unit * 0.18), unit * 0.12, 7, 0.4),
        loop(QPointF(cx + unit * 0.30, cy - unit * 0.16), unit * 0.11, 7, 1.1),
        loop(QPointF(cx + unit * 0.06, cy + unit * 0.30), unit * 0.12, 7, 2.2),
    ]

    p.setPen(QPen(QColor("#9fb4c9"), 1.6))
    p.setBrush(Qt.NoBrush)
    for group in [hub] + arms:
        ring = QPainterPath()
        for i, pt in enumerate(group):
            ring.lineTo(pt) if i else ring.moveTo(pt)
        ring.closeSubpath()
        p.drawPath(ring)

    # stems joining each arm to the hub, drawn as paired rungs
    for index, arm in enumerate(arms):
        start = hub[(index * 3) % len(hub)]
        end = arm[0]
        p.setPen(QPen(QColor("#7f93a8"), 1.4))
        p.drawLine(start, end)
        for step in range(1, 3):
            t = step / 3.0
            mx = start.x() + (end.x() - start.x()) * t
            my = start.y() + (end.y() - start.y()) * t
            p.setPen(QPen(QColor("#b9c7d6"), 1.1))
            p.drawLine(QPointF(mx - 3, my - 3), QPointF(mx + 3, my + 3))

    p.setPen(Qt.NoPen)
    for group in [hub] + arms:
        for pt in group:
            p.setBrush(QColor(tints[int(rnd() * 4)]))
            p.drawEllipse(QRectF(pt.x() - 3.2, pt.y() - 3.2, 6.4, 6.4))

def blast_hits(p, r, rnd):
    """A query with its high-scoring segment pairs, scored by colour."""
    _panel(p, r)
    left = r.x() + r.width() * 0.06
    width = r.width() * 0.88
    p.setPen(Qt.NoPen)

    bar = QRectF(left, r.y() + r.height() * 0.10, width, 9)
    g = QLinearGradient(bar.topLeft(), bar.bottomLeft())
    g.setColorAt(0.0, QColor("#3f6f9f"))
    g.setColorAt(1.0, QColor("#1b3f6b"))
    p.setBrush(g)
    p.drawRoundedRect(bar, 4, 4)
    _tiny(p, "query", QRectF(left, r.y() + 1, 60, 9), GREY, 7)

    # The NCBI colour ladder: red is the best bit score, blue the weakest.
    ladder = ("#b2182b", "#d6604d", "#ef8a62", "#4393c3", "#2166ac")
    for i, tint in enumerate(ladder):
        y = r.y() + r.height() * (0.30 + i * 0.137)
        start = left + width * (rnd() * 0.40)
        length = width * (0.28 + rnd() * 0.46)
        length = min(length, left + width - start)
        p.setBrush(QColor(tint))
        p.drawRoundedRect(QRectF(start, y, length, 7), 3.5, 3.5)
        if rnd() < 0.4 and start + length + 12 < left + width:
            p.setPen(QPen(QColor(tint), 1.0, Qt.DotLine))
            p.drawLine(QPointF(start + length, y + 3.5),
                       QPointF(start + length + 10, y + 3.5))
            p.setPen(Qt.NoPen)

def domains(p, r, rnd):
    """A protein bar with annotated domains and PTM ticks."""
    _panel(p, r)
    left = r.x() + r.width() * 0.06
    width = r.width() * 0.88
    y = r.center().y()
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#cfd9e5"))
    p.drawRoundedRect(QRectF(left, y - 5, width, 10), 5, 5)
    pos = 0.04
    for tint in (PURPLE, TEAL, ORANGE):
        span = 0.16 + rnd() * 0.16
        if pos + span > 0.95:
            break
        p.setBrush(QColor(tint))
        p.drawRoundedRect(QRectF(left + width * pos, y - 8,
                                 width * span, 16), 4, 4)
        pos += span + 0.06
    p.setPen(QPen(QColor(RED), 1.4))
    for _ in range(5):
        x = left + width * rnd()
        p.drawLine(QPointF(x, y - 14), QPointF(x, y - 9))


def coverage_track(p, r, rnd):
    """Read depth with variant ticks: what a genome browser shows."""
    _panel(p, r)
    base = r.bottom() - r.height() * 0.22
    path = QPainterPath()
    path.moveTo(r.x(), base)
    n = 40
    for i in range(n + 1):
        x = r.x() + r.width() * i / n
        depth = r.height() * (0.18 + 0.34 * math.sin(i / 5.0) ** 2
                              + rnd() * 0.12)
        path.lineTo(x, base - depth)
    path.lineTo(r.right(), base)
    path.closeSubpath()
    fill = QColor(BLUE)
    fill.setAlpha(140)
    p.setPen(Qt.NoPen)
    p.setBrush(fill)
    p.drawPath(path)
    for _ in range(4):
        x = r.x() + r.width() * (0.1 + rnd() * 0.8)
        p.setBrush(QColor(RED))
        p.drawRect(QRectF(x, base + 3, 2.4, 7))
    p.setPen(QPen(QColor(GREY), 0.9))
    p.drawLine(QPointF(r.x(), base), QPointF(r.right(), base))


def manhattan(p, r, rnd):
    """Association points by chromosome, with a significance line."""
    _panel(p, r)
    area = _plot_area(r)
    _axes(p, r)
    tints = (BLUE, DEEP)
    p.setPen(Qt.NoPen)
    for i in range(110):
        block = int(i / 110.0 * 6)
        x = area.x() + area.width() * i / 110.0
        y = area.bottom() - area.height() * (rnd() ** 2.4)
        p.setBrush(QColor(tints[block % 2]))
        p.drawEllipse(QRectF(x, y, 2.6, 2.6))
    p.setPen(QPen(QColor(RED), 1.0, Qt.DashLine))
    p.drawLine(QPointF(area.x(), area.y() + area.height() * 0.22),
               QPointF(area.right(), area.y() + area.height() * 0.22))


def heatmap(p, r, rnd):
    """A clustered heatmap with its dendrogram."""
    _panel(p, r)
    top = r.y() + r.height() * 0.20
    cols, rows = 10, 6
    cw = r.width() * 0.92 / cols
    ch = (r.bottom() - top - 4) / rows
    for row in range(rows):
        for col in range(cols):
            v = rnd()
            tint = QColor("#2166ac") if v < 0.5 else QColor("#b2182b")
            tint.setAlphaF(0.25 + abs(v - 0.5) * 1.5)
            p.fillRect(QRectF(r.x() + r.width() * .04 + col * cw,
                              top + row * ch, cw - 0.6, ch - 0.6), tint)
    p.setPen(QPen(QColor(INK), 1.0))
    y0 = r.y() + 5
    for pair in range(0, cols - 1, 2):
        x1 = r.x() + r.width() * .04 + (pair + 0.5) * cw
        x2 = x1 + cw
        mid = r.y() + r.height() * 0.13
        p.drawLine(QPointF(x1, top), QPointF(x1, mid))
        p.drawLine(QPointF(x2, top), QPointF(x2, mid))
        p.drawLine(QPointF(x1, mid), QPointF(x2, mid))
        p.drawLine(QPointF((x1 + x2) / 2, mid), QPointF((x1 + x2) / 2, y0))


def volcano(p, r, rnd):
    """Fold change against significance, with the called points coloured."""
    _panel(p, r)
    area = _plot_area(r)
    _axes(p, r)
    p.setPen(Qt.NoPen)
    for _ in range(90):
        fc = (rnd() - 0.5) * 2
        sig = abs(fc) * rnd() * 1.6 + rnd() * 0.3
        x = area.center().x() + fc * area.width() * 0.46
        y = area.bottom() - min(sig, 1.0) * area.height() * 0.92
        if sig > 0.55 and abs(fc) > 0.34:
            p.setBrush(QColor(RED if fc > 0 else BLUE))
            size = 3.2
        else:
            p.setBrush(QColor(GREY))
            size = 2.4
        p.drawEllipse(QRectF(x, y, size, size))
    p.setPen(QPen(QColor(GREY), 0.9, Qt.DashLine))
    p.drawLine(QPointF(area.x(), area.y() + area.height() * 0.42),
               QPointF(area.right(), area.y() + area.height() * 0.42))


def umap(p, r, rnd):
    """Cells in two dimensions, coloured by cluster."""
    _panel(p, r)
    area = _plot_area(r)
    tints = (BLUE, TEAL, ORANGE, PURPLE, GREEN, PINK)
    p.setPen(Qt.NoPen)
    for c, tint in enumerate(tints):
        cx = area.x() + area.width() * (0.18 + rnd() * 0.64)
        cy = area.y() + area.height() * (0.18 + rnd() * 0.64)
        p.setBrush(QColor(tint))
        for _ in range(16):
            a = rnd() * math.tau
            d = rnd() ** 0.5 * min(area.width(), area.height()) * 0.14
            p.drawEllipse(QRectF(cx + math.cos(a) * d,
                                 cy + math.sin(a) * d * 0.85, 2.7, 2.7))


def pca(p, r, rnd):
    """Samples on two components, with group ellipses."""
    _panel(p, r)
    area = _plot_area(r)
    _axes(p, r)
    for tint, fx, fy in ((BLUE, 0.32, 0.36), (RED, 0.68, 0.62)):
        cx = area.x() + area.width() * fx
        cy = area.y() + area.height() * fy
        ring = QColor(tint)
        ring.setAlpha(42)
        p.setPen(Qt.NoPen)
        p.setBrush(ring)
        p.drawEllipse(QRectF(cx - area.width() * 0.17,
                             cy - area.height() * 0.17,
                             area.width() * 0.34, area.height() * 0.34))
        p.setBrush(QColor(tint))
        for _ in range(7):
            a, d = rnd() * math.tau, rnd() ** 0.5
            p.drawEllipse(QRectF(cx + math.cos(a) * d * area.width() * 0.14,
                                 cy + math.sin(a) * d * area.height() * 0.14,
                                 3.4, 3.4))


def boxplots(p, r, rnd):
    """Groups as boxes with whiskers, and the points behind them."""
    _panel(p, r)
    area = _plot_area(r)
    _axes(p, r)
    tints = (BLUE, TEAL, ORANGE, PURPLE)
    for i, tint in enumerate(tints):
        cx = area.x() + area.width() * (0.16 + i * 0.24)
        mid = area.y() + area.height() * (0.25 + rnd() * 0.45)
        half = area.height() * (0.08 + rnd() * 0.07)
        p.setPen(QPen(QColor(INK), 1.0))
        p.drawLine(QPointF(cx, mid - half * 2), QPointF(cx, mid + half * 2))
        box = QRectF(cx - 9, mid - half, 18, half * 2)
        fill = QColor(tint)
        fill.setAlpha(150)
        p.setBrush(fill)
        p.drawRect(box)
        p.setPen(QPen(QColor(INK), 1.4))
        p.drawLine(QPointF(cx - 9, mid), QPointF(cx + 9, mid))


def massspec(p, r, rnd):
    """A peak list: intensity against m/z."""
    _panel(p, r)
    area = _plot_area(r)
    _axes(p, r)
    p.setPen(QPen(QColor(DEEP), 1.2))
    for i in range(26):
        x = area.x() + area.width() * (i + 0.5) / 26
        height = area.height() * (rnd() ** 2.3)
        p.drawLine(QPointF(x, area.bottom()), QPointF(x, area.bottom() - height))
    p.setPen(QPen(QColor(RED), 1.4))
    for frac in (0.3, 0.52, 0.74):
        x = area.x() + area.width() * frac
        p.drawLine(QPointF(x, area.bottom()),
                   QPointF(x, area.bottom() - area.height() * (0.6 + rnd() * 0.35)))


def protein_ribbon(p, r, rnd):
    """A cartoon fold: helices as coiled ribbons, a sheet, depth shading."""
    _panel(p, r)
    cy = r.center().y()
    # Seeded wobble. Without it every structure method drew the identical
    # fold, and a grid of eight tiles looked like one tile repeated.
    bend = [0.6 + rnd() * 0.9 for _ in range(4)]
    lift = (rnd() - 0.5) * 10
    sheet_at = 0.16 + rnd() * 0.16

    for depth, (dark, light, offset, width) in enumerate((
            ("#14506f", "#2b7fa4", 13.0, 7.5),
            ("#1b7f8e", "#39b3ab", 2.0, 9.0),
            ("#2f9e8f", "#6fd3c0", -10.0, 6.0))):
        path = QPainterPath()
        x0 = r.x() + r.width() * 0.07
        top = cy + offset + lift
        path.moveTo(x0, top + 14 * bend[0])
        path.cubicTo(r.x() + r.width() * 0.20, top - 30 * bend[1],
                     r.x() + r.width() * 0.44, top + 32 * bend[2],
                     r.x() + r.width() * 0.58, top - 8 * bend[3])
        path.cubicTo(r.x() + r.width() * 0.70, top - 34 * bend[1],
                     r.x() + r.width() * 0.84, top + 14 * bend[2],
                     r.x() + r.width() * 0.95, top - 12 * bend[3])
        p.setPen(QPen(QColor(dark), width, Qt.SolidLine, Qt.RoundCap,
                      Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
        p.setPen(QPen(QColor(light), width * 0.42, Qt.SolidLine, Qt.RoundCap,
                      Qt.RoundJoin))
        p.drawPath(path)

    # a short beta sheet: arrows running the other way
    for i in range(2 + int(rnd() * 3)):
        y = cy + 20 + lift + i * 7
        arrow = QPainterPath()
        arrow.moveTo(r.x() + r.width() * sheet_at, y)
        arrow.lineTo(r.x() + r.width() * (sheet_at + 0.24), y)
        p.setPen(QPen(QColor("#e0a33c"), 5.0, Qt.SolidLine, Qt.FlatCap))
        p.drawPath(arrow)
        p.setPen(QPen(QColor("#f3c978"), 2.0, Qt.SolidLine, Qt.FlatCap))
        p.drawPath(arrow)

    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#c0392b"))
    p.drawEllipse(QRectF(r.x() + r.width() * (0.46 + rnd() * 0.30),
                         cy - 6 + lift, 8, 8))

def surface(p, r, rnd):
    """Two chains as shaded surfaces, the way a viewer renders a complex."""
    _panel(p, r)
    for cx_f, cy_f, scale, dark, mid, light in (
            (0.36, 0.52, 1.00, "#4b2f86", "#7b5bc4", "#b9a3ea"),
            (0.64, 0.48, 0.92, "#1d6f45", "#35a86a", "#8fdcb0")):
        cx = r.x() + r.width() * cx_f
        cy = r.y() + r.height() * cy_f
        unit = min(r.width(), r.height()) * 0.30 * scale
        blobs = []
        for i in range(7):
            a = i * math.tau / 7 + rnd() * 0.4
            d = unit * (0.30 + rnd() * 0.42)
            blobs.append((cx + math.cos(a) * d, cy + math.sin(a) * d * 0.9,
                          unit * (0.40 + rnd() * 0.26)))
        blobs.append((cx, cy, unit * 0.62))
        p.setPen(Qt.NoPen)
        for bx, by, br in blobs:              # body
            p.setBrush(QColor(mid))
            p.drawEllipse(QPointF(bx, by), br, br)
        for bx, by, br in blobs:              # shadowed underside
            shade = QColor(dark)
            shade.setAlpha(120)
            p.setBrush(shade)
            p.drawEllipse(QPointF(bx, by + br * 0.26), br * 0.80, br * 0.62)
        for bx, by, br in blobs:              # lit top, which reads as 3D
            sheen = QRadialGradient(QPointF(bx - br * 0.30, by - br * 0.34),
                                    br * 1.1)
            hot = QColor(light)
            hot.setAlpha(195)
            sheen.setColorAt(0.0, hot)
            cool = QColor(light)
            cool.setAlpha(0)
            sheen.setColorAt(1.0, cool)
            p.setBrush(sheen)
            p.drawEllipse(QPointF(bx, by), br, br)


def pocket_ligand(p, r, rnd):
    """A ligand sitting in a surface pocket, with contact dashes."""
    _panel(p, r)
    surface = QPainterPath()
    surface.moveTo(r.x() + r.width() * 0.04, r.bottom())
    surface.cubicTo(r.x() + r.width() * 0.10, r.y() + r.height() * 0.22,
                    r.x() + r.width() * 0.34, r.y() + r.height() * 0.18,
                    r.x() + r.width() * 0.42, r.y() + r.height() * 0.54)
    surface.cubicTo(r.x() + r.width() * 0.50, r.y() + r.height() * 0.92,
                    r.x() + r.width() * 0.64, r.y() + r.height() * 0.20,
                    r.x() + r.width() * 0.96, r.y() + r.height() * 0.30)
    surface.lineTo(r.right(), r.bottom())
    surface.closeSubpath()
    fill = QColor("#9bb8d4")
    fill.setAlpha(190)
    p.setPen(QPen(QColor("#6f93b8"), 1.2))
    p.setBrush(fill)
    p.drawPath(surface)
    cx = r.x() + r.width() * 0.50
    cy = r.y() + r.height() * 0.60
    p.setPen(QPen(QColor(GREEN), 1.1, Qt.DashLine))
    for dx, dy in ((-16, -10), (15, -8), (2, 15)):
        p.drawLine(QPointF(cx, cy), QPointF(cx + dx, cy + dy))
    p.setPen(QPen(QColor("#8a3b2a"), 1.2))
    for i, (dx, dy) in enumerate(((0, 0), (9, -5), (4, 9), (-8, 4))):
        p.setBrush(QColor((ORANGE, RED, "#e0b23c", ORANGE)[i]))
        p.drawEllipse(QRectF(cx + dx - 4, cy + dy - 4, 8, 8))


def docking_poses(p, r, rnd):
    """Scored poses: a score bar chart with the kept cluster marked."""
    _panel(p, r)
    area = _plot_area(r)
    _axes(p, r)
    for i in range(9):
        x = area.x() + area.width() * (i + 0.4) / 9
        value = 0.9 - i * 0.075 - rnd() * 0.08
        height = area.height() * max(0.08, value)
        tint = QColor(TEAL if i < 3 else GREY)
        p.setPen(Qt.NoPen)
        p.setBrush(tint)
        p.drawRoundedRect(QRectF(x, area.bottom() - height,
                                 area.width() / 13, height), 2, 2)
    _tiny(p, "kcal/mol", QRectF(area.x(), r.y() + 1, 60, 9), GREY, 7)


def md_trace(p, r, rnd):
    """RMSD against time: a rise, then a plateau with noise."""
    _panel(p, r)
    area = _plot_area(r)
    _axes(p, r)
    path = QPainterPath()
    for i in range(70):
        t = i / 69.0
        base = 1 - math.exp(-t * 5.5)
        y = area.bottom() - area.height() * (base * 0.62
                                             + (rnd() - 0.5) * 0.09 + 0.08)
        x = area.x() + area.width() * t
        path.lineTo(x, y) if i else path.moveTo(x, y)
    p.setPen(QPen(QColor(BLUE), 1.3))
    p.setBrush(Qt.NoBrush)
    p.drawPath(path)
    _tiny(p, "RMSD", QRectF(area.x(), r.y() + 1, 50, 9), GREY, 7)


def molecule(p, r, rnd):
    """A 2D skeleton: a ring, a chain and a heteroatom."""
    _panel(p, r)
    cx = r.x() + r.width() * 0.38
    cy = r.center().y()
    radius = min(r.width(), r.height()) * 0.21
    p.setPen(QPen(QColor(INK), 1.5))
    p.setBrush(Qt.NoBrush)
    ring = QPainterPath()
    for i in range(6):
        a = math.pi / 6 + i * math.pi / 3
        pt = QPointF(cx + radius * math.cos(a), cy + radius * math.sin(a))
        ring.lineTo(pt) if i else ring.moveTo(pt)
    ring.closeSubpath()
    p.drawPath(ring)
    inner = QPainterPath()
    for i in (0, 2, 4):
        a1 = math.pi / 6 + i * math.pi / 3
        a2 = math.pi / 6 + (i + 1) * math.pi / 3
        inner.moveTo(cx + radius * 0.74 * math.cos(a1),
                     cy + radius * 0.74 * math.sin(a1))
        inner.lineTo(cx + radius * 0.74 * math.cos(a2),
                     cy + radius * 0.74 * math.sin(a2))
    p.drawPath(inner)
    chain = QPointF(cx + radius, cy)
    steps = [(14 + rnd() * 6, (-1) ** i * (7 + rnd() * 7))
             for i in range(2 + int(rnd() * 3))]
    for i, (dx, dy) in enumerate(steps):
        nxt = QPointF(chain.x() + dx, chain.y() + dy)
        p.setPen(QPen(QColor(INK), 1.5))
        p.drawLine(chain, nxt)
        chain = nxt
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(RED))
    p.drawEllipse(QRectF(chain.x() - 4, chain.y() - 4, 8, 8))


def radar(p, r, rnd):
    """An ADMET-style radar over five properties."""
    _panel(p, r)
    cx, cy = r.center().x(), r.center().y() + 2
    radius = min(r.width(), r.height()) * 0.34
    p.setPen(QPen(QColor("#c5d2e0"), 1.0))
    for ring in (0.4, 0.7, 1.0):
        poly = QPainterPath()
        for i in range(5):
            a = -math.pi / 2 + i * math.tau / 5
            pt = QPointF(cx + radius * ring * math.cos(a),
                         cy + radius * ring * math.sin(a))
            poly.lineTo(pt) if i else poly.moveTo(pt)
        poly.closeSubpath()
        p.drawPath(poly)
    shape = QPainterPath()
    for i in range(5):
        a = -math.pi / 2 + i * math.tau / 5
        d = radius * (0.35 + rnd() * 0.6)
        pt = QPointF(cx + d * math.cos(a), cy + d * math.sin(a))
        shape.lineTo(pt) if i else shape.moveTo(pt)
    shape.closeSubpath()
    fill = QColor(PURPLE)
    fill.setAlpha(90)
    p.setPen(QPen(QColor(PURPLE), 1.5))
    p.setBrush(fill)
    p.drawPath(shape)


def antibody(p, r, rnd):
    """A Y with its CDR loops picked out."""
    _panel(p, r)
    cx = r.center().x()
    bottom = r.bottom() - r.height() * 0.10
    hinge = r.center().y() + 2
    p.setPen(QPen(QColor(DEEP), 4.5, Qt.SolidLine, Qt.RoundCap))
    p.drawLine(QPointF(cx, bottom), QPointF(cx, hinge))
    spread = 0.22 + rnd() * 0.12
    tips = ((cx - r.width() * spread, r.y() + r.height() * (0.12 + rnd() * .1)),
            (cx + r.width() * spread, r.y() + r.height() * (0.12 + rnd() * .1)))
    for tx, ty in tips:
        p.setPen(QPen(QColor(DEEP), 4.5, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(cx, hinge), QPointF(tx, ty))
        p.setPen(QPen(QColor(TEAL), 4.5, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(tx + (cx - tx) * 0.28, ty + (hinge - ty) * 0.28),
                   QPointF(tx, ty))
        p.setPen(Qt.NoPen)
        for i, tint in enumerate((RED, ORANGE, PURPLE)):
            p.setBrush(QColor(tint))
            p.drawEllipse(QRectF(tx - 7 + i * 5.5, ty - 7, 5, 5))


def flow_density(p, r, rnd):
    """FSC against SSC on log decades, two populations, a gate round one."""
    _panel(p, r)
    area = QRectF(r.x() + r.width() * 0.17, r.y() + r.height() * 0.07,
                  r.width() * 0.78, r.height() * 0.74)
    p.setPen(QPen(QColor("#e2e9f1"), 0.8))
    for i in range(1, 4):
        y = area.bottom() - area.height() * i / 4
        p.drawLine(QPointF(area.x(), y), QPointF(area.right(), y))
        x = area.x() + area.width() * i / 4
        p.drawLine(QPointF(x, area.y()), QPointF(x, area.bottom()))
    p.setPen(QPen(QColor(GREY), 1.0))
    p.drawLine(area.bottomLeft(), area.bottomRight())
    p.drawLine(area.topLeft(), area.bottomLeft())
    for i, decade in enumerate(("10²", "10³", "10⁴", "10⁵")):
        y = area.bottom() - area.height() * (i + 0.5) / 4
        _tiny(p, decade, QRectF(r.x() + 2, y - 5, area.x() - r.x() - 5, 10),
              GREY, 7, Qt.AlignRight | Qt.AlignVCenter)
        x = area.x() + area.width() * (i + 0.5) / 4
        _tiny(p, decade, QRectF(x - 12, area.bottom() + 1, 24, 9), GREY, 7,
              Qt.AlignCenter)

    # A rainbow density: cool at the skirt, hot at the core, which is how
    # cytometry software draws it and therefore what it should look like.
    bands = (("#2b4a9b", 1.00, 150), ("#2a9d8f", 0.76, 120),
             ("#9bcf3f", 0.54, 90), ("#e9b63a", 0.34, 60),
             ("#d1452f", 0.18, 34))
    for cx_f, cy_f, spread in ((0.33, 0.66, 0.15), (0.64, 0.33, 0.12)):
        cx = area.x() + area.width() * cx_f
        cy = area.y() + area.height() * cy_f
        for tint, scale, count in bands:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(tint))
            for _ in range(count):
                a = rnd() * math.tau
                d = (rnd() ** 0.5) * scale
                p.drawEllipse(QRectF(cx + math.cos(a) * d * area.width() * spread,
                                     cy + math.sin(a) * d * area.height() * spread * 1.15,
                                     2.1, 2.1))
    p.setPen(QPen(QColor(INK), 1.2, Qt.DashLine))
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(QRectF(area.x() + area.width() * 0.16,
                         area.y() + area.height() * 0.46,
                         area.width() * 0.36, area.height() * 0.44))
    _tiny(p, "SSC-A", QRectF(r.x() + 2, r.y() + 1, 40, 9), GREY, 7)
    _tiny(p, "FSC-A", QRectF(r.right() - 40, r.bottom() - 10, 38, 9), GREY, 7)

def standard_curve(p, r, rnd):
    """A fitted curve with its points and error bars."""
    _panel(p, r)
    area = _plot_area(r)
    _axes(p, r)
    path = QPainterPath()
    path.moveTo(area.x(), area.bottom() - area.height() * 0.06)
    path.cubicTo(area.x() + area.width() * 0.42,
                 area.bottom() - area.height() * 0.12,
                 area.x() + area.width() * 0.50,
                 area.y() + area.height() * 0.10,
                 area.right(), area.y() + area.height() * 0.06)
    p.setPen(QPen(QColor(BLUE), 1.5))
    p.setBrush(Qt.NoBrush)
    p.drawPath(path)
    p.setPen(QPen(QColor(DEEP), 1.0))
    for frac, value in ((0.10, 0.10), (0.28, 0.22), (0.46, 0.46),
                        (0.66, 0.74), (0.86, 0.88)):
        x = area.x() + area.width() * frac
        y = area.bottom() - area.height() * value
        err = area.height() * (0.03 + rnd() * 0.03)
        p.drawLine(QPointF(x, y - err), QPointF(x, y + err))
        p.setBrush(QColor(DEEP))
        p.drawEllipse(QRectF(x - 2.6, y - 2.6, 5.2, 5.2))


def dose_response(p, r, rnd):
    """A sigmoid with the midpoint marked."""
    _panel(p, r)
    area = _plot_area(r)
    _axes(p, r)
    path = QPainterPath()
    for i in range(60):
        t = i / 59.0
        y = area.bottom() - area.height() * (0.08 + 0.80 /
                                             (1 + math.exp(-(t - 0.5) * 11)))
        x = area.x() + area.width() * t
        path.lineTo(x, y) if i else path.moveTo(x, y)
    p.setPen(QPen(QColor(PURPLE), 1.6))
    p.setBrush(Qt.NoBrush)
    p.drawPath(path)
    mid_x = area.x() + area.width() * 0.5
    p.setPen(QPen(QColor(RED), 1.0, Qt.DashLine))
    p.drawLine(QPointF(mid_x, area.y()), QPointF(mid_x, area.bottom()))
    p.setPen(QPen(QColor("#3b2f5c"), 1.0))
    for frac in (0.12, 0.3, 0.5, 0.7, 0.9):
        y = area.bottom() - area.height() * (0.08 + 0.80 /
                                             (1 + math.exp(-(frac - 0.5) * 11)))
        x = area.x() + area.width() * frac
        err = area.height() * 0.05
        p.drawLine(QPointF(x, y - err), QPointF(x, y + err))
        p.setBrush(QColor("#3b2f5c"))
        p.drawEllipse(QRectF(x - 2.4, y - 2.4, 4.8, 4.8))


def western(p, r, rnd):
    """Blot lanes with a loading control underneath."""
    _panel(p, r, dark=True)
    lanes = 5
    lane_w = r.width() * 0.84 / lanes
    left = r.x() + r.width() * 0.08
    for i in range(lanes):
        x = left + i * lane_w
        strength = 90 + int(rnd() * 150)
        y = r.y() + r.height() * 0.28
        p.fillRect(QRectF(x, y - 5, lane_w - 6, 10), QColor(220, 240, 255, 30))
        p.fillRect(QRectF(x + 1, y - 3, lane_w - 8, 6),
                   QColor(235, 245, 255, strength))
        y2 = r.y() + r.height() * 0.66
        p.fillRect(QRectF(x + 1, y2 - 3, lane_w - 8, 6),
                   QColor(235, 245, 255, 195))
    _tiny(p, "target", QRectF(r.x() + 2, r.y() + r.height() * 0.28 - 5, 40, 10),
          "#9fb6cc", 7)
    _tiny(p, "loading", QRectF(r.x() + 2, r.y() + r.height() * 0.66 - 5, 40, 10),
          "#9fb6cc", 7)


def microscopy(p, r, rnd):
    """A multichannel fluorescence field."""
    _panel(p, r, dark=True)
    for tint, count, size in (("#38bdf8", 7, 0.13), ("#4ade80", 9, 0.09),
                              ("#f472b6", 5, 0.07)):
        for _ in range(count):
            cx = r.x() + r.width() * (0.08 + rnd() * 0.84)
            cy = r.y() + r.height() * (0.10 + rnd() * 0.80)
            radius = min(r.width(), r.height()) * size * (0.7 + rnd() * 0.6)
            glow = QRadialGradient(QPointF(cx, cy), radius * 1.9)
            hot = QColor(tint)
            hot.setAlpha(170)
            glow.setColorAt(0.0, hot)
            cool = QColor(tint)
            cool.setAlpha(0)
            glow.setColorAt(1.0, cool)
            p.setPen(Qt.NoPen)
            p.setBrush(glow)
            p.drawEllipse(QPointF(cx, cy), radius * 1.9, radius * 1.9)
            p.setBrush(QColor(tint))
            p.drawEllipse(QPointF(cx, cy), radius * 0.55, radius * 0.55)


def histology(p, r, rnd):
    """A stained section: packed nuclei on eosin-coloured tissue."""
    _panel(p, r)
    p.fillRect(r, QColor("#f0d9e4"))
    p.setPen(Qt.NoPen)
    for _ in range(90):
        cx = r.x() + r.width() * rnd()
        cy = r.y() + r.height() * rnd()
        size = 2.6 + rnd() * 3.4
        tint = QColor("#5b3a8e")
        tint.setAlpha(150 + int(rnd() * 80))
        p.setBrush(tint)
        p.drawEllipse(QRectF(cx, cy, size, size * 0.82))
    wash = QColor("#c9748f")
    wash.setAlpha(40)
    p.fillRect(r, wash)


def neuron(p, r, rnd):
    """A traced cell with concentric Sholl rings."""
    _panel(p, r, dark=True)
    cx, cy = r.center().x(), r.center().y()
    p.setPen(QPen(QColor(100, 150, 200, 90), 0.9, Qt.DashLine))
    p.setBrush(Qt.NoBrush)
    for ring in (0.22, 0.40, 0.58):
        radius = min(r.width(), r.height()) * ring
        p.drawEllipse(QPointF(cx, cy), radius, radius)
    p.setPen(QPen(QColor("#7dd3a0"), 1.3))
    for i in range(7):
        a = i * math.tau / 7 + rnd() * 0.3
        path = QPainterPath()
        path.moveTo(cx, cy)
        x, y = cx, cy
        for step in range(3):
            length = min(r.width(), r.height()) * (0.14 - step * 0.02)
            a += (rnd() - 0.5) * 0.9
            x += math.cos(a) * length
            y += math.sin(a) * length
            path.lineTo(x, y)
        p.drawPath(path)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#bff3d4"))
    p.drawEllipse(QPointF(cx, cy), 6, 6)


def cell_map(p, r, rnd):
    """A cell in section: membrane, nucleus, organelles."""
    _panel(p, r)
    body = r.adjusted(r.width() * 0.07, r.height() * 0.09,
                      -r.width() * 0.07, -r.height() * 0.09)
    g = QLinearGradient(body.topLeft(), body.bottomRight())
    g.setColorAt(0.0, QColor("#d7e9f7"))
    g.setColorAt(1.0, QColor("#cfe6e0"))
    p.setPen(QPen(QColor("#6f93b8"), 1.4))
    p.setBrush(g)
    p.drawEllipse(body)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(PURPLE))
    nucleus = QRectF(body.center().x() - body.width() * 0.15,
                     body.center().y() - body.height() * 0.17,
                     body.width() * 0.30, body.height() * 0.34)
    p.drawEllipse(nucleus)
    p.setBrush(QColor("#4b3a7a"))
    p.drawEllipse(nucleus.adjusted(nucleus.width() * 0.32,
                                   nucleus.height() * 0.30,
                                   -nucleus.width() * 0.40,
                                   -nucleus.height() * 0.38))
    for tint, count in ((RED, 4), (TEAL, 3), (ORANGE, 3)):
        p.setBrush(QColor(tint))
        for _ in range(count):
            a = rnd() * math.tau
            d = 0.28 + rnd() * 0.16
            p.drawEllipse(QRectF(
                body.center().x() + math.cos(a) * body.width() * d,
                body.center().y() + math.sin(a) * body.height() * d,
                7, 4.4))


def network(p, r, rnd):
    """Nodes and edges: a pathway or a knowledge graph."""
    _panel(p, r)
    nodes = []
    for _ in range(8):
        nodes.append((r.x() + r.width() * (0.12 + rnd() * 0.76),
                      r.y() + r.height() * (0.14 + rnd() * 0.72)))
    p.setPen(QPen(QColor(150, 172, 196, 190), 1.0))
    for i, (x1, y1) in enumerate(nodes):
        for j in range(i + 1, len(nodes)):
            if rnd() < 0.3:
                p.drawLine(QPointF(x1, y1), QPointF(*nodes[j]))
    tints = (BLUE, TEAL, ORANGE, PURPLE, GREEN, RED, BLUE, PINK)
    p.setPen(Qt.NoPen)
    for (x, y), tint in zip(nodes, tints):
        p.setBrush(QColor(tint))
        size = 7 + rnd() * 5
        p.drawEllipse(QRectF(x - size / 2, y - size / 2, size, size))


def timecourse(p, r, rnd):
    """Several species over time: what an ODE solve returns."""
    _panel(p, r)
    area = _plot_area(r)
    _axes(p, r)
    rate = 2.0 + rnd() * 3.0
    peak_at = 0.26 + rnd() * 0.34
    tints = [(BLUE, "decay"), (RED, "rise"), (GREEN, "pulse"), (PURPLE, "rise")]
    for tint, shape in tints[:3 + int(rnd() * 2)]:
        path = QPainterPath()
        for i in range(60):
            t = i / 59.0
            if shape == "decay":
                v = math.exp(-t * rate) * 0.8 + 0.08
            elif shape == "rise":
                v = (1 - math.exp(-t * rate * 1.1)) * 0.72 + 0.06
            else:
                v = math.exp(-((t - peak_at) ** 2) / 0.02) * 0.68 + 0.06
            x = area.x() + area.width() * t
            y = area.bottom() - area.height() * v
            path.lineTo(x, y) if i else path.moveTo(x, y)
        p.setPen(QPen(QColor(tint), 1.4))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)


def flux_map(p, r, rnd):
    """A metabolic map: nodes joined by arrows of varying thickness."""
    _panel(p, r)
    y = r.center().y()
    points = [r.x() + r.width() * f for f in (0.12, 0.36, 0.60, 0.86)]
    for i in range(len(points) - 1):
        thickness = 1.2 + rnd() * 3.6
        p.setPen(QPen(QColor(TEAL), thickness, Qt.SolidLine, Qt.RoundCap))
        offset = (-1) ** i * r.height() * 0.12
        p.drawLine(QPointF(points[i] + 7, y + offset * 0.4),
                   QPointF(points[i + 1] - 7, y - offset * 0.4))
    p.setPen(QPen(QColor(DEEP), 1.2))
    for i, x in enumerate(points):
        p.setBrush(QColor(("#dbe9f7", "#cfe8e2", "#f6e3cf", "#e4dcf5")[i]))
        offset = (-1) ** i * r.height() * 0.1
        p.drawEllipse(QRectF(x - 8, y + offset - 8, 16, 16))
    p.setPen(QPen(QColor(ORANGE), 1.6))
    p.drawLine(QPointF(points[1], y - r.height() * 0.30),
               QPointF(points[1], y - r.height() * 0.12))


def evidence(p, r, rnd):
    """Papers with a claim-to-source link: literature and RAG work."""
    _panel(p, r)
    for i in range(2 + int(rnd() * 3)):
        sheet = QRectF(r.x() + r.width() * (0.06 + i * 0.055),
                       r.y() + r.height() * (0.14 + i * 0.045),
                       r.width() * 0.34, r.height() * 0.62)
        p.setPen(QPen(QColor("#9fb4cc"), 1.0))
        p.setBrush(QColor(255, 255, 255, 245))
        p.drawRoundedRect(sheet, 3, 3)
        p.setPen(QPen(QColor(150, 170, 195, 170), 1.0))
        for row in range(4):
            ly = sheet.y() + sheet.height() * (0.22 + row * 0.18)
            p.drawLine(QPointF(sheet.x() + 5, ly),
                       QPointF(sheet.right() - (5 if row < 3 else 16), ly))
    p.setPen(QPen(QColor(ACCENT_LINK := "#0b5fd1"), 1.2, Qt.DashLine))
    p.drawLine(QPointF(r.x() + r.width() * 0.50, r.center().y()),
               QPointF(r.x() + r.width() * 0.68, r.center().y()))
    p.setPen(QPen(QColor("#9fb4cc"), 1.0))
    p.setBrush(QColor("#eef5ff"))
    p.drawRoundedRect(QRectF(r.x() + r.width() * 0.68,
                             r.y() + r.height() * 0.30,
                             r.width() * 0.26, r.height() * 0.40), 4, 4)
    cx = r.x() + r.width() * 0.81
    cy = r.center().y()
    if rnd() < 0.72:                      # supported
        p.setPen(QPen(QColor(GREEN), 1.6))
        p.drawLine(QPointF(cx - 5, cy), QPointF(cx - 1, cy + 4))
        p.drawLine(QPointF(cx - 1, cy + 4), QPointF(cx + 6, cy - 5))
    else:                                 # flagged as unsupported
        p.setPen(QPen(QColor(ORANGE), 1.8))
        p.drawLine(QPointF(cx, cy - 6), QPointF(cx, cy + 1))
        p.drawPoint(QPointF(cx, cy + 5))


def pipeline(p, r, rnd):
    """A DAG: tasks joined left to right, one branch."""
    _panel(p, r)
    rows = (r.center().y() - r.height() * 0.19,
            r.center().y() + r.height() * 0.19)
    boxes = []
    for i in range(2 + int(rnd() * 3)):
        x = r.x() + r.width() * (0.08 + i * 0.30)
        y = rows[0] if i != 1 else rows[0]
        boxes.append(QRectF(x, y - 9, r.width() * 0.20, 18))
    branch = QRectF(r.x() + r.width() * 0.38, rows[1] - 9,
                    r.width() * 0.20, 18)
    p.setPen(QPen(QColor(GREY), 1.1))
    for i in range(len(boxes) - 1):
        p.drawLine(QPointF(boxes[i].right(), boxes[i].center().y()),
                   QPointF(boxes[i + 1].x(), boxes[i + 1].center().y()))
    p.drawLine(QPointF(boxes[0].right(), boxes[0].center().y()),
               QPointF(branch.x(), branch.center().y()))
    for i, box in enumerate(boxes + [branch]):
        p.setPen(QPen(QColor(DEEP), 1.1))
        tints = ("#dbe9f7", "#cfe8e2", "#d9f0e3", "#f6e3cf")
        p.setBrush(QColor(tints[i % len(tints)]))
        p.drawRoundedRect(box, 4, 4)


def table_view(p, r, rnd):
    """A record table: a registry, a catalogue, a dashboard list."""
    _panel(p, r)
    head = QRectF(r.x() + 6, r.y() + 6, r.width() - 12, 13)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#dce8f6"))
    p.drawRoundedRect(head, 3, 3)
    cols = (0.30, 0.22, 0.26, 0.22)
    for row in range(5):
        y = r.y() + 23 + row * 13
        if row % 2 == 0:
            p.setBrush(QColor(255, 255, 255, 220))
            p.drawRect(QRectF(r.x() + 6, y - 2, r.width() - 12, 12))
        x = r.x() + 10
        for i, width in enumerate(cols):
            w = (r.width() - 22) * width
            tint = QColor(GREEN if (row + i) % 5 == 0 else
                          (ORANGE if (row + i) % 7 == 0 else "#b8c7d8"))
            p.setBrush(tint)
            p.drawRoundedRect(QRectF(x, y + 2, w * (0.5 + rnd() * 0.42), 5),
                              2, 2)
            x += w


def gauge(p, r, rnd):
    """Resource meters: CPU, memory, disk."""
    _panel(p, r)
    for i, (label, value, tint) in enumerate((("CPU", 0.3 + rnd() * 0.5, BLUE),
                                              ("RAM", 0.3 + rnd() * 0.5, TEAL),
                                              ("DISK", 0.2 + rnd() * 0.6,
                                               ORANGE))):
        y = r.y() + r.height() * (0.22 + i * 0.26)
        _tiny(p, label, QRectF(r.x() + 8, y - 5, 34, 10), GREY, 7)
        track = QRectF(r.x() + 44, y - 4, r.width() - 56, 8)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#dde6f0"))
        p.drawRoundedRect(track, 4, 4)
        p.setBrush(QColor(tint))
        p.drawRoundedRect(QRectF(track.x(), track.y(),
                                 track.width() * value, track.height()), 4, 4)


# ---------------------------------------------------------------------------
# which picture belongs to which method
# ---------------------------------------------------------------------------

RENDERERS: dict[str, Callable] = {
    "chromatogram": chromatogram, "sequence": sequence_blocks,
    "alignment": alignment, "tree": phylotree, "gel": gel,
    "rna": rna_structure, "blast": blast_hits, "domains": domains,
    "coverage": coverage_track, "manhattan": manhattan, "heatmap": heatmap,
    "volcano": volcano, "umap": umap, "pca": pca, "box": boxplots,
    "massspec": massspec, "ribbon": protein_ribbon, "pocket": pocket_ligand,
    "docking": docking_poses, "md": md_trace, "molecule": molecule,
    "radar": radar, "antibody": antibody, "flow": flow_density,
    "surface": surface,
    "curve": standard_curve, "dose": dose_response, "western": western,
    "microscopy": microscopy, "histology": histology, "neuron": neuron,
    "cell": cell_map, "network": network, "timecourse": timecourse,
    "flux": flux_map, "evidence": evidence, "pipeline": pipeline,
    "table": table_view, "gauge": gauge,
}

#: Matched in order against "<method name> <subcategory>", lower-cased. The
#: first hit wins, so the specific patterns come before the general ones.
RULES: tuple[tuple[tuple[str, ...], str], ...] = (
    (("sanger", "basecall", "chromatogram", "trace"), "chromatogram"),
    (("gel", "electrophoresis", "ladder", "digest"), "gel"),
    (("western", "densitometr", "blot"), "western"),
    (("phylogen", "tree", "clustal", "newick", "evolution"), "tree"),
    (("blast", "similarity search", "homolog"), "blast"),
    (("align",), "alignment"),
    (("rna secondary", "rna structure", "fold", "mfe", "hairpin"), "rna"),
    # Epigenomics before the general genomics rule: a methylation or ATAC
    # track is a coverage picture, while Hi-C is a contact matrix, and the
    # two should not look alike.
    (("hi-c", "hi c", "chromatin conformation", "contact matrix"), "heatmap"),
    (("methylation", "bisulfite", "atac", "cut&tag", "cut&run", "cut tag",
      "chip-seq", "chip seq", "multiome", "repeat expansion", "chromatin",
      "contamination screening"), "coverage"),
    (("bcr", "tcr", "v(d)j", "vdj", "repertoire"), "antibody"),
    (("metabolite", "lipid", "annotation of features"), "massspec"),
    (("ligand screening", "virtual screening"), "docking"),
    (("manhattan", "gwas", "association", "population"), "manhattan"),
    (("coverage", "variant call", "vcf", "ngs", "read", "bam",
      "copy number", "structural variant", "genome variant"), "coverage"),
    (("domain identification", "fold recognition", "complex", "quaternary",
      "oligomer", "interface prediction"), "surface"),
    (("domain", "motif", "interpro", "pfam", "ptm", "post-translational"),
     "domains"),
    (("antibody", "cdr", "immunoglobulin", "epitope", "paratope", "humanis",
      "developability"), "antibody"),
    (("docking", "pose", "virtual screen", "scoring function"), "docking"),
    (("pocket", "binding site", "interaction fingerprint", "surface",
      "cavity", "interface"), "pocket"),
    (("dynamics", "rmsd", "rmsf", "trajectory", "simulation of", "openmm",
      "gromacs", "free energy", "metadynamics", "umbrella"), "md"),
    (("structure", "pdb", "alphafold", "fold predict", "cryo", "ramachandran",
      "protein analysis", "secondary structure"), "ribbon"),
    (("admet", "dmpk", "toxicity", "permeability", "clearance", "solubility",
      "bioavailab", "drug-likeness", "lipinski"), "radar"),
    (("chemistry", "cheminformatic", "smiles", "molecul", "compound",
      "ligand prep", "fingerprint", "qsar", "scaffold"), "molecule"),
    (("mass spec", "ms/ms", "mzml", "spectra", "peptide", "proteomic",
      "glyco", "phospho", "dia ", "database search", "fdr"), "massspec"),
    (("volcano", "differential expression", "deseq", "edger", "limma",
      "bulk rna"), "volcano"),
    (("single-cell", "single cell", "scrna", "umap", "t-sne", "cluster",
      "spatial", "cell type", "trajectory infer", "doublet", "integration"),
     "umap"),
    (("pca", "dimensional", "batch effect", "multi-omics", "multiomic"),
     "pca"),
    (("heatmap", "enrichment", "pathway", "gsea", "over-representation",
      "correlation"), "heatmap"),
    (("flow cytometr", "fcs", "gating", "compensation", "unmixing",
      "immunophenotyp"), "flow"),
    (("microscop", "confocal", "fluorescen", "segmentation", "colocalis",
      "image", "z-stack", "deconvolution", "live-cell", "live cell"),
     "microscopy"),
    (("histolog", "stain", "tissue", "slide", "h&e", "pathology"),
     "histology"),
    (("neuron", "sholl", "dendrit", "neurite", "axon", "spine", "golgi",
      "brain", "atlas registration"), "neuron"),
    (("standard curve", "elisa", "bradford", "bca", "calibration",
      "quantific"), "curve"),
    (("dose", "ic50", "ec50", "kinetic", "michaelis", "inhibition",
      "viability", "cytotox"), "dose"),
    (("cell model", "compartment", "organelle", "blueprint", "cell view",
      "virtual cell", "digital twin", "uptake", "endocyt"), "cell"),
    (("network", "knowledge graph", "interactome", "string", "boolean",
      "regulatory", "graph"), "network"),
    (("ode", "kinetic model", "time course", "time-course", "sbml",
      "deterministic", "stochastic", "simulat"), "timecourse"),
    (("flux", "metabolic", "fba", "cobra", "biosynthetic", "strain",
      "pathway design", "synthetic biology"), "flux"),
    (("literature", "pubmed", "citation", "rag", "evidence", "copilot",
      "hypothes", "llm", "review", "claim"), "evidence"),
    (("workflow", "pipeline", "nextflow", "snakemake", "dag", "provenance",
      "reproducib", "report", "figure"), "pipeline"),
    (("compute", "resource", "gpu", "memory", "benchmark", "profil",
      "system", "health", "monitor"), "gauge"),
    (("registry", "catalogue", "repository", "download", "connector",
      "dataset", "metadata", "database", "import", "export", "notebook",
      "eln", "dashboard", "project", "search", "index"), "table"),
    (("crispr", "guide", "off-target", "primer", "pcr", "cloning",
      "assembly", "codon", "orf", "translation", "mutation", "sequence"),
     "sequence"),
    (("design", "power", "sample size", "randomis", "statistic", "test"),
     "box"),
)

#: When nothing matches, fall back on the category. Better a picture of the
#: right field than a blank tile — and this is reported, not hidden: see
#: :func:`coverage_report`.
BY_CATEGORY = {
    "01": "table", "02": "sequence", "03": "ribbon", "04": "pocket",
    "05": "volcano", "06": "microscopy", "07": "flow", "08": "timecourse",
    "09": "evidence", "10": "table", "11": "pipeline", "12": "gauge",
}


def kind_for(method: dict) -> tuple[str, bool]:
    """Pick a picture for one method. Returns (kind, matched_by_rule).

    The method's own name is matched first, and only then the subcategory.
    Matching both at once let a subcategory override a specific method:
    "BLAST search" sat under "2.2 Alignment & Phylogeny" and so drew a
    phylogenetic tree, and every method under "6.2 Neuronal & Histology" drew
    a stained section, including Sholl analysis. The name is the more
    specific fact and has to win.
    """
    name = (method.get("name", "") or "").lower()
    for needles, kind in RULES:
        if any(n in name for n in needles):
            return kind, True
    sub = (method.get("sub", "") or "").lower()
    for needles, kind in RULES:
        if any(n in sub for n in needles):
            return kind, True
    number = (method.get("category", "") or "")[:2]
    return BY_CATEGORY.get(number, "table"), False


def draw(p: QPainter, rect: QRectF, method: dict):
    """Draw the picture for one method into ``rect``."""
    kind, _ = kind_for(method)
    p.save()
    RENDERERS[kind](p, rect, _rng(method.get("id", "") or
                                  method.get("name", "")))
    p.restore()


def coverage_report(methods) -> dict:
    """How many methods got a picture chosen by rule, and how many fell back.

    A fallback is not wrong, but it is less specific, so the number is worth
    knowing rather than assuming every tile is well matched.
    """
    counts: dict[str, int] = {}
    fell_back = []
    for method in methods:
        kind, matched = kind_for(method)
        counts[kind] = counts.get(kind, 0) + 1
        if not matched:
            fell_back.append(method.get("id", ""))
    return {
        "methods": len(list(methods)) if not isinstance(methods, list)
        else len(methods),
        "renderers": len(RENDERERS),
        "by_kind": dict(sorted(counts.items(), key=lambda kv: -kv[1])),
        "matched_by_rule": sum(counts.values()) - len(fell_back),
        "fell_back_to_category": len(fell_back),
        "fallback_ids": fell_back,
        "caption": CAPTION,
    }
