"""The checks that decide whether a measurement from an image means anything.

Three of the honest limits in the Imaging module's own notes are not really
limits -- they are checks nobody was running:

* intensity is only comparable if the image is not saturated,
* an automatic threshold adapts to each image, so two images in a comparison
  were not measured the same way,
* counting objects is not counting cells.

Each one is answered here, and each answer is a refusal or a flag rather than
a silently adjusted number.
"""
from __future__ import annotations

import numpy as np

#: A detector's top and bottom codes. Pixels sitting on either are clipped:
#: the real value is outside the range the camera could record, so it is
#: unknown, not "the maximum".
SATURATION_FRACTION_WARN = 0.001      # 0.1% of pixels
SATURATION_FRACTION_REFUSE = 0.01     # 1% of pixels


def dynamic_range(image) -> dict:
    """The top and bottom codes this image could hold, from its dtype."""
    arr = np.asarray(image)
    kind = arr.dtype.kind
    if kind == "u":
        return {"low": 0.0, "high": float(np.iinfo(arr.dtype).max),
                "from": f"{arr.dtype} range"}
    if kind == "i":
        info = np.iinfo(arr.dtype)
        return {"low": float(info.min), "high": float(info.max),
                "from": f"{arr.dtype} range"}
    # float images are usually already scaled to 0-1 by the loader
    high = 1.0 if float(np.nanmax(arr)) <= 1.0 + 1e-9 else float(np.nanmax(arr))
    return {"low": 0.0, "high": high,
            "from": "float image, assumed scaled to 0-1" if high == 1.0
                    else "float image, taken from its own maximum"}


def saturation_report(image, channel_name: str = "image") -> dict:
    """How much of this image is clipped, and what that forbids.

    A pixel at the detector's maximum has an unknown true value: it could be
    one count over the top or a hundred. Mean intensity over a region that
    contains such pixels is therefore a lower bound, not a measurement, and no
    ratio built from it is meaningful.
    """
    arr = np.asarray(image, dtype=float)
    total = arr.size
    if total == 0:
        raise ValueError("The image is empty.")
    limits = dynamic_range(image)
    high = limits["high"]
    low = limits["low"]
    at_high = int(np.count_nonzero(arr >= high - 1e-9))
    at_low = int(np.count_nonzero(arr <= low + 1e-9))
    fraction_high = at_high / total
    fraction_low = at_low / total

    if fraction_high >= SATURATION_FRACTION_REFUSE:
        verdict = "refuse"
        message = (
            f"{fraction_high:.1%} of {channel_name} sits at the maximum value "
            f"({high:g}). Those pixels are clipped, so their real intensity is "
            f"unknown and any intensity measurement from this image is wrong "
            f"rather than approximate. Re-acquire with a shorter exposure or "
            f"lower gain. Counting and shape measurements are still usable.")
    elif fraction_high >= SATURATION_FRACTION_WARN:
        verdict = "warn"
        message = (
            f"{fraction_high:.2%} of {channel_name} is clipped at {high:g}. "
            f"Shape and count are fine; treat intensity as a lower bound, and "
            f"do not compare it with an image acquired differently.")
    else:
        verdict = "ok"
        message = (f"No meaningful clipping ({at_high} pixel(s) at the "
                   f"maximum). Intensity is usable within this acquisition.")
    if fraction_low >= 0.5:
        message += (f" Separately, {fraction_low:.0%} of the image is at the "
                    f"floor, which usually means the background was subtracted "
                    f"or the exposure was too short.")
    return {
        "channel": channel_name,
        "pixels": total,
        "pixels_at_maximum": at_high, "fraction_at_maximum": fraction_high,
        "pixels_at_minimum": at_low, "fraction_at_minimum": fraction_low,
        "dynamic_range": limits,
        "verdict": verdict,
        "intensity_usable": verdict != "refuse",
        "message": message,
        "method": "Counting pixels at the detector's top and bottom codes.",
        "limitations": [
            "A float image that has already been rescaled can hide clipping "
            "that happened at acquisition; check the raw file when it matters.",
            "This cannot see a detector that saturated below its nominal "
            "maximum, which some cameras do."],
    }


def fixed_threshold_for_batch(images, method: str = "Otsu",
                              names=None) -> dict:
    """One threshold for a whole comparison, chosen from the images themselves.

    An automatic threshold adapts to each image. That is convenient for
    looking at one field and wrong for comparing conditions, because each
    image then gets its own definition of "object". This computes the
    per-image thresholds, reports how far apart they are, and returns a single
    value to apply to all of them.
    """
    from . import core_image as ci

    frames = list(images)
    if len(frames) < 2:
        raise ValueError(
            "A fixed threshold is for comparing images. Give at least two.")
    labels = list(names) if names else [f"image {i + 1}"
                                        for i in range(len(frames))]
    if len(labels) != len(frames):
        raise ValueError("Give one name per image, or no names at all.")

    per_image = []
    for name, frame in zip(labels, frames):
        gray = np.asarray(frame, dtype=float)
        _, value = ci.threshold_image(gray, method)
        per_image.append({"image": name, "threshold": float(value)})
    values = [row["threshold"] for row in per_image]
    chosen = float(np.median(values))
    spread = float(max(values) - min(values))
    relative = spread / chosen if chosen else float("inf")

    if relative > 0.25:
        advice = (
            f"The per-image thresholds differ by {relative:.0%} of the median. "
            f"That is too much to paper over with one number: the images were "
            f"not acquired the same way, or one condition really has far more "
            f"signal. Fix the acquisition, or report each image separately and "
            f"say so.")
        safe = False
    else:
        advice = (f"The per-image thresholds agree to within {relative:.0%}, "
                  f"so one threshold across the set is reasonable.")
        safe = True
    return {
        "method_used_per_image": method,
        "per_image": per_image,
        "fixed_threshold": chosen,
        "spread": spread, "relative_spread": relative,
        "safe_to_fix": safe, "advice": advice,
        "how_to_use": ("Segment every image with method='Manual' and this "
                       "value, so each one is measured the same way."),
        "limitations": [
            "The median of the automatic thresholds is a starting point, not a "
            "correct value. Look at the outlines it gives on the brightest and "
            "the dimmest image before trusting the counts.",
            "A fixed threshold does not fix uneven illumination within an "
            "image; that needs background removal or a local threshold, and a "
            "local threshold cannot be fixed across images at all."],
    }


def objects_to_cells(nucleus_labels, cell_labels=None,
                     min_overlap_fraction: float = 0.5) -> dict:
    """How many cells the counted objects actually represent.

    Counting nuclei is not counting cells: a binucleate cell has two, a
    fragment of debris has none, and a cell whose nucleus was split by the
    watershed has one counted twice. With a cell-boundary channel this assigns
    nuclei to cells and reports the cases that differ. Without one, it says
    what it cannot tell you rather than guessing.
    """
    nuclei = np.asarray(nucleus_labels)
    n_objects = int(nuclei.max())
    if cell_labels is None:
        return {
            "objects_counted": n_objects,
            "cells_counted": None,
            "method": "Object count only. No cell-boundary channel was given.",
            "what_this_number_is": (
                f"{n_objects} objects passed the size and shape filters. That "
                f"is a count of objects, not of cells: a cell with two nuclei "
                f"contributes two, debris that passed the filter contributes "
                f"one, and a cell whose nucleus was split contributes two."),
            "to_count_cells": (
                "Image a membrane or cytoplasm marker as a second channel and "
                "pass it here. Then each nucleus can be assigned to a cell and "
                "the multinucleate and unassigned cases become visible."),
            "limitations": ["Without a boundary channel there is no way to "
                            "tell a binucleate cell from two cells."],
        }

    cells = np.asarray(cell_labels)
    if cells.shape != nuclei.shape:
        raise ValueError(
            f"The nucleus labels are {nuclei.shape} and the cell labels are "
            f"{cells.shape}. They must be the same image.")
    assignment = {}
    unassigned = []
    for index in range(1, n_objects + 1):
        where = nuclei == index
        area = int(where.sum())
        if area == 0:
            continue
        overlapping = cells[where]
        inside = overlapping[overlapping > 0]
        if inside.size / area < min_overlap_fraction:
            unassigned.append(index)
            continue
        values, counts = np.unique(inside, return_counts=True)
        best = int(values[int(np.argmax(counts))])
        assignment.setdefault(best, []).append(index)

    multinucleate = {int(cell): len(items) for cell, items in assignment.items()
                     if len(items) > 1}
    empty_cells = [int(c) for c in np.unique(cells) if c > 0
                   and int(c) not in assignment]
    notes = []
    if multinucleate:
        notes.append(
            f"{len(multinucleate)} cell(s) contain more than one nucleus "
            f"({sum(multinucleate.values())} nuclei between them). Counting "
            f"nuclei would have overcounted those cells.")
    if unassigned:
        notes.append(
            f"{len(unassigned)} nucleus-shaped object(s) do not sit inside any "
            f"cell. Those are debris, dead cells, or nuclei whose cell was not "
            f"segmented -- they inflate an object count.")
    if empty_cells:
        notes.append(
            f"{len(empty_cells)} cell outline(s) contain no nucleus. Either "
            f"the nucleus was missed or the outline is not a cell.")
    if not notes:
        notes.append("Every nucleus sits in exactly one cell, so here the "
                     "object count and the cell count agree.")
    return {
        "objects_counted": n_objects,
        "cells_counted": len(assignment),
        "nuclei_per_cell": {str(k): len(v) for k, v in sorted(assignment.items())},
        "multinucleate_cells": multinucleate,
        "unassigned_objects": unassigned,
        "cells_without_a_nucleus": empty_cells,
        "difference": n_objects - len(assignment),
        "notes": notes,
        "method": ("Each nucleus is assigned to the cell it overlaps most, "
                   f"provided at least {min_overlap_fraction:.0%} of it lies "
                   f"inside a cell."),
        "limitations": [
            "Only as good as the cell boundaries. Confluent cells whose "
            "outlines merge will pool their nuclei into one 'cell'.",
            "A nucleus split in two by the watershed looks exactly like a "
            "binucleate cell from here. Check the outlines.",
            "Cell cycle is not considered: a cell in late mitosis genuinely "
            "has two nuclei and is still one cell."],
    }
