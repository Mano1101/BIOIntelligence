"""Advanced PTM quantification and functional-context utilities.

These functions analyse user-supplied, site-resolved quantitative evidence and
curated annotation tables. They do not infer PTM occupancy from site intensity
alone or establish causal biological effects.
"""
from __future__ import annotations

from pathlib import Path
import numpy as np
import pandas as pd
from .lazy_import import lazy_attr, lazy_module

# Loaded on first use: see lazy_import for why.
fisher_exact = lazy_attr("scipy.stats", "fisher_exact")
ttest_ind = lazy_attr("scipy.stats", "ttest_ind")
multipletests = lazy_attr("statsmodels.stats.multitest", "multipletests")


REQUIRED_QUANT = {"protein_id", "position", "modification", "sample", "intensity"}


def read_site_quantification(path: str) -> pd.DataFrame:
    """Read long-format PTM site quantification CSV/TSV."""
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(path)
    sep = "\t" if p.suffix.lower() in {".tsv", ".txt"} else ","
    df = pd.read_csv(p, sep=sep)
    missing = REQUIRED_QUANT - set(df.columns)
    if missing:
        raise ValueError("Missing required columns: " + ", ".join(sorted(missing)))
    df = df.copy()
    for col in ("protein_id", "position", "modification", "sample"):
        df[col] = df[col].astype(str).str.strip()
    df["position"] = pd.to_numeric(df["position"], errors="coerce")
    df["intensity"] = pd.to_numeric(df["intensity"], errors="coerce")
    df = df.dropna(subset=["protein_id", "position", "modification", "sample", "intensity"])
    if (df["intensity"] < 0).any():
        raise ValueError("Intensity values must be non-negative.")
    df["position"] = df["position"].astype(int)
    if df.empty:
        raise ValueError("No valid PTM site observations were found.")
    df["site_id"] = (df["protein_id"] + "|" + df["position"].astype(str) +
                     "|" + df["modification"])
    return df


def differential_ptm_abundance(df: pd.DataFrame, group_a: list[str], group_b: list[str],
                               min_replicates: int = 2, log2_transform: bool = True,
                               pseudocount: float = 1.0) -> pd.DataFrame:
    """Unpaired Welch analysis for each protein-position-modification site."""
    if not group_a or not group_b or set(group_a) & set(group_b):
        raise ValueError("Provide two non-overlapping sample groups.")
    available = set(df["sample"].astype(str))
    missing = (set(group_a) | set(group_b)) - available
    if missing:
        raise ValueError("Unknown samples: " + ", ".join(sorted(missing)))
    if min_replicates < 2:
        raise ValueError("At least two valid replicates per group are required.")
    work = df[df["sample"].isin(group_a + group_b)].copy()
    if "site_id" not in work.columns:
        work["site_id"] = (work["protein_id"].astype(str) + "|" +
                           pd.to_numeric(work["position"]).astype(int).astype(str) + "|" +
                           work["modification"].astype(str))
    if log2_transform:
        if (work["intensity"] < 0).any() or pseudocount <= 0:
            raise ValueError("Log2 analysis requires non-negative intensities and positive pseudocount.")
        work["analysis_value"] = np.log2(work["intensity"] + pseudocount)
    else:
        work["analysis_value"] = work["intensity"]
    rows = []
    keys = ["site_id", "protein_id", "position", "modification"]
    for key, part in work.groupby(keys, dropna=False, sort=False):
        a = part.loc[part["sample"].isin(group_a), "analysis_value"].dropna().to_numpy(float)
        b = part.loc[part["sample"].isin(group_b), "analysis_value"].dropna().to_numpy(float)
        if len(a) < min_replicates or len(b) < min_replicates:
            continue
        p = 1.0 if np.all(a == b[0]) and np.all(b == a[0]) and a[0] == b[0] else float(
            ttest_ind(a, b, equal_var=False).pvalue)
        rows.append(dict(zip(keys, key)) | {
            "n_group_a": len(a), "n_group_b": len(b),
            "mean_group_a": float(a.mean()), "mean_group_b": float(b.mean()),
            "log2_fold_change_a_minus_b": float(a.mean() - b.mean()) if log2_transform else float(
                np.log2((a.mean() + pseudocount)/(b.mean() + pseudocount))),
            "p_value": p
        })
    out = pd.DataFrame(rows)
    if out.empty:
        return pd.DataFrame(columns=keys + ["n_group_a", "n_group_b", "mean_group_a",
            "mean_group_b", "log2_fold_change_a_minus_b", "p_value", "q_value"])
    out["q_value"] = multipletests(out["p_value"].fillna(1).to_numpy(), method="fdr_bh")[1]
    return out.sort_values(["q_value", "p_value"]).reset_index(drop=True)


def estimate_site_occupancy(df: pd.DataFrame) -> pd.DataFrame:
    """Estimate modified/(modified+unmodified) from matched measurements.

    Input columns: protein_id, position, modification, sample,
    modified_intensity, unmodified_intensity. This is an intensity-ratio
    estimate, not an absolute occupancy measurement unless response factors,
    peptide recovery and matching assumptions are justified.
    """
    required = {"protein_id", "position", "modification", "sample",
                "modified_intensity", "unmodified_intensity"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError("Occupancy requires matched modified and unmodified measurements. Missing: " +
                         ", ".join(sorted(missing)))
    out = df.copy()
    for c in ("modified_intensity", "unmodified_intensity"):
        out[c] = pd.to_numeric(out[c], errors="coerce")
    if (out[["modified_intensity", "unmodified_intensity"]].dropna() < 0).any().any():
        raise ValueError("Intensities must be non-negative.")
    denom = out["modified_intensity"] + out["unmodified_intensity"]
    out["occupancy_ratio_estimate"] = np.where(denom > 0, out["modified_intensity"] / denom, np.nan)
    out["occupancy_percent_estimate"] = out["occupancy_ratio_estimate"] * 100
    out["interpretation_note"] = "Intensity-ratio estimate; validate response-factor and peptide-matching assumptions"
    return out


def kinase_substrate_enrichment(significant_sites: pd.DataFrame, background_sites: pd.DataFrame,
                                kinase_substrates: pd.DataFrame,
                                alpha: float = 0.05) -> pd.DataFrame:
    """Fisher enrichment of observed significant sites in an imported kinase-substrate map.

    Required columns for site tables: protein_id, position.
    Required kinase map columns: kinase, substrate_protein_id, substrate_position.
    """
    for name, frame, cols in (
        ("significant sites", significant_sites, {"protein_id", "position"}),
        ("background sites", background_sites, {"protein_id", "position"}),
        ("kinase-substrate map", kinase_substrates,
         {"kinase", "substrate_protein_id", "substrate_position"})):
        missing = cols - set(frame.columns)
        if missing:
            raise ValueError(f"{name} missing columns: {', '.join(sorted(missing))}")
    sig = set(zip(significant_sites.protein_id.astype(str),
                  pd.to_numeric(significant_sites.position).astype(int)))
    bg = set(zip(background_sites.protein_id.astype(str),
                 pd.to_numeric(background_sites.position).astype(int)))
    if not sig or not bg or not sig.issubset(bg):
        raise ValueError("Significant sites must be a non-empty subset of the supplied background sites.")
    mapping = kinase_substrates.copy()
    mapping["substrate_position"] = pd.to_numeric(mapping["substrate_position"], errors="coerce")
    mapping = mapping.dropna(subset=["substrate_position"])
    mapping["substrate_position"] = mapping["substrate_position"].astype(int)
    rows = []
    for kinase, part in mapping.groupby("kinase"):
        targets = set(zip(part.substrate_protein_id.astype(str), part.substrate_position.astype(int))) & bg
        a = len(sig & targets)
        b = len(sig - targets)
        c = len(targets - sig)
        d = len(bg - (sig | targets))
        odds, p = fisher_exact([[a, b], [c, d]], alternative="greater")
        rows.append({"kinase": str(kinase), "overlap_significant_sites": a,
                     "significant_sites_tested": len(sig), "mapped_background_sites": len(targets),
                     "background_sites_tested": len(bg), "odds_ratio": float(odds),
                     "p_value": float(p)})
    result = pd.DataFrame(rows)
    if result.empty:
        return result
    result["q_value"] = multipletests(result.p_value, method="fdr_bh")[1]
    result["enriched_at_alpha"] = result.q_value < alpha
    return result.sort_values(["q_value", "p_value"]).reset_index(drop=True)


def map_sites_to_domains(sites: pd.DataFrame, domains: pd.DataFrame) -> pd.DataFrame:
    """Annotate PTM protein positions using imported protein-domain intervals."""
    required_sites = {"protein_id", "position"}
    required_domains = {"protein_id", "start", "end", "domain"}
    if required_sites - set(sites.columns):
        raise ValueError("Sites table requires protein_id and position.")
    if required_domains - set(domains.columns):
        raise ValueError("Domain table requires protein_id, start, end and domain.")
    d = domains.copy()
    for c in ("start", "end"):
        d[c] = pd.to_numeric(d[c], errors="raise").astype(int)
    if (d.start < 1).any() or (d.end < d.start).any():
        raise ValueError("Domain coordinates must be 1-based inclusive intervals.")
    s = sites.copy()
    s["position"] = pd.to_numeric(s.position, errors="raise").astype(int)
    merged = s.merge(d, on="protein_id", how="left")
    hit = merged[(merged.position >= merged.start) & (merged.position <= merged.end)]
    hit_cols = list(s.columns) + ["domain", "start", "end"]
    hit = hit[hit_cols].drop_duplicates()
    covered = set(zip(hit.protein_id.astype(str), hit.position.astype(int)))
    unmatched = s[~s.apply(lambda r: (str(r.protein_id), int(r.position)) in covered, axis=1)].copy()
    for c in ("domain", "start", "end"):
        unmatched[c] = pd.NA
    return pd.concat([hit, unmatched[hit_cols]], ignore_index=True)


def summarize_functional_context(site_results: pd.DataFrame,
                                 domain_annotations: pd.DataFrame | None = None,
                                 kinase_results: pd.DataFrame | None = None) -> pd.DataFrame:
    """Join site-level statistics to supplied domain and kinase evidence."""
    out = site_results.copy()
    if domain_annotations is not None and not domain_annotations.empty:
        cols = [c for c in ("protein_id", "position", "domain", "start", "end")
                if c in domain_annotations.columns]
        out = out.merge(domain_annotations[cols].drop_duplicates(),
                        on=[c for c in ("protein_id", "position") if c in out.columns and c in cols],
                        how="left")
    out["functional_interpretation"] = (
        "Evidence integration only; domain/kinase association does not establish causality.")
    if kinase_results is not None and not kinase_results.empty:
        out.attrs["kinase_enrichment_summary"] = kinase_results.to_dict(orient="records")
    return out
