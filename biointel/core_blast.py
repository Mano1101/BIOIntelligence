"""Remote NCBI BLAST submission and concise XML result parsing."""

from __future__ import annotations

from io import StringIO
import re
import threading

_BLAST_LOCK = threading.Lock()


def remote_blast(sequence: str, program: str, database: str, email: str, max_hits: int = 20, evalue: float = 1e-5) -> dict:
    sequence = "".join(sequence.split()).upper()
    program = program.strip().lower(); database = database.strip(); email = email.strip()
    if not sequence: raise ValueError("Enter a query sequence.")
    if program not in {"blastn", "blastp"}: raise ValueError("This interface supports blastn and blastp.")
    allowed = set("ACGTUNRYKMSWBDHV-") if program == "blastn" else set("ABCDEFGHIKLMNPQRSTVWXYZ*-")
    if not set(sequence) <= allowed: raise ValueError(f"Sequence contains characters invalid for {program}.")
    if not database or len(database) > 80: raise ValueError("Enter a valid NCBI database name.")
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email): raise ValueError("Enter a contact email for NCBI BLAST requests.")
    if not 1 <= max_hits <= 100: raise ValueError("Choose between 1 and 100 hits.")
    if not 0 < evalue <= 100: raise ValueError("E-value must be positive.")
    from Bio.Blast import NCBIWWW, NCBIXML
    with _BLAST_LOCK:
        old_email = getattr(NCBIWWW, "email", None)
        NCBIWWW.email = email
        try:
            handle = NCBIWWW.qblast(program, database, sequence, expect=evalue, hitlist_size=max_hits,
                                    alignments=max_hits, descriptions=max_hits, format_type="XML")
            try: xml = handle.read()
            finally: handle.close()
        finally:
            NCBIWWW.email = old_email
    records = list(NCBIXML.parse(StringIO(xml)))
    if not records: raise RuntimeError("NCBI returned no parseable BLAST XML results.")
    record = records[0]; hits = []
    for hit in record.alignments[:max_hits]:
        if not hit.hsps: continue
        hsp = hit.hsps[0]
        hits.append({"title": hit.title, "accession": hit.accession, "length": hit.length,
                     "bit_score": float(hsp.bits), "evalue": float(hsp.expect),
                     "identities": hsp.identities, "alignment_length": hsp.align_length,
                     "gaps": hsp.gaps, "query_start_1based": hsp.query_start,
                     "query_end_1based": hsp.query_end, "subject_start_1based": hsp.sbjct_start,
                     "subject_end_1based": hsp.sbjct_end,
                     "subject_url": f"https://www.ncbi.nlm.nih.gov/{'nuccore' if program == 'blastn' else 'protein'}/{hit.accession}"})
    return {"program": program, "database": database, "query_id": record.query, "query_length": record.query_length,
            "evalue_cutoff": evalue, "hits": hits,
            "method": "NCBI remote BLAST via Biopython NCBIWWW.qblast; XML parsed with NCBIXML",
            "limitations": "Similarity matches do not establish function or biological equivalence. Remote database state and defaults change; review the NCBI hit records and search parameters. NCBI limits this shared service; large-scale searches should use local BLAST+ or Elastic BLAST."}
