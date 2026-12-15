"""BIOINTELLIGENCE — multi-omics integration engine (section 10).

Join two or more measurement tables on shared sample IDs, then look for
structure across them: cross-omics correlation, joint PCA, sample clustering
and feature-pair ranking.

These are correlation and ordination methods. They describe how layers vary
together; they do not establish that one causes the other.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from .lazy_import import lazy_attr, lazy_module

# Loaded on first use: see lazy_import for why.
stats = lazy_module("scipy.stats")
multipletests = lazy_attr("statsmodels.stats.multitest", "multipletests")


@dataclass
class OmicsLayer:
    name: str                       # "Transcriptomics", "Proteomics", ...
    features: list[str]             # row labels (genes, proteins, metabolites)
    samples: list[str]              # column labels
    data: np.ndarray                # shape (n_features, n_samples)

    @property
    def shape(self):
        return self.data.shape

    def frame(self) -> pd.DataFrame:
        return pd.DataFrame(self.data, index=self.features, columns=self.samples)


def layer_from_frame(name: str, df: pd.DataFrame, feature_col: str,
                     sample_cols: list[str]) -> OmicsLayer:
    feats = df[feature_col].astype(str).tolist()
    mat = df[sample_cols].apply(pd.to_numeric, errors="coerce").to_numpy(float)
    return OmicsLayer(name, feats, list(sample_cols), mat)


def common_samples(layers: list[OmicsLayer]) -> list[str]:
    if not layers:
        return []
    common = set(layers[0].samples)
    for l in layers[1:]:
        common &= set(l.samples)
    return [s for s in layers[0].samples if s in common]


def align(layers: list[OmicsLayer], samples: list[str] | None = None) -> list[OmicsLayer]:
    """Cut every layer down to the same samples, in the same order."""
    samples = samples or common_samples(layers)
    if len(samples) < 3:
        raise ValueError(f"Only {len(samples)} sample names are shared by all layers. "
                         "Integration needs at least 3 — check that the column headers match.")
    out = []
    for l in layers:
        idx = [l.samples.index(s) for s in samples]
        out.append(OmicsLayer(l.name, l.features, list(samples), l.data[:, idx]))
    return out


# ------------------------------------------------------------- preparation
def log_transform(mat: np.ndarray, pseudocount: float = 1.0) -> np.ndarray:
    m = np.asarray(mat, float)
    if np.nanmin(m) < 0:
        return m                       # already log-like; leave it alone
    return np.log2(m + pseudocount)


def zscore(mat: np.ndarray) -> np.ndarray:
    m = np.asarray(mat, float)
    mu = np.nanmean(m, axis=1, keepdims=True)
    sd = np.nanstd(m, axis=1, keepdims=True)
    sd[sd == 0] = 1.0
    return (m - mu) / sd


def most_variable(layer: OmicsLayer, n: int = 500) -> OmicsLayer:
    v = np.nanvar(layer.data, axis=1)
    keep = np.argsort(v)[::-1][:min(n, len(layer.features))]
    keep = np.sort(keep)
    return OmicsLayer(layer.name, [layer.features[i] for i in keep],
                      layer.samples, layer.data[keep])


def drop_constant(layer: OmicsLayer) -> OmicsLayer:
    v = np.nanstd(layer.data, axis=1)
    keep = np.where(np.isfinite(v) & (v > 0))[0]
    return OmicsLayer(layer.name, [layer.features[i] for i in keep],
                      layer.samples, layer.data[keep])


# ------------------------------------------------------------- correlation
def cross_correlation(a: OmicsLayer, b: OmicsLayer, method: str = "pearson",
                      max_features: int = 300) -> dict:
    """Correlate every feature of layer A with every feature of layer B.

    Both layers must already share samples. Returns the matrix plus a ranked
    list of pairs with Benjamini-Hochberg FDR across all pairs tested.
    """
    if a.samples != b.samples:
        raise ValueError("Align the layers on shared samples first.")
    A = most_variable(drop_constant(a), max_features)
    B = most_variable(drop_constant(b), max_features)
    x = zscore(A.data)
    y = zscore(B.data)
    n = x.shape[1]
    if n < 3:
        raise ValueError("Need at least 3 shared samples.")
    if method == "spearman":
        x = np.apply_along_axis(stats.rankdata, 1, x)
        y = np.apply_along_axis(stats.rankdata, 1, y)
        x, y = zscore(x), zscore(y)
    corr = (x @ y.T) / (n - 1)
    corr = np.clip(corr, -1.0, 1.0)
    # t statistic for a correlation coefficient
    with np.errstate(divide="ignore", invalid="ignore"):
        t = corr * np.sqrt((n - 2) / np.maximum(1e-12, 1 - corr ** 2))
    p = 2 * stats.t.sf(np.abs(t), n - 2)
    flat_p = p.ravel()
    ok = np.isfinite(flat_p)
    q = np.full(flat_p.shape, np.nan)
    if ok.sum():
        q[ok] = multipletests(flat_p[ok], method="fdr_bh")[1]
    q = q.reshape(p.shape)
    pairs = []
    for i in range(corr.shape[0]):
        for j in range(corr.shape[1]):
            if np.isfinite(corr[i, j]):
                pairs.append({"feature_a": A.features[i], "feature_b": B.features[j],
                              "r": float(corr[i, j]), "p": float(p[i, j]),
                              "q": float(q[i, j])})
    pairs.sort(key=lambda d: abs(d["r"]), reverse=True)
    return {"matrix": corr, "p": p, "q": q, "features_a": A.features,
            "features_b": B.features, "pairs": pairs, "n_samples": n,
            "method": method, "layer_a": a.name, "layer_b": b.name}


def matched_feature_correlation(a: OmicsLayer, b: OmicsLayer,
                                method: str = "pearson") -> list[dict]:
    """Correlate features that share a name between two layers — the usual
    gene-versus-protein comparison."""
    if a.samples != b.samples:
        raise ValueError("Align the layers on shared samples first.")
    bidx = {f.upper(): i for i, f in enumerate(b.features)}
    rows = []
    for i, f in enumerate(a.features):
        j = bidx.get(f.upper())
        if j is None:
            continue
        x, y = a.data[i], b.data[j]
        ok = np.isfinite(x) & np.isfinite(y)
        if ok.sum() < 3 or np.std(x[ok]) == 0 or np.std(y[ok]) == 0:
            continue
        if method == "spearman":
            r, p = stats.spearmanr(x[ok], y[ok])
        else:
            r, p = stats.pearsonr(x[ok], y[ok])
        rows.append({"feature": f, "r": float(r), "p": float(p), "n": int(ok.sum())})
    if rows:
        q = multipletests([r["p"] for r in rows], method="fdr_bh")[1]
        for r, qq in zip(rows, q):
            r["q"] = float(qq)
    rows.sort(key=lambda d: abs(d["r"]), reverse=True)
    return rows


# -------------------------------------------------------------- joint PCA
def joint_pca(layers: list[OmicsLayer], n_components: int = 3,
              max_features: int = 500, scale_layers: bool = True) -> dict:
    """PCA on the layers stacked together.

    Each layer is z-scored per feature so units cancel. With scale_layers on,
    each layer is then divided by the square root of its feature count, so a
    20,000-gene layer does not drown a 50-metabolite layer.
    """
    layers = align(layers)
    blocks, origin = [], []
    for l in layers:
        sub = most_variable(drop_constant(l), max_features)
        if sub.data.shape[0] == 0:
            continue
        z = zscore(sub.data)
        z = np.nan_to_num(z, nan=0.0)
        if scale_layers:
            z = z / np.sqrt(z.shape[0])
        blocks.append(z)
        origin += [l.name] * z.shape[0]
    if not blocks:
        raise ValueError("No usable features in any layer.")
    X = np.vstack(blocks)                       # features × samples
    Xc = X - X.mean(axis=1, keepdims=True)
    u, s, vt = np.linalg.svd(Xc.T, full_matrices=False)
    scores = u * s
    var = (s ** 2) / max(1, Xc.shape[1] - 1)
    total = var.sum() or 1.0
    k = min(n_components, scores.shape[1])
    loadings = vt[:k].T                          # features × components
    return {"scores": scores[:, :k], "explained": (var / total * 100)[:k],
            "samples": layers[0].samples, "loadings": loadings,
            "feature_layer": origin, "n_features": X.shape[0],
            "layers": [l.name for l in layers]}


def top_loadings(pca: dict, layers: list[OmicsLayer], component: int = 0,
                 n: int = 15, max_features: int = 500) -> list[dict]:
    """Which features drive a component, with the layer each came from."""
    names = []
    for l in align(layers):
        sub = most_variable(drop_constant(l), max_features)
        names += [(l.name, f) for f in sub.features]
    load = pca["loadings"][:, component]
    order = np.argsort(np.abs(load))[::-1][:n]
    return [{"layer": names[i][0], "feature": names[i][1], "loading": float(load[i])}
            for i in order if i < len(names)]


# -------------------------------------------------------------- clustering
def sample_distance(layers: list[OmicsLayer], metric: str = "correlation",
                    max_features: int = 500) -> tuple[np.ndarray, list[str]]:
    layers = align(layers)
    blocks = []
    for l in layers:
        sub = most_variable(drop_constant(l), max_features)
        blocks.append(np.nan_to_num(zscore(sub.data), nan=0.0) / np.sqrt(max(1, sub.data.shape[0])))
    X = np.vstack(blocks).T                      # samples × features
    from scipy.spatial.distance import pdist, squareform
    d = squareform(pdist(X, metric=metric))
    return d, layers[0].samples


def cluster_samples(layers: list[OmicsLayer], n_clusters: int = 2,
                    metric: str = "correlation", method: str = "average",
                    max_features: int = 500) -> dict:
    d, samples = sample_distance(layers, metric, max_features)
    from scipy.cluster.hierarchy import linkage, fcluster, dendrogram
    from scipy.spatial.distance import squareform
    Z = linkage(squareform(d, checks=False), method=method)
    labels = fcluster(Z, t=max(1, min(n_clusters, len(samples))), criterion="maxclust")
    dend = dendrogram(Z, labels=samples, no_plot=True)
    return {"linkage": Z, "labels": list(map(int, labels)), "samples": samples,
            "distance": d, "order": dend["ivl"], "dendrogram": dend}


def biomarker_candidates(layers: list[OmicsLayer], group_labels: list[str],
                         group_a: str, group_b: str, max_features: int = 2000) -> list[dict]:
    """Features that separate two sample groups, across all layers, with FDR.

    This is a screen, not a validated biomarker: any hit needs an independent
    cohort before it means anything.
    """
    layers = align(layers)
    samples = layers[0].samples
    if len(group_labels) != len(samples):
        raise ValueError(f"{len(group_labels)} group labels for {len(samples)} shared samples.")
    ga = [i for i, g in enumerate(group_labels) if g == group_a]
    gb = [i for i, g in enumerate(group_labels) if g == group_b]
    if len(ga) < 2 or len(gb) < 2:
        raise ValueError("Each group needs at least 2 samples.")
    rows = []
    for l in layers:
        sub = drop_constant(l)
        data = sub.data[:max_features]
        feats = sub.features[:max_features]
        for i, f in enumerate(feats):
            x, y = data[i, ga], data[i, gb]
            x, y = x[np.isfinite(x)], y[np.isfinite(y)]
            if len(x) < 2 or len(y) < 2:
                continue
            try:
                t, p = stats.ttest_ind(x, y, equal_var=False)
            except Exception:
                continue
            if not np.isfinite(p):
                continue
            pooled = np.sqrt((x.var(ddof=1) + y.var(ddof=1)) / 2)
            rows.append({"layer": l.name, "feature": f, "mean_a": float(x.mean()),
                         "mean_b": float(y.mean()), "difference": float(y.mean() - x.mean()),
                         "cohens_d": float((y.mean() - x.mean()) / pooled) if pooled else np.nan,
                         "p": float(p)})
    if rows:
        q = multipletests([r["p"] for r in rows], method="fdr_bh")[1]
        for r, qq in zip(rows, q):
            r["q"] = float(qq)
    rows.sort(key=lambda d: d["p"])
    return rows


def demo_layers(seed: int = 0, n_samples: int = 12) -> list[OmicsLayer]:
    """Two linked layers: proteins partly follow their genes, with noise."""
    rng = np.random.default_rng(seed)
    samples = [f"S{i + 1}" for i in range(n_samples)]
    groups = np.array([0] * (n_samples // 2) + [1] * (n_samples - n_samples // 2))
    genes = [f"GENE{i}" for i in range(1, 121)]
    rna = rng.normal(8, 1.2, (len(genes), n_samples))
    for i in range(10):                       # 10 genes respond to the group
        rna[i] += groups * 2.5
    prots = genes[:60]
    prot = np.vstack([rna[i] * 0.8 + rng.normal(0, 0.6, n_samples) + 2 for i in range(60)])
    return [OmicsLayer("Transcriptomics", genes, samples, rna),
            OmicsLayer("Proteomics", prots, samples, prot)], list(map(str, groups))
