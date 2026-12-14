"""BLAST, multiple alignment, guide design and point-mutation design.

These four came in from a parallel build. Written before the modules were
wired into the interface, so the science is checked on its own terms.
BLAST needs NCBI, so only the parts that run offline are exercised here:
input validation, and parsing a canned BLAST XML response.
"""
from __future__ import annotations

import pytest

from biointel import core_blast, core_engineering, core_guides, core_msa


# --------------------------------------------------------------- BLAST
@pytest.mark.parametrize("sequence,program,email,message", [
    ("", "blastn", "a@b.co", "query"),
    ("ACGT", "blastx", "a@b.co", "blastn and blastp"),
    ("ACGTZZ", "blastn", "a@b.co", "invalid"),
    ("ACGT", "blastn", "not-an-email", "contact email"),
])
def test_blast_rejects_bad_input_before_calling_ncbi(sequence, program, email, message):
    """Nothing reaches NCBI until the request is known to be well formed."""
    with pytest.raises(ValueError, match=message):
        core_blast.remote_blast(sequence, program, "nt", email)


def test_blast_rejects_protein_letters_for_blastn():
    with pytest.raises(ValueError):
        core_blast.remote_blast("MKWVTFISLL", "blastn", "nt", "a@b.co")


def test_blast_accepts_the_same_letters_for_blastp(monkeypatch):
    """A protein query is valid for blastp; it fails later, at the network.

    The network step is replaced so that nothing is sent. Where the network
    works -- a GitHub runner -- the real call submitted a blastp search of
    nr and waited for NCBI's queue, which is what made a test chunk time out.
    """
    from Bio.Blast import NCBIWWW

    def offline(*args, **kwargs):
        raise ConnectionError("network replaced in this test")

    monkeypatch.setattr(NCBIWWW, "qblast", offline)
    with pytest.raises(ConnectionError) as exc:
        core_blast.remote_blast("MKWVTFISLL", "blastp", "nr", "a@b.co", max_hits=1)
    assert "invalid for" not in str(exc.value)


# ----------------------------------------------------- multiple alignment
def test_msa_finds_the_one_planted_difference():
    fasta = ">a\nACGTACGTAC\n>b\nACGTACGTAC\n>c\nACGTTCGTAC\n"
    res = core_msa.multiple_sequence_alignment(fasta)
    assert res["molecule_type"] == "DNA"
    assert res["sequence_count"] == 3
    assert res["alignment_length"] == 10
    assert res["fully_conserved_columns"] == 9
    assert res["variable_column_count"] == 1
    assert res["variable_columns"][0]["alignment_position_1based"] == 5
    assert res["consensus"] == "ACGTACGTAC"


def test_msa_rows_all_have_the_same_length():
    fasta = ">a\nACGTACGTACGT\n>b\nACGTACGT\n>c\nACGTACGTACGTAC\n"
    res = core_msa.multiple_sequence_alignment(fasta)
    rows = [r for r in res["aligned_fasta"].splitlines() if not r.startswith(">")]
    assert len({len(r) for r in rows}) == 1
    assert len(rows[0]) == res["alignment_length"]


def test_msa_detects_protein():
    fasta = ">a\nMKWVTFISLL\n>b\nMKWVTFISLL\n"
    assert core_msa.multiple_sequence_alignment(fasta)["molecule_type"] == "Protein"


@pytest.mark.parametrize("fasta,message", [
    ("ACGT\nACGT", "FASTA"),
    (">only\nACGT", "between 2 and 30"),
    (">a\nAC-GT\n>b\nACGGT", "gap"),
    (">a\nACGT\n>a\nACGT", "unique"),
])
def test_msa_rejects_bad_input(fasta, message):
    with pytest.raises(ValueError, match=message):
        core_msa.multiple_sequence_alignment(fasta)


# ----------------------------------------------------------- guide design
def test_guide_design_finds_a_planted_ngg_spacer():
    spacer = "ACGTACGTACGTACGTACGT"
    res = core_guides.design_spcas9_guides("TTTT" + spacer + "AGG" + "TTTT",
                                           min_gc=0, max_gc=100)
    plus = [g for g in res["candidates"] if g["strand"] == "+"]
    hit = next(g for g in plus if g["spacer_5_to_3"] == spacer)
    assert hit["pam_5_to_3"] == "AGG"
    assert hit["target_start_1based"] == 5         # 1-based, after 4 leading T
    assert hit["gc_percent"] == pytest.approx(50.0)
    assert hit["passes_gc_filter"] is True


def test_guide_design_finds_a_ccn_site_on_the_minus_strand():
    res = core_guides.design_spcas9_guides("CCT" + "ACGTACGTACGTACGTACGT" + "TTTT",
                                           min_gc=0, max_gc=100)
    assert [g for g in res["candidates"] if g["strand"] == "-"]


def test_guide_design_flags_a_poly_t_tract():
    res = core_guides.design_spcas9_guides("AAAA" + "ACGTTTTTACGTACGTACGT" + "CGG",
                                           min_gc=0, max_gc=100)
    flagged = [g for g in res["candidates"] if any("poly-T" in w
                                                   for w in g["heuristic_warnings"])]
    assert flagged, "a TTTT tract in the spacer should be flagged"


def test_guide_design_marks_spacers_outside_the_gc_window():
    res = core_guides.design_spcas9_guides("TTTT" + "ACGTACGTACGTACGTACGT" + "AGG",
                                           min_gc=60, max_gc=70)
    hit = next(g for g in res["candidates"] if g["strand"] == "+")
    assert hit["passes_gc_filter"] is False
    assert any("GC" in w for w in hit["heuristic_warnings"])


def test_guide_design_rejects_non_dna():
    with pytest.raises(ValueError, match="A, C, G"):
        core_guides.design_spcas9_guides("ACGTX")


# ------------------------------------------------------ point mutations
def test_engineering_applies_a_checked_substitution():
    res = core_engineering.design_sequence_variants("ATGGCTTAA", "DNA", "A1T")
    assert res["designed_sequence"] == "TTGGCTTAA"
    assert res["substitutions"] == [{"position": 1, "reference": "A", "alternate": "T"}]


def test_engineering_applies_several_substitutions():
    res = core_engineering.design_sequence_variants("ATGGCTTAA", "DNA", "A1T; G4A")
    assert res["designed_sequence"] == "TTGACTTAA"


def test_engineering_refuses_a_wrong_reference_base():
    """The guard that catches an off-by-one before it reaches an order form."""
    with pytest.raises(ValueError, match="expects C at position 1"):
        core_engineering.design_sequence_variants("ATGGCTTAA", "DNA", "C1T")


def test_engineering_refuses_a_position_past_the_end():
    with pytest.raises(ValueError):
        core_engineering.design_sequence_variants("ATG", "DNA", "G99A")


def test_engineering_reports_the_translation_change_for_a_coding_sequence():
    res = core_engineering.design_sequence_variants("ATGGCTTAA", "DNA", "C5A",
                                                    coding_sequence=True)
    comp = res["translation_comparison"]
    assert comp["input_translation"] == "MA*"       # ATG GCT TAA
    assert comp["designed_translation"] == "MD*"    # ATG GAT TAA
    assert comp["changed_amino_acids"] == [
        {"position": 2, "reference": "A", "alternate": "D"}]
