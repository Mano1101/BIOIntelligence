"""Reactome knowledgebase integration for pathway context and disease annotations.

Reactome analysis results are knowledgebase over-representation results. They are
not causal proof and are not converted automatically into activation/inhibition edges.
"""
from __future__ import annotations

import requests

ANALYSIS_BASE = "https://reactome.org/AnalysisService"
CONTENT_BASE = "https://reactome.org/ContentService"
from .version import APP_VERSION as _APP_VERSION

#: Sent to public services so they can see which build is calling.
#: Built from the application version rather than written out, so a
#: release does not quietly keep announcing an old one.
USER_AGENT = f"BIOINTELLIGENCE/{_APP_VERSION} (research desktop application)"


def _request(method, url, timeout=35, **kwargs):
    headers = kwargs.pop("headers", {})
    headers.setdefault("User-Agent", USER_AGENT)
    try:
        response = requests.request(method, url, timeout=timeout, headers=headers, **kwargs)
        response.raise_for_status()
    except requests.RequestException as exc:
        raise RuntimeError(f"Reactome request failed: {exc}") from exc
    return response


def analyse_identifiers(identifiers, species="9606", page_size=100,
                        include_disease=True):
    """Submit gene/protein identifiers to Reactome over-representation analysis."""
    cleaned=[]
    seen=set()
    for raw in identifiers or []:
        item=str(raw).strip()
        if item and item.upper() not in seen:
            seen.add(item.upper())
            cleaned.append(item)
    if len(cleaned)<2:
        raise ValueError("Provide at least two nonblank identifiers.")
    if not str(species).strip():
        raise ValueError("A Reactome species/taxonomy identifier is required.")
    body="#BIOINTELLIGENCE\n"+"\n".join(cleaned)
    params={"pageSize":max(1,min(int(page_size),500)),"page":1,
            "species":str(species),"includeDisease":str(bool(include_disease)).lower()}
    url=f"{ANALYSIS_BASE}/identifiers/"
    response=_request("POST",url,headers={"Content-Type":"text/plain","Accept":"application/json"},
                      params=params,data=body)
    try:
        raw=response.json()
    except ValueError as exc:
        raise RuntimeError("Reactome returned a response that was not valid JSON.") from exc
    summary=raw.get("summary") or {}
    token=summary.get("token")
    pathways=[]
    for item in raw.get("pathways") or []:
        if not isinstance(item,dict): continue
        entities=item.get("entities") if isinstance(item.get("entities"),dict) else {}
        reactions=item.get("reactions") if isinstance(item.get("reactions"),dict) else {}
        found=entities.get("found")
        total=entities.get("total")
        def count_value(v):
            if isinstance(v,dict):
                for key in ("count","total","found"):
                    if key in v:
                        return as_int(v.get(key))
                for key in ("identifier","name"):
                    if isinstance(v.get(key),list):
                        return len(v[key])
                return None
            if isinstance(v,list):
                return len(v)
            return as_int(v)
        def as_int(v):
            try: return int(v)
            except (TypeError,ValueError): return None
        def as_float(v):
            try: return float(v)
            except (TypeError,ValueError): return None
        sid=item.get("stId") or item.get("stableIdentifier") or ""
        pathways.append({
            "stId":str(sid),
            "name":str(item.get("name") or item.get("displayName") or sid),
            "species":(item.get("species") or {}).get("name","") if isinstance(item.get("species"),dict) else str(item.get("species") or ""),
            "found_entities":count_value(found),
            "total_entities":count_value(total),
            "p_value":as_float(entities.get("pValue",item.get("pValue",item.get("pvalue")))),
            "fdr":as_float(entities.get("fdr",item.get("fdr",item.get("FDR")))),
            "found_reactions":count_value(reactions.get("found")),
            "is_disease":bool(item.get("isInDisease",False)),
            "raw":item,
        })
    pathways.sort(key=lambda x:(x["fdr"] if x["fdr"] is not None else 1.0,
                                x["p_value"] if x["p_value"] is not None else 1.0))
    return {"token":token,"summary":summary,"pathways":pathways,
            "identifiers_not_found":raw.get("identifiersNotFound") or [],
            "identifiers_found":raw.get("identifiersFound") or [],
            "input_identifiers":cleaned,"species":str(species),
            "database":"Reactome","database_version":summary.get("version") or summary.get("databaseVersion"),
            "analysis_url":f"https://reactome.org/PathwayBrowser/#DTAB=AN&ANALYSIS={token}" if token else ""}


def pathway_details(stable_id):
    """Fetch a curated Reactome pathway record by stable identifier."""
    sid=str(stable_id or "").strip()
    if not sid or not sid.startswith("R-") or "/" in sid:
        raise ValueError("Enter a Reactome stable identifier such as R-HSA-69278.")
    response=_request("GET",f"{CONTENT_BASE}/data/query/{sid}",
                      headers={"Accept":"application/json"})
    try: data=response.json()
    except ValueError as exc:
        raise RuntimeError("Reactome pathway detail response was not valid JSON.") from exc
    diseases=data.get("disease") or []
    if isinstance(diseases,dict): diseases=[diseases]
    return {
        "stId":data.get("stId") or sid,
        "name":data.get("displayName") or data.get("name") or sid,
        "species":(data.get("species") or {}).get("displayName","") if isinstance(data.get("species"),dict) else "",
        "is_disease":bool(data.get("isInDisease",False)),
        "diseases":[str(x.get("displayName") or x.get("name") or "") for x in diseases if isinstance(x,dict)],
        "disease_identifiers":[str(x.get("identifier") or "") for x in diseases if isinstance(x,dict)],
        "release":data.get("releaseDate") or data.get("release"),
        "raw":data,
        "source_url":f"https://reactome.org/content/detail/{sid}",
    }


def pathway_analysis_rows(result):
    """Return export-safe pathway records without raw nested JSON."""
    return [{k:p.get(k) for k in ("stId","name","species","found_entities","total_entities",
                                  "p_value","fdr","found_reactions","is_disease")}
            for p in result.get("pathways",[])]
