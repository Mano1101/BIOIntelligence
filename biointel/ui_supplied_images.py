"""The image set supplied by the project owner, and what each picture is.

Two kinds of picture arrived in BIOINTELLIGENCE_SCIENTIFIC_IMAGES_PRO_V2:

``illustration``  115 images made by an image model.
``example plot``   51 plots drawn by code from invented numbers.

Neither is a photograph, and neither is a measurement. The package's own
review notes say so plainly, and this module carries that forward rather than
letting it get lost between the manifest and the screen:

    "AI-generated images must not be described as genuine microscopy,
     histology, clinical, experimental or product photographs."
    "Code-drawn plots are illustrative examples, not measured results."

So :class:`Supplied` has no credit line and no licence field. It has a
``kind``, and the interface prints that kind on the picture. A tile showing an
image-model rendering of a gel says *Illustration*; it does not say *Photo*,
and it never says the gel is a result. The four photographs that do carry a
source and a licence live in :mod:`biointel.ui_reference_images` and are
labelled separately.

Mapping
-------
The manifest's ``topic_id`` tells us what a picture was made for.

``BASE-001`` ... ``BASE-061`` were made from the 61-subject worklist, one per
subject, so they map by name onto the same subjects and cover all 362 items.

``PROMPT-001`` ... ``PROMPT-105`` were made per topic. Most match a method or
a subcategory by name; :data:`OVERRIDES` fixes the ones where a short image
name matched the wrong long method name -- "qPCR" scored higher against "FCS
import & validation" than against "qPCR analysis", and "Brightfield" landed on
time-lapse event detection. Every override below is a correction of a match
that was checked and found wrong, not a guess at one that was never made.
"""

from __future__ import annotations

import csv
import difflib
import json
import re
from dataclasses import dataclass
from pathlib import Path

#: Where the installed images live, under the application data folder.
FOLDER = "supplied_images"

#: What the manifest's ``method`` column means for the viewer.
KINDS = {
    "AI-generated illustration": "illustration",
    "code-drawn example plot (illustrative data)": "example plot",
}

#: Shown on the picture itself. Short, because it sits in a 10px strip.
LABELS = {
    "illustration": "Illustration — not a photograph",
    "example plot": "Example plot — invented numbers, not results",
}

#: Corrections to the automatic match, each one checked by eye.
#: topic_id -> the exact name of the method or subcategory it belongs to.
OVERRIDES: dict[str, str] = {
    # a short image name beat the right long method name
    "PROMPT-074": "qPCR analysis (Cq, efficiency, ddCt)",
    "PROMPT-049": "Multiome RNA + ATAC",
    "PROMPT-052": "Database search",
    "PROMPT-009": "Structural variant calling (SV: insertions, deletions, inversions, "
                      "duplications, translocations)",
    "PROMPT-037": "Structural-alert, PAINS and reactive-metabolite screening",
    "PROMPT-050": "Alignment & counting",
    "PROMPT-011": "Contamination screening",
    # imaging modalities, which are subjects rather than methods
    "PROMPT-058": "6.1 Cell Imaging",
    "PROMPT-059": "3D image analysis",
    "PROMPT-057": "Counting & density",
    "PROMPT-064": "Intensity & colocalisation",
    "PROMPT-010": "2.5 Advanced Genomics & Epigenomics",
    # the machine-learning images outnumber the machine-learning methods
    "PROMPT-090": "9.3 ML & Model Workbench",
    "PROMPT-091": "Leakage-safe ML pipeline (nested CV, group/time splits, "
                      "permutation control)",
    "PROMPT-092": "UMAP & Leiden",
    "PROMPT-093": "AI provenance & review",
    "PROMPT-094": "Calibration, uncertainty, OOD detection and explainability",
    "PROMPT-095": "Model registry and model/dataset cards",
    "PROMPT-098": "Scientific entity resolution and identifier normalisation",
    "PROMPT-097": "Resumable, checksum-verified data acquisition",
    "PROMPT-105": "12.1 Tools, Compute & Security",
}

#: Manifest category -> the number the application's category name starts with.
CATEGORY_NUMBER = {
    "Research Command Center": "01",
    "Molecular & Genomic Intelligence": "02",
    "Protein & Antibody Engineering": "03",
    "Structural Biology & Dynamics": "04",
    "Omics Intelligence": "05",
    "Microscopy & Image Intelligence": "06",
    "Flow Cytometry & Experimental Science": "07",
    "Simulation & Systems Biology": "08",
    "AI Research & Discovery": "09",
    "Data Integration Hub": "10",
    "Workflow & Reproducibility Center": "11",
    "System & Tool Management": "12",
}

STOPWORDS = frozenset({"and", "or", "the", "a", "of", "with", "for", "to",
                       "in", "analysis", "data"})


class SuppliedImageError(Exception):
    """Raised where the supplied set cannot be read as documented."""


@dataclass(frozen=True)
class Supplied:
    """One picture from the owner's set."""

    topic_id: str
    name: str
    category: str
    file: str
    kind: str
    description: str
    sha256: str
    width: int = 0
    height: int = 0

    @property
    def label(self) -> str:
        """What the interface prints over the picture."""
        return LABELS.get(self.kind, "Supplied image — origin not recorded")

    @property
    def is_photograph(self) -> bool:
        """Always false. Kept so no caller has to remember why."""
        return False

    def explain(self) -> str:
        return (f"{self.name} ({self.topic_id}): {self.kind}. "
                f"{self.label}.")


def _words(text: str) -> set[str]:
    return {w for w in re.sub(r"[^a-z0-9]+", " ", text.lower()).split()
            if w not in STOPWORDS and len(w) > 1}


def similarity(left: str, right: str) -> float:
    """How alike two names are, on words first and letters second."""
    a, b = _words(left), _words(right)
    if not a or not b:
        return 0.0
    overlap = len(a & b) / len(a | b)
    letters = difflib.SequenceMatcher(None, left.lower(), right.lower()).ratio()
    return 0.7 * overlap + 0.3 * letters


def read_manifest(path: Path) -> list[Supplied]:
    """Read the supplied manifest.csv.

    An unknown value in the ``method`` column is not guessed at: the picture
    gets kind ``"unknown"`` and a label that says the origin was not recorded,
    which is the honest thing for a viewer to show.
    """
    if not path.exists():
        raise SuppliedImageError(f"No manifest at {path}.")
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        raise SuppliedImageError(f"{path} has no rows.")
    needed = {"topic_id", "name", "category", "file", "method", "description"}
    missing = needed - set(rows[0])
    if missing:
        raise SuppliedImageError(
            f"{path} is missing columns: {', '.join(sorted(missing))}.")

    out = []
    for row in rows:
        out.append(Supplied(
            topic_id=row["topic_id"].strip(),
            name=row["name"].strip(),
            category=row["category"].strip(),
            file=row["file"].strip(),
            kind=KINDS.get(row["method"].strip(), "unknown"),
            description=re.sub(r"^:\s*", "", row["description"].strip()),
            sha256=row.get("sha256", "").strip(),
            width=int(row.get("width_px") or 0),
            height=int(row.get("height_px") or 0),
        ))
    return out


def map_to_items(images: list[Supplied], items: list[dict]) -> dict[str, str]:
    """Decide which picture each item shows.

    ``items`` are the 362 rows: 12 categories, 52 subcategories, 298 methods,
    each a dict with ``kind``, ``category``, ``name`` and ``term``.

    Returns item key -> image file. An item with no specific picture is left
    out here and falls back to its subject's BASE picture, which is resolved
    by the caller; nothing is invented to fill a gap.
    """
    base = {}
    for image in images:
        if image.topic_id.startswith("BASE"):
            base[re.sub(r"[^a-z0-9]+", "-", image.name.lower()).strip("-")] = image

    by_name = {}
    for item in items:
        by_name.setdefault(item["name"], item)

    chosen: dict[str, str] = {}
    for image in images:
        if not image.topic_id.startswith("PROMPT"):
            continue
        wanted = OVERRIDES.get(image.topic_id)
        if wanted is not None:
            target = by_name.get(wanted)
            if target is None:
                raise SuppliedImageError(
                    f"Override for {image.topic_id} names '{wanted}', which is "
                    f"not an item in the master. Fix the override rather than "
                    f"letting the picture land somewhere else.")
        else:
            number = CATEGORY_NUMBER.get(image.category)
            if number is None:
                continue                      # the application shell graphic
            pool = [i for i in items
                    if i["category"].startswith(number)
                    and i["kind"] in ("Method", "Subcategory")]
            if not pool:
                continue
            target = max(pool, key=lambda i: similarity(image.name, i["name"]))
        key = target["id"] or target["name"]
        chosen.setdefault(key, image.file)
    return chosen


def install_plan(images: list[Supplied], items: list[dict]) -> dict:
    """What every one of the 362 items will show, and from where.

    Each row gets ``file`` and ``source``: ``"specific"`` where a per-topic
    picture matched it, ``"subject"`` where it falls back to the picture for
    its subject, ``"none"`` where neither exists.
    """
    specific = map_to_items(images, items)
    base = {}
    for image in images:
        if image.topic_id.startswith("BASE"):
            slug = re.sub(r"[^a-z0-9]+", "-", image.name.lower()).strip("-")
            base[slug] = image.file

    plan = []
    for item in items:
        key = item["id"] or item["name"]
        stem = Path(item["term"]).name
        file = specific.get(key)
        source = "specific"
        if file is None:
            file = base.get(stem)
            source = "subject" if file else "none"
        plan.append({**item, "file": file or "", "source": source})
    return {
        "rows": plan,
        "specific": sum(1 for r in plan if r["source"] == "specific"),
        "subject": sum(1 for r in plan if r["source"] == "subject"),
        "none": sum(1 for r in plan if r["source"] == "none"),
    }
