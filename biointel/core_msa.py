"""Small, transparent center-star multiple sequence alignment."""

from __future__ import annotations

from collections import Counter
from io import StringIO
import re

from Bio.Align import PairwiseAligner
from Bio.SeqIO import parse


def multiple_sequence_alignment(fasta_text: str, molecule_type: str = "Auto-detect") -> dict:
    """Align a small FASTA set and report column conservation.

    The longest sequence is the center; each other sequence is globally aligned
    to it and insertion columns are reconciled across all pairwise alignments.
    This is useful for small exploratory sets, not a substitute for MAFFT,
    MUSCLE, or Clustal Omega on large or phylogenetically diverse datasets.
    """
    source = str(fasta_text or "").strip()
    if not source.startswith(">"):
        raise ValueError("Provide two or more FASTA records, each beginning with >.")
    try:
        records = [(record.id, re.sub(r"\s+", "", str(record.seq)).upper())
                   for record in parse(StringIO(source), "fasta")]
    except Exception as exc:
        raise ValueError(f"Could not parse FASTA: {exc}") from exc
    if not 2 <= len(records) <= 30:
        raise ValueError("Provide between 2 and 30 FASTA records.")
    if any(not name or not seq for name, seq in records):
        raise ValueError("Every FASTA record must have an identifier and a non-empty sequence.")
    if len({name for name, _ in records}) != len(records):
        raise ValueError("FASTA record identifiers must be unique.")
    if any("-" in seq or "." in seq for _, seq in records):
        raise ValueError("Input sequences must be unaligned and must not contain gap characters.")
    if any(len(seq) > 3000 for _, seq in records):
        raise ValueError("Each sequence is limited to 3,000 residues in this exploratory aligner.")

    requested = molecule_type.strip()
    detected = {"dna": "DNA", "rna": "RNA", "protein": "Protein",
                "auto-detect": "Auto-detect"}.get(requested.casefold(), requested)
    if detected == "Auto-detect":
        alphabets = [set(seq) for _, seq in records]
        if all(chars <= set("ACGTN") for chars in alphabets):
            detected = "DNA"
        elif all(chars <= set("ACGUN") for chars in alphabets):
            detected = "RNA"
        elif all(chars <= set("ABCDEFGHIKLMNPQRSTVWXYZ*") for chars in alphabets):
            detected = "Protein"
        else:
            raise ValueError("Sequences do not share a recognized DNA, RNA, or protein alphabet.")
    allowed = {"DNA": set("ACGTN"), "RNA": set("ACGUN"),
               "Protein": set("ABCDEFGHIKLMNPQRSTVWXYZ*")}
    if detected not in allowed:
        raise ValueError("Molecule type must be DNA, RNA, Protein, or Auto-detect.")
    for name, seq in records:
        if not set(seq) <= allowed[detected]:
            raise ValueError(f"FASTA record '{name}' contains characters invalid for {detected}.")
    if detected == "DNA" and any("U" in seq for _, seq in records):
        raise ValueError("DNA input cannot contain U; choose RNA or correct the sequence.")
    if detected == "RNA" and any("T" in seq for _, seq in records):
        raise ValueError("RNA input cannot contain T; choose DNA or correct the sequence.")

    center_index = max(range(len(records)), key=lambda i: (len(records[i][1]), -i))
    center_name, center = records[center_index]
    pair_cells = sum(len(center) * len(seq) for i, (_, seq) in enumerate(records) if i != center_index)
    if pair_cells > 20_000_000:
        raise ValueError("The total pairwise alignment size exceeds 20 million residue pairs; use fewer or shorter sequences.")

    aligner = PairwiseAligner()
    aligner.mode = "global"
    aligner.match_score = 2.0
    aligner.mismatch_score = -1.0
    aligner.open_gap_score = -5.0
    aligner.extend_gap_score = -0.5
    sequence_insertions: dict[int, list[str]] = {}
    aligned_center: dict[int, list[str]] = {}

    for i, (name, seq) in enumerate(records):
        if i == center_index:
            aligned_center[i] = list(center)
            continue
        alignment = aligner.align(center, seq)[0]
        target, query = str(alignment[0]), str(alignment[1])
        slots = [""] * (len(center) + 1)
        aligned = ["-"] * len(center)
        ref_pos = 0
        for ref_char, query_char in zip(target, query):
            if ref_char == "-":
                slots[ref_pos] += query_char
            else:
                if ref_pos >= len(center) or ref_char != center[ref_pos]:
                    raise RuntimeError("Pairwise alignment did not map consistently to the selected center sequence.")
                aligned[ref_pos] = query_char
                ref_pos += 1
        if ref_pos != len(center):
            raise RuntimeError("Pairwise alignment omitted residues from the center sequence.")
        sequence_insertions[i] = slots
        aligned_center[i] = aligned

    slot_widths = [max((len(slots[slot]) for slots in sequence_insertions.values()), default=0)
                   for slot in range(len(center) + 1)]
    # Build one row per original FASTA record, preserving source order.
    aligned_rows = []
    for i, (name, _) in enumerate(records):
        row = []
        for slot in range(len(center) + 1):
            inserted = "" if i == center_index else sequence_insertions[i][slot]
            row.append(inserted + "-" * (slot_widths[slot] - len(inserted)))
            if slot < len(center):
                row.append(aligned_center[i][slot])
        aligned_rows.append((name, "".join(row)))

    alignment_length = len(aligned_rows[0][1])
    consensus = []
    conserved = 0
    variable_positions = []
    for col in range(alignment_length):
        values = [seq[col] for _, seq in aligned_rows]
        residues = [value for value in values if value != "-"]
        if not residues:
            consensus.append("-")
            continue
        counts = Counter(residues)
        consensus.append(sorted(counts, key=lambda aa: (-counts[aa], aa))[0])
        if len(counts) == 1 and len(residues) == len(values):
            conserved += 1
        if len(counts) > 1:
            variable_positions.append({"alignment_position_1based": col + 1,
                                      "residue_counts": dict(sorted(counts.items()))})

    return {
        "molecule_type": detected,
        "sequence_count": len(records),
        "alignment_length": alignment_length,
        "center_sequence": center_name,
        "aligned_fasta": "\n".join(f">{name}\n{seq}" for name, seq in aligned_rows),
        "consensus": "".join(consensus),
        "fully_conserved_columns": conserved,
        "variable_column_count": len(variable_positions),
        "variable_columns": variable_positions,
        "method": "Biopython PairwiseAligner global center-star alignment; match +2, mismatch -1, gap open -5, gap extension -0.5. Pairwise insertions are reconciled into shared columns.",
        "limitations": "Exploratory center-star heuristic; not an iterative or phylogeny-aware optimizer. No substitution matrix, sequence weighting, guide tree, bootstrap, or evolutionary inference. Inspect alignments manually and use MAFFT, MUSCLE, or Clustal Omega for publication-grade/large analyses.",
    }
