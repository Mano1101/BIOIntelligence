"""Small-set pairwise-deletion p-distance and neighbor-joining trees."""

from __future__ import annotations

from io import StringIO

from Bio.Align import MultipleSeqAlignment
from Bio.Phylo import read as read_tree
from Bio.Phylo.TreeConstruction import DistanceMatrix, DistanceTreeConstructor
from Bio.SeqIO import parse
from Bio import Phylo

from .core_msa import multiple_sequence_alignment


def infer_neighbor_joining_tree(fasta_text: str, molecule_type: str = "Auto-detect") -> dict:
    """Align 2–30 sequences, compute uncorrected p-distances, and infer NJ tree."""
    alignment_result = multiple_sequence_alignment(fasta_text, molecule_type)
    records = list(parse(StringIO(alignment_result["aligned_fasta"]), "fasta"))
    aligned = MultipleSeqAlignment(records)
    kind = alignment_result["molecule_type"]
    canonical = {
        "DNA": set("ACGT"),
        "RNA": set("ACGU"),
        "Protein": set("ACDEFGHIKLMNPQRSTVWY"),
    }[kind]
    names = [record.id for record in records]
    sequences = [str(record.seq).upper() for record in records]
    lower_triangle = []
    pairs = []
    for i, first in enumerate(sequences):
        row = []
        for j in range(i):
            second = sequences[j]
            comparable = [(a, b) for a, b in zip(first, second) if a in canonical and b in canonical]
            if not comparable:
                raise ValueError(f"Sequences '{names[i]}' and '{names[j]}' have no pairwise-comparable aligned sites.")
            differences = sum(a != b for a, b in comparable)
            distance = differences / len(comparable)
            row.append(distance)
            pairs.append({"sequence_a": names[i], "sequence_b": names[j],
                          "p_distance": round(distance, 8), "differences": differences,
                          "comparable_sites": len(comparable)})
        row.append(0.0)
        lower_triangle.append(row)
    distance_matrix = DistanceMatrix(names, lower_triangle)
    tree = DistanceTreeConstructor().nj(distance_matrix)
    tree.rooted = False
    newick_handle = StringIO()
    Phylo.write(tree, newick_handle, "newick", format_branch_length="%1.8f")
    newick = newick_handle.getvalue().strip()
    # Parse the serialized representation as a final structural integrity check.
    checked_tree = read_tree(StringIO(newick), "newick")
    terminal_names = sorted(clade.name for clade in checked_tree.get_terminals())
    if terminal_names != sorted(names):
        raise RuntimeError("The generated tree did not preserve all input sequence identifiers.")
    return {
        "molecule_type": kind,
        "sequence_count": len(records),
        "alignment_length": aligned.get_alignment_length(),
        "pairwise_distances": pairs,
        "tree_method": "Neighbor joining (Biopython) on uncorrected p-distances with pairwise deletion of gaps and ambiguous residues.",
        "tree_rooting": "Unrooted; the displayed Newick root is arbitrary and does not imply an ancestor or evolutionary direction.",
        "newick": newick,
        "aligned_fasta": alignment_result["aligned_fasta"],
        "alignment_method": alignment_result["method"],
        "limitations": "Small exploratory dataset only. Center-star alignment and uncorrected p-distance are simple heuristics; no substitution model, rate heterogeneity, codon model, outgroup rooting, clock calibration, bootstrap support, or model selection is performed. p-distance can underestimate divergence when sites change repeatedly. Do not interpret this as a validated phylogenetic analysis without alignment and model review.",
    }
