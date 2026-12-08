"""Neuroscience microscopy results: mask metrics and animal-level aggregation.

Measurements from images/sections are nested within animals. Group summaries
therefore use one aggregated value per animal, not image/section counts as n.
"""
from __future__ import annotations

import csv
import math
from collections import defaultdict
from pathlib import Path

REQUIRED = {"animal_id", "group", "brain_region", "section_id", "marker",
            "metric", "value", "unit"}
OPTIONAL = {"sex", "image_id", "roi_id", "image_path", "method", "threshold",
            "pixel_size", "pixel_unit", "notes"}


def load_measurements(path: str) -> dict:
    rows = []
    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames:
            raise ValueError("CSV needs a header row.")
        headers = {h.strip().lower(): h for h in reader.fieldnames if h}
        missing = REQUIRED - set(headers)
        if missing:
            raise ValueError("Missing required columns: " + ", ".join(sorted(missing)))
        for line, raw in enumerate(reader, start=2):
            row = {k: (raw.get(headers[k], "") or "").strip() for k in headers}
            for key in ("animal_id", "group", "brain_region", "section_id",
                        "marker", "metric", "unit"):
                if not row.get(key):
                    raise ValueError(f"Row {line}: {key} cannot be blank.")
            try:
                value = float(row["value"])
            except (TypeError, ValueError):
                raise ValueError(f"Row {line}: value must be numeric.")
            if not math.isfinite(value):
                raise ValueError(f"Row {line}: value must be finite.")
            row["value"] = value
            row["source_row"] = line
            rows.append(row)
    if not rows:
        raise ValueError("CSV contains no measurements.")
    # A biological animal must not silently belong to multiple groups or sexes.
    identity = {}
    for r in rows:
        old = identity.setdefault(r["animal_id"], (r["group"], r.get("sex", "")))
        if old != (r["group"], r.get("sex", "")):
            raise ValueError(f"Animal {r['animal_id']} has inconsistent group or sex metadata.")
    return {"rows": rows, "source": str(path), "n_measurements": len(rows),
            "n_animals": len(identity)}


def quantify_marker_masks(signal, roi_mask, positive_mask=None, background_mask=None,
                          pixel_size: float = 1.0, pixel_unit: str = "px") -> dict:
    """Quantify supplied ROI/positive/background masks; no marker detection is performed."""
    import numpy as np
    image = np.asarray(signal, dtype=float)
    roi = np.asarray(roi_mask, dtype=bool)
    if image.ndim != 2 or roi.shape != image.shape or not roi.any():
        raise ValueError("signal and non-empty ROI mask must be matching 2D arrays.")
    if not np.isfinite(image[roi]).all():
        raise ValueError("ROI signal contains non-finite values.")
    if not math.isfinite(float(pixel_size)) or pixel_size <= 0:
        raise ValueError("pixel_size must be positive and finite.")
    bg_mean = 0.0
    if background_mask is not None:
        bg = np.asarray(background_mask, dtype=bool)
        if bg.shape != image.shape or not bg.any():
            raise ValueError("background mask must be non-empty and match the image.")
        if np.any(bg & roi):
            raise ValueError("background and ROI masks must not overlap.")
        if not np.isfinite(image[bg]).all():
            raise ValueError("Background signal contains non-finite values.")
        bg_mean = float(image[bg].mean())
    vals = image[roi]
    out = {"roi_pixels": int(roi.sum()), "roi_area": float(roi.sum() * pixel_size**2),
           "mean_intensity": float(vals.mean()), "integrated_intensity": float(vals.sum()),
           "background_mean": bg_mean,
           "background_corrected_mean": float(vals.mean() - bg_mean),
           "pixel_size": float(pixel_size), "pixel_unit": str(pixel_unit),
           "area_unit": f"{pixel_unit}^2"}
    if positive_mask is not None:
        pos = np.asarray(positive_mask, dtype=bool)
        if pos.shape != image.shape:
            raise ValueError("positive mask must match image shape.")
        positive = pos & roi
        out.update({"positive_pixels": int(positive.sum()),
                    "positive_area": float(positive.sum() * pixel_size**2),
                    "positive_area_percent": float(100 * positive.sum() / roi.sum())})
    out["method_note"] = "Masks supplied by user; values quantify masks and do not identify marker-positive cells."
    return out


def aggregate_to_animals(dataset: dict) -> dict:
    """Average image/section rows within animal × group × region × marker × metric × unit."""
    buckets = defaultdict(list)
    for r in dataset.get("rows", []):
        key = (r["animal_id"], r["group"], r["brain_region"], r["marker"],
               r["metric"], r["unit"], r.get("sex", ""))
        buckets[key].append(float(r["value"]))
    animal_rows = []
    for key, values in sorted(buckets.items()):
        animal, group, region, marker, metric, unit, sex = key
        n = len(values)
        mean = sum(values) / n
        animal_rows.append({"animal_id": animal, "group": group, "sex": sex,
                            "brain_region": region, "marker": marker, "metric": metric,
                            "unit": unit, "animal_mean": mean,
                            "within_animal_sd": (sum((v-mean)**2 for v in values)/(n-1))**0.5 if n > 1 else 0.0,
                            "n_image_section_measurements": n})
    by = defaultdict(list)
    for r in animal_rows:
        key = (r["group"], r["brain_region"], r["marker"], r["metric"], r["unit"])
        by[key].append(r["animal_mean"])
    summaries = []
    for key, vals in sorted(by.items()):
        n = len(vals); mean = sum(vals)/n
        sd = (sum((v-mean)**2 for v in vals)/(n-1))**0.5 if n > 1 else float("nan")
        summaries.append({"group": key[0], "brain_region": key[1], "marker": key[2],
                          "metric": key[3], "unit": key[4], "n_animals": n,
                          "mean": mean, "sd": sd,
                          "sem": sd/(n**0.5) if n > 1 else float("nan")})
    return {"animal_level": animal_rows, "group_summary": summaries,
            "n_animals": len({r["animal_id"] for r in animal_rows}),
            "n_animal_metric_records": len(animal_rows),
            "replicate_unit": "animal",
            "aggregation": "arithmetic mean of image/section measurements within each animal and endpoint"}


def export_rows(path: str, rows: list[dict]) -> str:
    if not rows:
        raise ValueError("There are no rows to export.")
    fields = list(dict.fromkeys(k for row in rows for k in row))
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    return str(path)
