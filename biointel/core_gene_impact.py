"""Gene-to-pathway impact exploration with traceable evidence.

Membership, interaction, and regulation are deliberately separate concepts.
A pathway membership is not a causal edge. STRING edges are functional
associations unless their evidence channels independently support an
experimentally demonstrated physical interaction.
"""
from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
import json

from . import core_pathway_db as pathway_db
from . import services


def _pathway_row(record):
    return record.as_row() if hasattr(record, "as_row") else dict(record)


def analyse_single_gene(gene: str, taxon: int = 9606,
                        pathway_store: str | None = None,
                        identifier_db: str | None = None,
                        interaction_score: int = 400,
                        interaction_limit: int = 10) -> dict:
    """Return local curated pathway memberships and STRING neighbourhood.

    One-gene input is supported. No enrichment p-value is calculated.
    The optional STRING neighbourhood is exploratory functional association,
    not a proof of direct binding or direction of regulation.
    """
    symbol = str(gene or "").strip()
    if not symbol:
        raise ValueError("Enter a gene symbol or stable identifier.")
    if not 0 <= int(interaction_score) <= 1000:
        raise ValueError("STRING score must be in [0, 1000].")
    if not 0 <= int(interaction_limit) <= 50:
        raise ValueError("Interaction limit must be in [0, 50].")

    queries = [symbol]
    resolution = None
    if identifier_db and Path(identifier_db).exists():
        from .core_gene_ids import IdentifierIndex
        with IdentifierIndex(identifier_db) as index:
            resolution = index.resolve(symbol, int(taxon))
        if resolution.get("ambiguous") or (not resolution.get("official") and resolution.get("aliases")):
            return {
                "query": symbol, "taxon": int(taxon), "resolution": resolution,
                "requires_confirmation": True, "pathways": [],
                "interactions": [], "warnings": [
                    "Alias maps to multiple genes. Confirm the intended gene before analysis."
                ],
                "retrieved_utc": datetime.now(timezone.utc).isoformat()
            }
        for value in resolution.get("identifiers", []):
            if value not in queries:
                queries.append(value)

    pathways = []
    if pathway_store and Path(pathway_store).exists():
        seen = set()
        with pathway_db.PathwayStore(pathway_store) as store:
            for q in queries:
                for item in store.pathways_for_gene(q):
                    key = (item.source, item.pid)
                    if key not in seen:
                        seen.add(key)
                        pathways.append(_pathway_row(item))

    interactions, warnings = [], []
    if interaction_limit:
        try:
            # STRING's network endpoint requires >=2 identifiers. Add the seed
            # plus a bounded set of first-neighbour candidates via get_string_ids
            # and network query using the existing service adapters.
            mapped = services.string_map_ids([symbol], species=int(taxon))
            string_ids = [x.get("stringId") or x.get("string_id")
                          for x in mapped if x.get("stringId") or x.get("string_id")]
            if not string_ids:
                warnings.append("STRING did not map the input identifier.")
            else:
                # Ask STRING for a seed-centred network; one seed is valid for
                # identifier mapping, but the network adapter expects >=2.
                # Retrieve neighbours using STRING's direct API.
                import requests
                response = requests.get(
                    "https://string-db.org/api/tsv/interaction_partners",
                    params={"identifiers": string_ids[0], "species": int(taxon),
                            "required_score": int(interaction_score),
                            "limit": int(interaction_limit),
                            "caller_identity": "BIOINTELLIGENCE"},
                    timeout=60,
                    headers={"User-Agent": "BIOINTELLIGENCE research platform"}
                )
                response.raise_for_status()
                lines = [x for x in response.text.splitlines() if x.strip()]
                if lines:
                    header = lines[0].split("\t")
                    for line in lines[1:]:
                        d = dict(zip(header, line.split("\t")))
                        interactions.append({
                            "seed": symbol,
                            "partner": d.get("preferredName_B", ""),
                            "string_id": d.get("stringId_B", ""),
                            "score": float(d.get("score", 0) or 0),
                            "experimental": float(d.get("escore", 0) or 0),
                            "database": float(d.get("dscore", 0) or 0),
                            "coexpression": float(d.get("ascore", 0) or 0),
                            "text_mining": float(d.get("tscore", 0) or 0),
                            "relation_class": "functional_association",
                            "direction": "unknown",
                            "source": "STRING"
                        })
        except Exception as exc:
            warnings.append(f"STRING interaction lookup unavailable: {exc}")

    if not pathways:
        warnings.append(
            "No local pathway memberships found. Check that the pathway pack "
            "contains the selected organism and that the gene identifier is mapped."
        )
    return {
        "query": symbol, "taxon": int(taxon), "queries_used": queries,
        "resolution": resolution, "requires_confirmation": False,
        "pathways": pathways, "interactions": interactions,
        "warnings": warnings,
        "interpretation_limits": [
            "A single gene's pathway memberships are curated annotations, not enrichment.",
            "STRING functional associations do not establish direct physical binding.",
            "Undirected interaction records do not establish activation or inhibition.",
            "Absence from a database is not evidence that a biological relationship is absent."
        ],
        "retrieved_utc": datetime.now(timezone.utc).isoformat()
    }


def export_analysis(result: dict, output: str) -> str:
    """Write a JSON report with query, provenance, warnings and limitations."""
    path = Path(output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    return str(path)
