"""NCBI BLAST through its own URL API, with the results in this application.

Separate from `core_blast`, which Alignment uses through Biopython's
NCBIWWW. This one speaks the URL API directly so a search can be polled,
stopped and resumed from the interface, and so the browser links carry the
parameters the NCBI pages actually read.

The old behaviour built a URL and opened a browser. The parameters were not
the ones the page reads, so it landed on the BLAST front page with an empty
form -- a link that looks like it works and does nothing.

NCBI documents a URL API for exactly this: submit with CMD=Put and get back a
request id, poll with CMD=Get, then read the result. That is what this does,
so a search started here finishes here. The browser route is kept as well,
with the parameters the form actually reads, for when someone wants the full
web interface.
"""
from __future__ import annotations

import re
import time
from urllib.parse import urlencode

BASE = "https://blast.ncbi.nlm.nih.gov/Blast.cgi"
PRIMER_BLAST = "https://www.ncbi.nlm.nih.gov/tools/primer-blast/index.cgi"

#: NCBI asks clients not to poll more often than this.
MIN_POLL_SECONDS = 15
#: And not to submit more than one search at a time from a script.
PROGRAMS = ("blastn", "blastp", "blastx", "tblastn", "tblastx")
DATABASES = ("nt", "nr", "refseq_rna", "refseq_protein", "swissprot",
             "pdb", "refseq_representative_genomes")


class BlastError(RuntimeError):
    pass


def _session():
    import requests
    session = requests.Session()
    session.headers.update({"User-Agent": "BIOINTELLIGENCE (BLAST URL API)"})
    return session


def submit(sequence: str, program: str = "blastn", database: str = "nt",
           hitlist_size: int = 20, expect: float = 10.0,
           session=None) -> dict:
    """Start a search. Returns the request id and the wait NCBI suggests."""
    if program not in PROGRAMS:
        raise ValueError(f"Program must be one of: {', '.join(PROGRAMS)}.")
    seq = re.sub(r"\s+", "", sequence or "")
    if not seq:
        raise ValueError("Enter a sequence to search.")
    session = session or _session()
    response = session.post(BASE, data={
        "CMD": "Put", "PROGRAM": program, "DATABASE": database,
        "QUERY": seq, "HITLIST_SIZE": str(hitlist_size),
        "EXPECT": str(expect), "FORMAT_TYPE": "Text"}, timeout=120)
    response.raise_for_status()
    body = response.text
    rid = re.search(r"^\s*RID = (\S+)", body, re.MULTILINE)
    rtoe = re.search(r"^\s*RTOE = (\d+)", body, re.MULTILINE)
    if not rid:
        message = re.search(r"<p class=\"error\">(.*?)</p>", body, re.S)
        raise BlastError(
            "NCBI did not return a request id. "
            + (re.sub(r"<[^>]+>", " ", message.group(1)).strip()
               if message else "The submission was rejected."))
    return {"rid": rid.group(1),
            "estimated_seconds": int(rtoe.group(1)) if rtoe else 30,
            "program": program, "database": database,
            "query_length": len(seq)}


def check(rid: str, session=None) -> str:
    """WAITING, READY, UNKNOWN (expired) or FAILED."""
    session = session or _session()
    response = session.get(BASE, params={
        "CMD": "Get", "FORMAT_OBJECT": "SearchInfo", "RID": rid}, timeout=120)
    response.raise_for_status()
    status = re.search(r"Status=(\w+)", response.text)
    if not status:
        return "UNKNOWN"
    return status.group(1).upper()


def result(rid: str, session=None, hitlist_size: int = 20) -> str:
    session = session or _session()
    response = session.get(BASE, params={
        "CMD": "Get", "RID": rid, "FORMAT_TYPE": "Text",
        "HITLIST_SIZE": str(hitlist_size)}, timeout=180)
    response.raise_for_status()
    return response.text


def run(sequence: str, program: str = "blastn", database: str = "nt",
        hitlist_size: int = 20, expect: float = 10.0, timeout: int = 600,
        progress=None, should_stop=None, session=None,
        poll_seconds: int = MIN_POLL_SECONDS) -> dict:
    """Submit, wait, and bring the hits back. The whole search, in one call."""
    session = session or _session()
    started = time.time()
    job = submit(sequence, program, database, hitlist_size, expect, session)
    if progress:
        progress(f"Submitted. NCBI estimates {job['estimated_seconds']} s. "
                 f"Request id {job['rid']}.")
    waited = 0
    first = min(job["estimated_seconds"], poll_seconds)
    time.sleep(first)
    waited += first
    while True:
        if should_stop and should_stop():
            return {**job, "status": "stopped", "hits": [],
                    "note": f"Stopped while waiting. The search continues at "
                            f"NCBI; RID {job['rid']} can be opened in a "
                            f"browser for about 24 hours."}
        status = check(job["rid"], session)
        if status == "READY":
            break
        if status == "FAILED":
            raise BlastError(
                f"NCBI reports the search failed (RID {job['rid']}). A very "
                f"short or low-complexity query is the usual cause.")
        if status == "UNKNOWN":
            raise BlastError(
                f"NCBI no longer has RID {job['rid']}. Results expire; submit "
                f"again.")
        if time.time() - started > timeout:
            return {**job, "status": "timeout", "hits": [],
                    "note": f"Still running after {timeout} s. The search is "
                            f"not lost: open RID {job['rid']} at NCBI later."}
        if progress:
            progress(f"Still running at NCBI ({waited} s). Checking again in "
                     f"{poll_seconds} s.")
        time.sleep(poll_seconds)
        waited += poll_seconds

    text = result(job["rid"], session, hitlist_size)
    hits = parse_hits(text)
    return {
        **job, "status": "ready", "seconds": round(time.time() - started, 1),
        "hits": hits, "hit_count": len(hits), "report": text,
        "result_url": f"{BASE}?CMD=Get&RID={job['rid']}",
        "method": "NCBI BLAST URL API: CMD=Put to submit, CMD=Get to poll and "
                  "to read the report.",
        "limitations": [
            "The search runs on NCBI's public server, which is shared. A "
            "large query or a busy period means waiting, and NCBI asks that "
            "scripts not poll more often than every 15 seconds.",
            "The hit table is parsed from the text report, so it carries the "
            "description, score and E value. For alignments read the full "
            "report below it.",
            "A result expires at NCBI after about a day. The report is kept "
            "here once fetched."],
    }


def parse_hits(report: str) -> list[dict]:
    """The one-line summaries from a text BLAST report."""
    hits = []
    lines = report.splitlines()
    try:
        start = next(i for i, l in enumerate(lines)
                     if l.strip().startswith("Sequences producing significant"))
    except StopIteration:
        return hits
    for line in lines[start + 1:]:
        if not line.strip():
            if hits:
                break
            continue
        if line.startswith(">") or line.startswith("ALIGNMENTS"):
            break
        match = re.match(r"^(\S+)\s+(.*?)\s+(\d+(?:\.\d+)?)\s+"
                         r"(\d+(?:\.\d+)?|\S*e[-+]?\d+)\s*$", line.strip())
        if match:
            hits.append({"accession": match.group(1),
                         "description": match.group(2).strip(),
                         "score": match.group(3), "e_value": match.group(4)})
    return hits


# ------------------------------------------------------- the browser route
def web_url(sequence: str, program: str = "blastn", database: str = "nt") -> str:
    """A URL that opens the BLAST page with the query already in the box.

    `PAGE_TYPE=BlastSearch` is what selects the search form; without it the
    parameters are ignored and the front page loads empty, which is what the
    old link did.
    """
    seq = re.sub(r"\s+", "", sequence or "")
    if not seq:
        raise ValueError("Enter a sequence first.")
    return BASE + "?" + urlencode({
        "PAGE_TYPE": "BlastSearch", "CMD": "Web", "PROGRAM": program,
        "DATABASE": database, "QUERY": seq})


def result_url(rid: str) -> str:
    """The page for a search already running or finished at NCBI."""
    if not rid:
        raise ValueError("No request id.")
    return f"{BASE}?CMD=Get&RID={rid}"


def primer_blast_url(forward: str, reverse: str, organism: str = "",
                     template: str = "") -> str:
    """Primer-BLAST with the primers in the primer boxes.

    The form reads PRIMER_LEFT_INPUT and PRIMER_RIGHT_INPUT. The old link used
    PRIMER5 and PRIMER3, which the page does not read, so it opened blank.
    """
    f = re.sub(r"\s+", "", forward or "")
    r = re.sub(r"\s+", "", reverse or "")
    if not f and not r:
        raise ValueError("Enter at least one primer.")
    params = {"LINK_LOC": "bookmark", "PRIMER_LEFT_INPUT": f,
              "PRIMER_RIGHT_INPUT": r}
    if template:
        params["INPUT_SEQUENCE"] = re.sub(r"\s+", "", template)
    if organism:
        params["ORGANISM"] = organism
    return PRIMER_BLAST + "?" + urlencode(params)
