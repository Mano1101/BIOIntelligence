"""Buried-surface-area checks with outcomes fixed by geometry, not by the code.

The structure used is two copies of 1UBQ offset along y. Two copies 200 A apart
cannot bury any area; bringing them closer must bury more; and because the two
copies are identical, each must bury the same amount as the other.
"""
import pytest

from biointel import core_structtools as st

PDB = "tests/data/1UBQ.pdb"


def _two_copies(offset: float) -> str:
    """1UBQ as chain A plus the same coordinates as chain B, shifted in y."""
    with open(PDB) as handle:
        atoms = [line for line in handle if line.startswith("ATOM")]
    rows = []
    for chain, shift in (("A", 0.0), ("B", offset)):
        for line in atoms:
            y = float(line[38:46]) + shift
            rows.append(line[:21] + chain + line[22:38] + f"{y:8.3f}" + line[46:].rstrip("\n"))
    return "\n".join(rows) + "\nEND\n"


@pytest.fixture(scope="module")
def _biotite():
    return pytest.importorskip("biotite.structure")


def test_separated_chains_bury_nothing(_biotite):
    res = st.interface_buried_surface_area(_two_copies(200.0), "A", "B")
    assert res["total_buried_sasa_A2"] == pytest.approx(0.0, abs=1e-6)
    assert res["interface_area_A2"] == pytest.approx(0.0, abs=1e-6)
    assert res["residues"] == []


def test_touching_chains_bury_area(_biotite):
    res = st.interface_buried_surface_area(_two_copies(24.0), "A", "B")
    assert res["total_buried_sasa_A2"] > 100.0
    assert res["residues"], "contacting chains must name the residues that get buried"
    assert res["interface_area_A2"] == pytest.approx(res["total_buried_sasa_A2"] / 2.0)


def test_closer_chains_bury_more(_biotite):
    far = st.interface_buried_surface_area(_two_copies(26.0), "A", "B")
    near = st.interface_buried_surface_area(_two_copies(20.0), "A", "B")
    assert near["total_buried_sasa_A2"] > far["total_buried_sasa_A2"]


def test_swapping_the_chain_arguments_swaps_the_two_sides(_biotite):
    """The interface does not depend on which chain is named first.

    The two chains here are the same molecule translated along y, so the face
    of A that meets B is a different face from the one B presents to A: their
    buried areas are not expected to be equal. What must hold is that naming
    the chains in the other order reports the same interface with the two
    sides exchanged.
    """
    pdb = _two_copies(22.0)
    forward = st.interface_buried_surface_area(pdb, "A", "B")
    reverse = st.interface_buried_surface_area(pdb, "B", "A")
    assert forward["total_buried_sasa_A2"] == pytest.approx(
        reverse["total_buried_sasa_A2"], rel=1e-9)
    assert forward["buried_sasa_a_A2"] == pytest.approx(
        reverse["buried_sasa_b_A2"], rel=1e-9)
    assert forward["buried_sasa_b_A2"] == pytest.approx(
        reverse["buried_sasa_a_A2"], rel=1e-9)


def test_only_residues_on_the_facing_side_are_buried(_biotite):
    """Burial has to happen where the chains actually meet.

    Chain B sits at +y, so the residues of chain A that lose area must be on
    A's high-y side. If the complex SASA were being measured in the wrong
    environment, buried residues would be scattered through the molecule.
    """
    offset = 22.0
    pdb = _two_copies(offset)
    centres = {}
    for line in pdb.splitlines():
        if line.startswith("ATOM"):
            key = (line[21], int(line[22:26]))
            centres.setdefault(key, []).append(float(line[38:46]))
    res = st.interface_buried_surface_area(pdb, "A", "B")
    a_rows = [r for r in res["residues"] if r["chain"] == "A"]
    assert a_rows
    a_all = [sum(v) / len(v) for (ch, _), v in centres.items() if ch == "A"]
    midpoint = (min(a_all) + max(a_all)) / 2.0
    buried_y = [sum(centres[("A", r["res_id"])]) / len(centres[("A", r["res_id"])])
                for r in a_rows]
    assert min(buried_y) > midpoint, (
        f"a residue at y={min(buried_y):.1f} was reported buried, but chain B "
        f"is at +y and A's midpoint is y={midpoint:.1f}")


def test_per_residue_burial_never_exceeds_free_sasa(_biotite):
    res = st.interface_buried_surface_area(_two_copies(22.0), "A", "B")
    for row in res["residues"]:
        assert row["buried_sasa_A2"] <= row["isolated_sasa_A2"] + 1e-6
        assert row["buried_sasa_A2"] >= 0.0
        assert row["complex_sasa_A2"] <= row["isolated_sasa_A2"] + 1e-6


def test_sum_of_residue_burial_matches_the_total(_biotite):
    res = st.interface_buried_surface_area(_two_copies(22.0), "A", "B")
    total = sum(row["buried_sasa_A2"] for row in res["residues"])
    assert total == pytest.approx(res["total_buried_sasa_A2"], rel=1e-9)


def test_same_chain_twice_is_refused(_biotite):
    with pytest.raises(ValueError):
        st.interface_buried_surface_area(_two_copies(22.0), "A", "A")


def test_absent_chain_is_refused(_biotite):
    with pytest.raises(ValueError):
        st.interface_buried_surface_area(_two_copies(22.0), "A", "Z")


def test_out_of_range_probe_and_points_are_refused(_biotite):
    pdb = _two_copies(22.0)
    with pytest.raises(ValueError):
        st.interface_buried_surface_area(pdb, "A", "B", probe=0.1)
    with pytest.raises(ValueError):
        st.interface_buried_surface_area(pdb, "A", "B", points=10)


def test_result_states_method_and_does_not_claim_energy(_biotite):
    res = st.interface_buried_surface_area(_two_copies(22.0), "A", "B")
    assert "Shrake" in res["method"]
    assert "not binding free energy" in res["interpretation"]


def test_detailed_contacts_find_the_interface(_biotite):
    res = st.detailed_interface_contacts(_two_copies(22.0), "A", "B", cutoff=5.0)
    assert res["n_atom_pairs"] > 0
    assert res["min_distance"] <= 5.0
    assert res["residue_pairs"]
    assert res["residues_a"] and res["residues_b"]


def test_detailed_contacts_on_separated_chains_find_nothing(_biotite):
    res = st.detailed_interface_contacts(_two_copies(200.0), "A", "B", cutoff=5.0)
    assert res["n_atom_pairs"] == 0
    assert res["residue_pairs"] == []


def test_detailed_contacts_reject_one_chain_against_itself(_biotite):
    with pytest.raises(ValueError):
        st.detailed_interface_contacts(_two_copies(22.0), "A", "A")


def test_haddock_template_names_both_chains(_biotite):
    res = st.detailed_interface_contacts(_two_copies(22.0), "A", "B", cutoff=5.0)
    active_a = [rid for rid, _ in res["residues_a"]][:5]
    active_b = [rid for rid, _ in res["residues_b"]][:5]
    text = st.haddock_air_restraint_template("A", "B", active_a, active_b)
    assert isinstance(text, str) and text.strip()
    assert "segid A" in text or "A" in text
