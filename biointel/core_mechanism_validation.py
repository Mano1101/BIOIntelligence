"""Mechanism validation against independent observations and experiment planning.

Outputs are transparent hypothesis-testing aids. They do not establish causality.
"""
from __future__ import annotations
import csv, io
from collections import Counter

def parse_observation_table(text: str) -> dict:
    """Parse CSV/TSV with mechanism_id, expected_direction, observed_direction."""
    if not text or not text.strip():
        raise ValueError("Observation table is empty.")
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",\t;")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    if not reader.fieldnames:
        raise ValueError("Observation table needs a header.")
    cols = {str(x).strip().lower(): x for x in reader.fieldnames if x}
    required = ("mechanism_id", "expected_direction", "observed_direction")
    missing = [x for x in required if x not in cols]
    if missing:
        raise ValueError("Missing required columns: " + ", ".join(missing))
    rows=[]
    valid = {"increase","decrease","no_change","mixed","unknown"}
    for line, raw in enumerate(reader, 2):
        row={k:(raw.get(v) or "").strip() for k,v in cols.items()}
        exp=row["expected_direction"].lower()
        obs=row["observed_direction"].lower()
        if exp not in valid or obs not in valid:
            raise ValueError(f"Invalid direction on row {line}. Allowed: {', '.join(sorted(valid))}")
        if not row["mechanism_id"]:
            raise ValueError(f"Missing mechanism_id on row {line}.")
        rows.append({
            "mechanism_id":row["mechanism_id"],
            "expected_direction":exp,"observed_direction":obs,
            "perturbation":row.get("perturbation",""),
            "readout":row.get("readout",""),
            "species":row.get("species",""),
            "cell_type":row.get("cell_type",""),
            "timepoint":row.get("timepoint",""),
            "replicate_id":row.get("replicate_id",""),
            "evidence_source":row.get("evidence_source",""),
        })
    if not rows:
        raise ValueError("No observation rows found.")
    return {"observations":rows,"n_observations":len(rows)}

def validate_mechanism_observations(observations: list[dict]) -> dict:
    """Compare qualitative expected and observed directions without fitting."""
    if not observations:
        raise ValueError("No independent observations supplied.")
    allowed={"increase","decrease","no_change","mixed","unknown"}
    evaluated=[]
    counts=Counter()
    for row in observations:
        expected=str(row.get("expected_direction","unknown")).lower()
        observed=str(row.get("observed_direction","unknown")).lower()
        if expected not in allowed or observed not in allowed:
            raise ValueError("Observation direction must be increase/decrease/no_change/mixed/unknown.")
        if expected == "unknown" or observed == "unknown" or observed == "mixed":
            status="indeterminate"
        elif expected == observed:
            status="concordant"
        else:
            status="discordant"
        counts[status]+=1
        evaluated.append({**row,"validation_status":status})
    n=len(evaluated)
    determinate=counts["concordant"]+counts["discordant"]
    return {
        "observations":evaluated,"n_observations":n,
        "n_concordant":counts["concordant"],"n_discordant":counts["discordant"],
        "n_indeterminate":counts["indeterminate"],
        "concordance_fraction":(counts["concordant"]/determinate if determinate else None),
        "status_counts":dict(counts),
        "interpretation":"Qualitative direction agreement only. Observations may not be independent and context matching must be reviewed.",
        "limitations":[
            "This comparison does not test statistical significance or effect size.",
            "It does not account for biological replicate hierarchy or batch effects.",
            "Context mismatch in species, cell type, stimulus or timepoint can explain discordance.",
            "No causal conclusion follows from qualitative concordance."
        ]
    }

def propose_validation_experiments(mechanism_result: dict, max_suggestions: int = 20) -> list[dict]:
    """Generate generic testable experiment templates from candidate paths."""
    if not mechanism_result or not mechanism_result.get("paths"):
        raise ValueError("Reconstruct at least one candidate path first.")
    if not 1 <= int(max_suggestions) <= 100:
        raise ValueError("Maximum suggestions must be between 1 and 100.")
    suggestions=[]
    seen=set()
    for path_index,path in enumerate(mechanism_result["paths"],1):
        nodes=path.get("nodes",[])
        edges=path.get("edges",[])
        if len(nodes)<2: continue
        for i,node in enumerate(nodes[:-1]):
            downstream=nodes[i+1]
            key=(node,downstream)
            if key in seen: continue
            seen.add(key)
            edge=next((e for e in edges if e.get("source")==node and e.get("target")==downstream),{})
            relation=edge.get("relation","regulation")
            sign=edge.get("sign")
            direction="increase" if sign==1 else "decrease" if sign==-1 else "unknown"
            suggestions.append({
                "path_id":path_index,"perturbation_node":node,
                "candidate_edge":f"{node} -> {downstream}",
                "curated_relation":relation,
                "predicted_readout_direction":direction,
                "direction_assumption":"qualitative effect if the perturbation node is increased; loss-of-function is not inferred by simple inversion without system-specific context",
                "readout_candidate":downstream,
                "suggested_perturbations":["loss-of-function or inhibition","gain-of-function or stimulation"],
                "suggested_readouts":["protein abundance/activity","phosphorylation state where biologically appropriate",
                                      "downstream transcript or functional phenotype"],
                "controls":["vehicle/untreated control","non-targeting or matched control",
                            "positive control if a validated assay exists"],
                "orthogonal_validation":["independent assay modality","rescue experiment where feasible"],
                "design_note":"Choose perturbation, dose and timepoints from system-specific pilot data; include biological replicates and randomisation.",
                "evidence_pmids":sorted({str(e.get("pmid")) for e in edges if e.get("pmid")}),
                "warning":"Hypothesis-generating template; not a validated or guaranteed experimental outcome."
            })
            if len(suggestions)>=int(max_suggestions):
                return suggestions
    return suggestions

def export_validation_rows(result: dict) -> list[dict]:
    return [{k:v for k,v in row.items() if k!="raw"}
            for row in result.get("observations",[])]
