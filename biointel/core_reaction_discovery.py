"""Chemical identity resolution and curated reaction lookup.

A molecular formula is not a unique structure. Formula searches return candidate
identities only; the user must select/confirm a structure before reaction
matching. This module does not invent reaction products or conditions.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import csv, io, re, json
import requests

PUBCHEM = "https://pubchem.ncbi.nlm.nih.gov/rest/pug"
RHEA = "https://www.rhea-db.org/rhea"
UA = "BIOINTELLIGENCE/1.18.0 (research chemistry; contact via project metadata)"


@dataclass
class ChemicalCandidate:
    cid: int
    title: str = ""
    formula: str = ""
    molecular_weight: float | None = None
    canonical_smiles: str = ""
    isomeric_smiles: str = ""
    inchi: str = ""
    inchikey: str = ""
    source: str = "PubChem"
    source_url: str = ""


def _get_json(url: str, params=None, timeout=30):
    r = requests.get(url, params=params, timeout=timeout,
                     headers={"User-Agent": UA, "Accept": "application/json"})
    r.raise_for_status()
    return r.json()


def search_formula(formula: str, limit: int = 25, timeout: int = 30) -> dict:
    """Search PubChem by formula; report ambiguity rather than choosing silently."""
    formula = str(formula or "").strip()
    if not re.fullmatch(r"(?:[A-Z][a-z]?\d*)+", formula):
        raise ValueError("Enter a plain molecular formula, e.g. C8H10N4O2.")
    if not 1 <= int(limit) <= 100:
        raise ValueError("Candidate limit must be 1–100.")
    url = f"{PUBCHEM}/compound/fastformula/{formula}/cids/JSON"
    data = _get_json(url, timeout=timeout)
    cids = (data.get("IdentifierList") or {}).get("CID", [])[:int(limit)]
    if not cids:
        return {"query_formula": formula, "candidates": [], "ambiguous": False,
                "message": "No PubChem candidates returned."}
    props = "Title,MolecularFormula,MolecularWeight,CanonicalSMILES,IsomericSMILES,InChI,InChIKey"
    purl = f"{PUBCHEM}/compound/cid/{','.join(map(str,cids))}/property/{props}/JSON"
    pdata = _get_json(purl, timeout=timeout)
    candidates = []
    for row in (pdata.get("PropertyTable") or {}).get("Properties", []):
        candidates.append(ChemicalCandidate(
            cid=int(row.get("CID")),
            title=row.get("Title", ""),
            formula=row.get("MolecularFormula", ""),
            molecular_weight=float(row["MolecularWeight"]) if row.get("MolecularWeight") else None,
            canonical_smiles=row.get("ConnectivitySMILES", row.get("CanonicalSMILES", "")),
            isomeric_smiles=row.get("SMILES", row.get("IsomericSMILES", "")),
            inchi=row.get("InChI", ""),
            inchikey=row.get("InChIKey", ""),
            source_url=f"https://pubchem.ncbi.nlm.nih.gov/compound/{row.get('CID')}"
        ))
    return {
        "query_formula": formula, "candidates": [c.__dict__ for c in candidates],
        "ambiguous": len(candidates) > 1,
        "warning": ("Formula alone does not specify connectivity, stereochemistry or tautomer. "
                    "Choose a candidate by structure before searching reactions."),
        "retrieved_utc": datetime.now(timezone.utc).isoformat(),
        "source": "PubChem PUG REST"
    }


def search_rhea_by_chebi(chebi_id: str, limit: int = 100, timeout: int = 45) -> list[dict]:
    """Find curated reactions mentioning a ChEBI identifier through Rhea TSV API."""
    value = str(chebi_id or "").strip().upper()
    if not re.fullmatch(r"CHEBI:\d+", value):
        raise ValueError("Enter a ChEBI identifier such as CHEBI:15377.")
    if not 1 <= int(limit) <= 500:
        raise ValueError("Rhea result limit must be 1–500.")
    params = {
        "query": f'chebi-id:"{value}"',
        "columns": "rhea-id,equation,chebi,chebi-id,ec,uniprot,pubmed",
        "format": "tsv", "limit": int(limit)
    }
    r = requests.get(RHEA, params=params, timeout=timeout,
                     headers={"User-Agent": UA, "Accept": "text/tab-separated-values"})
    r.raise_for_status()
    lines = [x for x in r.text.splitlines() if x.strip()]
    if not lines:
        return []
    reader = csv.DictReader(io.StringIO("\n".join(lines)), delimiter="\t")
    out = []
    for row in reader:
        out.append({
            "rhea_id": row.get("rhea-id", ""),
            "equation": row.get("equation", ""),
            "participants": row.get("chebi", ""),
            "chebi_ids": row.get("chebi-id", ""),
            "ec_numbers": row.get("ec", ""),
            "uniprot_accessions": row.get("uniprot", ""),
            "pubmed_ids": row.get("pubmed", ""),
            "source": "Rhea",
            "source_url": f"https://www.rhea-db.org/rhea/{row.get('rhea-id','')}"
        })
    return out


def formula_atom_counts(formula: str) -> dict[str, int]:
    """Parse simple formulae including nested parentheses; charge suffix is ignored."""
    text = str(formula or "").strip()
    if not text:
        raise ValueError("Formula is empty.")
    text = re.sub(r"[\^]?\d*[+-]$", "", text)
    token = re.compile(r"([A-Z][a-z]?|\d+|[()])")
    tokens = token.findall(text)
    if "".join(tokens) != text:
        raise ValueError(f"Unsupported formula syntax: {formula}")
    stack = [{}]
    i = 0
    while i < len(tokens):
        t = tokens[i]
        if t == "(":
            stack.append({}); i += 1
        elif t == ")":
            if len(stack) == 1: raise ValueError("Unmatched closing parenthesis.")
            group = stack.pop(); i += 1
            mult = int(tokens[i]) if i < len(tokens) and tokens[i].isdigit() else 1
            if i < len(tokens) and tokens[i].isdigit(): i += 1
            for el, n in group.items(): stack[-1][el] = stack[-1].get(el, 0) + n*mult
        elif re.fullmatch(r"[A-Z][a-z]?", t):
            i += 1
            n = int(tokens[i]) if i < len(tokens) and tokens[i].isdigit() else 1
            if i < len(tokens) and tokens[i].isdigit(): i += 1
            stack[-1][t] = stack[-1].get(t, 0) + n
        else:
            raise ValueError("Unexpected number in formula.")
    if len(stack) != 1: raise ValueError("Unclosed parenthesis.")
    return stack[0]


def check_reaction_balance(reactants: list[tuple[str, float]],
                           products: list[tuple[str, float]]) -> dict:
    """Check atom balance for a user-entered, already-stoichiometric equation."""
    if not reactants or not products:
        raise ValueError("Provide at least one reactant and one product.")
    left, right = {}, {}
    for formula, coefficient in reactants:
        if float(coefficient) <= 0: raise ValueError("Coefficients must be positive.")
        for el, n in formula_atom_counts(formula).items():
            left[el] = left.get(el, 0) + n*float(coefficient)
    for formula, coefficient in products:
        if float(coefficient) <= 0: raise ValueError("Coefficients must be positive.")
        for el, n in formula_atom_counts(formula).items():
            right[el] = right.get(el, 0) + n*float(coefficient)
    elements = sorted(set(left) | set(right))
    delta = {el: right.get(el, 0)-left.get(el, 0) for el in elements}
    balanced = all(abs(v) < 1e-9 for v in delta.values())
    return {"balanced": balanced, "atom_delta_products_minus_reactants": delta,
            "reactants": reactants, "products": products,
            "note": "Atom balance is necessary but does not establish reaction feasibility, mechanism, kinetics or yield."}


def export_json(result: dict, output: str) -> str:
    path = Path(output); path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    return str(path)
