"""Local SpCas9 guide candidate enumeration around canonical NGG PAMs."""


def _reverse_complement(sequence: str) -> str:
    return sequence.translate(str.maketrans("ACGT", "TGCA"))[::-1]


def design_spcas9_guides(target_sequence: str, min_gc=40.0, max_gc=70.0) -> dict:
    """Enumerate 20-nt spacers adjacent to NGG PAMs in supplied DNA only."""
    raw = str(target_sequence).strip()
    if raw.startswith(">"):
        records = [line.strip() for line in raw.splitlines() if line.strip()]
        if sum(line.startswith(">") for line in records) != 1:
            raise ValueError("Enter a single FASTA target record.")
        sequence = "".join(line for line in records if not line.startswith(">"))
    else:
        sequence = "".join(raw.split())
    sequence = sequence.upper()
    if not sequence or set(sequence) - set("ACGT"):
        raise ValueError("Enter one DNA target containing only A, C, G, and T.")
    try:
        min_gc, max_gc = float(min_gc), float(max_gc)
    except (TypeError, ValueError) as exc:
        raise ValueError("GC bounds must be numeric percentages.") from exc
    if not (0 <= min_gc <= max_gc <= 100):
        raise ValueError("GC bounds must satisfy 0 ≤ minimum ≤ maximum ≤ 100.")
    candidates = []
    n = len(sequence)
    for pam_start in range(n - 2):
        pam = sequence[pam_start:pam_start + 3]
        if pam[1:] == "GG" and pam_start >= 20:
            spacer = sequence[pam_start - 20:pam_start]
            candidates.append((pam_start - 20, pam_start + 3, "+", spacer, pam))
        if pam[0:2] == "CC" and pam_start + 23 <= n:
            spacer = _reverse_complement(sequence[pam_start + 3:pam_start + 23])
            candidates.append((pam_start, pam_start + 23, "-", spacer, _reverse_complement(pam)))
    candidates.sort(key=lambda row: (row[0], row[2]))
    guides = []
    for start, end, strand, spacer, pam in candidates:
        gc = 100 * sum(base in "GC" for base in spacer) / len(spacer)
        warnings = []
        if not min_gc <= gc <= max_gc:
            warnings.append("GC fraction outside selected range")
        if "TTTT" in spacer:
            warnings.append("poly-T tract may be unsuitable for U6-driven expression")
        if len(set(spacer)) == 1:
            warnings.append("low sequence complexity")
        guides.append({"spacer_5_to_3": spacer, "pam_5_to_3": pam,
                       "strand": strand, "target_start_1based": start + 1,
                       "target_end_1based": end, "gc_percent": round(gc, 1),
                       "passes_gc_filter": min_gc <= gc <= max_gc,
                       "heuristic_warnings": warnings})
    return {"nuclease": "SpCas9", "input_length": n, "candidate_count": len(guides),
            "candidates": guides,
            "method": "Enumerates 20-nt spacers adjacent to canonical NGG PAMs on both strands of the supplied sequence.",
            "limitations": "Candidates are local sequence matches only. No genome-wide off-target search, seed mismatch model, chromatin/accessibility, transcript context, activity model, guide scaffold, cloning overhang, or experimental validation is included. GC and poly-T flags are simple heuristics, not efficacy scores."}
