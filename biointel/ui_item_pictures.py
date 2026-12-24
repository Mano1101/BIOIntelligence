"""The picture for one category, subcategory or method, ready to paint.

Three sources, most specific first:

1. the owner's supplied set, installed under ``biointel/data/images`` -- an
   illustration or an example plot, labelled as such;
2. a published photograph with a recorded source and licence
   (:mod:`biointel.ui_reference_images`);
3. a figure drawn by the application (:mod:`biointel.ui_method_art`).

The label is never inferred from the picture. It is read from the installed
index, which was written from the supplied manifest, so a rendering of a gel
is labelled *Illustration* however convincing it looks. That is the whole
point of this module: a picture on a method tile must never be mistaken for
that method's output.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from PySide6.QtGui import QPixmap

#: Where install_images.py puts the set.
FOLDER = Path(__file__).resolve().parent / "data" / "images"
INDEX = FOLDER / "index.json"

#: Short text painted over a picture.
LABELS = {
    "illustration": "Illustration",
    "example plot": "Example plot — invented numbers",
    "unknown": "Supplied image — origin not recorded",
}

#: The sentence shown on hover.
EXPLAIN = {
    "illustration": ("Made by an image model. Not a photograph, not a "
                     "micrograph, and not an experimental result."),
    "example plot": ("Drawn by code from invented numbers. Illustrative "
                     "only — not measured data."),
    "unknown": ("Supplied with the image set; its origin was not recorded, "
                "so it is shown without a claim about what it is."),
}


class PictureError(Exception):
    """Raised only where a caller asked for something impossible."""


@dataclass(frozen=True)
class Picture:
    """A picture and the truthful things that can be said about it."""

    pixmap: QPixmap | None
    label: str = ""
    explain: str = ""
    kind: str = ""
    #: "supplied", "photograph", "drawn", or "" when there is nothing.
    source: str = ""
    #: "specific" where the picture was made for this item, "subject" where
    #: it stands for the item's whole subject.
    fit: str = ""

    @property
    def ok(self) -> bool:
        return self.pixmap is not None and not self.pixmap.isNull()

    @property
    def is_photograph(self) -> bool:
        """Only a recorded photograph may answer yes."""
        return self.source == "photograph"

    @property
    def is_evidence(self) -> bool:
        """Never. No picture here is evidence of anything.

        Kept as a property so a caller that wants to show a picture beside a
        result has to read this and find out, rather than deciding by eye.
        """
        return False


@lru_cache(maxsize=1)
def index() -> dict:
    """The installed index, or an empty one when nothing is installed."""
    if not INDEX.exists():
        return {"images": {}, "items": {}}
    try:
        data = json.loads(INDEX.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise PictureError(
            f"{INDEX} exists but could not be read ({error}). The images are "
            f"installed but their provenance is not, and a picture is not "
            f"shown without it.") from error
    if not isinstance(data, dict) or "items" not in data:
        raise PictureError(f"{INDEX} is not an image index.")
    return data


def installed() -> int:
    """How many pictures are installed."""
    return len(index().get("images", {}))


def covered() -> int:
    """How many of the 362 items have a picture."""
    return len(index().get("items", {}))


@lru_cache(maxsize=512)
def _load(name: str) -> QPixmap | None:
    path = FOLDER / name
    if not path.exists():
        return None
    pixmap = QPixmap(str(path))
    return None if pixmap.isNull() else pixmap


def supplied_for(key: str) -> Picture | None:
    """The owner's picture for one item, or ``None``.

    ``key`` is a method's id (``BI-07-7.1-004``) or a category or
    subcategory's full name.
    """
    data = index()
    entry = data["items"].get(key)
    if entry is None:
        return None
    name = entry.get("image", "")
    meta = data["images"].get(name)
    if meta is None:
        # The index names a picture it has no record for. That is a broken
        # install, not a picture to show without a label.
        return None
    pixmap = _load(name)
    if pixmap is None:
        return None
    kind = meta.get("kind", "unknown")
    return Picture(
        pixmap=pixmap,
        label=LABELS.get(kind, LABELS["unknown"]),
        explain=f"{meta.get('name', name)} — {EXPLAIN.get(kind, EXPLAIN['unknown'])}",
        kind=kind, source="supplied", fit=entry.get("source", ""),
    )


def missing() -> list[str]:
    """Items whose index entry points at a picture that is not on disk."""
    data = index()
    out = []
    for key, entry in data["items"].items():
        if not (FOLDER / entry.get("image", "")).exists():
            out.append(key)
    return sorted(out)


def report() -> dict:
    """What is installed, for the diagnostics page and for the tests."""
    data = index()
    kinds: dict[str, int] = {}
    for meta in data["images"].values():
        kinds[meta.get("kind", "unknown")] = kinds.get(meta.get("kind", "unknown"), 0) + 1
    fits: dict[str, int] = {}
    for entry in data["items"].values():
        fits[entry.get("source", "")] = fits.get(entry.get("source", ""), 0) + 1
    return {
        "images": len(data["images"]),
        "items": len(data["items"]),
        "by_kind": kinds,
        "by_fit": fits,
        "missing_files": len(missing()),
        "photographs": 0,
    }
