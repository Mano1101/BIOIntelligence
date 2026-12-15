"""Draw the small arrows used by combo boxes and spin boxes.

    python tools/make_control_arrows.py

Writes PNGs into biointel/assets/ui/ at 1x and 2x. The stylesheets refer to
them as ``url(biointel:ui/NAME.png)``; ``widgets.apply_theme`` registers the
``biointel:`` search path. Qt picks the @2x file by itself on a high-DPI
screen, so the arrows stay sharp at 125 %, 150 % and 200 % scaling.

The stylesheet has to supply these once it styles a combo box's border:
from that point Qt stops drawing the platform's own arrow and leaves a plain
box with a stray edge where the arrow used to be.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "biointel" / "assets" / "ui"

COLOURS = {"": "#4a6378", "_dark": "#a9c7da", "_disabled": "#b3c3cf"}
SIZE = 10          # logical pixels


def main() -> int:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPen
    app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])  # noqa: F841
    OUT.mkdir(parents=True, exist_ok=True)
    for suffix, colour in COLOURS.items():
        for direction in ("down", "up"):
            for scale, tag in ((1, ""), (2, "@2x")):
                side = SIZE * scale
                image = QImage(side, side, QImage.Format_ARGB32_Premultiplied)
                image.fill(Qt.transparent)
                p = QPainter(image)
                p.setRenderHint(QPainter.Antialiasing)
                pen = QPen(QColor(colour), 1.6 * scale, Qt.SolidLine,
                           Qt.RoundCap, Qt.RoundJoin)
                p.setPen(pen)
                s = float(side)
                top, bottom = s * 0.35, s * 0.68
                if direction == "up":
                    top, bottom = bottom, top
                p.drawPolyline([QPointF(s * 0.18, top), QPointF(s * 0.5, bottom),
                                QPointF(s * 0.82, top)])
                p.end()
                name = OUT / f"chevron-{direction}{suffix}{tag}.png"
                image.save(str(name))
                print(name.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
