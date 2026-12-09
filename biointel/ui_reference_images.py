"""Published reference images, shown only where a real source is recorded.

A port of the `IMGS` registry from the HTML prototype. The rule is the same
one that prototype used, and it is the right rule:

* a published micrograph or figure appears **only** when a record names a
  matching source, with its author, its licence and a link;
* everything else draws the schematic from :mod:`ui_method_art`;
* if the image cannot be loaded — offline, blocked, moved — the schematic
  takes its place and says why. A tile never goes blank and never silently
  shows the wrong thing.

Each image is captioned as a *reference*, not as the user's own result,
because an unlabelled micrograph beside a method is exactly the thing someone
could later mistake for their own data.

**Licences are not all settled.** Two of these six are CC BY-SA 4.0 and say
so. The other four carry the note the prototype carried: the licence has to
be read on the source page. That is fine for a local page a single person
opens; it is **not** enough to redistribute inside an installer. `unresolved_
licences()` lists them, and :func:`fetch` refuses to cache anything whose
licence is unresolved unless the caller says it has been checked.

**None of these URLs has been fetched from this build environment** — every
outside host is blocked here — so the matching, the fallback and the caption
are tested, and the downloads are not.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

#: Where a record should be matched against "<name> <subcategory>" rather
#: than the method name alone. The prototype's SUBM list: these three
#: describe a whole subcategory's output, not one method's.
MATCH_SUBCATEGORY_TOO = frozenset({"umap", "pdb", "flow"})

#: Licence text that means "nobody has checked this yet".
UNRESOLVED = ("check article licence", "see pdb data access")


@dataclass(frozen=True)
class Reference:
    """One published image and everything needed to credit it."""

    key: str
    pattern: str
    url: str
    title: str
    caption: str
    source: str
    page: str
    licence: str
    licence_url: str = ""

    @property
    def licence_resolved(self) -> bool:
        low = self.licence.lower()
        return not any(flag in low for flag in UNRESOLVED)

    def matches(self, method: dict) -> bool:
        haystack = method.get("name", "") or ""
        if self.key in MATCH_SUBCATEGORY_TOO:
            haystack = f"{haystack} {method.get('sub', '')}"
        return bool(re.search(self.pattern, haystack, re.IGNORECASE))

    def credit(self) -> str:
        """The one line shown under the picture."""
        return f"{self.source} · {self.licence}"


REFERENCES: tuple[Reference, ...] = (
    Reference(
        key="pc12",
        pattern=r"pc.?12|sholl|neurite|dendrit|golgi|neuronal morpholog",
        url="https://upload.wikimedia.org/wikipedia/commons/3/37/"
            "Multicolor_fluorescence_image_of_a_living_PC-12_cell.jpeg",
        title="Live PC-12 cell fluorescence reference",
        caption=("Confocal image of a neuron-like PC-12 cell: mitochondria "
                 "red, nucleus blue, microtubules green. Published reference "
                 "micrograph, not your data."),
        source="Wikimedia Commons · author 8x57is",
        page="https://commons.wikimedia.org/wiki/File:"
             "Multicolor_fluorescence_image_of_a_living_PC-12_cell.jpeg",
        licence="CC BY-SA 4.0",
        licence_url="https://creativecommons.org/licenses/by-sa/4.0/",
    ),
    Reference(
        key="hela",
        pattern=r"confocal|live.?cell|fluorescence microscop|"
                r"immunofluorescen|image deconvolution|z.?stack",
        url="https://upload.wikimedia.org/wikipedia/commons/5/57/"
            "Multicolor_fluorescence_image_of_living_HeLa_cells.jpg",
        title="Multichannel live-cell confocal reference",
        caption=("Confocal micrograph of living HeLa cells with "
                 "mitochondria, nuclei and microtubules in separate "
                 "channels. Visual reference only."),
        source="Wikimedia Commons · author 8x57is",
        page="https://commons.wikimedia.org/wiki/File:"
             "Multicolor_fluorescence_image_of_living_HeLa_cells.jpg",
        licence="CC BY-SA 4.0",
        licence_url="https://creativecommons.org/licenses/by-sa/4.0/",
    ),
    Reference(
        key="gel",
        pattern=r"gel electrophoresis|agarose|rflp|restriction digest|"
                r"^(end.?point |conventional )?pcr( amplification)?$",
        url="https://cdn.ncbi.nlm.nih.gov/pmc/blobs/d4a6/7648195/"
            "609ca3c67ca8/gr2_lrg.jpg",
        title="PCR-RFLP agarose gel reference",
        caption=("A published agarose gel showing PCR-RFLP fragments. "
                 "Reference figure, not your gel."),
        source="Europe PMC / PMC figure",
        page="https://www.ncbi.nlm.nih.gov/pmc/articles/PMC7648195/",
        licence="Check article licence on the source page",
    ),
    Reference(
        key="pdb",
        pattern=r"docking|\bpdb\b|protein structure|crystallograph|x-ray|"
                r"cryo.?em|ligand|binding site",
        url="https://www.ebi.ac.uk/pdbe/static/entry/"
            "2lhb_deposited_chain_front_image-800x800.png",
        title="Experimental protein–ligand structure (PDB 2LHB)",
        caption=("A deposited experimental structure rendered by PDBe. "
                 "Reference structure, not your model."),
        source="PDBe · EMBL-EBI · PDB entry 2LHB",
        page="https://www.ebi.ac.uk/pdbe/entry/pdb/2lhb",
        licence="See PDB data access and reuse terms",
        licence_url="https://www.rcsb.org/pages/usage-policy",
    ),
    Reference(
        key="flow",
        pattern=r"flow cytometr|\bfcs\b|gating|compensation|"
                r"immunophenotyp|cell sorting",
        url="https://cdn.ncbi.nlm.nih.gov/pmc/blobs/1a15/6794446/"
            "8885bc615eb1/fimmu-10-02383-g0001.jpg",
        title="Flow cytometry gating reference",
        caption=("A published gating strategy across sequential plots. "
                 "Reference figure, not your run."),
        source="Europe PMC / PMC figure",
        page="https://www.ncbi.nlm.nih.gov/pmc/articles/PMC6794446/",
        licence="Check article licence on the source page",
    ),
    Reference(
        key="umap",
        pattern=r"single.?cell|scrna|umap|spatial transcript|clustering|"
                r"dimensionality reduction",
        url="https://cdn.ncbi.nlm.nih.gov/pmc/blobs/ae73/8821103/"
            "daeb77e2979a/fendo-12-826667-g003.jpg",
        title="Single-cell UMAP and expression heatmap reference",
        caption=("A published UMAP with an accompanying marker heatmap. "
                 "Reference figure, not your dataset."),
        source="Europe PMC / PMC figure",
        page="https://www.ncbi.nlm.nih.gov/pmc/articles/PMC8821103/",
        licence="Check article licence on the source page",
    ),
)

BY_KEY = {r.key: r for r in REFERENCES}


def match(method: dict) -> Reference | None:
    """The reference image for a method, or ``None`` to draw the schematic."""
    for reference in REFERENCES:
        if reference.matches(method):
            return reference
    return None


def unresolved_licences() -> list[Reference]:
    """Records whose licence nobody has confirmed. Read before shipping."""
    return [r for r in REFERENCES if not r.licence_resolved]


def coverage(methods) -> dict:
    """Which methods get a published image, and which record they get."""
    hits: dict[str, list[str]] = {}
    for method in methods:
        found = match(method)
        if found is not None:
            hits.setdefault(found.key, []).append(method.get("id", ""))
    total = sum(len(v) for v in hits.values())
    return {
        "records": len(REFERENCES),
        "methods_with_a_published_image": total,
        "methods_drawn_instead": len(list(methods)) - total,
        "per_record": {k: len(v) for k, v in sorted(hits.items())},
        "ids": hits,
        "licences_unresolved": [r.key for r in unresolved_licences()],
        "note": ("Every other method draws a schematic. A published image is "
                 "shown only where a record names its source and licence."),
    }


# ---------------------------------------------------------------------------
# loading
# ---------------------------------------------------------------------------

def _cache_key(reference: Reference) -> str:
    return f"reference_image::{reference.key}"


def load(reference: Reference, *, offline: bool = False,
         allow_unresolved_licence: bool = False,
         fetcher: Any = None):
    """Return a QPixmap for a reference, or ``None`` with a reason.

    Returns ``(pixmap, note)``. ``pixmap`` is ``None`` whenever the caller
    should fall back to the drawn schematic, and ``note`` always says why,
    so the interface can show the reason rather than an empty box.
    """
    from PySide6.QtGui import QPixmap

    from . import core_cache as cache

    if not reference.licence_resolved and not allow_unresolved_licence:
        return None, (
            f"{reference.title}: the licence has not been confirmed "
            f"({reference.licence}), so the image is not downloaded. The "
            f"schematic is shown instead.")

    held = cache.read(reference.url, allow_stale=True)
    if held is not None and isinstance(held.data, dict):
        raw = held.data.get("bytes_hex", "")
        if raw:
            pixmap = QPixmap()
            if pixmap.loadFromData(bytes.fromhex(raw)):
                return pixmap, f"{reference.credit()} · {held.label()}"
    if offline:
        return None, (
            "Offline and this reference image is not cached, so the "
            "schematic is shown. That says nothing about the method.")

    from . import core_resources as resources
    call = fetcher or resources.fetch
    try:
        envelope = call(reference.url, accept="image/*")
    except resources.ResourceError as error:
        return None, (f"The reference image could not be fetched ({error}). "
                      f"Schematic shown instead.")

    body = envelope.get("body", "")
    data = body.encode("latin-1", "ignore") if isinstance(body, str) else body
    pixmap = QPixmap()
    if not data or not pixmap.loadFromData(data):
        return None, ("The reference image came back in a form this build "
                      "could not read. Schematic shown instead.")
    cache.write(reference.url, {"bytes_hex": data.hex()},
                resource=envelope.get("resource", ""),
                status=int(envelope.get("status", 200) or 200))
    return pixmap, reference.credit()


def status() -> dict:
    return {
        "records": [
            {"key": r.key, "title": r.title, "source": r.source,
             "licence": r.licence, "resolved": r.licence_resolved,
             "page": r.page}
            for r in REFERENCES],
        "hosts": sorted({r.url.split("/")[2] for r in REFERENCES}),
        "method": ("Published images are matched by pattern against a "
                   "method's name, and for three records against its "
                   "subcategory as well. Anything unmatched is drawn."),
        "limitations": (
            "Four of the six records have a licence nobody has confirmed, so "
            "they are not downloaded unless a caller says the licence has "
            "been checked: a figure that is fine to view on its own page is "
            "not automatically fine to redistribute in an installer. None of "
            "these URLs has been fetched from the environment this was built "
            "in, so the matching and the fallback are tested and the "
            "downloads are not. Every image is a published reference, never "
            "the user's own data, and is captioned that way."),
    }
