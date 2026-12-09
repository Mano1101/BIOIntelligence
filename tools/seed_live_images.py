"""Seed the live-image cache with labelled placeholders, to verify layout.

This build machine has no route to Wikimedia Commons, so no real photograph
can be fetched here. To check that the rail, the two navigation columns and
the method tiles paint a photograph where one resolves, the cache is seeded
with generated images instead.

Every placeholder carries the word PLACEHOLDER and its search term across its
face, and the credit line it is stored with says the same. A screenshot taken
from a seeded cache therefore cannot be mistaken for one taken from real
photographs -- which is the only reason it is safe to generate images at all
in a project whose first rule is that nothing invented is ever presented as
a result.

    python tools/seed_live_images.py            # seed every term
    python tools/seed_live_images.py --clear    # remove the seeded files
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRectF, Qt
from PySide6.QtGui import (QColor, QFont, QImage, QLinearGradient, QPainter,
                           QPainterPath)
from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from biointel import ui_image_terms as terms       # noqa: E402
from biointel import ui_live_images as live        # noqa: E402
from biointel import ui_live_pictures as pics      # noqa: E402

MARK = "PLACEHOLDER"
CREDIT = "Placeholder · not a photograph · generated for layout check"


def _hue(term: str) -> int:
    return sum(ord(c) * (i + 3) for i, c in enumerate(term)) % 360


def placeholder(term: str, size=(640, 440)) -> bytes:
    """A labelled stand-in, as PNG bytes."""
    image = QImage(size[0], size[1], QImage.Format_RGB32)
    hue = _hue(term)
    top = QColor.fromHsv(hue, 90, 150)
    bottom = QColor.fromHsv((hue + 40) % 360, 120, 90)

    p = QPainter(image)
    p.setRenderHint(QPainter.Antialiasing)
    gradient = QLinearGradient(0, 0, size[0], size[1])
    gradient.setColorAt(0.0, top)
    gradient.setColorAt(1.0, bottom)
    p.fillRect(0, 0, size[0], size[1], gradient)

    # A coarse texture, so a thumbnail is visibly a picture and not a flat fill
    p.setPen(Qt.NoPen)
    for i in range(70):
        seed = (hue * 7 + i * 131) % 1000
        x = (seed * 37) % size[0]
        y = (seed * 17) % size[1]
        r = 8 + (seed % 46)
        p.setBrush(QColor(255, 255, 255, 14 + (seed % 22)))
        p.drawEllipse(QRectF(x - r, y - r, r * 2, r * 2))

    band = QRectF(0, size[1] / 2 - 46, size[0], 92)
    p.fillRect(band, QColor(0, 0, 0, 120))
    p.setPen(QColor("#ffffff"))
    p.setFont(QFont("DejaVu Sans", 19, QFont.Bold))
    p.drawText(QRectF(0, band.y() + 4, size[0], 30), Qt.AlignCenter, MARK)
    p.setFont(QFont("DejaVu Sans", 13))
    p.drawText(QRectF(10, band.y() + 38, size[0] - 20, 46),
               Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, term)

    stripe = QPainterPath()
    stripe.moveTo(0, 0)
    stripe.lineTo(118, 0)
    stripe.lineTo(0, 118)
    p.fillPath(stripe, QColor(255, 80, 80, 150))
    p.end()

    store = QByteArray()
    buffer = QBuffer(store)
    buffer.open(QIODevice.WriteOnly)
    image.save(buffer, "PNG")
    buffer.close()
    return bytes(store)


def every_term() -> list[tuple[str, str, str]]:
    """(level, identifier, term) for all 12 + 52 + 298 items."""
    data = json.loads((ROOT / "biointel" / "data" / "methods_master.json")
                      .read_text(encoding="utf-8"))
    rows: list[tuple[str, str, str]] = []
    for category in data["categories"]:
        rows.append(("category", category["name"],
                     terms.term_for_category(category["name"])))
        for sub in category["subcategories"]:
            rows.append(("subcategory", sub["name"],
                         terms.term_for_subcategory(sub["name"],
                                                    category["name"])))
    for method in data["methods"]:
        rows.append(("method", method.get("id") or method["name"],
                     terms.term_for_method(method)))
    return rows


def seed_all() -> dict:
    rows = every_term()
    seen: set[str] = set()
    for level, identifier, term in rows:
        pick = pics._pick_for(identifier, level)
        url = (f"https://upload.wikimedia.org/wikipedia/commons/placeholder/"
               f"{abs(hash((term, pick))) % 10**12}.png")
        found = live.Resolution(
            term=term, reason="ok",
            title=f"File:{MARK} {term}.png",
            url=url, artist=MARK, licence="CC0",
            width=640, height=440)
        live.remember(found, pick=pick)
        if url not in seen:
            pics.seed(url, placeholder(term))
            seen.add(url)
    return {"items": len(rows), "images": len(seen),
            "folder": str(pics._folder())}


def clear() -> int:
    folder = pics._folder()
    removed = 0
    for path in folder.glob("*.img"):
        path.unlink()
        removed += 1
    return removed


def main() -> int:
    app = QApplication(sys.argv)          # noqa: F841 - QImage needs it
    if "--clear" in sys.argv:
        print("removed", clear(), "placeholder files")
        return 0
    report = seed_all()
    print(f"seeded {report['items']} items from {report['images']} "
          f"placeholder images")
    print("folder:", report["folder"])
    print("every image is labelled", MARK, "on its face")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
