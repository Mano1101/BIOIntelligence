import pytest

from biointel.core_structtools import (
    interface_buried_surface_area, haddock_air_restraint_template,
)


def test_bsa_rejects_same_chain_before_optional_dependency():
    with pytest.raises(ValueError, match="different chains"):
        interface_buried_surface_area("", "A", "A")


def test_bsa_validates_probe_and_sampling():
    with pytest.raises(ValueError, match="Probe radius"):
        interface_buried_surface_area("", "A", "B", probe=0.1)
    with pytest.raises(ValueError, match="point number"):
        interface_buried_surface_area("", "A", "B", points=10)


def test_haddock_template_requires_active_residues():
    with pytest.raises(ValueError, match="active residue"):
        haddock_air_restraint_template("A", "B", [], [3])


def test_haddock_template_contains_chain_selections():
    result = haddock_air_restraint_template("A", "B", [12, 15], [34])
    assert "Chain/segment A" in result
    assert "Active residues: 12 15" in result
    assert "Chain/segment B" in result


def test_haddock_template_rejects_invalid_residue_numbers():
    with pytest.raises(ValueError, match="positive integers"):
        haddock_air_restraint_template("A", "B", [0], [4])
