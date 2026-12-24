"""Transparent multi-omics integration at gene/protein feature level.

Inputs are pre-analysed feature-level tables. This module harmonises identifiers,
summarises effect directions across layers and reports missing/discordant evidence.
It does not infer causality or reanalyse raw sequencing/mass-spectrometry data.
"""
from __future__ import annotations
import csv, io, math
from collections import defaultdict, Counter

LAYERS=("genomics","transcriptomics","proteomics","ptm")
REQUIRED=("feature_id","effect")
OPTIONAL=("gene_id","adjusted_p_value","condition","sample_id","feature_type","annotation","source_id")

def _float(value, label, allow_blank=True):
    if value in (None,""):
        if allow_blank: return None
        raise ValueError(f"{label} is required.")
    try: result=float(value)
    except (TypeError,ValueError): raise ValueError(f"{label} must be numeric.")
    if not math.isfinite(result): raise ValueError(f"{label} must be finite.")
    return result

def parse_layer_table(text: str, layer: str) -> dict:
    """Parse CSV/TSV feature-level results with feature_id and numeric effect."""
    layer=str(layer).strip().lower()
    if layer not in LAYERS: raise ValueError(f"Layer must be one of: {', '.join(LAYERS)}.")
    if not text or not text.strip(): raise ValueError("Input table is empty.")
    try: dialect=csv.Sniffer().sniff(text[:4096],delimiters=",\t;")
    except csv.Error: dialect=csv.excel
    reader=csv.DictReader(io.StringIO(text),dialect=dialect)
    if not reader.fieldnames: raise ValueError("Input table needs a header.")
    cols={str(c).strip().lower():c for c in reader.fieldnames if c}
    missing=[c for c in REQUIRED if c not in cols]
    if missing: raise ValueError("Missing required columns: "+", ".join(missing))
    rows=[]
    for line,raw in enumerate(reader,2):
        feature=(raw.get(cols["feature_id"]) or "").strip()
        if not feature: raise ValueError(f"Missing feature_id on row {line}.")
        effect=_float(raw.get(cols["effect"]),f"effect on row {line}",False)
        padj=_float(raw.get(cols["adjusted_p_value"]),f"adjusted_p_value on row {line}") if "adjusted_p_value" in cols else None
        if padj is not None and not 0 <= padj <= 1:
            raise ValueError(f"adjusted_p_value must be between 0 and 1 on row {line}.")
        def get(k): return (raw.get(cols[k]) or "").strip() if k in cols else ""
        gene=get("gene_id") or (feature if layer in ("genomics","transcriptomics") else "")
        rows.append({
            "layer":layer,"feature_id":feature,"gene_id":gene,
            "effect":effect,"direction":"increase" if effect>0 else "decrease" if effect<0 else "no_change",
            "adjusted_p_value":padj,"condition":get("condition"),
            "sample_id":get("sample_id"),"feature_type":get("feature_type"),
            "annotation":get("annotation"),"source_id":get("source_id"),
        })
    if not rows: raise ValueError("No feature rows found.")
    return {"layer":layer,"rows":rows,"n_rows":len(rows)}

def integrate_layers(layer_tables: dict[str,list[dict]], identifier_map: dict[str,str] | None=None,
                     significance_threshold: float=0.05) -> dict:
    """Join feature-level results by gene_id or explicit identifier mapping."""
    if not 0 < float(significance_threshold) <= 1:
        raise ValueError("Significance threshold must be greater than 0 and at most 1.")
    identifier_map=identifier_map or {}
    combined=defaultdict(list)
    unmapped=[]
    for layer,rows in layer_tables.items():
        if layer not in LAYERS: raise ValueError(f"Unsupported layer: {layer}")
        for row in rows:
            key=str(row.get("gene_id") or identifier_map.get(str(row.get("feature_id")),"")).strip()
            if not key:
                unmapped.append({"layer":layer,"feature_id":row.get("feature_id",""),
                                 "reason":"No gene_id or identifier-map entry"})
                continue
            item=dict(row); item["integration_id"]=key
            item["significant"]=(item.get("adjusted_p_value") is not None and
                                  float(item["adjusted_p_value"])<=significance_threshold)
            combined[key].append(item)
    integrated=[]
    for key,items in sorted(combined.items()):
        layer_summaries={}
        for layer in LAYERS:
            vals=[x for x in items if x["layer"]==layer]
            if not vals: continue
            directions=Counter(x["direction"] for x in vals)
            effects=[x["effect"] for x in vals]
            sig=[x for x in vals if x["significant"]]
            layer_summaries[layer]={
                "n_features":len(vals),"mean_effect":sum(effects)/len(effects),
                "directions":dict(directions),"n_significant":len(sig),
                "feature_ids":sorted({x["feature_id"] for x in vals}),
                "annotations":sorted({x["annotation"] for x in vals if x.get("annotation")}),
            }
        nonzero=[x["direction"] for x in items if x["direction"]!="no_change"]
        up=nonzero.count("increase"); down=nonzero.count("decrease")
        overall="increase" if up>down else "decrease" if down>up else "mixed_or_no_consensus"
        integrated.append({
            "integration_id":key,"layers_present":sorted(layer_summaries),
            "n_layers":len(layer_summaries),"layer_summaries":layer_summaries,
            "overall_direction_consensus":overall,"n_features":len(items),
            "n_significant_features":sum(x["significant"] for x in items),
            "evidence_rows":items,
        })
    return {
        "features":integrated,"n_integrated_ids":len(integrated),
        "n_unmapped":len(unmapped),"unmapped":unmapped,
        "layer_counts":{k:sum(1 for r in rows) for k,rows in layer_tables.items()},
        "significance_threshold":float(significance_threshold),
        "interpretation":"Feature-level cross-layer summary; effect directions are not causal and may not be comparable across assays.",
        "limitations":[
            "Inputs must be pre-analysed feature-level results; raw FASTQ, VCF, count matrices and raw MS spectra are not reprocessed here.",
            "Identifier mapping is user-supplied or based on gene_id columns; ambiguous protein-to-gene mappings need review.",
            "Effect sizes across different assay types are not on a common scale.",
            "Significance is reported from supplied adjusted p-values and is not recalculated.",
            "No causal inference, pathway flux inference, batch correction or multi-omics latent-factor model is performed."
        ]
    }

def parse_identifier_map(text: str) -> dict[str,str]:
    if not text or not text.strip(): return {}
    try: dialect=csv.Sniffer().sniff(text[:4096],delimiters=",\t;")
    except csv.Error: dialect=csv.excel
    reader=csv.DictReader(io.StringIO(text),dialect=dialect)
    if not reader.fieldnames: raise ValueError("Identifier map needs a header.")
    cols={str(c).strip().lower():c for c in reader.fieldnames if c}
    if not {"feature_id","gene_id"}.issubset(cols):
        raise ValueError("Identifier map requires feature_id and gene_id columns.")
    mapping={}
    for line,row in enumerate(reader,2):
        f=(row.get(cols["feature_id"]) or "").strip()
        g=(row.get(cols["gene_id"]) or "").strip()
        if not f or not g: raise ValueError(f"Blank mapping on row {line}.")
        if f in mapping and mapping[f]!=g: raise ValueError(f"Ambiguous mapping for {f}; resolve it before integration.")
        mapping[f]=g
    return mapping

def flatten_integrated(result: dict) -> list[dict]:
    out=[]
    for feature in result.get("features",[]):
        row={"integration_id":feature["integration_id"],
             "layers_present":";".join(feature["layers_present"]),
             "n_layers":feature["n_layers"],
             "overall_direction_consensus":feature["overall_direction_consensus"],
             "n_features":feature["n_features"],
             "n_significant_features":feature["n_significant_features"]}
        for layer,summary in feature["layer_summaries"].items():
            row[f"{layer}_mean_effect"]=summary["mean_effect"]
            row[f"{layer}_n_significant"]=summary["n_significant"]
            row[f"{layer}_feature_ids"]=";".join(summary["feature_ids"])
        out.append(row)
    return out
