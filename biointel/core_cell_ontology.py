"""The Cell Ontology, through the EMBL-EBI Ontology Lookup Service.

The cell-type vocabulary. Using an ontology rather than a list of names is
what makes a cell type the *same* cell type across resources: the CELLxGENE
Census filters on ``cell_type_ontology_term_id``, so a free-text name would
have to be guessed back into an identifier, and a wrong guess silently returns
another cell type's cells.

**The OLS4 endpoint shape was not verified when this was written.** EBI
rate-limited the check. The parsing here follows OLS4's documented JSON-HAL
shape and is tested against recorded responses, but :func:`health` in
``core_resources`` is what confirms it on a connected machine, and
:func:`search` reports a shape it cannot read as a changed API rather than as
"no such cell type".

Three things this module refuses to do:

* **Invent a term.** A cell type with no CL identifier is reported as not in
  the ontology. The alternative -- matching to the nearest-sounding term --
  would attach a user's query to another cell type's data.
* **Hide a provisional term.** Provisional Cell Ontology (PCL) terms are
  included when asked for, and flagged, because they are not settled.
* **Imply a species.** The Cell Ontology is species-neutral. A term existing
  does not mean any resource has data for it in the organism chosen, which is
  what the tier layer decides.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from typing import Any, Callable

BASE = "https://www.ebi.ac.uk/ols4/api"
#: The ontologies searched. ``cl`` is the Cell Ontology; ``pcl`` is the
#: provisional one, included only when asked for and always flagged.
CELL_ONTOLOGY = "cl"
PROVISIONAL_ONTOLOGY = "pcl"
#: Anatomy, used for the cross-references a cell type carries.
ANATOMY_ONTOLOGY = "uberon"

TERM_PATTERN = re.compile(r"^(CL|PCL|UBERON)[:_](\d{7})$", re.IGNORECASE)


class NotInOntology(Exception):
    """The query names no term the ontology holds."""


@dataclass
class CellType:
    """One cell-type term."""

    term_id: str
    label: str
    definition: str = ""
    synonyms: tuple[str, ...] = ()
    ontology: str = CELL_ONTOLOGY
    #: True for a Provisional Cell Ontology term: usable, but not settled.
    provisional: bool = False
    obsolete: bool = False
    #: ``is_a`` parents, as (id, label).
    parents: tuple[tuple[str, str], ...] = ()
    #: Uberon anatomy terms this cell type is recorded in.
    anatomy: tuple[tuple[str, str], ...] = ()
    source_url: str = ""

    def badge(self) -> str:
        if self.obsolete:
            return "OBSOLETE TERM"
        if self.provisional:
            return "PROVISIONAL (PCL) — not a settled Cell Ontology term"
        return ""

    def as_dict(self) -> dict:
        return {"term_id": self.term_id, "label": self.label,
                "definition": self.definition,
                "synonyms": list(self.synonyms), "ontology": self.ontology,
                "provisional": self.provisional, "obsolete": self.obsolete,
                "parents": [list(p) for p in self.parents],
                "anatomy": [list(a) for a in self.anatomy],
                "badge": self.badge(), "source_url": self.source_url}


def normalise(term: str) -> str:
    """``cl_0000235`` and ``CL:0000235`` are the same term. Returns ``CL:...``."""
    match = TERM_PATTERN.match((term or "").strip())
    if not match:
        raise NotInOntology(
            f"{term!r} is not a cell-type identifier. They look like "
            f"CL:0000235 (macrophage).")
    return f"{match.group(1).upper()}:{match.group(2)}"


def _iri(term_id: str) -> str:
    """OLS identifies a term by its IRI, double-URL-encoded in the path."""
    from urllib.parse import quote
    base = ("http://purl.obolibrary.org/obo/" + term_id.replace(":", "_"))
    return quote(quote(base, safe=""), safe="")


def _ontology_of(term_id: str) -> str:
    prefix = term_id.split(":")[0].upper()
    return {"CL": CELL_ONTOLOGY, "PCL": PROVISIONAL_ONTOLOGY,
            "UBERON": ANATOMY_ONTOLOGY}.get(prefix, CELL_ONTOLOGY)


def _ask(url: str, *, offline: bool, refresh: bool = False,
         fetcher: Callable[..., dict] | None = None) -> dict:
    """One OLS request, through the cache."""
    from . import core_cache as cache
    from . import core_resources as resources

    if not refresh:
        held = cache.read(url, allow_stale=offline)
        if held is not None:
            return {"data": held.data, "release": held.release,
                    "from_cache": True, "note": cache.offline_note(held)
                    if offline else ""}
    if offline:
        raise NotInOntology(
            "Offline, and this ontology query is not in the cache. Nothing "
            "can be shown; that is not evidence the cell type does not exist.")

    call = fetcher or resources.fetch_json
    envelope = call(url)
    cache.write(url, envelope.get("data"), resource="ols",
                release=envelope.get("release", ""))
    return {"data": envelope.get("data"), "release":
            envelope.get("release", ""), "from_cache": False, "note": ""}


def _embedded(data: Any, key: str) -> list | None:
    """OLS4 returns JSON-HAL: the payload sits under ``_embedded``.

    Returns ``None`` when the answer holds no list where one was expected,
    and ``[]`` when it holds an empty one. The two must stay apart: an empty
    list means the ontology has nothing, while a missing one means the answer
    was not the shape we read -- and reporting the second as the first is how
    a changed API comes to look like an absent cell type.
    """
    if not isinstance(data, dict):
        return None
    block = data.get("_embedded")
    if isinstance(block, dict) and isinstance(block.get(key), list):
        return block[key]
    # Some OLS4 endpoints answer with a bare list under `elements`.
    for name in ("elements", key):
        if isinstance(data.get(name), list):
            return data[name]
    return None


def _text(value: Any) -> str:
    """OLS fields come back as a string, a list, or a {type, value} object."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, dict):
        return _text(value.get("value"))
    if isinstance(value, (list, tuple)):
        for item in value:
            text = _text(item)
            if text:
                return text
    return ""


def _strings(value: Any) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        return (value.strip(),) if value.strip() else ()
    if isinstance(value, dict):
        return _strings(value.get("value"))
    found = []
    for item in value if isinstance(value, (list, tuple)) else ():
        found.extend(_strings(item))
    seen, unique = set(), []
    for item in found:
        if item.lower() not in seen:
            seen.add(item.lower())
            unique.append(item)
    return tuple(unique)


def _term_from(row: dict) -> CellType:
    term_id = _text(row.get("curie") or row.get("obo_id")
                    or row.get("short_form", "").replace("_", ":"))
    if not term_id:
        raise NotInOntology(
            "The ontology service answered without a term identifier. This is "
            "an API change, not an absent cell type.")
    term_id = normalise(term_id)
    # OLS4 names this field differently depending on the endpoint:
    # /search answers with ontology_name, the term endpoints with ontologyId.
    # Reading only one of them made a provisional term look settled.
    ontology = (_text(row.get("ontologyId"))
                or _text(row.get("ontology_name"))
                or _ontology_of(term_id))
    return CellType(
        term_id=term_id,
        label=_text(row.get("label")) or term_id,
        definition=_text(row.get("definition") or row.get("description")),
        synonyms=_strings(row.get("synonym") or row.get("synonyms")),
        ontology=ontology.lower(),
        provisional=ontology.lower() == PROVISIONAL_ONTOLOGY,
        obsolete=bool(row.get("is_obsolete") or row.get("isObsolete")),
        source_url=f"https://www.ebi.ac.uk/ols4/ontologies/"
                   f"{ontology.lower()}/classes?obo_id={term_id}",
    )


def search(text: str, *, limit: int = 20, include_provisional: bool = False,
           offline: bool = False, fetcher: Callable[..., dict] | None = None
           ) -> dict:
    """Find cell-type terms matching a name.

    Returns a report, not a bare list: a search that found nothing and a
    search that could not be run need different words on screen.
    """
    from urllib.parse import quote

    query = (text or "").strip()
    if not query:
        return {"ok": False, "query": query, "results": [],
                "error": "Type a cell-type name, such as macrophage."}

    # An identifier typed into the search box is a lookup, not a search.
    try:
        term_id = normalise(query)
    except NotInOntology:
        term_id = ""
    if term_id:
        try:
            found = term(term_id, offline=offline, fetcher=fetcher)
        except NotInOntology as error:
            return {"ok": False, "query": query, "results": [],
                    "error": str(error)}
        return {"ok": True, "query": query, "results": [found.as_dict()],
                "count": 1, "method": "looked up by identifier",
                "limitations": _LIMITATIONS}

    ontologies = ([CELL_ONTOLOGY, PROVISIONAL_ONTOLOGY]
                  if include_provisional else [CELL_ONTOLOGY])
    url = (f"{BASE}/search?q={quote(query)}"
           f"&ontology={','.join(ontologies)}"
           f"&type=class&rows={max(1, min(int(limit), 100))}"
           f"&fieldList=iri,label,short_form,obo_id,ontology_name,"
           f"description,synonym,is_defining_ontology")

    try:
        answer = _ask(url, offline=offline, fetcher=fetcher)
    except NotInOntology as error:
        return {"ok": False, "query": query, "results": [],
                "error": str(error)}
    except Exception as error:          # a ResourceError subclass
        return {"ok": False, "query": query, "results": [],
                "error": str(error),
                "kind": getattr(error, "kind", "")}

    data = answer["data"] or {}
    rows = (data.get("response", {}).get("docs")
            if isinstance(data.get("response"), dict) else None)
    if rows is None:
        rows = _embedded(data, "terms")
    if rows is None:
        return {"ok": False, "query": query, "results": [],
                "error": ("The ontology service answered in a shape this "
                          "build does not read. That is an API change, not "
                          "an absent cell type.")}

    found = []
    for row in rows:
        try:
            item = _term_from(row if isinstance(row, dict) else {})
        except NotInOntology:
            continue
        if item.obsolete:
            continue
        found.append(item)

    return {
        "ok": True, "query": query,
        "results": [item.as_dict() for item in found],
        "count": len(found),
        "provisional_included": include_provisional,
        "provisional_count": sum(1 for item in found if item.provisional),
        "from_cache": answer.get("from_cache", False),
        "note": answer.get("note", ""),
        "method": (f"Ontology Lookup Service search of "
                   f"{', '.join(o.upper() for o in ontologies)}."),
        "limitations": _LIMITATIONS,
        "nothing_found": ("" if found else
                          f"No cell type in the Cell Ontology matches "
                          f"{query!r}. Nothing was matched approximately: a "
                          f"near-miss would attach your query to a different "
                          f"cell type's data."),
    }


def term(term_id: str, *, offline: bool = False,
         with_hierarchy: bool = True,
         fetcher: Callable[..., dict] | None = None) -> CellType:
    """One term in full, with its parents and anatomy cross-references."""
    identifier = normalise(term_id)
    ontology = _ontology_of(identifier)
    url = f"{BASE}/ontologies/{ontology}/terms/{_iri(identifier)}"
    answer = _ask(url, offline=offline, fetcher=fetcher)
    data = answer["data"] or {}
    rows = _embedded(data, "terms")
    row = rows[0] if rows else (data if isinstance(data, dict) else {})
    # `rows is None` means the answer was not the shape we read; `rows == []`
    # means the service says there is no such term. _term_from raises on the
    # first, which is what reports an API change rather than an absence.
    found = _term_from(row)

    if with_hierarchy:
        found = replace(
            found,
            parents=_parents(identifier, ontology, offline=offline,
                             fetcher=fetcher),
            anatomy=_anatomy(row))
    return found


def _parents(term_id: str, ontology: str, *, offline: bool,
             fetcher: Callable[..., dict] | None) -> tuple[tuple[str, str], ...]:
    """Direct ``is_a`` parents. Failure here loses the tree, not the term."""
    url = f"{BASE}/ontologies/{ontology}/terms/{_iri(term_id)}/parents"
    try:
        answer = _ask(url, offline=offline, fetcher=fetcher)
    except Exception:
        return ()
    found = []
    for row in (_embedded(answer["data"] or {}, "terms") or []):
        try:
            parent = _term_from(row)
        except NotInOntology:
            continue
        found.append((parent.term_id, parent.label))
    return tuple(found)


def _anatomy(row: dict) -> tuple[tuple[str, str], ...]:
    """Uberon terms named in a term's cross-references."""
    found = []
    for key in ("obo_xref", "oboXref", "cross_references"):
        for item in (row.get(key) or []):
            if not isinstance(item, dict):
                continue
            identifier = _text(item.get("id") or item.get("curie"))
            if identifier.upper().startswith("UBERON"):
                found.append((normalise(identifier),
                              _text(item.get("description")
                                    or item.get("label"))))
    return tuple(dict(found).items())


def descendants(term_id: str, *, limit: int = 100, offline: bool = False,
                fetcher: Callable[..., dict] | None = None) -> dict:
    """The cell types under a term, for walking the tree downwards."""
    identifier = normalise(term_id)
    ontology = _ontology_of(identifier)
    url = (f"{BASE}/ontologies/{ontology}/terms/{_iri(identifier)}"
           f"/hierarchicalDescendants?size={max(1, min(int(limit), 500))}")
    try:
        answer = _ask(url, offline=offline, fetcher=fetcher)
    except Exception as error:
        return {"ok": False, "term_id": identifier, "results": [],
                "error": str(error)}
    found = []
    for row in (_embedded(answer["data"] or {}, "terms") or []):
        try:
            item = _term_from(row)
        except NotInOntology:
            continue
        if not item.obsolete:
            found.append(item.as_dict())
    return {"ok": True, "term_id": identifier, "results": found,
            "count": len(found),
            "truncated": len(found) >= limit,
            "from_cache": answer.get("from_cache", False),
            "method": "OLS hierarchicalDescendants.",
            "limitations": ("The ontology's own hierarchy. A cell type being "
                            "a descendant says nothing about whether any "
                            "resource has data for it.")}


_LIMITATIONS = (
    "The Cell Ontology is species-neutral: a term existing does not mean any "
    "resource holds data for it in the organism you chose. Cell-type "
    "definitions also differ between studies, so a dataset annotated with a "
    "term may not mean quite what another dataset means by it; the source "
    "dataset and its annotation method are shown with the data, not hidden "
    "behind the term. Nothing is matched approximately."
)


def status() -> dict:
    return {
        "service": "EMBL-EBI Ontology Lookup Service (OLS4)",
        "ontologies": {"cl": "Cell Ontology (the master vocabulary)",
                       "pcl": "Provisional Cell Ontology (flagged, opt-in)",
                       "uberon": "Uberon anatomy (cross-references only)"},
        "licence": "CC BY 4.0",
        "method": ("Terms, synonyms and hierarchy are read from OLS and "
                   "cached. Identifiers are what the Census is filtered on, "
                   "so the identifier is what travels, never the name."),
        "limitations": (_LIMITATIONS + " The OLS4 endpoint shape could not be "
                        "verified when this module was written (EBI rate-"
                        "limited the check), so a shape this build cannot "
                        "read is reported as a changed API rather than as an "
                        "absent cell type."),
    }
