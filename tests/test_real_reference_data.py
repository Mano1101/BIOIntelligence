"""Validation against real published data, not synthetic fixtures.

Every reference value here comes from outside this project:

* `tests/data/1UBQ.pdb` — ubiquitin, refined at 1.8 Å, deposited 1987. The file
  carries the depositors' own HELIX and SHEET records, which makes it an
  independent reference for the secondary-structure code.
* `tests/data/1A8O.pdb` — HIV-1 capsid C-terminal domain, an all-helical fold.
* Published masses, formulae and InChIKeys for three well known small molecules.

P-SEA, the geometric method behind `secondary_structure`, assigns α-helix and
β-strand only. It does not call 3-10 or π helices, so those are compared
separately rather than counted as misses.
"""
from __future__ import annotations

import pathlib

import pytest
from Bio.PDB import PDBParser, PPBuilder
from Bio.SeqUtils.ProtParam import ProteinAnalysis

from biointel import core_chem, core_structtools as cst

DATA = pathlib.Path(__file__).resolve().parent / "data"
UBQ = DATA / "1UBQ.pdb"
A8O = DATA / "1A8O.pdb"

# UniProt P0CG48, the ubiquitin monomer; also the sequence modelled in 1UBQ.
UBIQUITIN = ("MQIFVKTLTGKTITLEVEPSDTIENVKAKIQDKEGIPPDQQRLIFAGKQLEDGRTLSDYN"
             "IQKESTLHLVLRLRGG")


def annotated_sse(path):
    """The depositors' HELIX and SHEET records, as residue-number sets.

    HELIX class lives in columns 39-40: 1 is a right-handed α helix, 5 is 3-10.
    """
    alpha, helix_310, strand = set(), set(), set()
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("HELIX"):
            target = helix_310 if line[38:40].strip() == "5" else alpha
            target.update(range(int(line[21:25]), int(line[33:37]) + 1))
        elif line.startswith("SHEET"):
            strand.update(range(int(line[22:26]), int(line[33:37]) + 1))
    return alpha, helix_310, strand


@pytest.fixture(scope="module")
def ubiquitin_sequence():
    chain = PDBParser(QUIET=True).get_structure("u", str(UBQ))[0]["A"]
    return "".join(str(p.get_sequence()) for p in PPBuilder().build_peptides(chain))


# ------------------------------------------------------- 1UBQ, ubiquitin
def test_sequence_in_the_file_is_the_published_ubiquitin_sequence(ubiquitin_sequence):
    assert ubiquitin_sequence == UBIQUITIN
    assert len(ubiquitin_sequence) == 76


def test_molecular_weight_matches_the_published_value(ubiquitin_sequence):
    mw = ProteinAnalysis(ubiquitin_sequence).molecular_weight()
    assert mw == pytest.approx(8564.8, abs=1.0)


def test_isoelectric_point_is_near_the_reported_value(ubiquitin_sequence):
    pi = ProteinAnalysis(ubiquitin_sequence).isoelectric_point()
    assert 6.0 < pi < 7.2


def test_alpha_helix_agrees_with_the_depositors_annotation():
    alpha, _, _ = annotated_sse(UBQ)
    called = {r["res_id"] for r in cst.secondary_structure(UBQ.read_text(encoding="utf-8"))
              if r["sse"] == "helix"}
    assert len(called & alpha) / len(alpha) >= 0.85


def test_beta_sheet_agrees_with_the_depositors_annotation():
    _, _, strand = annotated_sse(UBQ)
    called = {r["res_id"] for r in cst.secondary_structure(UBQ.read_text(encoding="utf-8"))
              if r["sse"] == "sheet"}
    assert len(called & strand) / len(strand) >= 0.70


def test_the_310_helix_is_left_as_coil_rather_than_called_alpha():
    """P-SEA does not assign 3-10; guessing would be worse than leaving it."""
    _, helix_310, _ = annotated_sse(UBQ)
    assert helix_310, "1UBQ should annotate a 3-10 helix at 56-59"
    called = {r["res_id"] for r in cst.secondary_structure(UBQ.read_text(encoding="utf-8"))
              if r["sse"] == "helix"}
    assert not (called & helix_310)


def test_total_sasa_is_in_the_published_range():
    total = sum(r["sasa"] for r in cst.solvent_accessibility(UBQ.read_text(encoding="utf-8")))
    assert 4000 < total < 6000


def test_superposing_a_structure_on_itself_is_zero():
    """Zero to numerical precision: the fit runs an SVD in floating point."""
    sup = cst.superimpose(UBQ.read_text(encoding="utf-8"), UBQ.read_text(encoding="utf-8"))
    assert sup.rmsd < 1e-4
    assert sup.n_aligned == 76


# --------------------------------------------- 1A8O, an all-helical fold
def test_helix_agrees_with_the_annotation_for_an_all_helical_domain():
    alpha, _, _ = annotated_sse(A8O)
    called = {r["res_id"] for r in cst.secondary_structure(A8O.read_text(encoding="utf-8"))
              if r["sse"] == "helix"}
    assert len(called & alpha) / len(alpha) >= 0.80


def test_no_sheet_is_invented_where_none_is_annotated():
    _, _, strand = annotated_sse(A8O)
    called = {r["res_id"] for r in cst.secondary_structure(A8O.read_text(encoding="utf-8"))
              if r["sse"] == "sheet"}
    assert not strand and not called


# ------------------------------------------------------- small molecules
@pytest.mark.parametrize("smiles,name,mw,formula,inchikey", [
    ("CC(=O)Oc1ccccc1C(=O)O", "aspirin", 180.159, "C9H8O4",
     "BSYNRYMUTXBXSQ-UHFFFAOYSA-N"),
    ("Cn1cnc2c1c(=O)n(C)c(=O)n2C", "caffeine", 194.194, "C8H10N4O2",
     "RYYVLZVUVIJVGH-UHFFFAOYSA-N"),
    ("CC(C)Cc1ccc(cc1)C(C)C(=O)O", "ibuprofen", 206.285, "C13H18O2",
     "HEFNNWSXXWATRW-UHFFFAOYSA-N"),
])
def test_small_molecule_against_reference_values(smiles, name, mw, formula, inchikey):
    d = core_chem.descriptors(core_chem.parse_molecule(smiles))
    assert d["mw"] == pytest.approx(mw, abs=0.02), name
    assert d["formula"] == formula, name
    assert d["inchikey"] == inchikey, name
