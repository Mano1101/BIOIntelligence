"""The application's line icons, drawn rather than shipped.

One copy. ``draw_icon`` lived in both catalogue_ui and ui_chrome -- 8,880
characters, 96.4% the same -- and the two had already drifted: only the
ui_chrome copy could draw a cell, so the same icon name produced a picture
on one surface and nothing on the other. Both now call this.

Each icon is painted with the pen it is given, so one glyph serves every
size and colour the interface needs and nothing has to be re-exported when
the theme changes.
"""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget


def draw_icon(p, name, rect, color, width=2.0):
    r = QRectF(rect)
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    pen = QPen(color, width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    x, y, w, h = r.x(), r.y(), r.width(), r.height()
    cx, cy = r.center().x(), r.center().y()

    if name == "grid":
        s = w * 0.40
        g = w * 0.20
        for i in range(2):
            for j in range(2):
                p.drawRoundedRect(QRectF(x + i * (s + g), y + j * (s + g), s, s), s * 0.28, s * 0.28)

    elif name == "dna":  # vertical double helix
        pts1, pts2 = [], []
        n = 40
        for k in range(n + 1):
            t = k / n
            yy = y + t * h
            pts1.append(QPointF(cx + math.sin(t * 2 * math.pi) * w * 0.38, yy))
            pts2.append(QPointF(cx - math.sin(t * 2 * math.pi) * w * 0.38, yy))
        for pts in (pts1, pts2):
            path = QPainterPath(pts[0])
            for q in pts[1:]:
                path.lineTo(q)
            p.drawPath(path)
        for t in (0.12, 0.38, 0.62, 0.88):
            yy = y + t * h
            dx = abs(math.sin(t * 2 * math.pi) * w * 0.38) * 0.75
            p.drawLine(QPointF(cx - dx, yy), QPointF(cx + dx, yy))

    elif name == "dna_diag":  # diagonal helix for stat chip
        p.translate(cx, cy)
        p.rotate(-50)
        L = h * 1.25
        A = w * 0.26
        n = 60
        for sgn in (1, -1):
            path = QPainterPath()
            for k in range(n + 1):
                t = k / n
                pt = QPointF(math.sin(t * 2 * math.pi) * A * sgn, -L / 2 + t * L)
                path.moveTo(pt) if k == 0 else path.lineTo(pt)
            p.drawPath(path)
        for t in (0.25, 0.75):
            yy = -L / 2 + t * L
            p.drawLine(QPointF(-A * 0.85, yy), QPointF(A * 0.85, yy))
        for t in (0.1, 0.4, 0.6, 0.9):
            yy = -L / 2 + t * L
            dx = abs(math.sin(t * 2 * math.pi)) * A * 0.8
            p.drawLine(QPointF(-dx, yy), QPointF(dx, yy))
        p.restore()
        return

    elif name == "layers":
        def diamond(oy):
            path = QPainterPath()
            path.moveTo(cx, y + oy)
            path.lineTo(x + w, y + oy + h * 0.24)
            path.lineTo(cx, y + oy + h * 0.48)
            path.lineTo(x, y + oy + h * 0.24)
            path.closeSubpath()
            return path
        p.drawPath(diamond(0))
        for oy in (h * 0.26, h * 0.52):
            path = QPainterPath()
            path.moveTo(x, y + oy + h * 0.24)
            path.lineTo(cx, y + oy + h * 0.48)
            path.lineTo(x + w, y + oy + h * 0.24)
            p.drawPath(path)

    elif name == "db":
        ew = w
        eh = h * 0.28
        p.drawEllipse(QRectF(x, y, ew, eh))
        for k in (1, 2):
            path = QPainterPath()
            path.moveTo(x, y + eh / 2 + (h - eh) * k / 2)
            path.arcTo(QRectF(x, y + (h - eh) * k / 2, ew, eh), 180, 180)
            p.drawPath(path)
        p.drawLine(QPointF(x, y + eh / 2), QPointF(x, y + h - eh / 2))
        p.drawLine(QPointF(x + w, y + eh / 2), QPointF(x + w, y + h - eh / 2))

    elif name == "flask":
        path = QPainterPath()
        path.moveTo(x + w * 0.36, y)
        path.lineTo(x + w * 0.36, y + h * 0.38)
        path.lineTo(x + w * 0.04, y + h * 0.9)
        path.quadTo(x, y + h, x + w * 0.12, y + h)
        path.lineTo(x + w * 0.88, y + h)
        path.quadTo(x + w, y + h, x + w * 0.96, y + h * 0.9)
        path.lineTo(x + w * 0.64, y + h * 0.38)
        path.lineTo(x + w * 0.64, y)
        p.drawPath(path)
        p.drawLine(QPointF(x + w * 0.26, y), QPointF(x + w * 0.74, y))
        p.drawLine(QPointF(x + w * 0.2, y + h * 0.68), QPointF(x + w * 0.8, y + h * 0.68))

    elif name == "network":
        rr = w * 0.13
        c = QPointF(cx, cy)
        corners = [QPointF(x + rr, y + rr), QPointF(x + w - rr, y + rr),
                   QPointF(x + rr, y + h - rr), QPointF(x + w - rr, y + h - rr)]
        p.drawEllipse(c, rr * 1.1, rr * 1.1)
        for q in corners:
            p.drawEllipse(q, rr, rr)
            v = QPointF(q.x() - c.x(), q.y() - c.y())
            ln = math.hypot(v.x(), v.y())
            u = QPointF(v.x() / ln, v.y() / ln)
            p.drawLine(QPointF(c.x() + u.x() * rr * 1.1, c.y() + u.y() * rr * 1.1),
                       QPointF(q.x() - u.x() * rr, q.y() - u.y() * rr))

    elif name == "bell":
        path = QPainterPath()
        path.moveTo(x + w * 0.08, y + h * 0.78)
        path.quadTo(x + w * 0.2, y + h * 0.62, x + w * 0.2, y + h * 0.42)
        path.cubicTo(x + w * 0.2, y + h * 0.12, x + w * 0.8, y + h * 0.12, x + w * 0.8, y + h * 0.42)
        path.quadTo(x + w * 0.8, y + h * 0.62, x + w * 0.92, y + h * 0.78)
        path.closeSubpath()
        p.drawPath(path)
        p.drawLine(QPointF(cx, y + h * 0.02), QPointF(cx, y + h * 0.14))
        p.drawArc(QRectF(cx - w * 0.13, y + h * 0.78, w * 0.26, h * 0.2), 180 * 16, 180 * 16)

    elif name == "gear":
        teeth = 8
        ro, ri = w * 0.5, w * 0.38
        path = QPainterPath()
        for k in range(teeth * 4):
            a = (k / (teeth * 4)) * 2 * math.pi
            rad = ro if (k % 4) in (1, 2) else ri
            pt = QPointF(cx + math.cos(a) * rad, cy + math.sin(a) * rad)
            if k == 0:
                path.moveTo(pt)
            else:
                path.lineTo(pt)
        path.closeSubpath()
        p.drawPath(path)
        p.drawEllipse(QPointF(cx, cy), w * 0.16, w * 0.16)

    elif name == "chip":  # compute icon (cog with inner circle)
        teeth = 12
        ro, ri = w * 0.5, w * 0.40
        path = QPainterPath()
        for k in range(teeth * 2):
            a = (k / (teeth * 2)) * 2 * math.pi
            rad = ro if k % 2 == 0 else ri
            pt = QPointF(cx + math.cos(a) * rad, cy + math.sin(a) * rad)
            path.moveTo(pt) if k == 0 else path.lineTo(pt)
        path.closeSubpath()
        p.drawPath(path)
        p.drawEllipse(QPointF(cx, cy), w * 0.26, w * 0.26)

    elif name == "user":
        p.drawEllipse(QRectF(cx - w * 0.22, y, w * 0.44, h * 0.46))
        path = QPainterPath()
        path.moveTo(x + w * 0.02, y + h)
        path.cubicTo(x + w * 0.02, y + h * 0.5, x + w * 0.98, y + h * 0.5, x + w * 0.98, y + h)
        path.closeSubpath()
        p.drawPath(path)

    elif name == "folder":
        path = QPainterPath()
        path.moveTo(x, y + h * 0.1)
        path.lineTo(x + w * 0.38, y + h * 0.1)
        path.lineTo(x + w * 0.48, y + h * 0.26)
        path.lineTo(x + w, y + h * 0.26)
        path.lineTo(x + w, y + h)
        path.lineTo(x, y + h)
        path.closeSubpath()
        p.drawPath(path)
        p.drawLine(QPointF(x, y + h * 0.42), QPointF(x + w, y + h * 0.42))

    elif name == "bars":
        p.setPen(Qt.NoPen)
        p.setBrush(color)
        bw = w * 0.24
        for k, hh in enumerate((0.42, 0.68, 1.0)):
            p.drawRoundedRect(QRectF(x + k * (bw + w * 0.14), y + h * (1 - hh), bw, h * hh), 1.5, 1.5)

    elif name == "info":
        p.drawEllipse(r.adjusted(1, 1, -1, -1))
        p.drawLine(QPointF(cx, cy - h * 0.04), QPointF(cx, cy + h * 0.24))
        p.setBrush(color)
        p.setPen(Qt.NoPen)
        p.drawEllipse(QPointF(cx, cy - h * 0.2), width * 0.8, width * 0.8)

    elif name == "play":
        p.setPen(Qt.NoPen)
        p.setBrush(color)
        path = QPainterPath()
        path.moveTo(x + w * 0.1, y)
        path.lineTo(x + w * 0.95, cy)
        path.lineTo(x + w * 0.1, y + h)
        path.closeSubpath()
        p.drawPath(path)

    elif name == "chevron":
        p.drawLine(QPointF(x + w * 0.3, y), QPointF(x + w * 0.75, cy))
        p.drawLine(QPointF(x + w * 0.75, cy), QPointF(x + w * 0.3, y + h))

    elif name == "microscope":
        # tube
        p.save()
        p.translate(x + w * 0.55, y + h * 0.28)
        p.rotate(-35)
        p.drawRoundedRect(QRectF(-w * 0.11, -h * 0.30, w * 0.22, h * 0.50), 2, 2)
        p.drawLine(QPointF(-w * 0.15, -h * 0.30), QPointF(w * 0.15, -h * 0.30))
        p.restore()
        # arm / base
        path = QPainterPath()
        path.moveTo(x + w * 0.66, y + h * 0.46)
        path.quadTo(x + w * 0.95, y + h * 0.62, x + w * 0.62, y + h * 0.86)
        p.drawPath(path)
        p.drawLine(QPointF(x + w * 0.1, y + h * 0.97), QPointF(x + w * 0.9, y + h * 0.97))
        p.drawLine(QPointF(x + w * 0.3, y + h * 0.86), QPointF(x + w * 0.7, y + h * 0.86))
        p.drawLine(QPointF(x + w * 0.42, y + h * 0.62), QPointF(x + w * 0.42, y + h * 0.86))

    elif name == "cell":
        # A cell outline with a nucleus and two organelles, drawn rather
        # than shipped, like every other icon here.
        p.drawEllipse(QRectF(x + w * 0.04, y + h * 0.14, w * 0.92, h * 0.72))
        p.drawEllipse(QRectF(x + w * 0.30, y + h * 0.34, w * 0.30, h * 0.32))
        p.save()
        p.translate(x + w * 0.74, y + h * 0.38)
        p.rotate(-25)
        p.drawEllipse(QRectF(-w * 0.13, -h * 0.06, w * 0.26, h * 0.12))
        p.restore()
        p.save()
        p.translate(x + w * 0.28, y + h * 0.72)
        p.rotate(15)
        p.drawEllipse(QRectF(-w * 0.11, -h * 0.05, w * 0.22, h * 0.10))
        p.restore()

    elif name == "atom":
        for ang in (0, 60, 120):
            p.save()
            p.translate(cx, cy)
            p.rotate(ang)
            p.drawEllipse(QRectF(-w * 0.5, -h * 0.19, w, h * 0.38))
            p.restore()
        p.setBrush(color)
        p.drawEllipse(QPointF(cx, cy), w * 0.08, w * 0.08)

    # ---- one glyph per module -------------------------------------------
    # 28 modules wore 10 icons between them: six different pages carried the
    # same atom, three the same flask. The sidebar and the overview tiles
    # told the user nothing about which module they were looking at. The
    # fifteen below exist so every module has its own.

    elif name == "benzene":                      # Chemistry
        path = QPainterPath()
        for k in range(6):
            a = math.pi / 6 + k * math.pi / 3
            pt = QPointF(cx + w * 0.46 * math.cos(a), cy + h * 0.46 * math.sin(a))
            path.moveTo(pt) if k == 0 else path.lineTo(pt)
        path.closeSubpath()
        p.drawPath(path)
        p.drawEllipse(QPointF(cx, cy), w * 0.2, h * 0.2)

    elif name == "ribbon":                       # Structure
        path = QPainterPath()
        path.moveTo(x + w * 0.08, y + h * 0.78)
        path.cubicTo(x + w * 0.30, y + h * 0.10, x + w * 0.52, y + h * 0.92,
                     x + w * 0.74, y + h * 0.24)
        p.drawPath(path)
        path2 = QPainterPath()
        path2.moveTo(x + w * 0.26, y + h * 0.88)
        path2.cubicTo(x + w * 0.48, y + h * 0.20, x + w * 0.70, y + h * 1.00,
                      x + w * 0.92, y + h * 0.34)
        p.drawPath(path2)

    elif name == "waves":                        # Dynamics
        for k, off in enumerate((0.26, 0.5, 0.74)):
            path = QPainterPath()
            path.moveTo(x, y + h * off)
            path.cubicTo(x + w * 0.3, y + h * (off - 0.2),
                         x + w * 0.7, y + h * (off + 0.2), x + w, y + h * off)
            p.drawPath(path)

    elif name == "curve":                        # Simulation
        p.drawLine(QPointF(x + w * 0.1, y), QPointF(x + w * 0.1, y + h * 0.9))
        p.drawLine(QPointF(x + w * 0.1, y + h * 0.9), QPointF(x + w, y + h * 0.9))
        path = QPainterPath()
        path.moveTo(x + w * 0.16, y + h * 0.82)
        path.cubicTo(x + w * 0.45, y + h * 0.80, x + w * 0.5, y + h * 0.1,
                     x + w * 0.92, y + h * 0.16)
        p.drawPath(path)

    elif name == "spark":                        # BiOmni AI
        for scale, ox, oy in ((1.0, 0.0, 0.0), (0.45, 0.30, -0.28)):
            path = QPainterPath()
            r, q = w * 0.34 * scale, w * 0.12 * scale
            ccx, ccy = cx + w * ox, cy + h * oy
            for k in range(8):
                a = k * math.pi / 4
                rad = r if k % 2 == 0 else q
                pt = QPointF(ccx + rad * math.cos(a), ccy + rad * math.sin(a))
                path.moveTo(pt) if k == 0 else path.lineTo(pt)
            path.closeSubpath()
            p.drawPath(path)

    elif name == "droplets":                     # Flow Cytometry
        p.drawLine(QPointF(cx - w * 0.22, y), QPointF(cx - w * 0.1, y + h * 0.3))
        p.drawLine(QPointF(cx + w * 0.22, y), QPointF(cx + w * 0.1, y + h * 0.3))
        p.setBrush(color)
        for k, f in enumerate((0.44, 0.66, 0.88)):
            p.drawEllipse(QPointF(cx + (w * 0.1 if k == 1 else -w * 0.04), y + h * f),
                          w * 0.09, w * 0.09)
        p.setBrush(Qt.NoBrush)

    elif name == "reads":                        # Transcriptomics
        p.drawLine(QPointF(x, y + h * 0.88), QPointF(x + w, y + h * 0.88))
        for k, (a, b, t) in enumerate(((0.02, 0.42, 0.18), (0.30, 0.74, 0.40),
                                       (0.14, 0.58, 0.62), (0.52, 0.98, 0.18))):
            p.drawLine(QPointF(x + w * a, y + h * t), QPointF(x + w * b, y + h * t))

    elif name == "plasmid":                      # Molecular Biology
        p.drawEllipse(QRectF(x + w * 0.1, y + h * 0.1, w * 0.8, h * 0.8))
        p.drawLine(QPointF(cx + w * 0.26, cy - h * 0.34),
                   QPointF(cx + w * 0.44, cy - h * 0.46))
        p.drawLine(QPointF(cx - w * 0.40, cy + h * 0.16),
                   QPointF(cx - w * 0.52, cy + h * 0.30))

    elif name == "bulb":                         # Experiment AI
        p.drawEllipse(QRectF(cx - w * 0.3, y, w * 0.6, h * 0.6))
        p.drawLine(QPointF(cx - w * 0.16, y + h * 0.66),
                   QPointF(cx + w * 0.16, y + h * 0.66))
        p.drawLine(QPointF(cx - w * 0.12, y + h * 0.84),
                   QPointF(cx + w * 0.12, y + h * 0.84))

    elif name == "pulse":                        # Cell Stimulation
        p.drawEllipse(QRectF(x + w * 0.06, y + h * 0.18, w * 0.88, h * 0.64))
        path = QPainterPath()
        path.moveTo(x + w * 0.18, cy)
        path.lineTo(x + w * 0.36, cy)
        path.lineTo(x + w * 0.46, cy - h * 0.22)
        path.lineTo(x + w * 0.58, cy + h * 0.22)
        path.lineTo(x + w * 0.68, cy)
        path.lineTo(x + w * 0.84, cy)
        p.drawPath(path)

    elif name == "cube":                         # Structure Lab
        path = QPainterPath()
        path.moveTo(cx, y)
        path.lineTo(x + w, y + h * 0.26)
        path.lineTo(x + w, y + h * 0.74)
        path.lineTo(cx, y + h)
        path.lineTo(x, y + h * 0.74)
        path.lineTo(x, y + h * 0.26)
        path.closeSubpath()
        p.drawPath(path)
        p.drawLine(QPointF(x, y + h * 0.26), QPointF(cx, y + h * 0.5))
        p.drawLine(QPointF(x + w, y + h * 0.26), QPointF(cx, y + h * 0.5))
        p.drawLine(QPointF(cx, y + h * 0.5), QPointF(cx, y + h))

    elif name == "merge":                        # Multi-omics
        for off in (0.12, 0.5, 0.88):
            path = QPainterPath()
            path.moveTo(x, y + h * off)
            path.cubicTo(x + w * 0.4, y + h * off, x + w * 0.5, cy, x + w * 0.76, cy)
            p.drawPath(path)
        p.setBrush(color)
        p.drawEllipse(QPointF(x + w * 0.86, cy), w * 0.11, w * 0.11)
        p.setBrush(Qt.NoBrush)

    elif name == "compass":                      # Research Hub
        p.drawEllipse(QRectF(x + w * 0.06, y + h * 0.06, w * 0.88, h * 0.88))
        path = QPainterPath()
        path.moveTo(cx + w * 0.26, cy - h * 0.26)
        path.lineTo(cx - w * 0.08, cy - h * 0.08)
        path.lineTo(cx - w * 0.26, cy + h * 0.26)
        path.lineTo(cx + w * 0.08, cy + h * 0.08)
        path.closeSubpath()
        p.drawPath(path)

    elif name == "route":                        # Pathways
        path = QPainterPath()
        path.moveTo(x + w * 0.12, y + h * 0.84)
        path.cubicTo(x + w * 0.5, y + h * 0.84, x + w * 0.4, y + h * 0.2,
                     x + w * 0.86, y + h * 0.18)
        p.drawPath(path)
        p.setBrush(color)
        for px, py in ((0.12, 0.84), (0.5, 0.52), (0.86, 0.18)):
            p.drawEllipse(QPointF(x + w * px, y + h * py), w * 0.1, w * 0.1)
        p.setBrush(Qt.NoBrush)

    elif name == "magnifier":                    # Discovery Lab
        p.drawEllipse(QRectF(x + w * 0.08, y + h * 0.08, w * 0.6, h * 0.6))
        p.drawLine(QPointF(x + w * 0.62, y + h * 0.62), QPointF(x + w * 0.94, y + h * 0.94))

    p.restore()


class Icon(QWidget):
    def __init__(self, name, size, color, width=2.0, parent=None):
        super().__init__(parent)
        self.name, self.color, self.lw = name, QColor(color), width
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

    def set_color(self, c):
        self.color = QColor(c)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        m = self.lw
        draw_icon(p, self.name, QRectF(m, m, self.width() - 2 * m, self.height() - 2 * m), self.color, self.lw)
