"""Opt-in remote protein signature scanning through EMBL-EBI InterProScan.

Ported from the 0.3.x tree. The sequence and the contact email leave the
machine, so nothing here runs without the caller having asked the user first;
the panel that calls it states this before the submission.
"""
from __future__ import annotations

import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

BASE_URL = "https://www.ebi.ac.uk/Tools/services/rest/iprscan5"
PROTEIN_ALPHABET = set("ABCDEFGHIKLMNPQRSTVWXYZUOJ*")
MIN_LENGTH_AA = 10
MAX_LENGTH_AA = 10_000
USER_AGENT = "BIOINTELLIGENCE-desktop"


def clean_protein(sequence: str) -> str:
    """One protein sequence from a bare string or a single FASTA record.

    The header is removed before whitespace is collapsed. Doing it the other way
    round merges the '>' line into the sequence, and the record is then either
    refused outright or submitted with header letters stuck on the front.
    """
    text = str(sequence or "")
    if text.lstrip().startswith(">"):
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        if sum(line.startswith(">") for line in lines) != 1:
            raise ValueError("Provide one protein sequence or a single-record FASTA.")
        text = "".join(line for line in lines if not line.startswith(">"))
    protein = re.sub(r"\s+", "", text).upper()
    if not protein:
        raise ValueError("Enter a protein sequence.")
    invalid = sorted(set(protein) - PROTEIN_ALPHABET)
    if invalid:
        raise ValueError("InterProScan needs an amino-acid sequence; unusable symbols: "
                         + ", ".join(invalid))
    if "*" in protein[:-1]:
        raise ValueError("A stop symbol is only allowed at the end of the sequence.")
    protein = protein.rstrip("*")
    if len(protein) < MIN_LENGTH_AA:
        raise ValueError(f"Enter at least {MIN_LENGTH_AA} amino acids for a useful "
                         "signature scan.")
    if len(protein) > MAX_LENGTH_AA:
        raise ValueError(f"This desktop workflow accepts at most {MAX_LENGTH_AA:,} "
                         "amino acids per InterProScan job.")
    return protein


def check_email(contact_email: str) -> str:
    """EMBL-EBI requires a contact address; refuse anything that is not one."""
    email = str(contact_email or "").strip()
    if len(email) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        raise ValueError("Enter a valid contact email — the EMBL-EBI service requires one.")
    return email


def _get(url: str, timeout: float = 30) -> bytes:
    request = Request(url, headers={"User-Agent": USER_AGENT,
                                    "Accept": "text/plain, application/xml, */*"})
    try:
        with urlopen(request, timeout=timeout) as response:
            return response.read()
    except HTTPError as exc:
        message = exc.read(1000).decode("utf-8", errors="replace")
        raise RuntimeError(
            f"EMBL-EBI InterProScan returned HTTP {exc.code}: {message}") from exc
    except URLError as exc:
        raise RuntimeError(f"Could not reach EMBL-EBI InterProScan: {exc.reason}") from exc


def parse_tsv(tsv_text: str, input_length: int) -> list[dict]:
    """Signature matches from an InterProScan TSV result.

    A row whose coordinates fall outside the submitted protein is a sign the
    result does not belong to this query, so it is refused rather than shown.
    """
    matches: list[dict] = []
    for line_number, raw in enumerate(tsv_text.splitlines(), start=1):
        if not raw.strip() or raw.startswith("#"):
            continue
        columns = raw.split("\t")
        if len(columns) < 11:
            raise ValueError(f"InterProScan TSV row {line_number} has only "
                             f"{len(columns)} columns; at least 11 are expected.")
        try:
            start, end = int(columns[6]), int(columns[7])
        except (ValueError, IndexError) as exc:
            raise ValueError(f"InterProScan TSV row {line_number} has invalid "
                             "residue coordinates.") from exc
        if start < 1 or end < start or end > input_length:
            raise ValueError(f"InterProScan TSV row {line_number} has coordinates "
                             "outside the submitted protein.")
        score_text = columns[8].strip()
        try:
            score = float(score_text) if score_text not in {"", ".", "-"} else None
        except ValueError as exc:
            raise ValueError(f"InterProScan TSV row {line_number} has an "
                             "unreadable score.") from exc
        interpro = columns[11].strip() if len(columns) > 11 else ""

        def _list(index: int) -> list[str]:
            if len(columns) <= index:
                return []
            # InterProScan writes '-' (and sometimes '.') for an empty field.
            return [item for item in columns[index].split("|")
                    if item and item not in {".", "-"}]

        matches.append({
            "analysis": columns[3].strip(),
            "signature_accession": columns[4].strip(),
            "signature_description": columns[5].strip(),
            "start_1based": start,
            "end_1based": end,
            "score": score,
            "match_status": columns[9].strip(),
            "interpro_accession": interpro,
            "interpro_description": columns[12].strip() if len(columns) > 12 else "",
            "go_terms": _list(13),
            "pathways": _list(14),
            "interpro_url": (f"https://www.ebi.ac.uk/interpro/entry/InterPro/{interpro}"
                             if interpro and interpro != "." else None),
        })
    return sorted(matches, key=lambda hit: (hit["start_1based"], hit["end_1based"],
                                            hit["analysis"], hit["signature_accession"]))


def scan_protein_interpro(sequence: str, contact_email: str, *,
                          poll_interval: float = 3.0,
                          max_wait_seconds: int = 600) -> dict:
    """Submit one protein to InterProScan and return its signature matches.

    The caller must have the user's consent before this runs: the sequence and
    the contact email are sent to EMBL-EBI.
    """
    protein = clean_protein(sequence)
    email = check_email(contact_email)
    if not 1 <= float(poll_interval) <= 30 or not 30 <= int(max_wait_seconds) <= 900:
        raise ValueError("Polling must be 1–30 seconds with a maximum wait of "
                         "30–900 seconds.")

    submitted_at = datetime.now(timezone.utc).isoformat()
    fasta = f">BIOINTELLIGENCE_query\n{protein}\n"
    payload = urlencode({"email": email, "sequence": fasta, "stype": "p",
                         "goterms": "true", "pathways": "true"}).encode("utf-8")
    request = Request(BASE_URL + "/run/", data=payload, method="POST", headers={
        "User-Agent": USER_AGENT,
        "Content-Type": "application/x-www-form-urlencoded",
        "Accept": "text/plain",
    })
    try:
        with urlopen(request, timeout=30) as response:
            job_id = response.read(512).decode("utf-8", errors="replace").strip()
    except HTTPError as exc:
        message = exc.read(1000).decode("utf-8", errors="replace")
        raise RuntimeError(
            f"InterProScan rejected the job (HTTP {exc.code}): {message}") from exc
    except URLError as exc:
        raise RuntimeError(
            f"Could not submit the sequence to InterProScan: {exc.reason}") from exc
    if not re.fullmatch(r"[A-Za-z0-9_-]{4,100}", job_id):
        raise RuntimeError("InterProScan did not return a recognisable job identifier.")

    deadline = time.monotonic() + int(max_wait_seconds)
    while True:
        status = _get(f"{BASE_URL}/status/{job_id}").decode("utf-8",
                                                           errors="replace").strip().upper()
        if status == "FINISHED":
            break
        if status in {"ERROR", "FAILURE", "NOT_FOUND"}:
            raise RuntimeError(f"InterProScan job {job_id} ended with status {status}.")
        if status not in {"RUNNING", "QUEUED", "PENDING"}:
            raise RuntimeError(f"InterProScan returned an unexpected job status: {status!r}.")
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError(
                f"InterProScan job {job_id} is still {status.lower()}. EMBL-EBI keeps "
                "a finished job available for a limited time, so it may be worth "
                "retrieving later.")
        time.sleep(min(float(poll_interval), remaining))

    result_types = _get(f"{BASE_URL}/resulttypes/{job_id}").decode("utf-8", errors="replace")
    try:
        root = ET.fromstring(result_types)
    except ET.ParseError as exc:
        raise RuntimeError("InterProScan returned unreadable result metadata.") from exc
    identifiers = {element.attrib.get("identifier", element.attrib.get("id", ""))
                   for element in root.iter()}
    if "tsv" not in identifiers:
        raise RuntimeError("InterProScan finished, but its TSV result is unavailable.")
    tsv = _get(f"{BASE_URL}/result/{job_id}/tsv").decode("utf-8", errors="replace")
    matches = parse_tsv(tsv, len(protein))

    return {
        "service": "EMBL-EBI InterProScan",
        "job_id": job_id,
        "submitted_at_utc": submitted_at,
        "sequence_length": len(protein),
        "matches": matches,
        "match_count": len(matches),
        "method": ("InterProScan member-database signature scan; TSV result with "
                   "InterPro, GO and pathway fields where the member database "
                   "supplies them."),
        "source_url": f"https://www.ebi.ac.uk/interpro/result/InterProScan/{job_id}",
        "limitations": (
            "The sequence and contact email were submitted to EMBL-EBI with the "
            "user's consent. Results are versioned by the remote databases and "
            "change as those are updated. A match is computational evidence, not "
            "proof of function, and no match does not establish that a domain is "
            "absent. EMBL-EBI retains the job for a limited period. Read each "
            "member database's own method and evidence before interpreting a hit."),
        "provenance": "EMBL-EBI InterProScan REST service",
    }
