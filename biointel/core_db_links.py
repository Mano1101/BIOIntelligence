"""Turn a pasted database link into an identifier, or refuse it.

A researcher's working memory is a browser tab, not an accession. This module
takes the URL from that tab, works out which database it belongs to and what
identifier it names, and hands back something the rest of the application can
query through an official API.

What it deliberately does not do is read the page. A pasted link is not a
licence to fetch arbitrary HTML and scrape it: the host has to be on the list
below, the identifier has to match that host's own format, and the data then
comes from that database's API. Scraping would break the moment a page was
redesigned, and it would quietly produce whatever the new layout happened to
look like.

The allowlist is also the security boundary. An unknown host is rejected with
a message naming what is supported, never followed.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import parse_qs, unquote, urlparse

#: The accession shapes each database uses, so a link that names something
#: the wrong shape is caught here rather than by a failed API call.
PATTERNS = {
    "uniprot": r"(?:[OPQ][0-9][A-Z0-9]{3}[0-9]|[A-NR-Z][0-9](?:[A-Z][A-Z0-9]{2}[0-9]){1,2})(?:-\d+)?",
    "ensembl": r"ENS[A-Z]*[GTPR]\d{6,}(?:\.\d+)?",
    "pdb": r"[0-9][A-Za-z0-9]{3}",
    "reactome": r"R-[A-Z]{3}-\d+(?:\.\d+)?",
    "go": r"GO[:_]\d{7}",
    "chembl": r"CHEMBL\d+",
    "pubmed": r"\d{1,9}",
    "pmc": r"PMC\d{4,}",
    "ncbi_gene": r"\d{1,9}",
    "hgnc": r"HGNC[:_]\d+",
    "interpro": r"IPR\d{6}",
    "pfam": r"PF\d{5}",
    "string": r"\d+\.[A-Za-z0-9_.]+",
    "alphafold": r"AF-[A-Z0-9]+-F\d+",
    "hpa": r"ENSG\d{11}",
    "opentargets": r"ENSG\d{11}",
    "geo": r"G(?:SE|SM|PL|DS)\d+",
    "sra": r"[SED]R[APRSX]\d+",
    "idr": r"idr\d{4}-[a-z]+-[a-z]+",
    "cellosaurus": r"CVCL_[A-Z0-9]+",
}


@dataclass(frozen=True)
class Source:
    """One supported database: how to recognise its links and query it."""
    key: str
    name: str
    hosts: tuple[str, ...]
    #: Patterns tried in order against the URL path and query.
    paths: tuple[str, ...]
    id_kind: str
    api: str                 # how the identifier becomes an API URL
    page: str                # how it becomes a human-readable page URL
    licence: str
    note: str = ""


#: Every database a pasted link may name. Adding one here is what makes it
#: supported: the parser, the GUI's list of what works, and the tests all read
#: this table, so there is one place to change and nothing to keep in step.
SOURCES: tuple[Source, ...] = (
    Source(
        key="uniprot", name="UniProt", hosts=("uniprot.org", "www.uniprot.org",
                                              "rest.uniprot.org"),
        paths=(r"/uniprotkb/(?P<id>{uniprot})", r"/uniprot/(?P<id>{uniprot})",
               r"/(?P<id>{uniprot})(?:\.(?:json|txt|fasta|xml))?$"),
        id_kind="uniprot",
        api="https://rest.uniprot.org/uniprotkb/{id}.json",
        page="https://www.uniprot.org/uniprotkb/{id}/entry",
        licence="CC BY 4.0",
        note="Reviewed (Swiss-Prot) and unreviewed (TrEMBL) entries are "
             "labelled differently; unreviewed annotation may be predicted."),
    Source(
        key="ensembl", name="Ensembl",
        hosts=("ensembl.org", "www.ensembl.org", "rest.ensembl.org",
               "useast.ensembl.org", "asia.ensembl.org"),
        paths=(r"[?&]g=(?P<id>{ensembl})", r"[?&]t=(?P<id>{ensembl})",
               r"/id/(?P<id>{ensembl})", r"/(?P<id>{ensembl})"),
        id_kind="ensembl",
        api="https://rest.ensembl.org/lookup/id/{id}?content-type=application/json;expand=0",
        page="https://www.ensembl.org/id/{id}",
        licence="Open (Ensembl terms)"),
    Source(
        key="pdb", name="RCSB PDB",
        hosts=("rcsb.org", "www.rcsb.org", "files.rcsb.org", "data.rcsb.org",
               "pdbe.org", "www.ebi.ac.uk"),
        paths=(r"/structure/(?P<id>{pdb})", r"/entry/pdb/(?P<id>{pdb})",
               r"/pdbe/entry/pdb/(?P<id>{pdb})",
               r"/download/(?P<id>{pdb})\.(?:pdb|cif)",
               r"[?&]pdbId=(?P<id>{pdb})"),
        id_kind="pdb",
        api="https://data.rcsb.org/rest/v1/core/entry/{id}",
        page="https://www.rcsb.org/structure/{id}",
        licence="CC0 1.0",
        note="An experimentally determined structure. Never to be mixed with "
             "a predicted model."),
    Source(
        key="alphafold", name="AlphaFold DB",
        hosts=("alphafold.ebi.ac.uk",),
        paths=(r"/entry/(?P<id>{uniprot})", r"/files/(?P<id>{alphafold})",
               r"/(?P<id>{uniprot})$"),
        id_kind="uniprot",
        api="https://alphafold.ebi.ac.uk/api/prediction/{id}",
        page="https://alphafold.ebi.ac.uk/entry/{id}",
        licence="CC BY 4.0",
        note="A predicted structure. It carries a per-residue confidence and "
             "it is not experimental evidence."),
    Source(
        key="reactome", name="Reactome",
        hosts=("reactome.org", "www.reactome.org"),
        paths=(r"/content/detail/(?P<id>{reactome})",
               r"/PathwayBrowser/#/(?P<id>{reactome})",
               r"[?&]ID=(?P<id>{reactome})", r"/(?P<id>{reactome})"),
        id_kind="reactome",
        api="https://reactome.org/ContentService/data/query/{id}",
        page="https://reactome.org/content/detail/{id}",
        licence="CC BY 4.0"),
    Source(
        key="go", name="Gene Ontology / QuickGO",
        hosts=("amigo.geneontology.org", "geneontology.org",
               "www.ebi.ac.uk", "ebi.ac.uk"),
        paths=(r"/amigo/term/(?P<id>{go})", r"/QuickGO/term/(?P<id>{go})",
               r"/(?P<id>{go})"),
        id_kind="go",
        api="https://www.ebi.ac.uk/QuickGO/services/ontology/go/terms/{id}",
        page="https://www.ebi.ac.uk/QuickGO/term/{id}",
        licence="CC BY 4.0"),
    Source(
        key="string", name="STRING",
        hosts=("string-db.org", "www.string-db.org"),
        paths=(r"[?&]identifiers=(?P<id>[^&]+)",
               r"/network/(?P<id>{string})", r"/protein/(?P<id>{string})"),
        id_kind="free",
        api="https://string-db.org/api/json/network?identifiers={id}",
        page="https://string-db.org/network/{id}",
        licence="CC BY 4.0",
        note="A STRING combined score mixes experimental and predicted "
             "channels; the channels are reported separately."),
    Source(
        key="opentargets", name="Open Targets",
        hosts=("platform.opentargets.org", "www.opentargets.org",
               "api.platform.opentargets.org"),
        paths=(r"/target/(?P<id>{opentargets})",
               r"/disease/(?P<id>EFO_\d+)", r"/(?P<id>{opentargets})"),
        id_kind="ensembl_gene",
        api="https://api.platform.opentargets.org/api/v4/graphql",
        page="https://platform.opentargets.org/target/{id}",
        licence="CC0 1.0",
        note="Disease association is research context, never a diagnosis."),
    Source(
        key="chembl", name="ChEMBL",
        hosts=("ebi.ac.uk", "www.ebi.ac.uk"),
        paths=(r"/chembl/.*?(?P<id>{chembl})", r"/(?P<id>{chembl})"),
        id_kind="chembl",
        api="https://www.ebi.ac.uk/chembl/api/data/molecule/{id}.json",
        page="https://www.ebi.ac.uk/chembl/compound_report_card/{id}/",
        licence="CC BY-SA 3.0"),
    Source(
        key="hpa", name="Human Protein Atlas",
        hosts=("proteinatlas.org", "www.proteinatlas.org"),
        paths=(r"/(?P<id>{hpa})-",  r"/(?P<id>{hpa})"),
        id_kind="ensembl_gene",
        api="https://www.proteinatlas.org/{id}.json",
        page="https://www.proteinatlas.org/{id}",
        licence="CC BY-SA 3.0",
        note="Subcellular location from immunofluorescence, with its own "
             "reliability score."),
    Source(
        key="interpro", name="InterPro",
        hosts=("ebi.ac.uk", "www.ebi.ac.uk"),
        paths=(r"/interpro/entry/InterPro/(?P<id>{interpro})",
               r"/interpro/protein/UniProt/(?P<id>{uniprot})",
               r"/(?P<id>{interpro})"),
        id_kind="interpro",
        api="https://www.ebi.ac.uk/interpro/api/entry/interpro/{id}",
        page="https://www.ebi.ac.uk/interpro/entry/InterPro/{id}/",
        licence="CC0 1.0"),
    Source(
        key="pubmed", name="PubMed",
        hosts=("pubmed.ncbi.nlm.nih.gov", "www.ncbi.nlm.nih.gov"),
        paths=(r"/pubmed/(?P<id>{pubmed})", r"^/(?P<id>{pubmed})/?$",
               r"[?&]term=(?P<id>{pubmed})"),
        id_kind="pubmed",
        api="https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"
            "?db=pubmed&retmode=json&id={id}",
        page="https://pubmed.ncbi.nlm.nih.gov/{id}/",
        licence="Abstracts under publisher terms"),
    Source(
        key="pmc", name="Europe PMC",
        hosts=("europepmc.org", "www.ebi.ac.uk", "ncbi.nlm.nih.gov",
               "www.ncbi.nlm.nih.gov", "pmc.ncbi.nlm.nih.gov"),
        paths=(r"/article/MED/(?P<id>{pubmed})",
               r"/articles?/(?P<id>{pmc})", r"/(?P<id>{pmc})"),
        id_kind="pmc",
        api="https://www.ebi.ac.uk/europepmc/webservices/rest/search"
            "?query={id}&format=json",
        page="https://europepmc.org/article/PMC/{id}",
        licence="Varies by article"),
    Source(
        key="geo", name="NCBI GEO",
        hosts=("ncbi.nlm.nih.gov", "www.ncbi.nlm.nih.gov"),
        paths=(r"[?&]acc=(?P<id>{geo})", r"/(?P<id>{geo})"),
        id_kind="geo",
        api="https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
            "?db=gds&retmode=json&term={id}",
        page="https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc={id}",
        licence="Public, submitter terms"),
    Source(
        key="idr", name="Image Data Resource",
        hosts=("idr.openmicroscopy.org",),
        paths=(r"/(?P<id>{idr})", r"[?&]study=(?P<id>{idr})"),
        id_kind="idr",
        api="https://idr.openmicroscopy.org/api/v0/m/screens/",
        page="https://idr.openmicroscopy.org/search/?query=Name:{id}",
        licence="CC BY 4.0"),
    Source(
        key="cellosaurus", name="Cellosaurus",
        hosts=("web.expasy.org", "api.cellosaurus.org", "www.cellosaurus.org"),
        paths=(r"/cellosaurus/(?P<id>{cellosaurus})", r"/(?P<id>{cellosaurus})"),
        id_kind="cellosaurus",
        api="https://api.cellosaurus.org/cell-line/{id}?format=json",
        page="https://www.cellosaurus.org/{id}",
        licence="CC BY 4.0"),
)

BY_KEY = {source.key: source for source in SOURCES}


def supported() -> list[dict]:
    """The databases a pasted link may name, for the GUI and the docs."""
    return [{"key": s.key, "name": s.name, "hosts": list(s.hosts),
             "identifier": s.id_kind, "licence": s.licence, "note": s.note}
            for s in SOURCES]


def _expand(pattern: str) -> str:
    """Substitute the accession shapes into a path pattern."""
    out = pattern
    for name, shape in PATTERNS.items():
        out = out.replace("{" + name + "}", shape)
    out = out.replace("{ensembl_gene}", PATTERNS["hpa"])
    return out


@dataclass(frozen=True)
class Reference:
    """A resolved pointer into one database."""
    source: str
    source_name: str
    identifier: str
    api_url: str
    page_url: str
    licence: str
    note: str
    from_url: str = ""

    def as_dict(self) -> dict:
        return {"source": self.source, "source_name": self.source_name,
                "identifier": self.identifier, "api_url": self.api_url,
                "page_url": self.page_url, "licence": self.licence,
                "note": self.note, "from_url": self.from_url}


class UnsupportedLink(ValueError):
    """The host is not on the allowlist, or the link names no identifier."""


def _host_of(url: str) -> str:
    parsed = urlparse(url if "//" in url else f"https://{url}")
    return (parsed.hostname or "").lower().lstrip(".")


def _candidates(host: str) -> list[Source]:
    """Sources whose hosts match, most specific host first.

    Several databases live under www.ebi.ac.uk, so the host alone does not
    identify one and the path has to decide. Ordering by host length puts the
    specific hosts (alphafold.ebi.ac.uk) ahead of the shared ones.
    """
    matches = [s for s in SOURCES
               if any(host == h or host.endswith("." + h) for h in s.hosts)]
    return sorted(matches, key=lambda s: -max(len(h) for h in s.hosts
                                               if host == h or host.endswith("." + h)))


def resolve_url(url: str) -> Reference:
    """Work out which database a link names and which record in it.

    Raises `UnsupportedLink` with a message naming what is supported, rather
    than guessing or fetching the page.
    """
    text = (url or "").strip()
    if not text:
        raise UnsupportedLink("No link was given.")
    if not re.match(r"^(?:https?://|[a-z0-9.-]+\.[a-z]{2,}/)", text, re.I):
        raise UnsupportedLink(
            f"{text!r} is not a web link. Paste the address of a database "
            "page, or type the identifier on its own.")
    parsed = urlparse(text if "//" in text else f"https://{text}")
    if parsed.scheme and parsed.scheme not in ("http", "https"):
        raise UnsupportedLink(
            f"Only http and https links are followed; this one is "
            f"{parsed.scheme!r}.")
    host = _host_of(text)
    if not host:
        raise UnsupportedLink(f"{text!r} has no host to check.")

    candidates = _candidates(host)
    if not candidates:
        raise UnsupportedLink(
            f"{host} is not one of the databases this application reads. "
            "Supported: " + ", ".join(sorted(s.name for s in SOURCES)) + ".")

    # The fragment carries the identifier in Reactome's pathway browser, and
    # the query carries it in Ensembl and GEO, so all three parts are searched.
    searchable = unquote(parsed.path) + ("?" + unquote(parsed.query)
                                         if parsed.query else "")
    if parsed.fragment:
        searchable += "#" + unquote(parsed.fragment)

    for source in candidates:
        for pattern in source.paths:
            found = re.search(_expand(pattern), searchable, re.IGNORECASE)
            if not found:
                continue
            identifier = found.group("id")
            identifier = _normalise(source, identifier)
            return Reference(
                source=source.key, source_name=source.name,
                identifier=identifier,
                api_url=source.api.format(id=identifier),
                page_url=source.page.format(id=identifier),
                licence=source.licence, note=source.note, from_url=text)

    names = ", ".join(sorted({s.name for s in candidates}))
    raise UnsupportedLink(
        f"{host} is supported ({names}), but this link names no identifier "
        "this application recognises. Open the record's own page and paste "
        "that address, or type the identifier on its own.")


def _normalise(source: Source, identifier: str) -> str:
    """Put an identifier in the shape its own database uses."""
    if source.id_kind in ("uniprot", "ensembl", "pdb", "chembl", "geo",
                          "interpro", "cellosaurus", "ensembl_gene"):
        identifier = identifier.upper()
    if source.id_kind == "go":
        identifier = identifier.upper().replace("_", ":")
    if source.key == "alphafold" and identifier.startswith("AF-"):
        identifier = identifier.split("-")[1]
    if source.id_kind == "pmc":
        identifier = identifier.upper()
    return identifier


def resolve_identifier(text: str) -> list[Reference]:
    """Work out which databases a bare identifier could belong to.

    A typed accession carries no host, so more than one answer is possible --
    ENSG belongs to Ensembl, the Human Protein Atlas and Open Targets at
    once. All of them are returned, most likely first, and the caller asks
    the user rather than picking silently.
    """
    value = (text or "").strip()
    if not value:
        raise UnsupportedLink("No identifier was given.")
    if re.match(r"^(?:https?://|[a-z0-9.-]+\.[a-z]{2,}/)", value, re.I):
        return [resolve_url(value)]

    found: list[Reference] = []
    for source in SOURCES:
        shape = PATTERNS.get(source.id_kind)
        if source.id_kind == "ensembl_gene":
            shape = PATTERNS["hpa"]
        if not shape or not re.fullmatch(shape, value, re.IGNORECASE):
            continue
        # A bare number matches PubMed and NCBI Gene equally; neither is a
        # safe guess, so they are offered rather than chosen.
        identifier = _normalise(source, value)
        found.append(Reference(
            source=source.key, source_name=source.name, identifier=identifier,
            api_url=source.api.format(id=identifier),
            page_url=source.page.format(id=identifier),
            licence=source.licence, note=source.note))
    if not found:
        raise UnsupportedLink(
            f"{value!r} does not look like an accession from any database "
            "this application reads. A gene symbol such as EGFR goes in the "
            "gene box; an accession such as P00533 goes here.")
    order = {"uniprot": 0, "ensembl": 1, "pdb": 2, "reactome": 3, "go": 4,
             "chembl": 5, "hpa": 6, "opentargets": 7}
    found.sort(key=lambda r: order.get(r.source, 99))
    return found


def gene_symbol_query(symbol: str, organism: str = "9606") -> Reference:
    """A UniProt search for a gene symbol, reviewed entries first.

    Organism defaults to human. The search is restricted to reviewed entries
    because an unreviewed hit for a well-known gene is almost always the
    wrong record, and the caller can widen it.
    """
    clean = re.sub(r"[^A-Za-z0-9._-]", "", (symbol or "").strip())
    if not clean:
        raise UnsupportedLink("No gene symbol was given.")
    query = (f"https://rest.uniprot.org/uniprotkb/search?query=gene_exact:"
             f"{clean}+AND+organism_id:{organism}+AND+reviewed:true"
             "&format=json&size=5")
    return Reference(
        source="uniprot", source_name="UniProt", identifier=clean,
        api_url=query,
        page_url=f"https://www.uniprot.org/uniprotkb?query={clean}",
        licence=BY_KEY["uniprot"].licence,
        note="A gene symbol is not unique across organisms; this search is "
             f"restricted to organism {organism} and to reviewed entries.")


def reference() -> list[dict]:
    """What the allowlist rests on."""
    return [
        {"what": "why the identifier is extracted rather than the page read",
         "citation": "Each database here publishes a programmatic interface "
                     "with a stated licence and version. Reading the HTML "
                     "instead would return whatever the current page layout "
                     "happens to be, with no version and no licence.",
         "doi": ""},
        {"what": "UniProt accession format",
         "citation": "UniProt Consortium. UniProt: the Universal Protein "
                     "Knowledgebase. Accession numbers follow the published "
                     "pattern used here.",
         "doi": "10.1093/nar/gkac1052"},
    ]
