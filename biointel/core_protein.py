"""Protein sequence analysis using Biopython ProtParam.

All reported physicochemical values are sequence-derived estimates, not assays.
"""
from __future__ import annotations
from .version import APP_VERSION

import csv
import re
from pathlib import Path
from Bio.SeqUtils.ProtParam import ProteinAnalysis

AA20 = "ACDEFGHIKLMNPQRSTVWY"
AA_NAMES = {
    "A":"Alanine", "C":"Cysteine", "D":"Aspartate", "E":"Glutamate",
    "F":"Phenylalanine", "G":"Glycine", "H":"Histidine", "I":"Isoleucine",
    "K":"Lysine", "L":"Leucine", "M":"Methionine", "N":"Asparagine",
    "P":"Proline", "Q":"Glutamine", "R":"Arginine", "S":"Serine",
    "T":"Threonine", "V":"Valine", "W":"Tryptophan", "Y":"Tyrosine",
}


def clean_sequence(sequence: str) -> str:
    return re.sub(r"[\s\d\-]", "", sequence or "").upper()


def parse_fasta(text: str) -> list[dict]:
    text = (text or "").strip()
    if not text:
        return []
    records, header, buf = [], "sequence", []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith(">"):
            if buf:
                records.append({"name": header, "sequence": clean_sequence("".join(buf))})
            header, buf = line[1:].strip() or "sequence", []
        else:
            buf.append(line)
    if buf:
        records.append({"name": header, "sequence": clean_sequence("".join(buf))})
    elif not text.startswith(">"):
        records.append({"name": "sequence", "sequence": clean_sequence(text)})
    return records


def validate_sequence(sequence: str) -> list[str]:
    seq = clean_sequence(sequence)
    issues = []
    if not seq:
        return ["Sequence is empty."]
    invalid = sorted(set(seq) - set(AA20 + "BXZJUO"))
    if invalid:
        issues.append("Unsupported amino-acid symbols: " + ", ".join(invalid))
    if len(seq) < 2:
        issues.append("Sequence must contain at least 2 residues.")
    if set(seq) <= set("ACGTUN") and len(seq) >= 10:
        issues.append("This sequence appears to be nucleotide rather than protein.")
    return issues


def _require_standard(seq: str) -> str:
    issues = validate_sequence(seq)
    if issues:
        raise ValueError(" ".join(issues))
    # ProtParam requires standard residues; ambiguous residues are excluded explicitly.
    ambiguous = sorted(set(seq) - set(AA20))
    if ambiguous:
        raise ValueError("Biopython ProtParam cannot calculate these ambiguous residues: " + ", ".join(ambiguous))
    return seq


def analyse_sequence(sequence: str, name: str = "protein") -> dict:
    seq = _require_standard(clean_sequence(sequence))
    pa = ProteinAnalysis(seq)
    aa = pa.amino_acids_percent
    ext_reduced, ext_oxidised = pa.molar_extinction_coefficient()
    return {
        "name": name,
        "sequence": seq,
        "length": len(seq),
        "molecular_weight_da": round(pa.molecular_weight(), 3),
        "isoelectric_point": round(pa.isoelectric_point(), 3),
        "gravy": round(pa.gravy(), 4),
        "instability_index": round(pa.instability_index(), 3),
        "aromaticity": round(pa.aromaticity(), 5),
        "aliphatic_index": round(_aliphatic_index(seq), 3),
        "extinction_reduced_m1cm": int(ext_reduced),
        "extinction_oxidised_m1cm": int(ext_oxidised),
        "amino_acid_percent": {aa1: round(aa.get(aa1, 0.0), 3) for aa1 in AA20},
        "charge_at_pH7": round(pa.charge_at_pH(7.0), 3),
        "sequence_source": "Calculated from input sequence using Biopython ProtParam",
    }


def _aliphatic_index(seq: str) -> float:
    n = len(seq)
    return 100.0 * (seq.count("A") + 2.9 * seq.count("V") +
                    3.9 * (seq.count("I") + seq.count("L"))) / n


def hydropathy_profile(sequence: str, window: int = 19) -> list[dict]:
    seq = _require_standard(clean_sequence(sequence))
    if window < 1 or window > len(seq):
        raise ValueError("Window must be between 1 and sequence length.")
    kd = {"A":1.8,"R":-4.5,"N":-3.5,"D":-3.5,"C":2.5,"Q":-3.5,"E":-3.5,
          "G":-0.4,"H":-3.2,"I":4.5,"L":3.8,"K":-3.9,"M":1.9,"F":2.8,
          "P":-1.6,"S":-0.8,"T":-0.7,"W":-0.9,"Y":-1.3,"V":4.2}
    return [{"start": i + 1, "end": i + window,
             "mean_hydropathy": round(sum(kd[x] for x in seq[i:i+window]) / window, 4)}
            for i in range(len(seq) - window + 1)]


def scan_motifs(sequence: str, patterns: dict[str, str] | None = None) -> list[dict]:
    """Scan regex motifs; coordinates are 1-based inclusive."""
    seq = _require_standard(clean_sequence(sequence))
    patterns = patterns or {
        "N-linked glycosylation sequon (N-X-S/T, X != P)": r"N[^P][ST]",
        "Protein kinase A-like motif": r"[RK][RK].[ST]",
        "C-terminal prenylation-like CAAX": r"C.{2}[LIVM]$",
        "Tyrosine phosphorylation context (Yxx[ILV])": r"Y..[ILV]",
    }
    hits = []
    for label, pattern in patterns.items():
        try:
            regex = re.compile(pattern)
        except re.error as exc:
            raise ValueError(f"Invalid motif pattern '{label}': {exc}") from exc
        for match in regex.finditer(seq):
            hits.append({"motif": label, "pattern": pattern, "start": match.start()+1,
                         "end": match.end(), "match": match.group()})
    return sorted(hits, key=lambda x: (x["start"], x["motif"]))


def batch_analyse(text: str) -> list[dict]:
    rows = []
    for record in parse_fasta(text):
        try:
            result = analyse_sequence(record["sequence"], record["name"])
            result.pop("sequence", None)
            result["error"] = ""
            rows.append(result)
        except ValueError as exc:
            rows.append({"name": record["name"], "length": len(record["sequence"]), "error": str(exc)})
    return rows


def export_results_csv(rows: list[dict], path: str) -> None:
    fields = ["name", "length", "molecular_weight_da", "isoelectric_point", "gravy",
              "instability_index", "aromaticity", "aliphatic_index", "extinction_reduced_m1cm",
              "extinction_oxidised_m1cm", "charge_at_pH7", "error"]
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


# ---------------- Protein domains, PTMs and functional annotation ----------------
# Remote records are retrieved on demand. The returned feature annotations are
# database evidence, not experimentally validated observations in the user's sample.

def _http_json(url: str, timeout: int = 25) -> dict | list:
    """Fetch a JSON resource with a clear network/API error."""
    from urllib.request import Request, urlopen
    from urllib.error import HTTPError, URLError
    request = Request(url, headers={
        "Accept": "application/json",
        "User-Agent": f"BIOINTELLIGENCE/{APP_VERSION} (protein annotation; contact: local-user)"
    })
    try:
        with urlopen(request, timeout=timeout) as response:
            import json
            return json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        if exc.code == 404:
            raise ValueError(f"Accession or annotation was not found (HTTP 404): {url}") from exc
        raise ValueError(f"Annotation service returned HTTP {exc.code}: {exc.reason}") from exc
    except URLError as exc:
        raise ValueError(f"Could not reach annotation service: {exc.reason}") from exc
    except TimeoutError as exc:
        raise ValueError("Annotation request timed out. Check the connection and retry.") from exc


def _feature_location(feature: dict) -> tuple[int | None, int | None]:
    loc = feature.get("location") or {}
    start = loc.get("start") or {}
    end = loc.get("end") or {}
    try:
        return (int(start.get("value")), int(end.get("value")))
    except (TypeError, ValueError):
        return (None, None)


def _normalise_uniprot_feature(feature: dict) -> dict:
    start, end = _feature_location(feature)
    return {
        "type": feature.get("type", "UNKNOWN"),
        "description": feature.get("description") or feature.get("type", ""),
        "start": start,
        "end": end,
        "feature_id": feature.get("featureId") or "",
        "evidence": "; ".join(
            str(x.get("evidenceCode") or x.get("code") or "")
            for x in (feature.get("evidences") or []) if isinstance(x, dict)
        ),
        "source": "UniProtKB",
    }


def fetch_uniprot_annotation(accession: str) -> dict:
    """Retrieve UniProtKB JSON and split domains, PTMs and other features."""
    accession = (accession or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_.-]{3,20}", accession):
        raise ValueError("Enter a valid UniProt accession (for example P04637).")
    data = _http_json(f"https://rest.uniprot.org/uniprotkb/{accession}.json")
    features = [_normalise_uniprot_feature(f) for f in (data.get("features") or [])]
    domain_types = {"DOMAIN", "REGION", "REPEAT", "ZINC FINGER", "DNA BINDING"}
    ptm_types = {
        "MODIFIED RESIDUE", "LIPIDATION", "CARBOHYD", "GLYCOSYLATION",
        "CROSSLINK", "CROSS-LINK", "DISULFID", "DISULFIDE BOND",
        "INITIATOR METHIONINE", "SIGNAL", "TRANSIT", "PROPEPTIDE",
        "CHAIN", "PEPTIDE"
    }
    domains = [f for f in features if f["type"].upper() in domain_types]
    ptms = [f for f in features if f["type"].upper() in ptm_types]
    other = [f for f in features if f not in domains and f not in ptms]
    organism = (data.get("organism") or {}).get("scientificName", "")
    protein_desc = (data.get("proteinDescription") or {}).get("recommendedName") or {}
    protein_name = (protein_desc.get("fullName") or {}).get("value", "")
    gene_names = [g.get("geneName", {}).get("value", "") for g in (data.get("genes") or [])]
    sequence = (data.get("sequence") or {}).get("value", "")
    comments = data.get("comments") or []
    functional_comments = []
    for comment in comments:
        ctype = comment.get("commentType", "")
        if ctype in {"FUNCTION", "CATALYTIC ACTIVITY", "SUBCELLULAR LOCATION", "ACTIVITY REGULATION"}:
            texts = []
            for item in comment.get("texts") or []:
                if item.get("value"):
                    texts.append(item["value"])
            locations = []
            for sub in comment.get("subcellularLocations") or []:
                loc = sub.get("location", {}).get("value", "")
                if loc:
                    locations.append(loc)
            functional_comments.append({
                "type": ctype, "text": " ".join(texts),
                "locations": locations, "source": "UniProtKB"
            })
    go_terms = []
    for xref in data.get("uniProtKBCrossReferences") or []:
        if xref.get("database") == "GO":
            props = {p.get("key"): p.get("value") for p in xref.get("properties") or []}
            go_terms.append({
                "go_id": xref.get("id", ""),
                "term": props.get("GoTerm", ""),
                "evidence": props.get("GoEvidenceType", ""),
                "source": "UniProtKB GO cross-reference"
            })
    keywords = [k.get("name", "") for k in data.get("keywords") or [] if k.get("name")]
    return {
        "accession": data.get("primaryAccession", accession),
        "entry_name": data.get("uniProtkbId", ""),
        "protein_name": protein_name,
        "gene_names": [x for x in gene_names if x],
        "organism": organism,
        "sequence_length": (data.get("sequence") or {}).get("length"),
        "sequence": sequence,
        "domains": domains,
        "ptms": ptms,
        "other_features": other,
        "functional_comments": functional_comments,
        "go_terms": go_terms,
        "keywords": keywords,
        "feature_count": len(features),
        "source": "UniProtKB REST API",
        "retrieved_at": __import__("datetime").datetime.now(
            __import__("datetime").timezone.utc
        ).isoformat(timespec="seconds"),
        "url": f"https://www.uniprot.org/uniprotkb/{data.get('primaryAccession', accession)}/entry",
    }


def fetch_interpro_annotation(accession: str, max_pages: int = 5) -> list[dict]:
    """Retrieve InterPro matches for a UniProt accession using the public API."""
    accession = (accession or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_.-]{3,20}", accession):
        raise ValueError("Enter a valid UniProt accession (for example P04637).")
    from urllib.parse import quote
    url = f"https://www.ebi.ac.uk/interpro/api/protein/uniprot/{quote(accession)}/?format=json"
    rows, pages = [], 0
    while url and pages < max_pages:
        payload = _http_json(url)
        results = payload.get("results", []) if isinstance(payload, dict) else []
        for item in results:
            metadata = item.get("metadata") or {}
            proteins = item.get("proteins") or []
            locations = []
            for protein in proteins:
                for loc in protein.get("entry_protein_locations") or []:
                    for fragment in loc.get("fragments") or []:
                        locations.append({
                            "start": fragment.get("start"),
                            "end": fragment.get("end"),
                            "description": fragment.get("description", ""),
                        })
            rows.append({
                "accession": metadata.get("accession", ""),
                "name": metadata.get("name") or metadata.get("short_name") or "",
                "type": metadata.get("type", ""),
                "source_database": metadata.get("source_database", ""),
                "integrated": metadata.get("integrated", ""),
                "locations": locations,
                "source": "InterPro",
            })
        url = payload.get("next") if isinstance(payload, dict) else None
        pages += 1
    return rows


def annotation_summary(uniprot: dict, interpro: list[dict] | None = None) -> dict:
    """Compact, export-friendly annotation summary with explicit provenance."""
    return {
        "accession": uniprot.get("accession", ""),
        "protein_name": uniprot.get("protein_name", ""),
        "organism": uniprot.get("organism", ""),
        "domain_count": len(uniprot.get("domains", [])),
        "ptm_feature_count": len(uniprot.get("ptms", [])),
        "interpro_match_count": len(interpro or []),
        "retrieved_at": uniprot.get("retrieved_at", ""),
        "sources": ["UniProtKB REST API"] + (["InterPro API"] if interpro is not None else []),
    }


def export_annotation_json(uniprot: dict, interpro: list[dict] | None, path: str) -> None:
    """Save complete remote annotation with provenance as JSON."""
    import json
    payload = {"uniprot": uniprot, "interpro": interpro}
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)