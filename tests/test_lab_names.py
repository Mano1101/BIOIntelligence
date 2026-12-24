"""The names a lab types, which are not gene symbols."""
import pytest

from biointel import core_lab_names as ln


def test_a_phospho_form_resolves_to_its_gene():
    """pJNK returned nothing because it is not a symbol."""
    result = ln.resolve("pJNK")
    assert result["symbols"] == ["MAPK8", "MAPK9", "MAPK10"]
    assert result["modification"] == "phosphorylated"
    assert "not a different gene" in result["note"]


def test_c_fos_resolves_with_and_without_the_hyphen():
    for query in ("cFos", "c-Fos", "c fos"):
        assert ln.resolve(query)["symbols"] == ["FOS"]


def test_a_family_name_returns_every_gene_and_says_to_choose():
    result = ln.resolve("ERK")
    assert set(result["symbols"]) == {"MAPK1", "MAPK3"}
    assert result["ambiguous"] is True
    assert "MAPK3" in result["note"]


def test_the_erk_numbering_trap_is_spelled_out():
    assert "other way round" in ln.resolve("ERK")["note"]


def test_p53_is_tp53():
    assert ln.resolve("p53")["symbols"] == ["TP53"]


def test_p21_warns_about_the_other_p21():
    assert "PAK1" in ln.resolve("p21")["note"]


def test_a_real_symbol_is_left_alone_when_it_is_also_a_lab_name():
    assert ln.resolve("AhR")["symbols"] == ["AHR"]


def test_a_bare_p_prefix_is_not_stripped_from_an_unrelated_name():
    """PARP must not be read as phospho-ARP."""
    assert ln.resolve("PARP")["symbols"] == ["PARP1"]
    assert ln.resolve("PARP")["modification"] == ""


def test_an_unknown_name_is_reported_not_approximated():
    result = ln.resolve("ZZZ9")
    assert result["symbols"] == []
    assert result["is_lab_name"] is False


def test_an_empty_query_is_refused():
    with pytest.raises(ValueError):
        ln.resolve("  ")


def test_phospho_spelled_out_works_too():
    assert ln.resolve("phospho-AKT")["symbols"][0] == "AKT1"


def test_cleaved_caspase_resolves():
    result = ln.resolve("cleaved-Caspase-3")
    assert result["symbols"] == ["CASP3"]
    assert result["modification"] == "cleaved"


def test_antibody_names_are_mapped_to_their_gene():
    assert ln.resolve("NeuN")["symbols"] == ["RBFOX3"]
    assert "antibody name" in ln.resolve("NeuN")["note"]


def test_suggestions_help_a_near_miss():
    assert "ERK1" in ln.suggestions("ERK")


def test_the_lookup_sends_the_translated_symbols_to_the_search():
    from biointel import mod_pathway_lookup as mpl
    import tempfile, os
    empty = os.path.join(tempfile.mkdtemp(), "none.sqlite")
    result = mpl.run_lookup(empty, "", "pJNK", "", ["Reactome"], 0, 0, 9606,
                            False)
    assert "MAPK8" in result["queries"]
    assert result["lab_name"]["symbols"] == ["MAPK8", "MAPK9", "MAPK10"]
