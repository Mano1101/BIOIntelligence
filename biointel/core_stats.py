"""BIOINTELLIGENCE — statistics engine.

Covers the quantitative work a wet-lab molecular biology project actually needs:
qPCR relative quantification, differential expression from count tables, standard
curves for ELISA / Bradford / BCA, Western blot densitometry, and sample-size
planning.

Every method states what it is. Where a published method is approximated, the
function says so in its docstring and the UI repeats it. No GUI code here, so
each function can be tested on its own.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from .lazy_import import lazy_attr, lazy_module

# Loaded on first use: see lazy_import for why.
stats = lazy_module("scipy.stats")
curve_fit = lazy_attr("scipy.optimize", "curve_fit")
multipletests = lazy_attr("statsmodels.stats.multitest", "multipletests")
TTestIndPower = lazy_attr("statsmodels.stats.power", "TTestIndPower")
FTestAnovaPower = lazy_attr("statsmodels.stats.power", "FTestAnovaPower")


# ===================================================================== helpers
def benjamini_hochberg(pvals) -> np.ndarray:
    """Benjamini-Hochberg FDR-adjusted p-values (q-values)."""
    p = np.asarray(pvals, dtype=float)
    ok = np.isfinite(p)
    out = np.full(p.shape, np.nan)
    if ok.sum():
        out[ok] = multipletests(p[ok], method="fdr_bh")[1]
    return out


def bonferroni(pvals) -> np.ndarray:
    p = np.asarray(pvals, dtype=float)
    ok = np.isfinite(p)
    out = np.full(p.shape, np.nan)
    if ok.sum():
        out[ok] = multipletests(p[ok], method="bonferroni")[1]
    return out


def cohens_d(a, b) -> float:
    """Cohen's d with the pooled standard deviation."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    a, b = a[np.isfinite(a)], b[np.isfinite(b)]
    na, nb = len(a), len(b)
    if na < 2 or nb < 2:
        return float("nan")
    sp = math.sqrt(((na - 1) * a.var(ddof=1) + (nb - 1) * b.var(ddof=1)) / (na + nb - 2))
    return float((a.mean() - b.mean()) / sp) if sp > 0 else float("nan")


def sem(x) -> float:
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    return float(x.std(ddof=1) / math.sqrt(len(x))) if len(x) > 1 else float("nan")


def ci95(x) -> tuple[float, float]:
    """95% confidence interval of the mean (t distribution)."""
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    n = len(x)
    if n < 2:
        return (float("nan"), float("nan"))
    h = stats.t.ppf(0.975, n - 1) * x.std(ddof=1) / math.sqrt(n)
    return (float(x.mean() - h), float(x.mean() + h))


# ================================================================ group testing
TEST_NAMES = ["Auto", "Unpaired t-test", "Welch's t-test", "Paired t-test",
              "Mann-Whitney U", "Wilcoxon signed-rank", "One-way ANOVA", "Kruskal-Wallis"]


def normality(x) -> tuple[float, str]:
    """Shapiro-Wilk. Returns (p, verdict). Needs n >= 3."""
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    if len(x) < 3:
        return (float("nan"), "too few values to test")
    if np.allclose(x, x[0]):
        return (float("nan"), "all values identical")
    try:
        p = float(stats.shapiro(x).pvalue)
    except Exception:
        return (float("nan"), "could not test")
    return (p, "consistent with normal" if p >= 0.05 else "not normal (p < 0.05)")


def choose_test(groups: list[list[float]], paired: bool = False) -> str:
    """Pick a test the way a careful analyst would: normality and variance first."""
    clean = [np.asarray(g, float)[np.isfinite(g)] for g in groups]
    clean = [g for g in clean if len(g) > 0]
    if len(clean) < 2:
        return "Unpaired t-test"
    small = any(len(g) < 3 for g in clean)
    normal = all(len(g) >= 3 and normality(g)[0] >= 0.05 for g in clean)
    if len(clean) > 2:
        return "One-way ANOVA" if (normal and not small) else "Kruskal-Wallis"
    if paired:
        return "Paired t-test" if (normal and not small) else "Wilcoxon signed-rank"
    if not normal or small:
        return "Mann-Whitney U"
    # equal variances?
    try:
        lev = stats.levene(*clean).pvalue
    except Exception:
        lev = 1.0
    return "Unpaired t-test" if lev >= 0.05 else "Welch's t-test"


def compare_groups(groups: list[list[float]], labels: list[str] | None = None,
                   test: str = "Auto", paired: bool = False) -> dict:
    """Compare two or more groups. Returns statistic, p, effect size and the
    reason the test was chosen."""
    clean = [np.asarray(g, float)[np.isfinite(np.asarray(g, float))] for g in groups]
    labels = labels or [f"Group {i + 1}" for i in range(len(clean))]
    chosen = choose_test(clean, paired) if test == "Auto" else test
    stat = p = float("nan")
    note = ""
    try:
        if chosen == "Unpaired t-test":
            stat, p = stats.ttest_ind(clean[0], clean[1], equal_var=True)
        elif chosen == "Welch's t-test":
            stat, p = stats.ttest_ind(clean[0], clean[1], equal_var=False)
        elif chosen == "Paired t-test":
            n = min(len(clean[0]), len(clean[1]))
            stat, p = stats.ttest_rel(clean[0][:n], clean[1][:n])
            if len(clean[0]) != len(clean[1]):
                note = "Paired test used the first n matching values of each group."
        elif chosen == "Mann-Whitney U":
            stat, p = stats.mannwhitneyu(clean[0], clean[1], alternative="two-sided")
        elif chosen == "Wilcoxon signed-rank":
            n = min(len(clean[0]), len(clean[1]))
            stat, p = stats.wilcoxon(clean[0][:n], clean[1][:n])
        elif chosen == "One-way ANOVA":
            stat, p = stats.f_oneway(*clean)
        elif chosen == "Kruskal-Wallis":
            stat, p = stats.kruskal(*clean)
    except Exception as e:
        note = f"Test failed: {e}"
    summary = [{"label": lab, "n": int(len(g)), "mean": float(g.mean()) if len(g) else float("nan"),
                "sd": float(g.std(ddof=1)) if len(g) > 1 else float("nan"),
                "sem": sem(g), "ci95": ci95(g),
                "median": float(np.median(g)) if len(g) else float("nan"),
                "normality_p": normality(g)[0]}
               for lab, g in zip(labels, clean)]
    out = {"test": chosen, "statistic": float(stat), "p": float(p), "groups": summary,
           "note": note, "stars": p_stars(p)}
    if len(clean) == 2:
        out["cohens_d"] = cohens_d(clean[0], clean[1])
        a, b = clean[0].mean(), clean[1].mean()
        out["fold_change"] = float(b / a) if a else float("nan")
    return out


def p_stars(p: float) -> str:
    if not np.isfinite(p):
        return ""
    return "****" if p < 1e-4 else "***" if p < 1e-3 else "**" if p < 0.01 else \
           "*" if p < 0.05 else "ns"


def posthoc_pairwise(groups: list[list[float]], labels: list[str],
                     parametric: bool = True) -> list[dict]:
    """All pairwise comparisons with Benjamini-Hochberg correction.

    Note: this is pairwise testing with FDR control, not Tukey HSD or Dunn's test.
    """
    clean = [np.asarray(g, float)[np.isfinite(np.asarray(g, float))] for g in groups]
    pairs, raw = [], []
    for i in range(len(clean)):
        for j in range(i + 1, len(clean)):
            try:
                if parametric:
                    st, p = stats.ttest_ind(clean[i], clean[j], equal_var=False)
                else:
                    st, p = stats.mannwhitneyu(clean[i], clean[j], alternative="two-sided")
            except Exception:
                st, p = float("nan"), float("nan")
            pairs.append({"a": labels[i], "b": labels[j], "statistic": float(st),
                          "p": float(p), "cohens_d": cohens_d(clean[i], clean[j])})
            raw.append(p)
    q = benjamini_hochberg(raw)
    for d, qq in zip(pairs, q):
        d["q"] = float(qq)
        d["stars"] = p_stars(qq)
    return pairs


# ======================================================================= qPCR
@dataclass
class QpcrResult:
    gene: str
    groups: list[str]
    dct: dict[str, list[float]] = field(default_factory=dict)      # per group
    ddct: dict[str, float] = field(default_factory=dict)
    fold: dict[str, float] = field(default_factory=dict)
    fold_ci: dict[str, tuple[float, float]] = field(default_factory=dict)
    stats: dict = field(default_factory=dict)
    efficiency: float = 2.0
    control: str = ""


def delta_delta_ct(target: dict[str, list[float]], reference: dict[str, list[float]],
                   control_group: str, efficiency: float = 2.0,
                   test: str = "Auto") -> QpcrResult:
    """Livak (2^-ddCt) relative quantification.

    target / reference: {group name: [Ct values, one per biological replicate]}
    The two dicts must share group names and replicate order, because dCt is
    computed replicate by replicate (Ct_target - Ct_reference).

    efficiency: 2.0 is the ideal doubling. Pass a measured amplification factor
    (e.g. 1.95 for 95% efficiency) to use the Pfaffl-style E^-ddCt instead.

    Statistics are run on dCt values, not on fold changes, because fold changes
    are not normally distributed.
    """
    groups = [g for g in target if g in reference]
    if control_group not in groups:
        raise ValueError(f"Control group '{control_group}' is not in the data.")
    res = QpcrResult(gene="", groups=groups, efficiency=efficiency, control=control_group)
    for g in groups:
        t = np.asarray(target[g], float)
        r = np.asarray(reference[g], float)
        n = min(len(t), len(r))
        if n == 0:
            continue
        res.dct[g] = list(t[:n] - r[:n])
    if control_group not in res.dct or not res.dct[control_group]:
        raise ValueError("The control group has no usable Ct values.")
    ctrl_mean = float(np.nanmean(res.dct[control_group]))
    for g in groups:
        d = np.asarray(res.dct.get(g, []), float)
        if d.size == 0:
            continue
        dd = float(np.nanmean(d)) - ctrl_mean
        res.ddct[g] = dd
        res.fold[g] = float(efficiency ** (-dd))
        lo, hi = ci95(d)
        if np.isfinite(lo):
            # CI on dCt, then transformed — high dCt means low expression, so flip
            res.fold_ci[g] = (float(efficiency ** (-(hi - ctrl_mean))),
                              float(efficiency ** (-(lo - ctrl_mean))))
    others = [g for g in groups if g != control_group and res.dct.get(g)]
    if others:
        labels = [control_group] + others
        res.stats = compare_groups([res.dct[g] for g in labels], labels, test=test)
        if len(labels) > 2:
            res.stats["posthoc"] = posthoc_pairwise(
                [res.dct[g] for g in labels], labels,
                parametric=res.stats["test"] in ("One-way ANOVA",))
    return res


def qpcr_efficiency(dilutions: list[float], cts: list[float]) -> dict:
    """Standard-curve efficiency from a dilution series.

    Fits Ct against log10(template amount). E = 10^(-1/slope); percent
    efficiency = (E - 1) * 100. A slope of -3.32 is 100%.
    """
    x = np.log10(np.asarray(dilutions, float))
    y = np.asarray(cts, float)
    ok = np.isfinite(x) & np.isfinite(y)
    if ok.sum() < 3:
        raise ValueError("Need at least 3 dilution points.")
    lr = stats.linregress(x[ok], y[ok])
    E = 10 ** (-1 / lr.slope)
    return {"slope": float(lr.slope), "intercept": float(lr.intercept),
            "r2": float(lr.rvalue ** 2), "efficiency": float(E),
            "efficiency_percent": float((E - 1) * 100),
            "verdict": ("good (90–110%)" if 90 <= (E - 1) * 100 <= 110
                        else "outside the usual 90–110% range")}


# ============================================== differential expression (counts)
def cpm(counts: np.ndarray) -> np.ndarray:
    """Counts per million, per column (sample)."""
    lib = counts.sum(axis=0)
    lib[lib == 0] = 1
    return counts / lib * 1e6


def median_of_ratios(counts: np.ndarray) -> np.ndarray:
    """DESeq2-style size factors (Anders & Huber median-of-ratios).

    Genes with a zero in any sample are excluded from the reference, as in DESeq2.
    """
    c = np.asarray(counts, float)
    with np.errstate(divide="ignore", invalid="ignore"):
        logc = np.log(c)
        logc[~np.isfinite(logc)] = np.nan
        ref = np.nanmean(np.where(np.isfinite(logc), logc, np.nan), axis=1)
    usable = np.all(c > 0, axis=1) & np.isfinite(ref)
    if usable.sum() == 0:
        return np.ones(c.shape[1])
    ratios = logc[usable] - ref[usable][:, None]
    sf = np.exp(np.median(ratios, axis=0))
    sf[~np.isfinite(sf) | (sf <= 0)] = 1.0
    return sf


def normalise_counts(counts: np.ndarray, method: str = "Median of ratios") -> np.ndarray:
    c = np.asarray(counts, float)
    if method == "CPM":
        return cpm(c)
    if method == "Median of ratios":
        return c / median_of_ratios(c)[None, :]
    if method == "None":
        return c
    raise ValueError(f"Unknown normalisation '{method}'")


@dataclass
class DEResult:
    genes: list[str]
    log2fc: np.ndarray
    pvals: np.ndarray
    qvals: np.ndarray
    base_mean: np.ndarray
    mean_a: np.ndarray
    mean_b: np.ndarray
    test: str
    normalisation: str
    group_a: str
    group_b: str
    n_a: int
    n_b: int

    def table(self, fc_cut: float = 1.0, q_cut: float = 0.05) -> list[dict]:
        rows = []
        for i, g in enumerate(self.genes):
            fc = self.log2fc[i]
            q = self.qvals[i]
            sig = np.isfinite(q) and q < q_cut and abs(fc) >= fc_cut
            rows.append({
                "gene": g, "base_mean": float(self.base_mean[i]),
                "mean_a": float(self.mean_a[i]), "mean_b": float(self.mean_b[i]),
                "log2fc": float(fc), "fold_change": float(2 ** fc) if np.isfinite(fc) else np.nan,
                "p": float(self.pvals[i]), "q": float(q),
                "direction": "up" if fc > 0 else "down" if fc < 0 else "—",
                "significant": bool(sig),
            })
        rows.sort(key=lambda r: (np.inf if not np.isfinite(r["q"]) else r["q"], -abs(r["log2fc"])))
        return rows


def differential_expression(counts: np.ndarray, genes: list[str],
                            group_labels: list[str], group_a: str, group_b: str,
                            normalisation: str = "Median of ratios",
                            test: str = "Welch's t-test",
                            min_count: int = 10) -> DEResult:
    """Differential expression between two groups of samples.

    IMPORTANT: this is a normalisation + per-gene test + Benjamini-Hochberg
    pipeline on log2 values. It is NOT DESeq2 or edgeR: those fit a negative
    binomial model with shrunken, empirical-Bayes dispersion estimates, which
    gives better power at small replicate numbers. For a publication, run
    DESeq2 or edgeR. Use this for a quick look, for teaching, and for ranking.
    """
    c = np.asarray(counts, float)
    labels = np.asarray(group_labels)
    ia = np.where(labels == group_a)[0]
    ib = np.where(labels == group_b)[0]
    if len(ia) < 2 or len(ib) < 2:
        raise ValueError(f"Need at least 2 samples per group "
                         f"(got {len(ia)} for '{group_a}', {len(ib)} for '{group_b}').")
    keep = c.sum(axis=1) >= min_count
    if keep.sum() == 0:
        raise ValueError(f"No gene reaches the minimum total count of {min_count}.")
    c = c[keep]
    kept_genes = [g for g, k in zip(genes, keep) if k]

    norm = normalise_counts(c, normalisation)
    log = np.log2(norm + 1.0)
    la, lb = log[:, ia], log[:, ib]
    mean_a, mean_b = la.mean(axis=1), lb.mean(axis=1)
    log2fc = mean_b - mean_a

    p = np.full(len(kept_genes), np.nan)
    for i in range(len(kept_genes)):
        x, y = la[i], lb[i]
        if np.allclose(x, x[0]) and np.allclose(y, y[0]) and np.allclose(x[0], y[0]):
            p[i] = 1.0
            continue
        try:
            if test == "Mann-Whitney U":
                p[i] = stats.mannwhitneyu(x, y, alternative="two-sided").pvalue
            elif test == "Unpaired t-test":
                p[i] = stats.ttest_ind(x, y, equal_var=True).pvalue
            else:
                p[i] = stats.ttest_ind(x, y, equal_var=False).pvalue
        except Exception:
            p[i] = np.nan
    q = benjamini_hochberg(p)
    return DEResult(kept_genes, log2fc, p, q, norm.mean(axis=1), 2 ** mean_a - 1,
                    2 ** mean_b - 1, test, normalisation, group_a, group_b,
                    len(ia), len(ib))


def pca(matrix: np.ndarray, n_components: int = 2) -> dict:
    """PCA of samples (columns), on log2 values, centred per gene.

    Uses SVD directly, which is numerically the same as sklearn's PCA.
    """
    x = np.asarray(matrix, float)
    x = np.log2(x + 1.0)
    x = x[np.isfinite(x).all(axis=1)]
    if x.shape[0] < 2 or x.shape[1] < 2:
        raise ValueError("Need at least 2 genes and 2 samples for PCA.")
    xc = x - x.mean(axis=1, keepdims=True)      # centre each gene
    u, s, vt = np.linalg.svd(xc.T, full_matrices=False)
    scores = u * s
    var = (s ** 2) / max(1, (xc.shape[1] - 1))
    total = var.sum() or 1.0
    k = min(n_components, scores.shape[1])
    return {"scores": scores[:, :k], "explained": (var / total * 100)[:k],
            "n_genes": int(x.shape[0])}


def top_variable_genes(matrix: np.ndarray, genes: list[str], n: int = 50):
    """Most variable genes on the log2 scale — the usual choice for a heatmap."""
    x = np.log2(np.asarray(matrix, float) + 1.0)
    v = x.var(axis=1)
    idx = np.argsort(v)[::-1][:min(n, len(genes))]
    return idx, [genes[i] for i in idx]


def zscore_rows(matrix: np.ndarray) -> np.ndarray:
    x = np.log2(np.asarray(matrix, float) + 1.0)
    mu = x.mean(axis=1, keepdims=True)
    sd = x.std(axis=1, keepdims=True)
    sd[sd == 0] = 1.0
    return (x - mu) / sd


# ================================================================ standard curves
def linear_curve(x, a, b):
    return a * x + b


def four_pl(x, bottom, top, ec50, hill):
    """4-parameter logistic — the standard ELISA curve."""
    return bottom + (top - bottom) / (1.0 + (x / ec50) ** (-hill))


def fit_standard_curve(conc: list[float], signal: list[float],
                       model: str = "4PL") -> dict:
    """Fit a standard curve and report R^2.

    model: '4PL' (ELISA), 'Linear' (Bradford/BCA in the linear range),
    'Quadratic' (BCA over a wide range), 'Semi-log' (linear in log10 concentration).
    """
    x = np.asarray(conc, float)
    y = np.asarray(signal, float)
    ok = np.isfinite(x) & np.isfinite(y)
    x, y = x[ok], y[ok]
    if len(x) < 3:
        raise ValueError("Need at least 3 standard points.")
    out = {"model": model, "n_points": int(len(x)), "x": x.tolist(), "y": y.tolist()}

    if model == "Linear":
        lr = stats.linregress(x, y)
        out.update(params={"slope": lr.slope, "intercept": lr.intercept},
                   r2=float(lr.rvalue ** 2),
                   equation=f"y = {lr.slope:.5g}·x + {lr.intercept:.5g}")
        out["predict"] = lambda xx: lr.slope * np.asarray(xx, float) + lr.intercept
        out["inverse"] = lambda yy: (np.asarray(yy, float) - lr.intercept) / lr.slope \
            if lr.slope else np.full(np.shape(yy), np.nan)
    elif model == "Semi-log":
        pos = x > 0
        lr = stats.linregress(np.log10(x[pos]), y[pos])
        out.update(params={"slope": lr.slope, "intercept": lr.intercept},
                   r2=float(lr.rvalue ** 2),
                   equation=f"y = {lr.slope:.5g}·log10(x) + {lr.intercept:.5g}")
        out["predict"] = lambda xx: lr.slope * np.log10(np.asarray(xx, float)) + lr.intercept
        out["inverse"] = lambda yy: 10 ** ((np.asarray(yy, float) - lr.intercept) / lr.slope) \
            if lr.slope else np.full(np.shape(yy), np.nan)
    elif model == "Quadratic":
        cf = np.polyfit(x, y, 2)
        pred = np.polyval(cf, x)
        out.update(params={"a": cf[0], "b": cf[1], "c": cf[2]}, r2=_r2(y, pred),
                   equation=f"y = {cf[0]:.5g}·x² + {cf[1]:.5g}·x + {cf[2]:.5g}")
        out["predict"] = lambda xx: np.polyval(cf, np.asarray(xx, float))
        out["inverse"] = lambda yy: _invert_quadratic(cf, yy, x.min(), x.max())
    elif model == "4PL":
        pos = x > 0
        if pos.sum() < 4:
            raise ValueError("4PL needs at least 4 standards with concentration > 0.")
        p0 = [float(y.min()), float(y.max()), float(np.median(x[pos])), 1.0]
        try:
            popt, _ = curve_fit(four_pl, x[pos], y[pos], p0=p0, maxfev=20000)
        except Exception as e:
            raise ValueError(f"The 4PL fit did not converge ({e}). Try Semi-log or Linear.")
        bottom, top, ec50, hill = popt
        pred = four_pl(x[pos], *popt)
        out.update(params={"bottom": bottom, "top": top, "ec50": ec50, "hill": hill},
                   r2=_r2(y[pos], pred),
                   equation=(f"y = {bottom:.4g} + ({top:.4g} − {bottom:.4g}) / "
                             f"(1 + (x/{ec50:.4g})^−{hill:.4g})"))
        out["predict"] = lambda xx: four_pl(np.asarray(xx, float), *popt)

        def inv(yy):
            yy = np.asarray(yy, float)
            with np.errstate(divide="ignore", invalid="ignore"):
                frac = (top - bottom) / (yy - bottom) - 1.0
                res = ec50 * frac ** (-1.0 / hill)
            res = np.where(np.isfinite(res), res, np.nan)
            return res
        out["inverse"] = inv
    else:
        raise ValueError(f"Unknown curve model '{model}'")
    out["x_range"] = (float(x.min()), float(x.max()))
    return out


def _r2(y, pred) -> float:
    y, pred = np.asarray(y, float), np.asarray(pred, float)
    ss_res = float(((y - pred) ** 2).sum())
    ss_tot = float(((y - y.mean()) ** 2).sum())
    return 1.0 - ss_res / ss_tot if ss_tot else float("nan")


def _invert_quadratic(cf, yy, xmin, xmax):
    a, b, c = cf
    yy = np.atleast_1d(np.asarray(yy, float))
    out = np.full(yy.shape, np.nan)
    for i, y in enumerate(yy):
        roots = np.roots([a, b, c - y])
        real = [float(r.real) for r in roots if abs(r.imag) < 1e-9]
        inside = [r for r in real if xmin - abs(xmin) * 0.5 - 1e-9 <= r <= xmax * 1.5 + 1e-9]
        if inside:
            out[i] = min(inside, key=lambda r: abs(r - (xmin + xmax) / 2))
        elif real:
            out[i] = real[0]
    return out


def interpolate_unknowns(fit: dict, signals: list[float], dilution: float = 1.0) -> list[dict]:
    """Read unknown concentrations off a fitted curve, flagging extrapolation."""
    inv = fit["inverse"]
    lo, hi = fit["x_range"]
    vals = np.atleast_1d(inv(np.asarray(signals, float)))
    out = []
    for s, v in zip(signals, vals):
        flag = ""
        if not np.isfinite(v):
            flag = "outside the curve — cannot be read"
        elif v < lo:
            flag = "below the lowest standard (extrapolated)"
        elif v > hi:
            flag = "above the highest standard (extrapolated)"
        out.append({"signal": float(s), "concentration": float(v) if np.isfinite(v) else float("nan"),
                    "final_concentration": float(v * dilution) if np.isfinite(v) else float("nan"),
                    "flag": flag})
    return out


# ============================================================ Western densitometry
def western_normalise(target: dict[str, list[float]], loading: dict[str, list[float]],
                      control_group: str) -> dict:
    """Normalise target band intensity to a loading control, then to the control group.

    target / loading: {group: [band intensities, one per lane]}. Subtract background
    before entering values; this function does not do image analysis.
    """
    groups = [g for g in target if g in loading]
    if control_group not in groups:
        raise ValueError(f"Control group '{control_group}' is not in the data.")
    ratios = {}
    for g in groups:
        t = np.asarray(target[g], float)
        l = np.asarray(loading[g], float)
        n = min(len(t), len(l))
        with np.errstate(divide="ignore", invalid="ignore"):
            r = t[:n] / l[:n]
        ratios[g] = list(np.where(np.isfinite(r), r, np.nan))
    ctrl = np.nanmean(ratios[control_group]) if ratios.get(control_group) else np.nan
    if not np.isfinite(ctrl) or ctrl == 0:
        raise ValueError("The control group's normalised value is zero or missing.")
    rel = {g: list(np.asarray(v, float) / ctrl) for g, v in ratios.items()}
    labels = [control_group] + [g for g in groups if g != control_group]
    st = compare_groups([rel[g] for g in labels], labels) if len(labels) > 1 else {}
    if len(labels) > 2 and st:
        st["posthoc"] = posthoc_pairwise([rel[g] for g in labels], labels,
                                         parametric=st.get("test") == "One-way ANOVA")
    return {"ratios": ratios, "relative": rel, "control": control_group,
            "groups": labels, "stats": st}


# ============================================================== design of experiments
def sample_size_ttest(effect_size: float, power: float = 0.8, alpha: float = 0.05,
                      ratio: float = 1.0) -> float:
    """Samples needed PER GROUP for a two-sample t-test."""
    return float(TTestIndPower().solve_power(effect_size=effect_size, power=power,
                                             alpha=alpha, ratio=ratio))


def power_ttest(effect_size: float, n: int, alpha: float = 0.05, ratio: float = 1.0) -> float:
    return float(TTestIndPower().solve_power(effect_size=effect_size, nobs1=n,
                                             alpha=alpha, ratio=ratio))


def sample_size_anova(effect_size_f: float, k_groups: int, power: float = 0.8,
                      alpha: float = 0.05) -> float:
    """Samples per group for one-way ANOVA. effect_size_f is Cohen's f
    (0.10 small, 0.25 medium, 0.40 large)."""
    return float(FTestAnovaPower().solve_power(effect_size=effect_size_f, k_groups=k_groups,
                                               power=power, alpha=alpha))


def effect_from_means(mean1: float, mean2: float, sd: float) -> float:
    """Cohen's d from an expected difference and a pilot SD."""
    return float(abs(mean2 - mean1) / sd) if sd else float("nan")


def power_curve(effect_size: float, alpha: float = 0.05, n_max: int = 60):
    ns = list(range(2, n_max + 1))
    return ns, [power_ttest(effect_size, n, alpha) for n in ns]


def animal_numbers(per_group: int, groups: int, attrition_percent: float = 10.0) -> dict:
    """Total animals including an attrition allowance — for an ethics application."""
    per = math.ceil(per_group * (1 + attrition_percent / 100.0))
    return {"per_group": per, "groups": groups, "total": per * groups,
            "attrition_percent": attrition_percent}
