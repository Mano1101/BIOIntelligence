"""Qt side of the live images: a term in, a pixmap and a credit line out.

Keeps every Qt import out of :mod:`biointel.ui_live_images`, so the resolver
and its licence gate can be tested without a display, and keeps the disk
cache of image bytes in one place rather than in each widget.

Nothing here decides what may be shown. The licence gate lives in the
resolver and is applied before any bytes are requested; this module only
refuses to paint what the resolver refused to fetch.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice
from PySide6.QtGui import QImageReader, QPixmap

from . import core_cache as cache
from . import ui_image_terms as terms
from . import ui_live_images as live

#: Images are bytes, not JSON, so they live beside the JSON cache rather than
#: inside it.
FOLDER = "live_images"

#: A seed per level, so a category and a method that happen to share a term
#: do not fight over the same cached file.
LEVELS = ("category", "subcategory", "method")


@dataclass(frozen=True)
class Picture:
    """What a widget needs in order to paint, and to explain itself."""

    pixmap: QPixmap | None
    credit: str = ""
    note: str = ""
    term: str = ""

    @property
    def ok(self) -> bool:
        return self.pixmap is not None and not self.pixmap.isNull()


def _folder() -> Path:
    path = cache.cache_root() / FOLDER
    path.mkdir(parents=True, exist_ok=True)
    return path


def _file_for(url: str) -> Path:
    digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:24]
    return _folder() / f"{digest}.img"


def _pixmap_from(data: bytes) -> QPixmap | None:
    """Decode bytes without letting a truncated file raise into a paint call.

    The QByteArray is bound to a name on purpose: a temporary passed straight
    into QBuffer is collected while the buffer still points at it, and the
    process dies inside Qt where no Python handler can catch it.
    """
    if not data:
        return None
    store = QByteArray(data)
    buffer = QBuffer(store)
    buffer.open(QIODevice.ReadOnly)
    reader = QImageReader(buffer)
    reader.setAutoTransform(True)
    image = reader.read()
    buffer.close()
    if image.isNull():
        return None
    return QPixmap.fromImage(image)


def cached_bytes(url: str) -> bytes | None:
    """Image bytes already on disk for this URL, or ``None``."""
    path = _file_for(url)
    if not path.exists():
        return None
    try:
        return path.read_bytes()
    except OSError:
        return None


def store_bytes(url: str, data: bytes) -> None:
    try:
        _file_for(url).write_bytes(data)
    except OSError:
        pass          # a cache that cannot be written is not a failed render


def seed(url: str, data: bytes) -> Path:
    """Put bytes in the cache directly. Used by tests and by verification."""
    store_bytes(url, data)
    return _file_for(url)


def _pick_for(identifier: str, level: str) -> int:
    """Which of a term's licence-clean hits this item takes.

    Stable for a given item, so a tile does not change picture between runs,
    and spread across items, so a subcategory of twelve methods sharing one
    term does not show the same photograph twelve times.
    """
    seed_text = f"{level}:{identifier}"
    return int(hashlib.sha256(seed_text.encode("utf-8")).hexdigest()[:8], 16)


def fetch_for(term: str, *, identifier: str = "", level: str = "method",
              offline: bool = True, download: bool = True) -> Picture:
    """Resolve ``term`` and return something paintable, or a stated reason."""
    pick = _pick_for(identifier or term, level)
    found = live.resolve_cached(term, pick=pick, offline=offline)
    if not found.ok:
        return Picture(None, note=found.explain(), term=term)

    data = cached_bytes(found.url)
    if data is None:
        if offline or not download:
            return Picture(
                None, term=term,
                note=(f"{found.title} is licensed {found.licence} and may be "
                      f"shown, but its file has not been downloaded yet."))
        try:
            data = live.image_bytes(found)
        except Exception as error:            # noqa: BLE001 - reported, not raised
            return Picture(None, term=term,
                           note=f"{found.title} could not be downloaded: "
                                f"{error}")
        store_bytes(found.url, data)

    pixmap = _pixmap_from(data)
    if pixmap is None:
        return Picture(None, term=term,
                       note=(f"The cached file for {found.title} could not be "
                             f"read as an image. The schematic is shown "
                             f"instead."))
    return Picture(pixmap, credit=found.attribution, term=term)


def for_category(name: str, **kwargs) -> Picture:
    return fetch_for(terms.term_for_category(name), identifier=name,
                     level="category", **kwargs)


def for_subcategory(name: str, category: str = "", **kwargs) -> Picture:
    return fetch_for(terms.term_for_subcategory(name, category),
                     identifier=name, level="subcategory", **kwargs)


def for_method(method: dict, **kwargs) -> Picture:
    return fetch_for(terms.term_for_method(method),
                     identifier=method.get("id", "") or method.get("name", ""),
                     level="method", **kwargs)
