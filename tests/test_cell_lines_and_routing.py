"""The cell line catalogue, and the router that uses it.

The router's alias lists began as a handful of hardcoded examples. They now
come from the catalogues, so these tests check two things: that the
catalogues are deep enough to be useful, and that matching against them is
done on whole terms. Plain substring matching found the alias "ST" inside
"luxol fast blue" and "IF" inside "different", which is the kind of failure
nobody notices until a query routes somewhere absurd.
"""
import pytest

from biointel import core_cell_lines as cl
from biointel import core_techniques as ct
from biointel.core_universal_intelligence import classify_query, search_workspace


# --------------------------------------------------------------------------
# the catalogue
# --------------------------------------------------------------------------

SPEC_LISTED = ["HeLa", "HEK293", "HEK293T", "A549", "RAW 264.7", "THP-1",
               "Jurkat", "SH-SY5Y", "PC12", "BV2", "U87", "Caco-2", "HCT116",
               "MCF-7", "MDA-MB-231", "Primary neurons", "Astrocytes",
               "Microglia", "Macrophages", "T cells", "B cells",
               "Fibroblasts", "Endothelial cells"]


@pytest.mark.parametrize("listed", SPEC_LISTED)
def test_every_cell_line_the_specification_lists_is_findable(listed):
    assert cl.find(listed), f"the specification lists {listed!r} and nothing matches"


def test_the_catalogue_goes_past_the_listed_examples():
    assert len(cl.CELL_LINES) > len(SPEC_LISTED) * 2


def test_several_organisms_are_represented():
    stats = cl.statistics()
    assert stats["total"] == len(cl.CELL_LINES)
    assert len(stats["by_organism"]) >= 5
    assert stats["primary_or_stem"] >= 10, \
        "primary and stem-cell models are not optional context"


@pytest.mark.parametrize("key", sorted(cl.CELL_LINES))
def test_every_entry_warns_about_something_specific(key):
    """A cell line entry without its catch is just a name."""
    line = cl.CELL_LINES[key]
    assert len(line.caution) > 40, f"{line.name}: the caution says nothing"
    for field in ("organism", "tissue", "cell_type", "growth"):
        assert getattr(line, field), f"{line.name}: {field} is empty"


def test_no_cell_line_is_listed_twice():
    names = [line.name.lower() for line in cl.CELL_LINES.values()]
    assert len(names) == len(set(names))


def test_the_catches_that_change_an_experiment_are_recorded():
    """Each of these is a result someone has wasted months on."""
    assert "TLR4" in cl.get("HEK293").caution
    assert "aspase-3" in cl.get("MCF-7").caution
    assert "PMA" in cl.get("THP-1").caution
    assert "differentiat" in cl.get("SH-SY5Y").caution
    assert "nterferon" in cl.get("Vero").caution


def test_identity_is_not_claimed_by_the_catalogue():
    note = cl.AUTHENTICATION_NOTE
    assert "STR profiling" in note
    assert "Nothing here authenticates" in note
    assert "cross-contamination" in note


@pytest.mark.parametrize("written", ["RAW264.7", "RAW 264.7", "raw-264.7",
                                     "RAW 264,7".replace(",", ".")])
def test_punctuation_does_not_stop_a_match(written):
    assert cl.find(written)[0].name == "RAW 264.7"


def test_the_more_specific_line_wins_over_its_parent():
    assert cl.find("HEK293T")[0].name == "HEK293T"


def test_a_tissue_word_finds_the_models_for_it():
    microglia = {line.name for line in cl.find("microglia")}
    assert {"BV2", "HMC3", "Primary microglia"} <= microglia


def test_an_unknown_line_returns_nothing():
    assert cl.find("NOT-A-CELL-LINE-9000") == []


# --------------------------------------------------------------------------
# routing
# --------------------------------------------------------------------------

def test_short_aliases_no_longer_match_inside_words():
    """'ST' is spatial transcriptomics and must not be found in 'fast'."""
    matches = {m for e in classify_query("Luxol Fast Blue")["entities"]
               for m in e["matches"]}
    assert "luxol fast blue" in matches
    assert "st" not in matches


def test_if_is_not_found_inside_different():
    matches = {m for e in classify_query("a difference in staining")["entities"]
               for m in e["matches"]}
    assert "if" not in matches


def test_a_standalone_abbreviation_still_routes():
    types = {e["type"] for e in classify_query("IF staining of cortex")["entities"]}
    assert "technique" in types


def test_a_gene_is_recognised_by_shape_not_by_a_hardcoded_list():
    """The old list held ten genes. A gene query must not depend on being
    one of them."""
    entities = {e["type"]: e for e in classify_query("SLC17A7 expression")["entities"]}
    assert "gene" in entities
    assert "SLC17A7" in entities["gene"]["matches"]


def test_a_gene_hit_says_whether_it_was_confirmed(tmp_path):
    entity = [e for e in classify_query("TP53")["entities"]
              if e["type"] == "gene"][0]
    assert "confirmed_against_ncbi" in entity
    assert "gene_table_available" in entity
    assert entity["gene_table_available"] in (True, False)


def test_a_cell_line_query_returns_the_catalogue_entry():
    result = search_workspace("RAW 264.7 + LPS")
    assert result["cell_line_matches"]
    first = result["cell_line_matches"][0]
    assert first["cell line"] == "RAW 264.7"
    assert "watch out for" in first


def test_a_technique_query_returns_catalogue_records():
    result = search_workspace("Golgi-Cox")
    assert result["technique_matches"]
    assert result["technique_matches"][0]["name"] == "Golgi-Cox staining"


def test_the_router_reports_how_big_its_catalogues_are():
    sizes = search_workspace("HeLa")["catalogue_sizes"]
    assert sizes["techniques"] == len(ct.TECHNIQUES)
    assert sizes["cell_lines"] == len(cl.CELL_LINES)
    assert sizes["techniques"] > 150 and sizes["cell_lines"] > 50


def test_the_router_still_classifies_sequences():
    assert classify_query("ACDEFGHIKLMNPQRSTVWY")["entities"][0]["type"] \
        == "protein_sequence"
    assert classify_query("ACGTACGTACGTACGTACGTACGT")["entities"][0]["type"] \
        == "nucleic_acid_sequence"


def test_routing_is_called_a_suggestion_not_a_finding():
    notice = classify_query("TP53")["scientific_notice"]
    assert "not biological validation" in notice
