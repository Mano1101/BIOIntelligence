"""BIOINTELLIGENCE — flow cytometry engine (section 16).

FCS reading through FlowKit; transforms, compensation, gating and population
statistics implemented here on plain arrays so the gate maths is explicit and
testable.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np


# ------------------------------------------------------------------ loading
@dataclass
class FlowSample:
    name: str
    channels: list[str]          # detector names (PnN)
    markers: list[str]           # marker names (PnS), may be blank
    data: np.ndarray             # raw events, shape (n_events, n_channels)
    path: str = ""
    meta: dict = field(default_factory=dict)

    @property
    def n_events(self) -> int:
        return int(self.data.shape[0])

    def label(self, i: int) -> str:
        m = self.markers[i] if i < len(self.markers) else ""
        return f"{self.channels[i]} ({m})" if m else self.channels[i]

    def labels(self) -> list[str]:
        return [self.label(i) for i in range(len(self.channels))]

    def index(self, channel: str) -> int:
        if channel in self.channels:
            return self.channels.index(channel)
        for i, lab in enumerate(self.labels()):
            if lab == channel:
                return i
        raise ValueError(f"Channel '{channel}' not found in {self.name}.")

    def column(self, channel: str) -> np.ndarray:
        return self.data[:, self.index(channel)]


def load_fcs(path: str) -> FlowSample:
    import flowkit as fk
    s = fk.Sample(path)
    df = s.as_dataframe(source="raw")
    data = np.asarray(df.values, dtype=float)
    pnn = list(s.pnn_labels)
    pns = list(s.pns_labels) if s.pns_labels else [""] * len(pnn)
    meta = {}
    for k in ("$CYT", "$DATE", "$BTIM", "$TOT", "$PAR", "$OP", "$SRC", "tube name"):
        v = (s.metadata or {}).get(k.lower().lstrip("$")) or (s.metadata or {}).get(k)
        if v:
            meta[k.lstrip("$")] = str(v)
    import os
    return FlowSample(name=os.path.basename(path), channels=pnn, markers=pns,
                      data=data, path=path, meta=meta)


def sample_from_array(name: str, data: np.ndarray, channels: list[str],
                      markers: list[str] | None = None) -> FlowSample:
    return FlowSample(name=name, channels=list(channels),
                      markers=list(markers or [""] * len(channels)),
                      data=np.asarray(data, float))


# --------------------------------------------------------------- transforms
TRANSFORMS = ["linear", "log10", "asinh", "logicle", "hyperlog"]


def transform(x: np.ndarray, kind: str = "asinh", cofactor: float = 150.0,
              t: float = 262144.0, m: float = 4.5, w: float = 0.5, a: float = 0.0) -> np.ndarray:
    """Scale fluorescence for display.

    linear   — unchanged
    log10    — log of positive values; non-positive become NaN
    asinh    — arcsinh(x / cofactor); handles negatives, the usual CyTOF choice
    logicle  — the standard biexponential display scale (via FlowKit)
    hyperlog — alternative biexponential (via FlowKit)
    """
    x = np.asarray(x, float)
    if kind == "linear":
        return x
    if kind == "log10":
        out = np.full(x.shape, np.nan)
        pos = x > 0
        out[pos] = np.log10(x[pos])
        return out
    if kind == "asinh":
        return np.arcsinh(x / max(cofactor, 1e-9))
    if kind in ("logicle", "hyperlog"):
        import flowkit as fk
        cls = (fk.transforms.LogicleTransform if kind == "logicle"
               else fk.transforms.HyperlogTransform)
        try:
            xf = cls(param_t=t, param_w=w, param_m=m, param_a=a)
        except TypeError:
            xf = cls("x", param_t=t, param_w=w, param_m=m, param_a=a)
        flat = x.reshape(-1, 1)
        return np.asarray(xf.apply(flat)).reshape(x.shape)
    raise ValueError(f"Unknown transform '{kind}'")


def suggest_cofactor(x: np.ndarray) -> float:
    """A usable asinh cofactor: a fraction of the positive spread."""
    x = np.asarray(x, float)
    pos = x[np.isfinite(x) & (x > 0)]
    if pos.size < 10:
        return 150.0
    return float(max(5.0, np.percentile(pos, 50) / 5.0))


# -------------------------------------------------------------- compensation
def apply_compensation(data: np.ndarray, spillover: np.ndarray) -> np.ndarray:
    """Undo spectral spillover: compensated = raw @ inv(spillover).

    `spillover` is the square matrix for the fluorescence channels, rows =
    source, columns = detector, with 1.0 on the diagonal.
    """
    s = np.asarray(spillover, float)
    if s.ndim != 2 or s.shape[0] != s.shape[1]:
        raise ValueError("The spillover matrix must be square.")
    if data.shape[1] != s.shape[0]:
        raise ValueError(f"Spillover is {s.shape[0]}×{s.shape[0]} but "
                         f"{data.shape[1]} channels were given.")
    try:
        inv = np.linalg.inv(s)
    except np.linalg.LinAlgError:
        raise ValueError("The spillover matrix cannot be inverted — check it for "
                         "duplicated or empty rows.")
    return np.asarray(data, float) @ inv


def parse_spillover(text: str, n: int) -> np.ndarray:
    rows = []
    for line in (text or "").strip().splitlines():
        vals = [float(v) for v in line.replace(",", " ").split() if v.strip()]
        if vals:
            rows.append(vals)
    m = np.array(rows, float)
    if m.shape != (n, n):
        raise ValueError(f"Expected a {n}×{n} matrix, got {m.shape[0]}×"
                         f"{m.shape[1] if m.ndim > 1 else 0}.")
    return m


# -------------------------------------------------------------------- gates
@dataclass
class Gate:
    name: str
    kind: str                       # rectangle | polygon | threshold | quadrant
    x_channel: str
    y_channel: str = ""
    bounds: tuple = ()              # rectangle: (xmin, xmax, ymin, ymax)
    vertices: list = field(default_factory=list)   # polygon: [(x, y), ...]
    threshold: float = 0.0
    above: bool = True
    parent: str = ""
    scale: str = "transformed"      # "linear" for scatter gates, "transformed" otherwise

    def mask(self, xs: np.ndarray, ys: np.ndarray | None = None) -> np.ndarray:
        if self.kind == "rectangle":
            xmin, xmax, ymin, ymax = self.bounds
            m = (xs >= xmin) & (xs <= xmax)
            if ys is not None:
                m &= (ys >= ymin) & (ys <= ymax)
            return m
        if self.kind == "threshold":
            return (xs >= self.threshold) if self.above else (xs < self.threshold)
        if self.kind == "polygon":
            from matplotlib.path import Path
            if ys is None or len(self.vertices) < 3:
                raise ValueError("A polygon gate needs two channels and at least 3 points.")
            pts = np.column_stack([xs, ys])
            return Path(np.asarray(self.vertices, float)).contains_points(pts)
        raise ValueError(f"Unknown gate kind '{self.kind}'")


@dataclass
class Population:
    name: str
    mask: np.ndarray
    parent: str = ""

    @property
    def count(self) -> int:
        return int(self.mask.sum())


def apply_gates(sample: FlowSample, gates: list[Gate], xform: str = "asinh",
                cofactor: float = 150.0, data: np.ndarray | None = None) -> dict[str, Population]:
    """Apply gates in order; a gate with a parent is evaluated inside that parent."""
    src = sample.data if data is None else data
    n = src.shape[0]
    pops: dict[str, Population] = {"All events": Population("All events", np.ones(n, bool))}
    for g in gates:
        kind = "linear" if g.scale == "linear" else xform
        xs = transform(src[:, sample.index(g.x_channel)], kind, cofactor)
        ys = None
        if g.y_channel:
            ys = transform(src[:, sample.index(g.y_channel)], kind, cofactor)
        m = g.mask(xs, ys)
        parent = g.parent or "All events"
        if parent in pops:
            m = m & pops[parent].mask
        pops[g.name] = Population(g.name, m, parent)
    return pops


def population_stats(sample: FlowSample, pops: dict[str, Population],
                     channels: list[str] | None = None, xform: str = "asinh",
                     cofactor: float = 150.0, data: np.ndarray | None = None) -> list[dict]:
    """Counts, percentages and per-channel medians for every population."""
    src = sample.data if data is None else data
    total = src.shape[0] or 1
    channels = channels or sample.channels
    rows = []
    for name, p in pops.items():
        parent_n = pops[p.parent].count if p.parent and p.parent in pops else total
        row = {"population": name, "parent": p.parent or "—", "count": p.count,
               "percent_of_total": 100.0 * p.count / total,
               "percent_of_parent": (100.0 * p.count / parent_n) if parent_n > 0
                                    else float("nan")}
        for ch in channels:
            v = src[p.mask, sample.index(ch)]
            v = v[np.isfinite(v)]
            if v.size:
                row[f"median_{ch}"] = float(np.median(v))
                row[f"mean_{ch}"] = float(v.mean())
                row[f"rcv_{ch}"] = _robust_cv(v)
                tv = transform(v, xform, cofactor)
                tv = tv[np.isfinite(tv)]
                row[f"medianx_{ch}"] = float(np.median(tv)) if tv.size else float("nan")
            else:
                for pre in ("median_", "mean_", "rcv_", "medianx_"):
                    row[pre + ch] = float("nan")
        rows.append(row)
    return rows


def _robust_cv(v: np.ndarray) -> float:
    """Robust CV (%) from the median and the median absolute deviation."""
    med = np.median(v)
    if med == 0:
        return float("nan")
    mad = np.median(np.abs(v - med))
    return float(100.0 * 1.4826 * mad / abs(med))


def auto_threshold(values: np.ndarray, method: str = "otsu") -> float:
    """Pick a positive/negative split automatically.

    otsu     — maximise between-class variance (needs two clear peaks)
    valley   — the lowest point of the histogram between the two largest peaks
    quantile — the 99th percentile, useful as an 'unstained' style cut
    """
    v = np.asarray(values, float)
    v = v[np.isfinite(v)]
    if v.size < 20:
        raise ValueError("Too few events to pick a threshold.")
    if method == "quantile":
        return float(np.percentile(v, 99))
    hist, edges = np.histogram(v, bins=256)
    centres = (edges[:-1] + edges[1:]) / 2
    if method == "otsu":
        from skimage.filters import threshold_otsu
        return float(threshold_otsu(v))
    if method == "valley":
        order = np.argsort(hist)[::-1]
        peaks = []
        for i in order:
            if all(abs(i - p) > 15 for p in peaks):
                peaks.append(i)
            if len(peaks) == 2:
                break
        if len(peaks) < 2:
            raise ValueError("Could not find two peaks — set the threshold by hand.")
        lo, hi = sorted(peaks)
        return float(centres[lo + int(np.argmin(hist[lo:hi]))])
    raise ValueError(f"Unknown method '{method}'")


def density_2d(xs: np.ndarray, ys: np.ndarray, bins: int = 220):
    """2D histogram for a density plot, with empty bins masked out."""
    ok = np.isfinite(xs) & np.isfinite(ys)
    h, xe, ye = np.histogram2d(xs[ok], ys[ok], bins=bins)
    return np.ma.masked_where(h.T == 0, h.T), xe, ye


def demo_sample(seed: int = 0, n: int = 9000) -> FlowSample:
    """A synthetic 4-channel sample: cells plus debris, with a positive subset."""
    rng = np.random.default_rng(seed)
    cells = np.column_stack([rng.normal(60000, 9000, n), rng.normal(45000, 8000, n)])
    debris = np.column_stack([rng.normal(12000, 4000, n // 3), rng.normal(9000, 3000, n // 3)])
    scatter = np.vstack([cells, debris])
    k = scatter.shape[0]
    npos = int(n * 0.3)
    fitc = np.concatenate([rng.lognormal(5.8, 0.6, n - npos), rng.lognormal(9.6, 0.4, npos),
                           rng.lognormal(5.4, 0.7, k - n)])
    pe = np.concatenate([rng.lognormal(6.2, 0.9, n), rng.lognormal(5.6, 0.8, k - n)])
    data = np.column_stack([scatter[:, 0], scatter[:, 1], fitc[:k], pe[:k]])
    idx = rng.permutation(k)
    return sample_from_array("synthetic_demo.fcs", data[idx],
                             ["FSC-A", "SSC-A", "FITC-A", "PE-A"],
                             ["", "", "CD4", "CD8"])
