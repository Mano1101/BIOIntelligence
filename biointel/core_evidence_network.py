"""Evidence-aware molecular interaction and regulatory network records.

This module preserves evidence provenance and distinguishes physical interactions,
signed regulation, reaction participation, and functional associations.
"""
from __future__ import annotations
import csv, io
from collections import Counter

RELATIONS = {
    "physical_interaction", "phosphorylation", "dephosphorylation",
    "activation", "inhibition", "transcriptional_activation",
    "transcriptional_repression", "reaction_participation",
    "functional_association", "unknown"
}
SIGNED_RELATIONS = {
    "activation": 1, "transcriptional_activation": 1,
    "inhibition": -1, "transcriptional_repression": -1,
}

def parse_evidence_table(text: str) -> list[dict]:
    """Parse CSV/TSV evidence rows and retain source/evidence provenance."""
    if not text or not text.strip():
        raise ValueError("Evidence table is empty.")
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",\\t;")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    if not reader.fieldnames:
        raise ValueError("A header row is required.")
    cols = {str(c).strip().lower(): c for c in reader.fieldnames if c}
    src = cols.get("source") or cols.get("subject")
    dst = cols.get("target") or cols.get("object")
    if not src or not dst:
        raise ValueError("Required columns: source,target.")
    rows=[]
    for line, raw in enumerate(reader, 2):
        a=(raw.get(src) or "").strip(); b=(raw.get(dst) or "").strip()
        if not a or not b: continue
        def get(k, default=""):
            c=cols.get(k); return (raw.get(c) or default).strip() if c else default
        relation=get("relation", get("interaction", "unknown")).lower().replace(" ","_")
        aliases={"ppi":"physical_interaction","binds":"physical_interaction",
                 "association":"functional_association","positive_regulation":"activation",
                 "negative_regulation":"inhibition","transcription":"transcriptional_activation"}
        relation=aliases.get(relation, relation)
        if relation not in RELATIONS:
            raise ValueError(f"Unknown relation on row {line}: {relation}")
        direction=get("direction","directed" if relation in SIGNED_RELATIONS else "undirected").lower()
        if direction not in {"directed","undirected"}:
            raise ValueError(f"Invalid direction on row {line}.")
        raw_conf=get("confidence","")
        try: confidence=float(raw_conf) if raw_conf else None
        except ValueError: raise ValueError(f"Invalid confidence on row {line}.")
        if confidence is not None and not 0 <= confidence <= 1:
            raise ValueError(f"Confidence on row {line} must be between 0 and 1.")
        sign=SIGNED_RELATIONS.get(relation)
        # Never assign a sign to physical or functional associations.
        rows.append({
            "source":a,"target":b,"relation":relation,"direction":direction,
            "sign":sign,"confidence":confidence,
            "evidence_type":get("evidence_type", "unspecified"),
            "source_database":get("source_database", "user_supplied"),
            "source_id":get("source_id"),"source_url":get("source_url"),
            "pmid":get("pmid"),"species":get("species"),
            "experimental":get("experimental","unknown").lower(),
            "description":get("description"),
        })
    if not rows: raise ValueError("No valid evidence rows found.")
    return rows

def summarise_evidence(rows: list[dict]) -> dict:
    """Summarise evidence without converting associations into regulation."""
    if not rows: raise ValueError("No evidence rows supplied.")
    nodes=set(); relation_counts=Counter(); db_counts=Counter()
    for r in rows:
        nodes.update((r["source"],r["target"]))
        relation_counts[r["relation"]]+=1
        db_counts[r.get("source_database") or "unspecified"]+=1
    regulatory=[r for r in rows if r.get("sign") in (-1,1) and r.get("direction")=="directed"]
    unsigned=[r for r in rows if r not in regulatory]
    return {
        "n_nodes":len(nodes),"n_evidence_records":len(rows),
        "relation_counts":dict(relation_counts),"database_counts":dict(db_counts),
        "signed_directed_regulations":len(regulatory),
        "unsigned_or_nonregulatory_records":len(unsigned),
        "regulatory_edges":regulatory,
        "limitations":[
            "Evidence records inherit the scope and quality of their source database.",
            "Physical interaction does not establish activation or inhibition.",
            "Functional association may not represent direct physical binding.",
            "A signed regulatory edge is a curated assertion, not a calibrated kinetic rate.",
            "Conflicting evidence is retained as separate records, not silently resolved."
        ]
    }

def simulation_ready_regulations(rows: list[dict]) -> list[dict]:
    """Return only explicitly signed, directed regulatory assertions."""
    return [dict(r) for r in rows
            if r.get("direction")=="directed" and r.get("sign") in (-1,1)]
