"""Histology-specific quantitative measurements for BIOINTELLIGENCE v0.40.0.

These functions quantify user-defined ROIs and masks. They do not identify
biological markers or assign histopathological diagnoses.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np
from skimage import filters, morphology, measure


def sha256_file(path: str | Path, chunk_size: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(chunk_size), b""):
            h.update(block)
    return h.hexdigest()


def _validate_image(image):
    a = np.asarray(image, dtype=float)
    if a.ndim != 2 or not a.size or not np.isfinite(a).all():
        raise ValueError("Expected a non-empty 2D image with finite values.")
    return a


def fluorescence_roi_metrics(image, roi_mask, background_mask=None, pixel_size=1.0, unit="px"):
    """Background-corrected fluorescence metrics within a user-defined ROI."""
    a = _validate_image(image)
    roi = np.asarray(roi_mask, dtype=bool)
    if roi.shape != a.shape or not roi.any():
        raise ValueError("ROI mask must match the image and contain pixels.")
    if not np.isfinite(pixel_size) or pixel_size <= 0:
        raise ValueError("pixel_size must be positive and finite.")
    bg = np.asarray(background_mask, dtype=bool) if background_mask is not None else ~roi
    if bg.shape != a.shape:
        raise ValueError("Background mask must match the image.")
    bg_values = a[bg]
    if bg_values.size == 0:
        raise ValueError("Background mask contains no pixels.")
    background = float(np.median(bg_values))
    values = a[roi]
    corrected = np.clip(values - background, 0, None)
    area_px = int(roi.sum())
    mean_raw = float(values.mean())
    mean_corrected = float(corrected.mean())
    return {
        "roi_area_px": area_px, "roi_area": area_px * pixel_size ** 2,
        "mean_intensity_raw": mean_raw, "background_median": background,
        "mean_intensity_corrected": mean_corrected,
        "integrated_density_corrected": float(corrected.sum()),
        "max_intensity_raw": float(values.max()), "pixel_size": float(pixel_size),
        "unit": unit,
    }


def stain_area_metrics(image, roi_mask, method="Otsu", manual_threshold=None,
                       positive_bright=True, pixel_size=1.0, unit="px"):
    """Threshold-based stain-positive area fraction inside a user ROI.

    For dark chromogens on a bright background, set positive_bright=False.
    Thresholds must be reviewed against controls and representative images.
    """
    a = _validate_image(image)
    roi = np.asarray(roi_mask, dtype=bool)
    if roi.shape != a.shape or not roi.any():
        raise ValueError("ROI mask must match the image and contain pixels.")
    if pixel_size <= 0 or not np.isfinite(pixel_size):
        raise ValueError("pixel_size must be positive and finite.")
    vals = a[roi]
    if method == "Otsu":
        threshold = float(filters.threshold_otsu(vals))
    elif method == "Li":
        threshold = float(filters.threshold_li(vals))
    elif method == "Yen":
        threshold = float(filters.threshold_yen(vals))
    elif method == "Manual":
        if manual_threshold is None or not np.isfinite(manual_threshold):
            raise ValueError("A finite manual_threshold is required.")
        threshold = float(manual_threshold)
    else:
        raise ValueError("method must be Otsu, Li, Yen, or Manual")
    positive = (a > threshold) if positive_bright else (a < threshold)
    positive &= roi
    n_roi = int(roi.sum())
    n_pos = int(positive.sum())
    return {"threshold_method": method, "threshold": threshold,
            "positive_pixels": n_pos, "roi_pixels": n_roi,
            "positive_area_fraction": n_pos / n_roi,
            "positive_area_percent": 100.0 * n_pos / n_roi,
            "positive_area": n_pos * pixel_size ** 2,
            "roi_area": n_roi * pixel_size ** 2, "pixel_size": float(pixel_size),
            "unit": unit, "positive_bright": bool(positive_bright)}


def sholl_intersections(binary_trace, center_yx, radii, pixel_size=1.0):
    """Count skeleton crossings of concentric annuli around a traced soma centre.

    Input must be a binary neuronal trace/mask. This function does not detect
    neurons or trace dendrites. Counts are based on skeleton pixels crossing
    each radial ring and should be visually validated.
    """
    mask = np.asarray(binary_trace, dtype=bool)
    if mask.ndim != 2 or not mask.any():
        raise ValueError("binary_trace must be a non-empty 2D mask")
    if len(center_yx) != 2:
        raise ValueError("center_yx must be (y, x)")
    cy, cx = map(float, center_yx)
    if not (0 <= cy < mask.shape[0] and 0 <= cx < mask.shape[1]):
        raise ValueError("Soma centre is outside the image")
    rr = np.asarray(list(radii), dtype=float)
    if rr.size == 0 or not np.isfinite(rr).all() or (rr <= 0).any() or np.any(np.diff(rr) <= 0):
        raise ValueError("radii must be positive, finite and strictly increasing")
    if pixel_size <= 0 or not np.isfinite(pixel_size):
        raise ValueError("pixel_size must be positive and finite")
    skel = morphology.skeletonize(mask)
    yy, xx = np.indices(mask.shape)
    dist = np.sqrt((yy - cy) ** 2 + (xx - cx) ** 2)
    rows = []
    # Count connected skeleton fragments within a one-pixel-thick radial band.
    for radius in rr:
        ring = (dist >= radius - 0.5) & (dist < radius + 0.5)
        crossing = skel & ring
        labels = measure.label(crossing, connectivity=2)
        rows.append({"radius_px": float(radius), "radius": float(radius * pixel_size),
                     "intersections": int(labels.max())})
    return {"center_y": cy, "center_x": cx, "pixel_size": float(pixel_size),
            "unit": "px" if pixel_size == 1 else "calibrated", "points": rows,
            "method": "skeleton ring-component count; validate against traced overlay"}


def aggregate_animal_measurements(rows, animal_key="animal_id", value_keys=None):
    """Summarise section/image measurements within animal; animal remains the unit."""
    if not rows:
        return []
    value_keys = value_keys or [k for k, v in rows[0].items()
                                if isinstance(v, (int, float)) and k != animal_key]
    grouped = {}
    for row in rows:
        animal = str(row.get(animal_key, "")).strip()
        if not animal:
            raise ValueError(f"Every row requires a non-empty {animal_key}")
        grouped.setdefault(animal, []).append(row)
    out = []
    for animal, items in sorted(grouped.items()):
        result = {animal_key: animal, "n_sections": len(items)}
        for key in value_keys:
            vals = np.asarray([r.get(key, np.nan) for r in items], dtype=float)
            vals = vals[np.isfinite(vals)]
            if vals.size:
                result[f"{key}_mean"] = float(vals.mean())
                result[f"{key}_sd"] = float(vals.std(ddof=1)) if vals.size > 1 else 0.0
        out.append(result)
    return out
