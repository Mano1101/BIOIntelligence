"""BIOINTELLIGENCE — microscopy image analysis engine (section 15).

Segmentation, counting, per-object intensity and colocalisation, built on
scikit-image. Classical algorithms only (thresholding + watershed), which are
transparent and need no GPU. Deep-learning segmentation (Cellpose, StarDist)
is not included; the UI says so.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from .lazy_import import lazy_module

# Loaded on first use: see lazy_import for why.
ndi = lazy_module("scipy.ndimage")
from skimage import color, exposure, feature, filters, measure, morphology, segmentation, util

THRESHOLD_METHODS = ["Otsu", "Li", "Yen", "Triangle", "Mean", "Local (adaptive)", "Manual"]



def _remove_small(mask, min_size):
    """remove_small_objects across scikit-image versions.

    Up to 0.25 the keyword was `min_size` and it removed objects *smaller*
    than the value. From 0.26 it is `max_size` and it removes objects smaller
    than *or equal to* the value, so the threshold shifts by one.
    """
    import inspect
    params = inspect.signature(morphology.remove_small_objects).parameters
    if "max_size" in params:
        return morphology.remove_small_objects(mask, max_size=max(0, int(min_size) - 1))
    return morphology.remove_small_objects(mask, min_size=int(min_size))


def load_image(path: str) -> np.ndarray:
    from skimage import io as skio
    img = skio.imread(path)
    return np.asarray(img)


def image_info(img: np.ndarray) -> dict:
    return {"shape": tuple(img.shape), "dtype": str(img.dtype),
            "channels": (img.shape[2] if img.ndim == 3 and img.shape[2] in (2, 3, 4) else 1),
            "min": float(np.nanmin(img)), "max": float(np.nanmax(img)),
            "mean": float(np.nanmean(img))}


def to_gray(img: np.ndarray, channel: int | None = None) -> np.ndarray:
    """Pick one channel, or convert RGB to grey. Always returns float 0–1."""
    a = np.asarray(img)
    if a.ndim == 3 and a.shape[2] in (3, 4):
        if channel is not None and channel < a.shape[2]:
            a = a[:, :, channel]
        else:
            a = color.rgb2gray(a[:, :, :3])
    elif a.ndim == 3:
        a = a[:, :, channel or 0]
    return util.img_as_float(a.astype(np.float64) if a.dtype == np.uint16 else a)


def channel_count(img: np.ndarray) -> int:
    a = np.asarray(img)
    if a.ndim == 3 and a.shape[2] in (2, 3, 4):
        return a.shape[2]
    return 1


def preprocess(gray: np.ndarray, denoise: float = 1.0, background: int = 0,
               equalise: bool = False) -> np.ndarray:
    """Gaussian denoise, rolling-ball style background removal, optional CLAHE."""
    out = gray.astype(float)
    if denoise > 0:
        out = filters.gaussian(out, sigma=denoise, preserve_range=True)
    if background > 0:
        bg = morphology.opening(out, morphology.disk(background))
        out = np.clip(out - bg, 0, None)
    if equalise:
        out = exposure.equalize_adapthist(np.clip(out, 0, 1), clip_limit=0.02)
    return out


def threshold_image(gray: np.ndarray, method: str = "Otsu", manual: float = 0.5,
                    block_size: int = 51) -> tuple[np.ndarray, float]:
    """Return (binary mask, threshold used). Local thresholding returns NaN."""
    g = np.clip(gray, 0, None)
    if method == "Otsu":
        t = filters.threshold_otsu(g)
    elif method == "Li":
        t = filters.threshold_li(g)
    elif method == "Yen":
        t = filters.threshold_yen(g)
    elif method == "Triangle":
        t = filters.threshold_triangle(g)
    elif method == "Mean":
        t = filters.threshold_mean(g)
    elif method == "Manual":
        t = float(manual)
    elif method.startswith("Local"):
        bs = block_size if block_size % 2 else block_size + 1
        local = filters.threshold_local(g, block_size=bs, method="gaussian")
        return g > local, float("nan")
    else:
        raise ValueError(f"Unknown threshold method '{method}'")
    return g > t, float(t)


def clean_mask(mask: np.ndarray, min_size: int = 50, fill_holes: bool = True,
               clear_edges: bool = False, open_radius: int = 0) -> np.ndarray:
    m = mask.astype(bool)
    if open_radius > 0:
        m = morphology.binary_opening(m, morphology.disk(open_radius))
    if fill_holes:
        m = ndi.binary_fill_holes(m)
    if min_size > 0:
        m = _remove_small(m, min_size)
    if clear_edges:
        m = segmentation.clear_border(m)
    return m


def split_touching(mask: np.ndarray, min_distance: int = 10) -> np.ndarray:
    """Watershed on the distance transform — separates touching round objects."""
    distance = ndi.distance_transform_edt(mask)
    coords = feature.peak_local_max(distance, min_distance=max(1, min_distance),
                                    labels=mask)
    markers = np.zeros(distance.shape, dtype=int)
    for i, (r, c) in enumerate(coords, start=1):
        markers[r, c] = i
    if markers.max() == 0:
        return measure.label(mask)
    return segmentation.watershed(-distance, markers, mask=mask)


def segment(gray: np.ndarray, method: str = "Otsu", manual: float = 0.5,
            min_size: int = 50, split: bool = True, min_distance: int = 10,
            fill_holes: bool = True, clear_edges: bool = False,
            open_radius: int = 0, block_size: int = 51) -> dict:
    """Full segmentation pipeline. Returns labels, mask and the threshold used."""
    mask, t = threshold_image(gray, method, manual, block_size)
    mask = clean_mask(mask, min_size, fill_holes, clear_edges, open_radius)
    labels = split_touching(mask, min_distance) if split else measure.label(mask)
    if min_size > 0:
        labels = _remove_small(labels, min_size)
        labels = measure.label(labels > 0) if labels.max() else labels
    return {"labels": labels, "mask": labels > 0, "threshold": t,
            "n_objects": int(labels.max())}


@dataclass
class ObjectTable:
    rows: list[dict] = field(default_factory=list)
    pixel_size: float = 1.0
    unit: str = "px"

    def values(self, key: str) -> np.ndarray:
        return np.array([r[key] for r in self.rows if np.isfinite(r.get(key, np.nan))])


def measure_objects(labels: np.ndarray, intensity: np.ndarray | None = None,
                    pixel_size: float = 1.0, unit: str = "px",
                    extra_channels: dict[str, np.ndarray] | None = None) -> ObjectTable:
    """Per-object shape and intensity measurements.

    pixel_size is the length of one pixel side; areas are scaled by its square.
    """
    props = ["label", "area", "perimeter", "eccentricity", "solidity",
             "major_axis_length", "minor_axis_length", "centroid", "equivalent_diameter"]
    rp = measure.regionprops_table(labels, intensity_image=intensity, properties=tuple(
        props + (["mean_intensity", "max_intensity", "min_intensity"] if intensity is not None
                 else [])))
    n = len(rp["label"])
    rows = []
    for i in range(n):
        area_px = float(rp["area"][i])
        maj = float(rp["major_axis_length"][i])
        mnr = float(rp["minor_axis_length"][i])
        row = {
            "label": int(rp["label"][i]),
            "area_px": area_px,
            "area": area_px * pixel_size ** 2,
            "perimeter": float(rp["perimeter"][i]) * pixel_size,
            "equivalent_diameter": float(rp["equivalent_diameter"][i]) * pixel_size,
            "major_axis": maj * pixel_size,
            "minor_axis": mnr * pixel_size,
            "aspect_ratio": (maj / mnr) if mnr > 0 else float("nan"),
            "eccentricity": float(rp["eccentricity"][i]),
            "solidity": float(rp["solidity"][i]),
            "circularity": _circularity(area_px, float(rp["perimeter"][i])),
            "centroid_y": float(rp["centroid-0"][i]),
            "centroid_x": float(rp["centroid-1"][i]),
        }
        if intensity is not None:
            row["mean_intensity"] = float(rp["mean_intensity"][i])
            row["max_intensity"] = float(rp["max_intensity"][i])
            row["min_intensity"] = float(rp["min_intensity"][i])
            row["integrated_intensity"] = row["mean_intensity"] * area_px
        rows.append(row)
    if extra_channels:
        for cname, cimg in extra_channels.items():
            m = measure.regionprops_table(labels, intensity_image=cimg,
                                          properties=("label", "mean_intensity"))
            for i in range(len(m["label"])):
                rows[i][f"mean_{cname}"] = float(m["mean_intensity"][i])
                rows[i][f"integrated_{cname}"] = float(m["mean_intensity"][i]) * rows[i]["area_px"]
    return ObjectTable(rows, pixel_size, unit)


def _circularity(area: float, perimeter: float) -> float:
    """4πA/P². 1.0 is a perfect circle."""
    return float(4 * np.pi * area / (perimeter ** 2)) if perimeter > 0 else float("nan")


# ----------------------------------------------------------- colocalisation
def colocalisation(a: np.ndarray, b: np.ndarray, mask: np.ndarray | None = None,
                   thr_a: float | None = None, thr_b: float | None = None) -> dict:
    """Pearson, Manders M1/M2 and overlap coefficients.

    Pearson measures covariance and is sensitive to background. Manders measures
    the fraction of each channel's signal that sits on top of the other, and
    depends entirely on the thresholds — which is why both are reported with the
    thresholds that produced them.
    """
    x = np.asarray(a, float).ravel()
    y = np.asarray(b, float).ravel()
    if x.shape != y.shape:
        raise ValueError("The two channels must be the same size.")
    if mask is not None:
        m = np.asarray(mask, bool).ravel()
        x, y = x[m], y[m]
    ok = np.isfinite(x) & np.isfinite(y)
    x, y = x[ok], y[ok]
    if x.size < 10:
        raise ValueError("Too few pixels to measure colocalisation.")
    ta = filters.threshold_otsu(x) if thr_a is None else float(thr_a)
    tb = filters.threshold_otsu(y) if thr_b is None else float(thr_b)
    xc, yc = x - x.mean(), y - y.mean()
    denom = np.sqrt((xc ** 2).sum() * (yc ** 2).sum())
    pearson = float((xc * yc).sum() / denom) if denom > 0 else float("nan")
    above_a, above_b = x > ta, y > tb
    sum_a, sum_b = x[above_a].sum(), y[above_b].sum()
    m1 = float(x[above_a & above_b].sum() / sum_a) if sum_a > 0 else float("nan")
    m2 = float(y[above_a & above_b].sum() / sum_b) if sum_b > 0 else float("nan")
    overlap = float((x * y).sum() / np.sqrt((x ** 2).sum() * (y ** 2).sum()))
    from scipy.stats import spearmanr
    try:
        spearman = float(spearmanr(x, y).statistic)
    except Exception:
        spearman = float("nan")
    return {"pearson": pearson, "spearman": spearman, "manders_m1": m1, "manders_m2": m2,
            "overlap": overlap, "threshold_a": ta, "threshold_b": tb,
            "n_pixels": int(x.size),
            "fraction_a_positive": float(above_a.mean()),
            "fraction_b_positive": float(above_b.mean()),
            "fraction_both": float((above_a & above_b).mean())}


def costes_shuffle_test(a: np.ndarray, b: np.ndarray, n_iter: int = 50,
                        block: int = 8, seed: int = 0) -> dict:
    """Is the Pearson value better than chance? Scramble one channel in blocks
    and compare. This is a block-shuffle control, not the full Costes method."""
    rng = np.random.default_rng(seed)
    x = np.asarray(a, float)
    y = np.asarray(b, float)
    real = colocalisation(x, y)["pearson"]
    h, w = y.shape
    bh, bw = max(1, h // block), max(1, w // block)
    null = []
    for _ in range(n_iter):
        blocks = [y[i:i + bh, j:j + bw] for i in range(0, h, bh) for j in range(0, w, bw)]
        rng.shuffle(blocks)
        rows, k = [], 0
        for i in range(0, h, bh):
            row = []
            for j in range(0, w, bw):
                blk = blocks[k]
                k += 1
                row.append(blk[:min(bh, h - i), :min(bw, w - j)])
            rows.append(np.hstack(row))
        shuffled = np.vstack(rows)[:h, :w]
        null.append(colocalisation(x, shuffled)["pearson"])
    null = np.array(null)
    return {"pearson": real, "null_mean": float(null.mean()), "null_sd": float(null.std()),
            "p_value": float((null >= real).mean()), "n_iter": n_iter}


def overlay_labels(gray: np.ndarray, labels: np.ndarray) -> np.ndarray:
    """Outline every object on the grey image, for display."""
    base = np.clip(gray, 0, 1) if gray.max() <= 1.001 else gray / (gray.max() or 1)
    return segmentation.mark_boundaries(base, labels, color=(0.13, 0.83, 0.93), mode="thick")


def demo_image(seed: int = 0, size: int = 512, n_cells: int = 45):
    """Synthetic two-channel field: nuclei plus a partly overlapping marker.

    Cells are placed without overlapping, so the object count is exact ground
    truth and the demo can be used to check that segmentation is working.
    Returns (nuclei, marker, n_cells_placed, n_marker_positive).
    """
    rng = np.random.default_rng(seed)
    nuc = np.zeros((size, size), float)
    marker = np.zeros((size, size), float)
    yy, xx = np.mgrid[0:size, 0:size]
    placed, positives = [], 0
    attempts = 0
    while len(placed) < n_cells and attempts < n_cells * 400:
        attempts += 1
        r = int(rng.integers(10, 18))
        cy, cx = rng.integers(r + 6, size - r - 6, 2)
        if any(np.hypot(cy - py, cx - px) < (r + pr) * 1.35 for py, px, pr in placed):
            continue
        placed.append((cy, cx, r))
        d2 = (yy - cy) ** 2 + (xx - cx) ** 2
        nuc += np.exp(-d2 / (2 * (r / 1.7) ** 2)) * rng.uniform(0.75, 1.0)
        if rng.random() < 0.45:
            positives += 1
            marker += np.exp(-d2 / (2 * (r / 2.0) ** 2)) * rng.uniform(0.6, 1.0)
    nuc = np.clip(nuc + rng.normal(0, 0.02, nuc.shape) + 0.05, 0, 1)
    marker = np.clip(marker + rng.normal(0, 0.02, marker.shape) + 0.04, 0, 1)
    return nuc, marker, len(placed), positives
