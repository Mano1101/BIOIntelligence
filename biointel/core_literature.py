"""Biomedical literature discovery and cautious candidate evidence extraction.

Search results and text-mined candidates are discovery aids. They are not
validated molecular interactions or causal evidence.
"""
from __future__ import annotations
import re
import requests
import xml.etree.ElementTree as ET

SEARCH_URL = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
from .version import APP_VERSION as _APP_VERSION

#: Sent to public services so they can see which build is calling.
#: Built from the application version rather than written out, so a
#: release does not quietly keep announcing an old one.
USER_AGENT = f"BIOINTELLIGENCE/{_APP_VERSION} (literature discovery)"

def _clean_text(value):
    return re.sub(r"\s+", " ", str(value or "")).strip()

def search_literature(query: str, page_size: int = 25, sort: str = "RELEVANCE",
                      open_access_only: bool = False, timeout: int = 30) -> dict:
    """Search Europe PMC and return bibliographic metadata and abstracts."""
    query = _clean_text(query)
    if not query:
        raise ValueError("Enter a literature search query.")
    if not 1 <= int(page_size) <= 100:
        raise ValueError("Page size must be between 1 and 100.")
    if sort not in {"RELEVANCE", "FIRST_PDATE_D", "CITED"}:
        raise ValueError("Unsupported sort option.")
    terms = query
    if open_access_only:
        terms = f"({terms}) AND OPEN_ACCESS:y"
    params = {"query": terms, "format": "json", "resultType": "core",
              "pageSize": int(page_size)}
    # Europe PMC sorts through its own `sort` parameter, "<field> asc|desc".
    # Sorting by date used to be folded into the query as
    # "... AND FIRST_PDATE_D:[* TO *] sort_date:y"; FIRST_PDATE_D is a sort
    # field, not a searchable one, so that clause matched nothing and
    # "newest first" came back empty.
    if sort == "FIRST_PDATE_D":
        params["sort"] = "P_PDATE_D desc"
    elif sort == "CITED":
        params["sort"] = "CITED desc"
    try:
        response = requests.get(SEARCH_URL, params=params, timeout=timeout,
                                headers={"User-Agent": USER_AGENT,
                                         "Accept": "application/json"})
        response.raise_for_status()
        payload = response.json()
    except requests.RequestException as exc:
        raise RuntimeError(f"Europe PMC search failed: {exc}") from exc
    except ValueError as exc:
        raise RuntimeError("Europe PMC returned invalid JSON.") from exc
    result_list = payload.get("resultList") or {}
    articles = []
    for item in result_list.get("result") or []:
        if not isinstance(item, dict):
            continue
        pmid = str(item.get("pmid") or "")
        pmcid = str(item.get("pmcid") or "")
        doi = str(item.get("doi") or "")
        abstract = _clean_text(item.get("abstractText"))
        articles.append({
            "title": _clean_text(item.get("title")),
            "author_string": _clean_text(item.get("authorString")),
            "journal": _clean_text(item.get("journalTitle") or item.get("journalInfo", {}).get("journal", {}).get("title", "")),
            "year": _clean_text(item.get("pubYear")),
            "first_publication_date": _clean_text(item.get("firstPublicationDate")),
            "pmid": pmid, "pmcid": pmcid, "doi": doi,
            "abstract": abstract,
            "is_open_access": str(item.get("isOpenAccess") or "").upper() == "Y",
            "publication_type": _clean_text(item.get("pubType")),
            "source": _clean_text(item.get("source")),
            "article_url": (f"https://europepmc.org/article/MED/{pmid}" if pmid else
                            f"https://europepmc.org/article/PMC/{pmcid}" if pmcid else
                            f"https://doi.org/{doi}" if doi else ""),
        })
    return {"query": query, "hit_count": int(payload.get("hitCount") or 0),
            "returned": len(articles), "articles": articles,
            "database": "Europe PMC"}

def _find_mentions(text: str, entity: str):
    if not entity:
        return []
    try:
        pattern = re.compile(r"(?<![A-Za-z0-9])" + re.escape(entity) +
                             r"(?![A-Za-z0-9])", re.IGNORECASE)
    except re.error:
        return []
    return [m.span() for m in pattern.finditer(text)]

def extract_pair_candidates(articles: list[dict], entity_a: str, entity_b: str,
                             window: int = 220) -> list[dict]:
    """Find abstract passages co-mentioning two entities and contextual verbs.

    The returned relation is always a candidate for human review, never a
    database-ready signed interaction.
    """
    a, b = _clean_text(entity_a), _clean_text(entity_b)
    if not a or not b or a.casefold() == b.casefold():
        raise ValueError("Provide two distinct, nonblank entity names.")
    if not 40 <= int(window) <= 1000:
        raise ValueError("Context window must be between 40 and 1000 characters.")
    candidates=[]
    relation_terms = {
        "physical_interaction": r"\b(bind(?:s|ing)?|interact(?:s|ed|ing)?|complex formation|co[- ]?immunoprecipitation)\b",
        "activation": r"\b(activat(?:e|es|ed|ion|ing)|stimulat(?:e|es|ed|ion|ing))\b",
        "inhibition": r"\b(inhibit(?:s|ed|ion|ing)|suppress(?:es|ed|ion)|block(?:s|ed|ing))\b",
        "phosphorylation": r"\b(phosphorylat(?:e|es|ed|ion|ing))\b",
        "transcriptional_regulation": r"\b(transcription(?:ally)? regulat(?:e|es|ed|ion|ing)|upregulat(?:e|es|ed|ion|ing)|downregulat(?:e|es|ed|ion|ing))\b",
    }
    for article in articles:
        abstract = _clean_text(article.get("abstract"))
        if not abstract:
            continue
        spans_a, spans_b = _find_mentions(abstract,a), _find_mentions(abstract,b)
        if not spans_a or not spans_b:
            continue
        pair_spans=[]
        for sa in spans_a:
            for sb in spans_b:
                left=min(sa[0],sb[0]); right=max(sa[1],sb[1])
                if right-left <= int(window)*2:
                    pair_spans.append((max(0,left-int(window)//2),
                                       min(len(abstract),right+int(window)//2)))
        seen=set()
        for start,end in pair_spans:
            snippet=abstract[start:end]
            if snippet in seen: continue
            seen.add(snippet)
            terms=[name for name,pat in relation_terms.items()
                   if re.search(pat,snippet,re.IGNORECASE)]
            candidates.append({
                "entity_a":a,"entity_b":b,"candidate_relation_terms":terms,
                "review_status":"needs_manual_review",
                "passage":snippet,
                "pmid":article.get("pmid",""),"pmcid":article.get("pmcid",""),
                "doi":article.get("doi",""),"title":article.get("title",""),
                "year":article.get("year",""),"article_url":article.get("article_url",""),
                "source_database":"Europe PMC",
                "interpretation":"Abstract co-mention/context candidate only; inspect the paper and methods."
            })
    return candidates

def validate_citation_fields(article: dict) -> dict:
    """Basic metadata completeness check, not a verification of paper contents."""
    identifiers=[]
    for key in ("pmid","pmcid","doi"):
        value=_clean_text(article.get(key))
        if value: identifiers.append(key)
    missing=[key for key in ("title","year") if not _clean_text(article.get(key))]
    return {"has_stable_identifier":bool(identifiers),"identifier_types":identifiers,
            "missing_metadata":missing,
            "metadata_status":"metadata_present" if identifiers and not missing else "incomplete_metadata",
            "warning":"Identifier and metadata presence do not verify the cited claims."}

def fulltext_xml_to_text(xml_text: str) -> str:
    """Extract readable text from an explicitly supplied OA JATS XML payload."""
    try:
        root=ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise ValueError("The supplied full-text XML is not well formed.") from exc
    return _clean_text(" ".join(node.text or "" for node in root.iter()))


# --------------------------------------------------------------- PubMed
# The Literature panel searches PubMed itself (its provenance line records
# "NCBI PubMed E-utilities"), which is a different service from the Europe PMC
# search above. The function it called did not exist, so the Search button
# raised AttributeError -- and Qt swallows exceptions raised inside a slot, so
# the button simply did nothing.
EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
# NCBI asks every program to identify itself with tool and email, and allows
# three requests a second without an API key. One search is two requests.
EUTILS_TOOL = "BIOINTELLIGENCE"
EUTILS_METHOD = ("NCBI PubMed searched with E-utilities esearch; records fetched "
                 "with efetch and parsed from PubMed XML")
EUTILS_LIMITS = (
    "PubMed indexes the biomedical literature; a hit is a published record, not "
    "evidence that a claim is correct. Relevance ranking is NCBI's. Records "
    "without an abstract in PubMed show none here. Without an NCBI API key this "
    "shared service allows three requests a second and may rate-limit bursts.")


def _text(node, path: str) -> str:
    found = node.find(path)
    return _clean_text("".join(found.itertext())) if found is not None else ""


def _pubmed_date(article) -> str:
    """A readable date from whichever of PubMed's date forms is present."""
    for path in ("MedlineCitation/Article/Journal/JournalIssue/PubDate",
                 "MedlineCitation/Article/ArticleDate"):
        node = article.find(path)
        if node is None:
            continue
        year = _text(node, "Year")
        if year:
            month = _text(node, "Month")
            day = _text(node, "Day")
            return " ".join(part for part in (year, month, day) if part)
        medline = _text(node, "MedlineDate")   # e.g. "2019 Nov-Dec"
        if medline:
            return medline
    return ""


def _pubmed_authors(article) -> list[str]:
    names = []
    for author in article.findall("MedlineCitation/Article/AuthorList/Author"):
        collective = _text(author, "CollectiveName")
        if collective:
            names.append(collective)
            continue
        last = _text(author, "LastName")
        initials = _text(author, "Initials")
        if last:
            names.append(f"{last} {initials}".strip())
    return names


def _pubmed_abstract(article) -> str:
    """PubMed splits structured abstracts into labelled sections; keep labels."""
    parts = []
    for section in article.findall("MedlineCitation/Article/Abstract/AbstractText"):
        body = _clean_text("".join(section.itertext()))
        if not body:
            continue
        label = _clean_text(section.get("Label") or "")
        parts.append(f"{label}: {body}" if label else body)
    return " ".join(parts)


def _pubmed_doi(article) -> str:
    for path in ("PubmedData/ArticleIdList/ArticleId",
                 "MedlineCitation/Article/ELocationID"):
        for node in article.findall(path):
            kind = (node.get("IdType") or node.get("EIdType") or "").lower()
            if kind == "doi":
                return _clean_text("".join(node.itertext()))
    return ""


def parse_pubmed_xml(xml_text: str) -> list[dict]:
    """Turn an efetch PubmedArticleSet into the records the panel displays."""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise RuntimeError(f"PubMed returned XML that could not be parsed: {exc}") from exc
    articles = []
    for article in root.findall("PubmedArticle"):
        pmid = _text(article, "MedlineCitation/PMID")
        if not pmid:
            continue
        journal = (_text(article, "MedlineCitation/Article/Journal/ISOAbbreviation")
                   or _text(article, "MedlineCitation/Article/Journal/Title"))
        articles.append({
            "pmid": pmid,
            "title": _text(article, "MedlineCitation/Article/ArticleTitle"),
            "journal": journal,
            "pubdate": _pubmed_date(article),
            "authors": _pubmed_authors(article),
            "abstract": _pubmed_abstract(article),
            "doi": _pubmed_doi(article),
            "url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
        })
    return articles


def search_pubmed(query: str, max_results: int = 10, *, email: str = "",
                  api_key: str = "", timeout: int = 30) -> dict:
    """Search PubMed and return the matching records, most relevant first.

    Two calls: esearch for the PMIDs and the total match count, then efetch for
    the records themselves. Order is preserved, so the table reads in NCBI's
    relevance order.
    """
    query = _clean_text(query)
    if not query:
        raise ValueError("Enter a PubMed search query.")
    max_results = int(max_results)
    if not 1 <= max_results <= 100:
        raise ValueError("Ask for between 1 and 100 results.")

    common = {"db": "pubmed", "tool": EUTILS_TOOL}
    if email.strip():
        common["email"] = email.strip()
    if api_key.strip():
        common["api_key"] = api_key.strip()
    headers = {"User-Agent": USER_AGENT}

    try:
        found = requests.get(f"{EUTILS}/esearch.fcgi", timeout=timeout, headers=headers,
                             params={**common, "term": query, "retmax": max_results,
                                     "retmode": "json", "sort": "relevance"})
        found.raise_for_status()
        payload = found.json()
    except requests.RequestException as exc:
        raise RuntimeError(f"Could not reach PubMed ({exc.__class__.__name__}). "
                           "Check your internet connection.") from exc
    except ValueError as exc:
        raise RuntimeError("PubMed returned a search response that was not valid JSON.") from exc

    result = payload.get("esearchresult") or {}
    if result.get("ERROR"):
        raise RuntimeError(f"PubMed rejected the query: {result['ERROR']}")
    pmids = [str(i) for i in (result.get("idlist") or []) if str(i).strip()]
    total = int(str(result.get("count") or 0) or 0)

    articles = []
    if pmids:
        try:
            records = requests.get(f"{EUTILS}/efetch.fcgi", timeout=timeout, headers=headers,
                                   params={**common, "id": ",".join(pmids),
                                           "retmode": "xml"})
            records.raise_for_status()
        except requests.RequestException as exc:
            raise RuntimeError(f"PubMed found {total} matches but the records could not be "
                               f"fetched ({exc.__class__.__name__}).") from exc
        by_pmid = {a["pmid"]: a for a in parse_pubmed_xml(records.text)}
        articles = [by_pmid[p] for p in pmids if p in by_pmid]

    return {"query": query, "total_matches": total, "returned": len(articles),
            "articles": articles, "database": "PubMed",
            "method": EUTILS_METHOD, "limitations": EUTILS_LIMITS}
