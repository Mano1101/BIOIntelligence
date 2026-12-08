"""Automated gel reading: find the lanes, find the bands, size them.

The chain is image -> lane positions -> band positions -> base pairs. Each step
is reported separately so a wrong answer can be traced to the step that made
it, rather than appearing as one unexplained number at the end.

Sizing is a calibration against a ladder *on the same gel*. Migration depends
on agarose percentage, voltage, buffer and run time, so a calibration from
another gel is not transferable and this module will not let you pretend it is.
"""
from __future__ import annotations

import math
import os

import numpy as np

MIN_LANE_WIDTH_PX = 6
MIN_BAND_SEPARATION_PX = 4


def _load_grey(image) -> np.ndarray:
    """A 2-D float array, bands bright, background dark."""
    if isinstance(image, np.ndarray):
        arr = image.astype(float)
    else:
        if not os.path.isfile(str(image)):
            raise FileNotFoundError(f"No image at {image}.")
        from PIL import Image
        arr = np.asarray(Image.open(str(image)).convert("L"), dtype=float)
    if arr.ndim != 2:
        arr = arr.mean(axis=2)
    # A stained gel photographed under UV has bright bands on a dark field; a
    # scanned or inverted image has the opposite. Decide from the data rather
    # than from the mean, which sits almost on the median in a gel image and
    # makes any comparison between the two a coin toss: the bands are the
    # minority, so whichever direction the rare extreme lies in is the band
    # direction.
    median = float(np.median(arr))
    if (median - float(arr.min())) > (float(arr.max()) - median):
        arr = arr.max() - arr
    return arr


def _otsu(values: np.ndarray) -> float:
    """Threshold between the two groups in a one-dimensional profile.

    A gel's column profile is bimodal -- lane or no lane -- and a threshold
    taken from the median plus a fraction of the spread lands inside whichever
    group is larger, so most lanes fall below it. Otsu's method finds the split
    that separates the two groups instead of assuming where it is.
    """
    lo, hi = float(values.min()), float(values.max())
    if hi <= lo:
        return hi
    counts, edges = np.histogram(values, bins=64, range=(lo, hi))
    centres = (edges[:-1] + edges[1:]) / 2.0
    total = counts.sum()
    if total == 0:
        return (lo + hi) / 2.0
    weight_b = np.cumsum(counts)
    weight_f = total - weight_b
    sum_all = float((counts * centres).sum())
    sum_b = np.cumsum(counts * centres)
    with np.errstate(invalid="ignore", divide="ignore"):
        mean_b = np.where(weight_b > 0, sum_b / np.maximum(weight_b, 1), 0.0)
        mean_f = np.where(weight_f > 0, (sum_all - sum_b) / np.maximum(weight_f, 1), 0.0)
        between = weight_b * weight_f * (mean_b - mean_f) ** 2
    return float(centres[int(np.argmax(between))])


def detect_lanes(image, expected: int | None = None,
                 smooth: int = 5) -> dict:
    """Find vertical lanes from the column intensity profile."""
    arr = _load_grey(image)
    profile = arr.mean(axis=0)
    profile = _smooth(profile, smooth)
    threshold = _otsu(profile)
    runs = _runs_above(profile, threshold, MIN_LANE_WIDTH_PX)
    lanes = [{"lane": i + 1, "x_start": int(a), "x_end": int(b),
              "centre_x": int((a + b) // 2), "width_px": int(b - a)}
             for i, (a, b) in enumerate(runs)]
    note = ""
    if expected and len(lanes) != expected:
        note = (f"{len(lanes)} lane(s) found but {expected} expected. Lanes that "
                f"touch are read as one and an empty lane is not seen at all; "
                f"set the lane edges by hand if this is wrong.")
    return {"lanes": lanes, "lane_count": len(lanes),
            "image_shape_px": list(arr.shape), "note": note,
            "method": "Column mean intensity split by Otsu's threshold.",
            "limitations": ["A smiling or distorted gel breaks the assumption "
                            "that a lane is a straight vertical strip."]}


def detect_bands(image, lanes=None, min_prominence: float = 3.0,
                 faint_cut: float = 0.05) -> dict:
    """Band centres in every lane, as pixel rows from the top of the image."""
    arr = _load_grey(image)
    if lanes is None:
        lanes = detect_lanes(arr)["lanes"]
    out = []
    for lane in lanes:
        strip = arr[:, lane["x_start"]:lane["x_end"] + 1]
        if strip.size == 0:
            continue
        profile = _smooth(strip.mean(axis=1), 3)
        base = float(np.median(profile))
        noise = float(np.median(np.abs(profile - base))) or 1e-9
        span = float(profile.max()) - base
        # Two tests, and a peak has to pass both. The noise test alone lets
        # ripples through on a smooth profile; the relative test alone would
        # drop every band on a lane that is genuinely faint all over.
        threshold = base + max(min_prominence * noise * 1.4826, faint_cut * span)
        peaks = _peaks(profile, threshold, MIN_BAND_SEPARATION_PX)
        bands = [{"band": i + 1, "y_px": int(p),
                  "intensity": round(float(profile[p] - base), 2),
                  "relative_intensity": 0.0}
                 for i, p in enumerate(peaks)]
        total = sum(b["intensity"] for b in bands) or 1.0
        for b in bands:
            b["relative_intensity"] = round(b["intensity"] / total, 4)
        out.append({"lane": lane["lane"], "x_range": [lane["x_start"], lane["x_end"]],
                    "bands": bands, "band_count": len(bands)})
    return {"lanes": out, "method": "Per-lane row profile; peaks above the "
                                    "median by a multiple of the robust noise "
                                    "estimate.",
            "faint_cut": faint_cut,
            "limitations": [
                f"A peak under {faint_cut:.0%} of the strongest band in its own "
                f"lane is not reported. Lower faint_cut to see faint bands, and "
                f"expect noise peaks with them.",
                "Two bands closer than a few pixels merge into one peak.",
                "Intensity is uncalibrated and saturates: a band at the top of "
                "the camera's range is not quantitative.",
                "Relative intensity is not molar. A long fragment binds more "
                "dye than a short one at the same molarity."]}


def size_from_ladder(band_rows: dict, ladder_lane: int, ladder_bp,
                     well_row_px: float | None = None) -> dict:
    """Size every band by calibrating against the ladder lane of the same gel."""
    lanes = {l["lane"]: l for l in band_rows["lanes"]}
    if ladder_lane not in lanes:
        raise ValueError(
            f"Lane {ladder_lane} is not among the lanes found "
            f"({', '.join(str(k) for k in sorted(lanes))}).")
    sizes = sorted((float(b) for b in ladder_bp), reverse=True)
    ladder_bands = sorted(lanes[ladder_lane]["bands"], key=lambda b: b["y_px"])
    if len(ladder_bands) < 3:
        raise ValueError(
            f"Only {len(ladder_bands)} band(s) were found in the ladder lane. "
            f"Calibration needs at least three.")
    if len(ladder_bands) != len(sizes):
        raise ValueError(
            f"{len(ladder_bands)} ladder band(s) were found but {len(sizes)} "
            f"size(s) were given. Fix the list, or the calibration will assign "
            f"the wrong size to every band on the gel.")
    origin = (float(well_row_px) if well_row_px is not None
              else float(min(b["y_px"] for b in ladder_bands)) - 1.0)
    xs, ys = [], []
    for band, bp in zip(ladder_bands, sizes):
        distance = band["y_px"] - origin
        if distance <= 0:
            raise ValueError(
                "A ladder band sits at or above the well row. Give the well row "
                "explicitly with well_row_px.")
        xs.append(distance)
        ys.append(math.log10(bp))
    slope, intercept, r2 = _fit(xs, ys)
    if r2 is not None and r2 < 0.98:
        quality = (f"The ladder fit is poor (R^2 = {r2:.3f}). Sizes from it are "
                   f"unreliable -- check that the band order matches the sizes "
                   f"you listed.")
    else:
        quality = f"Ladder fit R^2 = {r2:.4f}." if r2 is not None else ""
    results = []
    for lane in band_rows["lanes"]:
        rows = []
        for band in sorted(lane["bands"], key=lambda b: b["y_px"]):
            distance = band["y_px"] - origin
            bp = 10 ** (intercept + slope * distance) if distance > 0 else None
            inside = (min(xs) <= distance <= max(xs)) if distance else False
            rows.append({
                "band": band["band"], "y_px": band["y_px"],
                "migration_px": round(distance, 1),
                "estimated_bp": round(bp) if bp else None,
                "within_ladder_range": inside,
                "note": "" if inside else
                        "Outside the ladder's range, so this size is an "
                        "extrapolation and the error grows quickly."})
        results.append({"lane": lane["lane"],
                        "is_ladder": lane["lane"] == ladder_lane,
                        "bands": rows})
    return {
        "ladder_lane": ladder_lane, "ladder_sizes_bp": sizes,
        "well_row_px": origin, "slope": slope, "intercept": intercept,
        "r_squared": r2, "fit_quality": quality,
        "model": "log10(bp) = intercept + slope x migration distance",
        "lanes": results,
        "method": "Semi-log calibration against the ladder on this gel.",
        "limitations": [
            "Valid for this gel only: agarose percentage, voltage, buffer and "
            "run time all change migration.",
            "The semi-log relation bends at both ends, so sizes outside the "
            "ladder's range are extrapolations.",
            "Supercoiled, nicked and linear forms of the same plasmid run "
            "differently; a size here is the size of a linear fragment."],
    }


def read_gel(image, ladder_lane: int, ladder_bp, expected_lanes=None) -> dict:
    """The whole chain in one call: lanes, bands and sizes."""
    lane_result = detect_lanes(image, expected=expected_lanes)
    band_result = detect_bands(image, lane_result["lanes"])
    sized = size_from_ladder(band_result, ladder_lane, ladder_bp)
    return {"lane_detection": lane_result, "band_detection": band_result,
            "sizing": sized,
            "summary": _summary(lane_result, band_result, sized)}


def _summary(lane_result, band_result, sized) -> str:
    bands = sum(l["band_count"] for l in band_result["lanes"])
    return (f"{lane_result['lane_count']} lane(s), {bands} band(s). "
            f"{sized['fit_quality']}")


# ------------------------------------------------------------------ helpers
def _smooth(values: np.ndarray, window: int) -> np.ndarray:
    if window <= 1 or values.size < window:
        return values
    kernel = np.ones(window) / window
    return np.convolve(values, kernel, mode="same")


def _runs_above(profile, threshold, minimum):
    runs, start = [], None
    for i, v in enumerate(profile):
        if v >= threshold and start is None:
            start = i
        elif v < threshold and start is not None:
            if i - start >= minimum:
                runs.append((start, i - 1))
            start = None
    if start is not None and len(profile) - start >= minimum:
        runs.append((start, len(profile) - 1))
    return runs


def _peaks(profile, threshold, separation):
    candidates = [i for i in range(1, len(profile) - 1)
                  if profile[i] >= profile[i - 1] and profile[i] > profile[i + 1]
                  and profile[i] >= threshold]
    kept = []
    for i in sorted(candidates, key=lambda j: -profile[j]):
        if all(abs(i - k) >= separation for k in kept):
            kept.append(i)
    return sorted(kept)


def _fit(xs, ys):
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    denom = sum((x - mx) ** 2 for x in xs)
    if denom == 0:
        raise ValueError("All ladder bands are at the same position.")
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / denom
    intercept = my - slope * mx
    pred = [intercept + slope * x for x in xs]
    ssr = sum((y - p) ** 2 for y, p in zip(ys, pred))
    sst = sum((y - my) ** 2 for y in ys)
    return slope, intercept, (1 - ssr / sst if sst else None)
