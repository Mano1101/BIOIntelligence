"""Off-target search for a CRISPR guide across a reference you supply.

What this is
------------
An exhaustive mismatch search. For a guide and a reference sequence it finds
every position, on either strand, where the protospacer differs from the guide
by at most `max_mismatches` *and* the PAM is present. Nothing is sampled and
nothing is heuristically pruned: the pigeonhole index below is an exact
accelerator, so a site within the mismatch budget cannot be missed.

What this is not
----------------
It is not a published off-target score. Ranking cut likelihood needs the
experimentally fitted position weights of a score such as CFD (Doench 2016) or
the MIT score (Hsu 2013); those matrices are not built in, so this module
reports what it can count -- how many mismatches, where they sit, and how many
of them fall in the PAM-proximal seed -- and leaves the ranking to you. It also
does not model DNA or RNA bulges, so a site that tolerates a one-base
insertion will not be found.

Scale
-----
Practical on anything up to a few tens of megabases: a gene, a plasmid, a
bacterial genome, a single chromosome you have on disk. A whole 3.1 Gb human
genome is out of reach for a pure-Python scanner, and the honest answer there
is to run a dedicated aligner.
"""
from __future__ import annotations

import os
import re

from .core_gene_editing import get_nuclease, DEFAULT_NUCLEASE

_COMPLEMENT = str.maketrans("ACGTN", "TGCAN")

#: The PAM-proximal bases whose mismatches hurt most for Cas9-type enzymes.
SEED_LENGTH = 12

MAX_SUPPORTED_MISMATCHES = 6


def _rc(seq: str) -> str:
    return seq.translate(_COMPLEMENT)[::-1]


def _clean(seq: str) -> str:
    out = re.sub(r"[^A-Za-z]", "", seq or "").upper().replace("U", "T")
    bad = set(out) - set("ACGTN")
    if bad:
        raise ValueError(
            f"The sequence contains {''.join(sorted(bad))}, which is not DNA. "
            f"Use A, C, G, T or N.")
    return out


def read_fasta(path: str) -> list[tuple[str, str]]:
    """Every record in a FASTA file, as (name, sequence)."""
    if not os.path.isfile(path):
        raise FileNotFoundError(f"No file at {path}.")
    records, name, chunks = [], None, []
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            if line.startswith(">"):
                if name is not None:
                    records.append((name, "".join(chunks)))
                name = line[1:].split()[0] or f"record{len(records) + 1}"
                chunks = []
            else:
                chunks.append(line)
    if name is not None:
        records.append((name, "".join(chunks)))
    if not records:
        raise ValueError(f"{os.path.basename(path)} holds no FASTA records.")
    return [(n, _clean(s)) for n, s in records]


def _candidate_positions(target: str, guide: str, max_mismatches: int):
    """Positions where the guide could sit, by the pigeonhole principle.

    Split the guide into max_mismatches+1 blocks. A site differing by at most
    max_mismatches must match at least one block exactly, so indexing the
    target on block-sized k-mers finds every such site and no site is missed.
    """
    blocks = max_mismatches + 1
    size = len(guide) // blocks
    if size < 4:                      # too short to index usefully
        return range(len(target) - len(guide) + 1)
    index: dict[str, list[int]] = {}
    for i in range(len(target) - size + 1):
        index.setdefault(target[i:i + size], []).append(i)
    found = set()
    for b in range(blocks):
        offset = b * size
        block = guide[offset:offset + size]
        for hit in index.get(block, ()):  # start of the block in the target
            start = hit - offset
            if 0 <= start <= len(target) - len(guide):
                found.add(start)
    return sorted(found)


def scan_offtargets(guide: str, sequences, nuclease: str = DEFAULT_NUCLEASE,
                    max_mismatches: int = 3, max_hits: int = 5000,
                    require_pam: bool = True, progress=None) -> dict:
    """Find every near-match to `guide` with a valid PAM.

    `sequences` is a list of (name, sequence) pairs, a single sequence string,
    or a path to a FASTA file.
    """
    enzyme = get_nuclease(nuclease)
    guide = _clean(guide)
    if not guide:
        raise ValueError("Enter a guide sequence.")
    if "N" in guide:
        raise ValueError(
            "The guide contains N. An off-target search needs a defined guide: "
            "an N matches everything and every count would be meaningless.")
    if not 15 <= len(guide) <= 30:
        raise ValueError(
            f"The guide is {len(guide)} nt. This search expects 15-30 nt; a "
            f"{enzyme.name} guide is normally {enzyme.guide_length} nt.")
    if not 0 <= max_mismatches <= MAX_SUPPORTED_MISMATCHES:
        raise ValueError(
            f"Allow between 0 and {MAX_SUPPORTED_MISMATCHES} mismatches. Above "
            f"that the hit list stops being informative and the search stops "
            f"being quick.")

    if isinstance(sequences, str):
        records = (read_fasta(sequences) if os.path.isfile(sequences)
                   else [("query", _clean(sequences))])
    else:
        records = [(str(n), _clean(s)) for n, s in sequences]

    pam_len = len(enzyme.pam)
    matcher = enzyme.pam_regex
    hits: list[dict] = []
    truncated = False
    searched_bp = 0
    for rec_name, target in records:
        searched_bp += len(target)
        if progress:
            progress(f"Scanning {rec_name} ({len(target):,} bp)")
        for strand in ("+", "-"):
            search = target if strand == "+" else _rc(target)
            for start in _candidate_positions(search, guide, max_mismatches):
                protospacer = search[start:start + len(guide)]
                if "N" in protospacer:
                    continue
                mismatches = [i for i in range(len(guide))
                              if protospacer[i] != guide[i]]
                if len(mismatches) > max_mismatches:
                    continue
                if enzyme.pam_side == "3prime":
                    pam = search[start + len(guide):start + len(guide) + pam_len]
                else:
                    pam = search[start - pam_len:start]
                if len(pam) < pam_len:
                    continue
                if require_pam and ("N" in pam or not matcher.fullmatch(pam)):
                    continue
                if strand == "+":
                    plus_start = start
                else:
                    plus_start = len(target) - start - len(guide)
                seed = _seed_mismatches(mismatches, len(guide), enzyme.pam_side)
                hits.append({
                    "sequence_name": rec_name, "strand": strand,
                    "start_1based": plus_start + 1,
                    "end_1based": plus_start + len(guide),
                    "protospacer": protospacer, "pam": pam,
                    "mismatches": len(mismatches),
                    "mismatch_positions": [m + 1 for m in mismatches],
                    "seed_mismatches": seed,
                    "alignment": _alignment(guide, protospacer)})
                if len(hits) >= max_hits:
                    truncated = True
                    break
            if truncated:
                break
        if truncated:
            break

    hits.sort(key=lambda h: (h["mismatches"], h["seed_mismatches"],
                             h["sequence_name"], h["start_1based"]))
    by_mismatch = {}
    for h in hits:
        by_mismatch[h["mismatches"]] = by_mismatch.get(h["mismatches"], 0) + 1
    perfect = [h for h in hits if h["mismatches"] == 0]
    return {
        "guide": guide, "guide_length": len(guide),
        "nuclease": enzyme.name, "pam": enzyme.pam,
        "pam_side": "5'" if enzyme.pam_side == "5prime" else "3'",
        "max_mismatches": max_mismatches,
        "sequences_searched": len(records),
        "bases_searched": searched_bp,
        "hits": hits, "total_hits": len(hits),
        "hits_by_mismatch_count": {str(k): by_mismatch[k]
                                   for k in sorted(by_mismatch)},
        "perfect_matches": len(perfect),
        "truncated": truncated,
        "seed_definition": (
            f"The {SEED_LENGTH} bases nearest the PAM. Mismatches there are the "
            f"ones most often reported to abolish cutting; they are counted, "
            f"not weighted."),
        "method": (
            "Exhaustive mismatch search with a pigeonhole k-mer index, then a "
            "PAM check. Within the mismatch budget no site in the supplied "
            "reference is missed."),
        "interpretation": _interpretation(perfect, hits, searched_bp),
        "limitations": [
            "Only the reference supplied is searched. A site elsewhere in the "
            "genome is not found by a search that was never shown that sequence.",
            "No published off-target score is applied. Mismatch count and seed "
            "position are reported; ranking cut likelihood needs an "
            "experimentally fitted score such as CFD or the MIT score.",
            "DNA and RNA bulges are not modelled, so sites tolerating an "
            "insertion or deletion are not found.",
            "A predicted off-target is a candidate for sequencing, not a "
            "measured cut. GUIDE-seq, CIRCLE-seq or amplicon sequencing is "
            "what settles it."],
    }


def _seed_mismatches(positions, guide_length, pam_side) -> int:
    """How many mismatches sit in the PAM-proximal seed."""
    if pam_side == "3prime":          # PAM follows the guide: seed is the 3' end
        cut = guide_length - SEED_LENGTH
        return sum(1 for p in positions if p >= cut)
    cut = SEED_LENGTH                 # PAM precedes: seed is the 5' end
    return sum(1 for p in positions if p < cut)


def _alignment(guide: str, protospacer: str) -> str:
    return "".join("." if a == b else b for a, b in zip(guide, protospacer))


def _interpretation(perfect, hits, searched_bp) -> str:
    if not hits:
        return ("No site within the mismatch budget carries a valid PAM in the "
                "reference searched. That is a clean result for this reference "
                "only.")
    parts = []
    if len(perfect) == 0:
        parts.append("No perfect match was found, so the intended target is not "
                     "in the reference searched -- check that you scanned the "
                     "right sequence.")
    elif len(perfect) == 1:
        parts.append("One perfect match, which is the intended site.")
    else:
        parts.append(f"{len(perfect)} perfect matches. A guide that matches more "
                     f"than one place exactly will cut all of them.")
    close = [h for h in hits if 0 < h["mismatches"] <= 2]
    tight = [h for h in close if h["seed_mismatches"] == 0]
    if tight:
        parts.append(f"{len(tight)} site(s) differ only outside the seed, which "
                     f"is where mismatches are tolerated best. Those are the "
                     f"ones to sequence first.")
    elif close:
        parts.append(f"{len(close)} site(s) within two mismatches, all with at "
                     f"least one seed mismatch.")
    return " ".join(parts)
