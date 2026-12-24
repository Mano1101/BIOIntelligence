"""The cell-type vocabulary and ortholog transfer.

Both are tested against recorded response shapes. The point of most of these
is the same: when the parser cannot read an answer, or a resource genuinely
holds nothing, the two must not come out looking alike.
"""
import pytest

from biointel import core_cell_ontology as onto
from biointel import core_orthologs as homology
from biointel import core_tiers as tiers


@pytest.fixture(autouse=True)
def temporary_cache(monkeypatch, tmp_path):
    monkeypatch.setenv("BIOINTELLIGENCE_DATA_DIR", str(tmp_path))


# ===========================================================================
# the Cell Ontology
# ===========================================================================

@pytest.mark.parametrize("given,expected", [
    ("CL:0000235", "CL:0000235"),
    ("cl_0000235", "CL:0000235"),
    ("CL_0000235", "CL:0000235"),
    (" cl:0000235 ", "CL:0000235"),
    ("PCL:0017000", "PCL:0017000"),
    ("UBERON:0002048", "UBERON:0002048"),
])
def test_an_identifier_is_recognised_however_it_is_written(given, expected):
    assert onto.normalise(given) == expected


@pytest.mark.parametrize("bad", [
    "macrophage", "CL:123", "GO:0005886", "", "CL:00002355",
])
def test_something_that_is_not_an_identifier_is_refused(bad):
    with pytest.raises(onto.NotInOntology):
        onto.normalise(bad)


def solr_answer(*docs):
    return {"data": {"response": {"docs": list(docs)}}}


def doc(term_id="CL:0000235", label="macrophage", ontology="cl", **extra):
    row = {"obo_id": term_id, "label": label, "ontology_name": ontology,
           "description": ["A mononuclear phagocyte."],
           "synonym": ["histiocyte"]}
    row.update(extra)
    return row


def test_a_search_returns_terms_with_their_identifiers_and_synonyms():
    report = onto.search("macrophage", fetcher=lambda url, **k: solr_answer(doc()))
    assert report["ok"] is True
    assert report["count"] == 1
    found = report["results"][0]
    assert found["term_id"] == "CL:0000235"
    assert found["label"] == "macrophage"
    assert "histiocyte" in found["synonyms"]
    assert found["source_url"].startswith("https://www.ebi.ac.uk/ols4/")


def test_an_identifier_typed_into_the_search_box_is_a_lookup():
    def fetcher(url, **kwargs):
        assert "/terms/" in url, "an identifier should not go to /search"
        return {"data": {"_embedded": {"terms": [doc()]}}}

    report = onto.search("CL:0000235", fetcher=fetcher)
    assert report["method"] == "looked up by identifier"
    assert report["results"][0]["term_id"] == "CL:0000235"


def test_a_search_that_matches_nothing_says_nothing_was_approximated():
    report = onto.search("not a cell type at all",
                         fetcher=lambda url, **k: solr_answer())
    assert report["ok"] is True
    assert report["count"] == 0
    assert "Nothing was matched approximately" in report["nothing_found"]
    assert "different cell type's data" in report["nothing_found"]


def test_an_unreadable_answer_is_an_api_change_not_an_absent_cell_type():
    report = onto.search("macrophage",
                         fetcher=lambda url, **k: {"data": {"unexpected": 1}})
    assert report["ok"] is False
    assert "API change, not an absent cell type" in report["error"]


def test_provisional_terms_are_excluded_unless_asked_for_and_then_flagged():
    searched = []

    def fetcher(url, **kwargs):
        searched.append(url)
        return solr_answer(doc(), doc("PCL:0017000", "a provisional type",
                                      "pcl"))

    without = onto.search("macrophage", fetcher=fetcher)
    assert "pcl" not in searched[0].split("ontology=")[1].split("&")[0]

    with_provisional = onto.search("macrophage", include_provisional=True,
                                   fetcher=fetcher)
    assert "pcl" in searched[1]
    assert with_provisional["provisional_count"] == 1
    flagged = [r for r in with_provisional["results"] if r["provisional"]]
    assert "PROVISIONAL" in flagged[0]["badge"]
    assert "not a settled" in flagged[0]["badge"]


def test_an_obsolete_term_is_not_offered():
    report = onto.search("macrophage", fetcher=lambda url, **k: solr_answer(
        doc(), doc("CL:0000001", "an old term", is_obsolete=True)))
    assert report["count"] == 1


def test_a_term_without_an_identifier_is_skipped_rather_than_half_shown():
    report = onto.search("macrophage", fetcher=lambda url, **k: solr_answer(
        {"label": "a term with no id"}, doc()))
    assert report["count"] == 1


def test_an_empty_query_asks_for_a_name_instead_of_searching():
    report = onto.search("   ")
    assert report["ok"] is False
    assert "macrophage" in report["error"]


def test_a_term_carries_its_parents_and_its_anatomy_cross_references():
    def fetcher(url, **kwargs):
        if url.endswith("/parents"):
            return {"data": {"_embedded": {"terms": [
                doc("CL:0000113", "mononuclear phagocyte")]}}}
        return {"data": {"_embedded": {"terms": [doc(obo_xref=[
            {"id": "UBERON:0002048", "description": "lung"},
            {"id": "GO:0005886", "description": "not anatomy"}])]}}}

    found = onto.term("CL:0000235", fetcher=fetcher)
    assert found.parents == (("CL:0000113", "mononuclear phagocyte"),)
    assert found.anatomy == (("UBERON:0002048", "lung"),)


def test_a_failed_hierarchy_lookup_loses_the_tree_not_the_term():
    calls = []

    def fetcher(url, **kwargs):
        calls.append(url)
        if url.endswith("/parents"):
            raise RuntimeError("parents endpoint is down")
        return {"data": {"_embedded": {"terms": [doc()]}}}

    found = onto.term("CL:0000235", fetcher=fetcher)
    assert found.label == "macrophage"
    assert found.parents == ()


def test_descendants_report_whether_they_were_truncated():
    rows = [doc(f"CL:000{1000 + n}", f"type {n}") for n in range(3)]
    report = onto.descendants("CL:0000235", limit=3,
                              fetcher=lambda url, **k:
                              {"data": {"_embedded": {"terms": rows}}})
    assert report["count"] == 3
    assert report["truncated"] is True
    assert "says nothing about whether any" in report["limitations"]


def test_offline_with_nothing_cached_does_not_claim_the_type_is_absent():
    report = onto.search("macrophage", offline=True)
    assert report["ok"] is False
    assert "not evidence the cell type does not exist" in report["error"]


def test_a_cached_search_is_served_offline_with_its_date():
    onto.search("macrophage", fetcher=lambda url, **k: solr_answer(doc()))
    report = onto.search("macrophage", offline=True)
    assert report["ok"] is True
    assert report["from_cache"] is True
    assert "Offline mode" in report["note"]


def test_the_module_says_the_ontology_is_species_neutral():
    for text in (onto.status()["limitations"], onto._LIMITATIONS):
        assert "species-neutral" in text
    assert "differ between studies" in onto._LIMITATIONS
    assert "could not be verified" in onto.status()["limitations"]


# ===========================================================================
# orthologs
# ===========================================================================

def homology_answer(*rows):
    return {"data": {"data": [{"id": "ENSG00000146648",
                               "homologies": list(rows)}]}}


def homology_row(target_species="oryctolagus_cuniculus",
                 kind="ortholog_one2one", target_identity=84.2,
                 source_identity=83.1, target_id="ENSOCUG00000001",
                 symbol="EGFR"):
    return {"type": kind, "method_link_type": "ENSEMBL_ORTHOLOGUES",
            "taxonomy_level": "Boreoeutheria",
            "source": {"species": "homo_sapiens", "id": "ENSG00000146648",
                       "perc_id": source_identity},
            "target": {"species": target_species, "id": target_id,
                       "gene_symbol": symbol, "perc_id": target_identity}}


def test_an_ortholog_keeps_its_type_and_both_identities():
    report = homology.orthologs_for_symbol(
        "EGFR", target_species="oryctolagus_cuniculus",
        fetcher=lambda url, **k: homology_answer(homology_row()))
    assert report["ok"] is True
    row = report["orthologs"][0]
    assert row["ortholog_type"] == "ortholog_one2one"
    assert row["identity"] == 84.2
    assert row["source_identity"] == 83.1
    assert row["one_to_one"] is True
    assert row["taxonomy_level"] == "Boreoeutheria"


def test_an_ortholog_is_badged_inferred_not_measured():
    """The rule the module exists to hold."""
    report = homology.orthologs_for_symbol(
        "EGFR", fetcher=lambda url, **k: homology_answer(homology_row()))
    badge = report["orthologs"][0]["badge"]
    assert "INFERRED" in badge
    assert "MEASURED" not in badge
    assert "from homo_sapiens" in badge


def test_a_transferred_fact_cannot_be_shown_without_its_caveat():
    found = homology._read_homologies(
        homology_answer(homology_row())["data"], "homo_sapiens", "EGFR")
    row = homology.transfer("Plasma membrane", found[0],
                            what="subcellular location")
    assert row["tier"] == "C"
    assert row["meaning"] == "inferred"
    assert "No experiment in oryctolagus_cuniculus is claimed" in row["caveat"]
    assert row["identity"] == 84.2
    assert row["what"] == "subcellular location"


def test_paralogues_and_projections_are_not_treated_as_orthologs():
    report = homology.orthologs_for_symbol("EGFR", fetcher=lambda url, **k:
                                           homology_answer(
                                               homology_row(),
                                               homology_row(kind="within_species_paralog"),
                                               homology_row(kind="projection")))
    assert report["count"] == 1


def test_a_one_to_many_call_says_so_in_its_confidence_note():
    report = homology.orthologs_for_symbol("EGFR", fetcher=lambda url, **k:
                                           homology_answer(homology_row(
                                               kind="ortholog_one2many")))
    note = report["orthologs"][0]["confidence_note"]
    assert "One-to-many" in note
    assert "not settled by the ortholog call" in note


def test_widely_different_identities_are_called_out():
    """A large gap between the two directions usually means a partial gene."""
    report = homology.orthologs_for_symbol("EGFR", fetcher=lambda url, **k:
                                           homology_answer(homology_row(
                                               target_identity=92.0,
                                               source_identity=41.0)))
    assert "one gene model is partial" in \
        report["orthologs"][0]["confidence_note"]


def test_an_unknown_ortholog_type_is_treated_as_weak_not_ignored():
    report = homology.orthologs_for_symbol("EGFR", fetcher=lambda url, **k:
                                           homology_answer(homology_row(
                                               kind="ortholog_something_new")))
    assert "treat it as weak" in report["orthologs"][0]["confidence_note"]


def test_results_can_be_narrowed_to_one_organism():
    answer = homology_answer(
        homology_row(target_species="oryctolagus_cuniculus"),
        homology_row(target_species="mus_musculus",
                     target_id="ENSMUSG00000020122"))
    both = homology.orthologs_for_symbol("EGFR",
                                         fetcher=lambda url, **k: answer)
    assert both["count"] == 2
    one = homology.orthologs_for_symbol("EGFR",
                                        target_species="mus_musculus",
                                        fetcher=lambda url, **k: answer)
    assert one["count"] == 1
    assert one["orthologs"][0]["target_species"] == "mus_musculus"


def test_no_ortholog_call_is_not_an_absent_gene():
    report = homology.orthologs_for_symbol(
        "EGFR", target_species="cavia_porcellus",
        fetcher=lambda url, **k: homology_answer())
    assert report["ok"] is True and report["count"] == 0
    assert "an absent call is not an absent gene" in report["nothing_found"]


def test_an_unreadable_answer_is_not_reported_as_no_orthologs():
    report = homology.orthologs_for_symbol(
        "EGFR", fetcher=lambda url, **k: {"data": {"wrong": "shape"}})
    assert report["ok"] is False
    assert "API change, not an absence of orthologs" in report["error"]


def test_a_gene_ensembl_does_not_have_is_told_apart_from_a_network_failure():
    from biointel import core_resources as resources

    def missing(url, **kwargs):
        raise resources.NotFound("no such gene", url=url)

    def broken(url, **kwargs):
        raise resources.Offline("no network", url=url)

    absent = homology.orthologs_for_symbol("NOTAGENE", fetcher=missing)
    assert "Check the symbol" in absent["error"]

    offline = homology.orthologs_for_symbol("EGFR", fetcher=broken)
    assert offline["kind"] == "offline"


def test_an_empty_query_is_refused_for_both_lookups():
    assert "gene symbol" in homology.orthologs_for_symbol("")["error"]
    assert "ENSG" in homology.orthologs_for_id("  ")["error"]


def test_offline_with_nothing_cached_does_not_claim_there_is_no_ortholog():
    report = homology.orthologs_for_symbol("EGFR", offline=True)
    assert report["ok"] is False
    assert "not evidence there is none" in report["error"]


# --------------------------------------------------- choosing between calls

def test_a_single_one_to_one_is_offered_as_the_clearest_case():
    report = homology.orthologs_for_symbol(
        "EGFR", fetcher=lambda url, **k: homology_answer(homology_row()))
    choice = homology.best_and_alternatives(report)
    assert choice["best"]["one_to_one"] is True
    assert choice["alternatives"] == []
    assert choice["ambiguous"] is False
    assert "still an inference" in choice["choice_note"]


def test_a_one_to_many_set_keeps_the_alternatives_instead_of_hiding_them():
    """Picking one is the user's judgement, not the parser's."""
    report = homology.orthologs_for_symbol("EGFR", fetcher=lambda url, **k:
        homology_answer(
            homology_row(kind="ortholog_one2many", target_identity=61.0,
                         target_id="A"),
            homology_row(kind="ortholog_one2many", target_identity=74.0,
                         target_id="B"),
            homology_row(kind="ortholog_one2many", target_identity=38.0,
                         target_id="C")))
    choice = homology.best_and_alternatives(report)
    assert choice["best"]["target_id"] == "B", "highest identity first"
    assert len(choice["alternatives"]) == 2
    assert choice["ambiguous"] is True
    assert "this choice is yours" in choice["choice_note"]


def test_a_one_to_one_is_preferred_over_a_higher_identity_one_to_many():
    report = homology.orthologs_for_symbol("EGFR", fetcher=lambda url, **k:
        homology_answer(
            homology_row(kind="ortholog_one2many", target_identity=99.0,
                         target_id="many"),
            homology_row(kind="ortholog_one2one", target_identity=70.0,
                         target_id="one")))
    choice = homology.best_and_alternatives(report)
    assert choice["best"]["target_id"] == "one"
    assert "not discarded" in choice["choice_note"]


def test_choosing_from_nothing_does_not_invent_a_best():
    choice = homology.best_and_alternatives({"orthologs": [],
                                             "nothing_found": "none here"})
    assert choice["best"] is None
    assert choice["choice_note"] == "none here"


def test_the_limitations_say_identity_is_not_function():
    text = homology.LIMITATIONS
    assert "not evidence that a gene does the same thing" in text
    assert "sequence similarity, which is not function" in text
    assert "never shown as measured" in text
    assert "change between releases" in text
