"""Bulk RNA-seq differential testing through the optional PyDESeq2 engine."""

from __future__ import annotations

import importlib.metadata
import math
import re
from pathlib import Path


_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def run_deseq2(counts_path: str | Path, metadata_path: str | Path, design_formula: str,
               contrast_factor: str, tested_level: str, reference_level: str,
               alpha: float = 0.05, n_cpus: int = 1) -> dict:
    """Run PyDESeq2 on raw integer counts and sample metadata.

    Counts CSV: feature IDs in rows, sample IDs in columns. Metadata CSV must
    include a ``sample_id`` column and categorical columns named by the formula.
    Designs are additive categorical factors (e.g. ``~batch+condition``).
    """
    try:
        alpha = float(alpha); n_cpus = int(n_cpus)
    except (TypeError, ValueError) as exc:
        raise ValueError("Alpha and CPU count must be numeric.") from exc
    if not math.isfinite(alpha) or not 0 < alpha < 1:
        raise ValueError("Alpha must be between 0 and 1.")
    if not 1 <= n_cpus <= 64:
        raise ValueError("CPU count must be between 1 and 64.")
    formula = str(design_formula).replace(" ", "")
    if not formula.startswith("~"):
        raise ValueError("Design must start with '~', for example ~batch+condition.")
    terms = formula[1:].split("+")
    if not terms or any(not _IDENTIFIER.fullmatch(term) for term in terms):
        raise ValueError("Only additive categorical design factors are supported (e.g. ~batch+condition); interactions and transformations are not supported.")
    if len(set(terms)) != len(terms):
        raise ValueError("Each design factor may appear only once.")
    if contrast_factor not in terms:
        raise ValueError("The contrast factor must appear in the design formula.")
    if not tested_level or not reference_level or tested_level == reference_level:
        raise ValueError("Select distinct non-empty tested and reference levels.")

    try:
        import numpy as np
        import pandas as pd
        from pydeseq2.dds import DeseqDataSet
        from pydeseq2.ds import DeseqStats
    except ImportError as exc:
        raise RuntimeError("Differential-expression support is optional. Install requirements-rnaseq.txt to enable PyDESeq2.") from exc

    counts_file, metadata_file = Path(counts_path), Path(metadata_path)
    if not counts_file.is_file():
        raise FileNotFoundError(f"Count matrix does not exist: {counts_file}")
    if not metadata_file.is_file():
        raise FileNotFoundError(f"Sample metadata does not exist: {metadata_file}")
    raw = pd.read_csv(counts_file, index_col=0)
    if raw.empty or raw.shape[0] < 1 or raw.shape[1] < 4:
        raise ValueError("Count matrix needs at least one feature and four sample columns.")
    raw.index = raw.index.astype(str)
    raw.columns = raw.columns.astype(str)
    if raw.index.has_duplicates or any(not x for x in raw.index):
        raise ValueError("Feature IDs must be unique and non-empty.")
    if raw.columns.has_duplicates or any(not x for x in raw.columns):
        raise ValueError("Sample IDs in the count matrix must be unique and non-empty.")
    numeric = raw.apply(pd.to_numeric, errors="coerce")
    values = numeric.to_numpy(dtype=float)
    if not np.isfinite(values).all() or (values < 0).any() or not np.equal(values, np.floor(values)).all():
        raise ValueError("PyDESeq2 requires finite, non-negative integer raw counts; normalized values are not accepted.")
    raw = numeric.astype("int64")

    meta = pd.read_csv(metadata_file, dtype=str)
    if "sample_id" not in meta.columns:
        raise ValueError("Metadata CSV must contain a sample_id column.")
    if meta["sample_id"].isna().any() or meta["sample_id"].duplicated().any():
        raise ValueError("Metadata sample_id values must be unique and non-empty.")
    meta = meta.set_index("sample_id")
    sample_ids = list(raw.columns)
    if set(meta.index) != set(sample_ids):
        missing = sorted(set(sample_ids) - set(meta.index))
        extra = sorted(set(meta.index) - set(sample_ids))
        raise ValueError(f"Count/metadata sample IDs must match exactly. Missing metadata: {missing[:8]}; extra metadata: {extra[:8]}.")
    meta = meta.loc[sample_ids]
    for term in terms:
        if term not in meta.columns:
            raise ValueError(f"Design factor '{term}' is missing from sample metadata.")
        if meta[term].isna().any() or (meta[term].str.strip() == "").any():
            raise ValueError(f"Design factor '{term}' contains missing values.")
        meta[term] = meta[term].astype("category")
    levels = set(meta[contrast_factor].astype(str))
    if tested_level not in levels or reference_level not in levels:
        raise ValueError(f"Both contrast levels must exist in metadata. Available: {sorted(levels)}.")
    counts_by_level = meta[contrast_factor].astype(str).value_counts()
    if counts_by_level[tested_level] < 2 or counts_by_level[reference_level] < 2:
        raise ValueError("At least two biological replicate samples per contrast level are required.")
    if (raw.sum(axis=0) == 0).any():
        raise ValueError("A sample has zero total counts.")

    min_samples = min(counts_by_level[tested_level], counts_by_level[reference_level])
    keep = raw.sum(axis=1) >= 10
    filtered_count = int((~keep).sum())
    raw = raw.loc[keep]
    if raw.empty:
        raise ValueError("No features remain after the minimum total count filter (10 reads).")
    # PyDESeq2 expects samples as rows and features as columns.
    counts = raw.T
    try:
        # PyDESeq2 0.5 replaced design_factors/ref_level with a formula string.
        # Both spellings are accepted here so the module survives the upgrade.
        import inspect as _inspect
        params = _inspect.signature(DeseqDataSet.__init__).parameters
        common = dict(counts=counts, metadata=meta, refit_cooks=True,
                      n_cpus=n_cpus, quiet=True)
        if "design" in params:
            design = "~" + " + ".join(
                f"C({t}, Treatment('{reference_level}'))" if t == contrast_factor else t
                for t in terms)
            dds = DeseqDataSet(design=design, **common)
        else:
            dds = DeseqDataSet(design_factors=terms,
                               ref_level=[contrast_factor, reference_level], **common)
        dds.deseq2()
        stats = DeseqStats(dds, contrast=[contrast_factor, tested_level, reference_level],
                           alpha=alpha, cooks_filter=True, independent_filter=True,
                           quiet=True)
        stats.summary()
    except Exception as exc:
        raise RuntimeError(f"PyDESeq2 could not fit this design: {exc}") from exc
    table = stats.results_df.copy()
    table.index = table.index.astype(str)
    table = table.replace({np.nan: None})
    results = []
    for feature, row in table.iterrows():
        record = {"feature": feature}
        for source, target in (("baseMean", "base_mean"), ("log2FoldChange", "log2_fold_change"),
                               ("lfcSE", "log2_fold_change_se"), ("stat", "wald_statistic"),
                               ("pvalue", "p_value"), ("padj", "adjusted_p_value")):
            value = row.get(source)
            record[target] = float(value) if value is not None and pd.notna(value) else None
        results.append(record)
    results.sort(key=lambda row: (row["adjusted_p_value"] is None,
                                  row["adjusted_p_value"] if row["adjusted_p_value"] is not None else 1.0))
    return {"engine": "PyDESeq2", "engine_version": importlib.metadata.version("pydeseq2"),
            "reference_method": "DESeq2-style negative-binomial differential expression",
            "design_formula": formula,
            "contrast": {"factor": contrast_factor, "tested_level": tested_level,
                         "reference_level": reference_level},
            "alpha": alpha, "sample_count": len(sample_ids), "samples": sample_ids,
            "features_input": len(keep), "features_filtered_low_count": filtered_count,
            "features_tested": len(results), "minimum_replicates_per_contrast_level": int(min_samples),
            "results": results,
            "method": "PyDESeq2 negative-binomial model with size-factor normalization, dispersion estimation/shrinkage, Wald test, Cook's filtering, independent filtering, and adjusted p-values as implemented by the installed PyDESeq2 version.",
            "limitations": "PyDESeq2 is a Python reimplementation and may differ numerically/features-wise from R DESeq2. Additive categorical designs only; no interactions, continuous covariates, pairing, or custom contrast vectors in this UI. The low-count filter is a simple total-count threshold. Results require biological replication and a pre-specified, non-confounded design; statistical significance is not biological validation."}
