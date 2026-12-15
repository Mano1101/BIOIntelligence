"""Core calculations for molecular assay data. No image processing is performed."""
from __future__ import annotations
import math
import numpy as np
from .lazy_import import lazy_attr, lazy_module

# Loaded on first use: see lazy_import for why.
curve_fit = lazy_attr("scipy.optimize", "curve_fit")
stats = lazy_module("scipy.stats")


def qpcr_delta_delta_ct(rows, reference_gene: str, control_group: str):
    """Rows: dicts with sample_id, group, gene, ct; technical replicates are averaged."""
    required = {"sample_id", "group", "gene", "ct"}
    if not rows:
        raise ValueError("No qPCR observations supplied.")
    if not required.issubset(rows[0]):
        raise ValueError(f"Rows must contain: {', '.join(sorted(required))}")
    vals = {}
    for r in rows:
        sid, grp, gene = str(r["sample_id"]).strip(), str(r["group"]).strip(), str(r["gene"]).strip()
        ct = float(r["ct"])
        if not sid or not grp or not gene or not math.isfinite(ct) or ct < 0:
            raise ValueError("Sample, group, gene and a finite non-negative Ct are required.")
        vals.setdefault((sid, grp, gene), []).append(ct)
    means = {k: float(np.mean(v)) for k, v in vals.items()}
    samples = sorted({(k[0], k[1]) for k in means})
    genes = sorted({k[2] for k in means})
    if reference_gene not in genes:
        raise ValueError(f"Reference gene '{reference_gene}' is missing.")
    target_genes = [g for g in genes if g != reference_gene]
    if not target_genes:
        raise ValueError("At least one target gene besides the reference is required.")
    ref_ct = {}
    for sid, grp in samples:
        key = (sid, grp, reference_gene)
        if key not in means:
            raise ValueError(f"Missing reference Ct for sample {sid}.")
        ref_ct[(sid, grp)] = means[key]
    control_values = {}
    for gene in target_genes:
        dcts = []
        for sid, grp in samples:
            if grp == control_group and (sid, grp, gene) in means:
                dcts.append(means[(sid, grp, gene)] - ref_ct[(sid, grp)])
        if not dcts:
            raise ValueError(f"No control samples for target gene '{gene}'.")
        control_values[gene] = float(np.mean(dcts))
    output = []
    for sid, grp in samples:
        for gene in target_genes:
            key = (sid, grp, gene)
            if key not in means:
                continue
            dct = means[key] - ref_ct[(sid, grp)]
            ddct = dct - control_values[gene]
            output.append({"sample_id": sid, "group": grp, "gene": gene,
                           "target_mean_ct": means[key], "reference_mean_ct": ref_ct[(sid, grp)],
                           "delta_ct": dct, "delta_delta_ct": ddct,
                           "fold_change": float(2.0 ** (-ddct))})
    return output


def enzyme_kinetics(substrate, rate):
    """Fit Michaelis-Menten model to initial-rate data; returns Km and Vmax."""
    x, y = np.asarray(substrate, float), np.asarray(rate, float)
    ok = np.isfinite(x) & np.isfinite(y)
    x, y = x[ok], y[ok]
    if len(x) < 4 or np.any(x < 0) or np.any(y < 0) or len(np.unique(x)) < 4:
        raise ValueError("Provide at least four distinct non-negative substrate concentrations and rates.")
    def mm(s, vmax, km): return vmax * s / (km + s)
    p0 = [max(float(y.max()), 1e-9), max(float(np.median(x[x > 0])) if np.any(x > 0) else 1.0, 1e-9)]
    popt, pcov = curve_fit(mm, x, y, p0=p0, bounds=(0, np.inf), maxfev=30000)
    pred = mm(x, *popt)
    ss_res = float(np.sum((y-pred)**2)); ss_tot = float(np.sum((y-y.mean())**2))
    return {"vmax": float(popt[0]), "km": float(popt[1]),
            "r2": float(1-ss_res/ss_tot) if ss_tot else float("nan"),
            "substrate": x.tolist(), "rate": y.tolist(),
            "predicted": pred.tolist(), "model": "Michaelis-Menten"}


def dose_response(concentration, response, direction="increasing"):
    """Four-parameter logistic fit; concentration must be positive."""
    x, y = np.asarray(concentration, float), np.asarray(response, float)
    ok = np.isfinite(x) & np.isfinite(y) & (x > 0)
    x, y = x[ok], y[ok]
    if len(x) < 5 or len(np.unique(x)) < 5:
        raise ValueError("Provide at least five distinct positive concentrations.")
    if direction not in ("increasing", "decreasing"):
        raise ValueError("Direction must be increasing or decreasing.")
    def f(c, bottom, top, ec50, hill):
        return bottom + (top-bottom)/(1+(ec50/c)**hill)
    p0 = [float(y.min()), float(y.max()), float(np.median(x)), 1.0]
    if direction == "decreasing":
        p0 = [float(y.min()), float(y.max()), float(np.median(x)), -1.0]
    bounds = ([-np.inf, -np.inf, np.finfo(float).tiny, -10],
              [np.inf, np.inf, np.inf, 10])
    popt, _ = curve_fit(f, x, y, p0=p0, bounds=bounds, maxfev=30000)
    pred = f(x, *popt)
    ss_res = float(np.sum((y-pred)**2)); ss_tot = float(np.sum((y-y.mean())**2))
    return {"bottom": float(popt[0]), "top": float(popt[1]),
            "ec50": float(popt[2]), "hill_slope": float(popt[3]),
            "r2": float(1-ss_res/ss_tot) if ss_tot else float("nan"),
            "concentration": x.tolist(), "response": y.tolist(),
            "predicted": pred.tolist(), "direction": direction,
            "note": "EC50 is the fitted midpoint; IC50 interpretation depends on assay design and response definition."}


def specific_activity(rate_umol_min, protein_mg):
    rate, protein = float(rate_umol_min), float(protein_mg)
    if not math.isfinite(rate) or not math.isfinite(protein) or rate < 0 or protein <= 0:
        raise ValueError("Rate must be non-negative and protein mass must be positive.")
    return rate / protein
