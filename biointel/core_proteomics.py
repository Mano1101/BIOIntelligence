"""Quantitative proteomics utilities for BIOINTELLIGENCE Module 06.

Supports tabular protein/peptide/PTM abundance matrices and optional mzML
acquisition-level QC. mzML spectra are not identified or quantified into
proteins here; peptide identification requires a search engine and database.
"""
from __future__ import annotations

from pathlib import Path
import csv
import numpy as np
import pandas as pd
from .lazy_import import lazy_attr, lazy_module

# Loaded on first use: see lazy_import for why.
stats = lazy_module("scipy.stats")
multipletests = lazy_attr("statsmodels.stats.multitest", "multipletests")


def read_quant_table(path: str, feature_column: str | None = None) -> tuple[pd.DataFrame, dict]:
    """Read CSV/TSV/TXT abundance tables; auto-detect MaxQuant proteinGroups."""
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(path)
    sep = "\t" if p.suffix.lower() in {".tsv", ".txt"} else ","
    df = pd.read_csv(p, sep=sep, dtype=str, keep_default_na=False)
    if df.empty:
        raise ValueError("The input table is empty.")
    # MaxQuant proteinGroups: prefer LFQ intensity columns, then intensity.
    if feature_column is None:
        candidates = [c for c in ("Protein IDs", "Majority protein IDs", "Gene names",
                                   "Proteins", "Protein", "Feature", "Sequence", "Modified sequence",
                                   "Leading razor protein") if c in df.columns]
        feature_column = candidates[0] if candidates else df.columns[0]
    if feature_column not in df.columns:
        raise ValueError(f"Feature column '{feature_column}' is not present.")
    sample_cols = [c for c in df.columns if c != feature_column and
                   (c.startswith("LFQ intensity ") or c.startswith("Intensity ") or
                    c.startswith("iBAQ ") or c.startswith("Abundance ") or
                    c.startswith("Reporter intensity ") or c.startswith("Sample") or
                    c.startswith("Intensity_") or c.startswith("LFQ_"))]
    # Generic matrices: numeric-like columns excluding annotation columns.
    if not sample_cols:
        annotation = {"Protein IDs", "Majority protein IDs", "Gene names", "Fasta headers",
                      "Peptides", "Razor + unique peptides", "Unique peptides", "Sequence",
                      "Modified sequence", "Amino acid", "Position", "Localization prob",
                      "Potential contaminant", "Reverse", "Only identified by site"}
        for c in df.columns:
            if c != feature_column and c not in annotation:
                vals = pd.to_numeric(df[c].replace({"": np.nan, "NA": np.nan, "NaN": np.nan}), errors="coerce")
                if vals.notna().sum() >= max(1, int(len(df) * 0.5)):
                    sample_cols.append(c)
    if not sample_cols:
        raise ValueError("No quantitative sample columns found. Use a wide table with one sample per column.")
    meta = {"feature_column": feature_column, "sample_columns": sample_cols,
            "rows_imported": int(len(df)), "path": str(p), "format": p.suffix.lower()}
    return df, meta


def build_abundance_matrix(df: pd.DataFrame, feature_column: str,
                           sample_columns: list[str], remove_maxquant_flags: bool = True) -> pd.DataFrame:
    """Return feature-by-sample numeric matrix; optionally remove MaxQuant decoys/contaminants."""
    if feature_column not in df.columns:
        raise ValueError("Feature identifier column is missing.")
    missing = [c for c in sample_columns if c not in df.columns]
    if missing:
        raise ValueError(f"Unknown sample columns: {', '.join(missing)}")
    work = df.copy()
    if remove_maxquant_flags:
        for flag in ("Reverse", "Potential contaminant", "Only identified by site"):
            if flag in work.columns:
                work = work[~work[flag].astype(str).str.strip().isin({"+", "True", "true", "1"})]
    features = work[feature_column].astype(str).str.strip()
    valid = features.ne("") & ~features.str.lower().isin({"nan", "none"})
    work = work.loc[valid].copy()
    work[feature_column] = features[valid]
    numeric = work[sample_columns].apply(lambda col: pd.to_numeric(
        col.replace({"": np.nan, "NA": np.nan, "NaN": np.nan, "nan": np.nan}), errors="coerce"))
    numeric.index = work[feature_column].astype(str)
    # Collapse duplicated identifiers using median, not arbitrary first-row selection.
    numeric = numeric.groupby(level=0, sort=False).median()
    return numeric


def differential_abundance(matrix: pd.DataFrame, group_a: list[str], group_b: list[str],
                            log2_transform: bool = True, pseudocount: float = 1.0,
                            min_replicates: int = 2) -> pd.DataFrame:
    """Unpaired Welch tests per feature with BH correction.

    Input is a feature-by-sample matrix of non-negative raw intensities unless
    log2_transform=False. Missing values are omitted feature-wise.
    """
    if not group_a or not group_b:
        raise ValueError("Specify sample columns for both groups.")
    if set(group_a) & set(group_b):
        raise ValueError("A sample cannot belong to both comparison groups.")
    missing = [s for s in group_a + group_b if s not in matrix.columns]
    if missing:
        raise ValueError(f"Sample columns not found: {', '.join(missing)}")
    if min_replicates < 2:
        raise ValueError("At least two valid replicates per group are required.")
    a = matrix[group_a].astype(float).to_numpy()
    b = matrix[group_b].astype(float).to_numpy()
    if log2_transform:
        finite_values = np.concatenate([a.ravel(), b.ravel()])
        finite_values = finite_values[np.isfinite(finite_values)]
        if finite_values.size == 0:
            raise ValueError("No finite quantitative values were found in the selected groups.")
        if np.min(finite_values) < 0:
            raise ValueError("Negative values detected; disable log2 transform for already transformed data.")
        if pseudocount <= 0:
            raise ValueError("Pseudocount must be greater than zero.")
        a = np.log2(a + pseudocount)
        b = np.log2(b + pseudocount)
    rows = []
    for i, feature in enumerate(matrix.index):
        av = a[i][np.isfinite(a[i])]
        bv = b[i][np.isfinite(b[i])]
        if len(av) < min_replicates or len(bv) < min_replicates:
            continue
        if np.var(av) == 0 and np.var(bv) == 0 and np.mean(av) == np.mean(bv):
            p = 1.0
        else:
            p = float(stats.ttest_ind(av, bv, equal_var=False, nan_policy="omit").pvalue)
        mean_a, mean_b = float(np.mean(av)), float(np.mean(bv))
        rows.append({"feature": str(feature), "n_group_a": len(av), "n_group_b": len(bv),
                     "mean_group_a_log2": mean_a, "mean_group_b_log2": mean_b,
                     "log2_fold_change": mean_a - mean_b, "p_value": p})
    result = pd.DataFrame(rows)
    if result.empty:
        return pd.DataFrame(columns=["feature", "n_group_a", "n_group_b", "mean_group_a_log2",
                                     "mean_group_b_log2", "log2_fold_change", "p_value", "q_value"])
    result["q_value"] = multipletests(result["p_value"].to_numpy(), method="fdr_bh")[1]
    return result.sort_values(["q_value", "p_value"], ascending=True).reset_index(drop=True)


def parse_ptm_site_table(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Recognise MaxQuant-like site tables and preserve site identifiers."""
    feature_col = next((c for c in ("Gene", "Protein", "Proteins", "Protein IDs",
                                    "Modified sequence", "Sequence", "id") if c in df.columns),
                       df.columns[0])
    # Prefer an explicit site key if present; do not merge different residues.
    site_col = next((c for c in ("Positions within proteins", "Position", "Amino acid") if c in df.columns), None)
    if site_col and site_col != feature_col:
        keys = df[feature_col].astype(str) + " | " + df[site_col].astype(str)
        df = df.copy()
        df["BIOINTELLIGENCE site key"] = keys
        feature_col = "BIOINTELLIGENCE site key"
    return df, {"feature_column": feature_col, "site_key_source": site_col}


def mzml_qc(path: str, max_spectra: int | None = None) -> dict:
    """Summarise mzML scan metadata with optional pyteomics dependency.

    This is acquisition-level QC only; it does not identify peptide sequences.
    """
    try:
        from pyteomics import mzml
    except ImportError as exc:
        raise RuntimeError("mzML QC requires optional dependency pyteomics. Install with: pip install pyteomics>=4.7") from exc
    count = 0
    ms_levels: dict[str, int] = {}
    rt, tic, mz_values, peaks = [], [], [], []
    with mzml.MzML(path) as reader:
        for spectrum in reader:
            count += 1
            level = str(spectrum.get("ms level", "unknown"))
            ms_levels[level] = ms_levels.get(level, 0) + 1
            scan_list = spectrum.get("scanList", {}).get("scan", [])
            if scan_list:
                value = scan_list[0].get("scan start time")
                if value is not None:
                    rt.append(float(value))
            tic_value = spectrum.get("total ion current")
            if tic_value is not None:
                tic.append(float(tic_value))
            mz = spectrum.get("m/z array")
            inten = spectrum.get("intensity array")
            if mz is not None and len(mz):
                mz_values.extend(np.asarray(mz, float)[::max(1, len(mz)//1000)].tolist())
                peaks.append(len(mz))
            if max_spectra and count >= max_spectra:
                break
    return {
        "file": str(path), "spectra_count": count, "ms_level_counts": ms_levels,
        "rt_min": float(np.min(rt)) if rt else None,
        "rt_max": float(np.max(rt)) if rt else None,
        "tic_median": float(np.median(tic)) if tic else None,
        "median_peaks_per_spectrum": float(np.median(peaks)) if peaks else None,
        "mz_min_sampled": float(np.min(mz_values)) if mz_values else None,
        "mz_max_sampled": float(np.max(mz_values)) if mz_values else None,
        "scope": "mzML acquisition QC only; no peptide identification or protein quantification",
    }


def export_results_csv(results: pd.DataFrame, path: str) -> None:
    results.to_csv(path, index=False)
