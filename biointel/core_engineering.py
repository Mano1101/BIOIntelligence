"""Auditable point-mutation design for DNA, RNA, peptides, and proteins."""

from __future__ import annotations

import re
from Bio.Seq import Seq


_ALPHABETS = {
    "DNA": set("ACGTN"),
    "RNA": set("ACGUN"),
    "Protein": set("ACDEFGHIKLMNPQRSTVWYBXZJUO"),
    "Peptide": set("ACDEFGHIKLMNPQRSTVWYBXZJUO"),
}


def design_sequence_variants(sequence: str, molecule: str, substitutions: str,
                             coding_sequence: bool = False) -> dict:
    """Apply researcher-specified substitutions using one-based original positions.

    Edit grammar: reference-residue + one-based position + alternate-residue,
    e.g. ``A12G; C15T``. Substitutions are verified against the input sequence.
    """
    molecule = str(molecule).strip().capitalize()
    if molecule == "Dna": molecule = "DNA"
    if molecule == "Rna": molecule = "RNA"
    if molecule not in _ALPHABETS:
        raise ValueError("Molecule must be DNA, RNA, Protein, or Peptide.")
    raw = str(sequence).strip()
    if raw.startswith(">"):
        raw = "".join(line.strip() for line in raw.splitlines() if not line.startswith(">"))
    normalized = "".join(raw.split()).upper()
    if not normalized:
        raise ValueError("Enter a non-empty sequence.")
    invalid = sorted(set(normalized) - _ALPHABETS[molecule])
    if invalid:
        raise ValueError(f"Invalid {molecule} symbols: {', '.join(invalid)}.")
    if molecule not in {"DNA", "RNA"} and coding_sequence:
        raise ValueError("Translation comparison is available only for DNA or RNA coding sequences.")

    edits = []
    for token in re.split(r"[;,\s]+", str(substitutions).strip()):
        if not token:
            continue
        match = re.fullmatch(r"([A-Za-z])([1-9][0-9]*)([A-Za-z])", token)
        if not match:
            raise ValueError(f"Invalid edit '{token}'. Use reference + one-based position + alternate, e.g. A12G.")
        reference, position_text, alternate = match.groups()
        reference, alternate = reference.upper(), alternate.upper()
        position = int(position_text)
        if reference not in _ALPHABETS[molecule] or alternate not in _ALPHABETS[molecule]:
            raise ValueError(f"Edit '{token}' uses symbols outside the {molecule} alphabet.")
        if position > len(normalized):
            raise ValueError(f"Edit '{token}' is beyond the sequence length ({len(normalized)}).")
        observed = normalized[position - 1]
        if observed != reference:
            raise ValueError(f"Edit '{token}' expects {reference} at position {position}, but the sequence has {observed}.")
        if reference == alternate:
            raise ValueError(f"Edit '{token}' does not change the sequence.")
        edits.append({"position": position, "reference": reference, "alternate": alternate})
    if not edits:
        raise ValueError("Enter at least one substitution.")
    positions = [edit["position"] for edit in edits]
    if len(set(positions)) != len(positions):
        raise ValueError("Only one substitution per position is allowed in a design.")

    designed = list(normalized)
    for edit in edits:
        designed[edit["position"] - 1] = edit["alternate"]
    designed_sequence = "".join(designed)
    result = {"molecule": molecule, "input_sequence": normalized,
              "designed_sequence": designed_sequence, "length": len(normalized),
              "substitutions": sorted(edits, key=lambda edit: edit["position"]),
              "method": "Direct researcher-specified substitutions; one-based positions and reference residues checked against the original sequence.",
              "limitations": "Sequence edits are not predictions of function. No motif/domain preservation, specificity/off-target assessment, structure compatibility, stability, immunogenicity, or biological activity is inferred. Validate designed sequences computationally with fit-for-purpose tools and experimentally."}
    if coding_sequence:
        if len(normalized) % 3:
            raise ValueError("Coding-sequence translation requires a length divisible by three; no partial codon handling is applied.")
        original_protein = str(Seq(normalized.replace("U", "T")).translate())
        designed_protein = str(Seq(designed_sequence.replace("U", "T")).translate())
        result["translation_comparison"] = {
            "input_translation": original_protein,
            "designed_translation": designed_protein,
            "changed_amino_acids": [{"position": i + 1, "reference": ref, "alternate": alt}
                                     for i, (ref, alt) in enumerate(zip(original_protein, designed_protein)) if ref != alt],
            "method": "Standard genetic code, first reading frame, complete codons only; stop codons are retained as '*'.",
            "limitations": "No organism-specific codon table, splice model, alternative start site, RNA processing, or protein context is considered."}
    return result
