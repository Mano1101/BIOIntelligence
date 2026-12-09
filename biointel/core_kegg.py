"""KEGG pathway membership for one gene, looked up live.

KEGG is the one pathway database in this application that is never held on
disk. Its FTP distribution is a subscription arranged through Pathway
Solutions and KEGG states that it is not a public database, so bundling or
caching its content would be a licensing problem rather than an engineering
one. The public REST service at rest.kegg.jp answers per-gene questions, and
that is what this module uses: a query at the moment the user asks, no local
copy kept.

The consequence is honest and worth repeating in the panel: the KEGG results
need a working internet connection, and they are the only part of the pathway
lookup that does.

Endpoint forms are taken from the KEGG REST documentation. `link/pathway/<org>:<id>`
and `link/<org>/<pathway>` are documented with examples. The single-organism
`find/<org>/<query>` form follows the documented `find/<database>/<query>`
pattern with an organism code as the database; the documentation lists an
organism code as a valid database but shows no symbol example, so a lookup
that returns nothing falls back to the documented `find/genes/<query>` search
and filters by organism prefix rather than assuming the first form worked.
"""
from __future__ import annotations

import re

import requests

BASE = "https://rest.kegg.jp"
from .version import APP_VERSION as _APP_VERSION

#: Sent to public services so they can see which build is calling.
#: Built from the application version rather than written out, so a
#: release does not quietly keep announcing an old one.
USER_AGENT = f"BIOINTELLIGENCE/{_APP_VERSION} (research desktop application)"

#: KEGG three- or four-letter organism codes for the species the rest of the
#: application offers, keyed by NCBI taxonomy id.
ORGANISM_BY_TAXON = {
    9606: "hsa", 10090: "mmu", 10116: "rno", 7955: "dre", 7227: "dme",
    6239: "cel", 4932: "sce", 3702: "ath", 511145: "eco",
}

LICENCE_NOTE = (
    "KEGG is queried live and never stored. KEGG is not a public database: "
    "bulk distribution requires a licence arranged through Pathway Solutions, "
    "so this application holds no KEGG content on disk.")


def _get(path: str, timeout: int = 30) -> str:
    url = f"{BASE}/{path.lstrip('/')}"
    try:
        response = requests.get(url, timeout=timeout,
                                headers={"User-Agent": USER_AGENT})
    except requests.RequestException as exc:
        raise RuntimeError(
            f"KEGG could not be reached ({exc}). KEGG is the only pathway "
            f"source that needs the internet; the local databases still work."
        ) from exc
    if response.status_code == 404:
        return ""
    if response.status_code == 400:
        raise RuntimeError(f"KEGG rejected the request {url} as malformed.")
    try:
        response.raise_for_status()
    except requests.RequestException as exc:
        raise RuntimeError(f"KEGG request failed: {exc}") from exc
    return response.text


def _rows(text: str) -> list[list[str]]:
    out = []
    for line in (text or "").splitlines():
        line = line.rstrip()
        if line:
            out.append(line.split("\t"))
    return out


def resolve_gene(symbol: str, organism: str = "hsa") -> list[dict]:
    """Find the KEGG gene entries for a symbol.

    Returns every candidate rather than picking one: KEGG's search matches
    description text too, so narrowing to a single hit here would silently
    choose for the user.
    """
    query = str(symbol or "").strip()
    if not query:
        raise ValueError("Enter a gene symbol to look up in KEGG.")
    org = (organism or "hsa").strip().lower()
    candidates = []
    for path in (f"find/{org}/{requests.utils.quote(query)}",
                 f"find/genes/{requests.utils.quote(query)}"):
        for row in _rows(_get(path)):
            entry = row[0].strip()
            if not entry.startswith(f"{org}:"):
                continue
            description = row[1].strip() if len(row) > 1 else ""
            names = description.split(";")[0]
            symbols = [s.strip() for s in names.split(",") if s.strip()]
            candidates.append({
                "entry": entry, "symbols": symbols,
                "description": description,
                "exact": query.upper() in {s.upper() for s in symbols},
            })
        if candidates:
            break
    # Exact symbol matches first; KEGG's keyword search puts text matches
    # alongside them and the gene the user typed should not be buried.
    seen = set()
    unique = []
    for item in sorted(candidates, key=lambda c: not c["exact"]):
        if item["entry"] in seen:
            continue
        seen.add(item["entry"])
        unique.append(item)
    return unique


def pathways_for_entry(entry: str) -> list[dict]:
    """Pathways containing a KEGG gene entry such as hsa:7157."""
    key = str(entry or "").strip()
    if not re.match(r"^[a-z]{3,4}:\S+$", key):
        raise ValueError(
            "A KEGG gene entry looks like hsa:7157 (organism code, colon, id).")
    org = key.split(":", 1)[0]
    ids = []
    for row in _rows(_get(f"link/pathway/{key}")):
        if len(row) < 2:
            continue
        pid = row[1].strip().replace("path:", "")
        if pid:
            ids.append(pid)
    if not ids:
        return []
    names = pathway_names(org)
    out = []
    for pid in sorted(set(ids)):
        out.append({
            "source": "KEGG", "id": pid,
            "name": names.get(pid, names.get(pid.replace(org, "map"), pid)),
            "url": f"https://www.kegg.jp/pathway/{pid}",
            "organism": org, "licence": LICENCE_NOTE,
        })
    return out


_NAME_CACHE: dict[str, dict] = {}


def pathway_names(organism: str = "hsa") -> dict:
    """Pathway id to name for one organism.

    Held in memory for the life of the process only -- this is a convenience
    so a lookup of ten pathways is not ten requests, not a stored copy of
    KEGG. It is gone when the application closes.
    """
    org = (organism or "hsa").strip().lower()
    if org in _NAME_CACHE:
        return _NAME_CACHE[org]
    names = {}
    for row in _rows(_get(f"list/pathway/{org}")):
        if len(row) < 2:
            continue
        pid = row[0].strip().replace("path:", "")
        label = row[1].strip()
        # KEGG appends " - Homo sapiens (human)" to each name.
        names[pid] = label.split(" - ")[0].strip() if " - " in label else label
    _NAME_CACHE[org] = names
    return names


def genes_in_pathway(pathway_id: str) -> list[str]:
    """Gene symbols in a KEGG pathway, for comparing against local sources."""
    pid = str(pathway_id or "").strip().replace("path:", "")
    if not re.match(r"^[a-z]{3,4}\d{5}$", pid):
        raise ValueError("A KEGG pathway id looks like hsa04115.")
    org = re.match(r"^([a-z]{3,4})", pid).group(1)
    entries = []
    for row in _rows(_get(f"link/{org}/{pid}")):
        if len(row) < 2:
            continue
        entries.append(row[1].strip())
    if not entries:
        return []
    symbols = []
    # KEGG's list endpoint takes up to 10 entries per request.
    for i in range(0, len(entries), 10):
        batch = "+".join(entries[i:i + 10])
        for row in _rows(_get(f"list/{batch}")):
            if len(row) < 2:
                continue
            first = row[1].split(";")[0]
            name = first.split(",")[0].strip()
            if name:
                symbols.append(name)
    return sorted(set(symbols))


def lookup(symbol: str, organism: str = "hsa") -> dict:
    """One gene symbol to its KEGG pathways, with the chosen entry reported."""
    candidates = resolve_gene(symbol, organism)
    if not candidates:
        return {"symbol": symbol, "organism": organism, "entry": "",
                "candidates": [], "pathways": [],
                "method": "KEGG REST find + link/pathway",
                "note": f"KEGG has no {organism} gene matching {symbol!r}.",
                "licence": LICENCE_NOTE}
    chosen = candidates[0]
    return {
        "symbol": symbol, "organism": organism, "entry": chosen["entry"],
        "entry_description": chosen["description"],
        "candidates": candidates,
        "exact_symbol_match": chosen["exact"],
        "pathways": pathways_for_entry(chosen["entry"]),
        "method": ("KEGG REST: find the gene entry, then link/pathway for "
                   "that entry. Nothing is cached to disk."),
        "note": ("" if chosen["exact"] else
                 f"No KEGG gene carries the exact symbol {symbol!r}; the "
                 f"closest keyword match {chosen['entry']} was used. Check "
                 f"the candidate list before trusting these pathways."),
        "licence": LICENCE_NOTE,
    }
