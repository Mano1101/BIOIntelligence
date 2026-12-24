"""Neighbour-joining trees, ligand contacts and copy-number screening.

These three came from a third parallel build. Tested here against structures
and sequences whose answers are known in advance.
"""
from __future__ import annotations

import importlib.util
import pathlib

import pytest

from biointel import core_cnv, core_interactions, core_phylogeny

DATA = pathlib.Path(__file__).resolve().parent / "data"
pysam_only = pytest.mark.skipif(importlib.util.find_spec("pysam") is None,
                                reason="pysam is not installed (no Windows build)")


# ------------------------------------------------------------ phylogeny
def test_tree_groups_the_two_similar_sequences():
    """a and b differ at one site; c differs from both at two more.

    Neighbour joining should give a and b the shorter branches.
    """
    fasta = (">a\nACGTACGTAA\n"
             ">b\nACGTACGTAC\n"
             ">c\nTTGTACGTAC\n")
    res = core_phylogeny.infer_neighbor_joining_tree(fasta)
    assert res["sequence_count"] == 3
    assert res["molecule_type"] == "DNA"
    assert res["newick"].endswith(";")
    assert {"a", "b", "c"} <= set(res["newick"].replace("(", " ").replace(")", " ")
                                  .replace(",", " ").replace(":", " ").split())
    dist = {frozenset((d["sequence_a"], d["sequence_b"])): d["p_distance"]
            for d in res["pairwise_distances"]}
    assert dist[frozenset(("a", "b"))] < dist[frozenset(("a", "c"))]
    assert dist[frozenset(("a", "b"))] < dist[frozenset(("b", "c"))]


def test_identical_sequences_are_zero_distance_apart():
    res = core_phylogeny.infer_neighbor_joining_tree(">x\nACGTACGT\n>y\nACGTACGT\n")
    row = res["pairwise_distances"][0]
    assert row["p_distance"] == pytest.approx(0.0)
    assert row["differences"] == 0
    assert row["comparable_sites"] == 8


def test_tree_states_its_method_and_limits():
    res = core_phylogeny.infer_neighbor_joining_tree(">a\nACGT\n>b\nACGA\n")
    assert "neighbor" in res["tree_method"].lower() or "neighbour" in res["tree_method"].lower()
    assert res["limitations"]


def test_tree_needs_at_least_two_sequences():
    with pytest.raises(ValueError):
        core_phylogeny.infer_neighbor_joining_tree(">only\nACGT\n")


# ---------------------------------------------------- ligand contacts
# A structure built here, so the distances are known exactly: three alanines
# on a line 4 A apart, and a single-atom ligand 3.0 A from the middle one.
SYNTHETIC_PDB = """\
ATOM      1  N   ALA A   1       0.000   0.000   0.000  1.00  0.00           N
ATOM      2  CA  ALA A   1       1.458   0.000   0.000  1.00  0.00           C
ATOM      3  C   ALA A   1       2.009   1.420   0.000  1.00  0.00           C
ATOM      4  O   ALA A   1       1.251   2.390   0.000  1.00  0.00           O
ATOM      5  CB  ALA A   1       2.000  -0.770  -1.200  1.00  0.00           C
ATOM      6  N   ALA A   2       4.000   0.000   0.000  1.00  0.00           N
ATOM      7  CA  ALA A   2       5.458   0.000   0.000  1.00  0.00           C
ATOM      8  C   ALA A   2       6.009   1.420   0.000  1.00  0.00           C
ATOM      9  O   ALA A   2       5.251   2.390   0.000  1.00  0.00           O
ATOM     10  CB  ALA A   2       6.000  -0.770  -1.200  1.00  0.00           C
ATOM     11  N   ALA A   3       8.000   0.000   0.000  1.00  0.00           N
ATOM     12  CA  ALA A   3       9.458   0.000   0.000  1.00  0.00           C
ATOM     13  C   ALA A   3      10.009   1.420   0.000  1.00  0.00           C
ATOM     14  O   ALA A   3       9.251   2.390   0.000  1.00  0.00           O
ATOM     15  CB  ALA A   3      10.000  -0.770  -1.200  1.00  0.00           C
HETATM   16  O1  LIG A 101       5.458   0.000   3.000  1.00  0.00           O
HETATM   17  O   HOH A 201      40.000  40.000  40.000  1.00  0.00           O
END
"""


@pytest.fixture
def synthetic_structure(tmp_path):
    path = tmp_path / "synthetic.pdb"
    path.write_text(SYNTHETIC_PDB, encoding="utf-8")
    return path


def test_listing_ligands_finds_the_planted_ligand(synthetic_structure):
    res = core_interactions.list_ligand_residues(synthetic_structure)
    names = {lig["residue_name"] for lig in res["ligands"]}
    assert "LIG" in names


def test_modified_residues_are_not_listed_as_ligands():
    """1A8O is a selenomethionine derivative. MSE is a residue in the chain,
    not a bound ligand, and listing it as one would be wrong."""
    res = core_interactions.list_ligand_residues(DATA / "1A8O.pdb")
    assert "MSE" not in {lig["residue_name"] for lig in res["ligands"]}


def test_ubiquitin_has_no_ligand_other_than_water():
    res = core_interactions.list_ligand_residues(DATA / "1UBQ.pdb")
    names = {lig["residue_name"] for lig in res["ligands"]}
    assert not (names - {"HOH", "WAT"})


def test_contact_distance_matches_the_geometry_it_was_given(synthetic_structure):
    """The ligand atom sits exactly 3.0 A above the CA of residue 2."""
    res = core_interactions.analyze_ligand_contacts(synthetic_structure, "LIG",
                                                    "A", 101, cutoff_angstrom=8.0)
    by_residue = {c["residue_number"]: c for c in res["protein_residue_contacts"]}
    assert 2 in by_residue
    assert by_residue[2]["minimum_distance_angstrom"] == pytest.approx(3.0, abs=0.01)
    for other in (1, 3):
        if other in by_residue:
            assert (by_residue[other]["minimum_distance_angstrom"]
                    > by_residue[2]["minimum_distance_angstrom"])


def test_a_tighter_cutoff_drops_the_distant_residues(synthetic_structure):
    close = core_interactions.analyze_ligand_contacts(synthetic_structure, "LIG",
                                                      "A", 101, cutoff_angstrom=3.5)
    wide = core_interactions.analyze_ligand_contacts(synthetic_structure, "LIG",
                                                     "A", 101, cutoff_angstrom=8.0)
    assert len(close["protein_residue_contacts"]) < len(wide["protein_residue_contacts"])


def test_water_is_not_counted_as_a_contacting_residue(synthetic_structure):
    res = core_interactions.analyze_ligand_contacts(synthetic_structure, "LIG",
                                                    "A", 101, cutoff_angstrom=20.0)
    assert "HOH" not in {c["residue_name"] for c in res["protein_residue_contacts"]}


def test_asking_for_a_ligand_that_is_not_there_is_an_error_not_an_empty_answer():
    with pytest.raises(ValueError):
        core_interactions.analyze_ligand_contacts(DATA / "1UBQ.pdb", "ATP", "A", 1)


# -------------------------------------------------------- copy number
@pysam_only
def test_copy_number_screen_reports_windows_over_a_small_bam(tmp_path):
    """Uniform coverage over one contig: no window should look amplified."""
    pysam = pytest.importorskip("pysam")
    ref = tmp_path / "ref.fa"
    ref.write_text(">chr1\n" + "ACGT" * 500 + "\n", encoding="utf-8")
    pysam.faidx(str(ref))
    header = "@HD\tVN:1.6\tSO:coordinate\n@SQ\tSN:chr1\tLN:2000\n"
    reads = "\n".join(
        f"r{i}\t0\tchr1\t{1 + i * 20}\t60\t100M\t*\t0\t0\t{'A' * 100}\t{'I' * 100}"
        for i in range(90))
    sam = tmp_path / "r.sam"
    sam.write_text(header + reads + "\n", encoding="utf-8")
    bam = tmp_path / "r.bam"
    pysam.view("-b", "-o", str(bam), str(sam), catch_stdout=False)
    pysam.index(str(bam))
    res = core_cnv.screen_copy_number_from_bam(str(bam), window_size=500,
                                               min_mean_depth=0.5)
    assert res["windows_scanned"] > 0
    assert res["baseline_median_depth"] > 0
    # coverage is uniform, so nothing should be called amplified or deleted
    assert res["segments"] == []
    assert res["limitations"]


def test_copy_number_screen_reports_a_missing_file():
    with pytest.raises((FileNotFoundError, RuntimeError, ValueError)):
        core_cnv.screen_copy_number_from_bam("nope.bam")
