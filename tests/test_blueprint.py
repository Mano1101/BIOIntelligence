"""The blueprint: the layer where facts from different resources meet.

The tests that matter most here are the ones that try to get human data to
appear under another organism's name, and the ones that check an empty answer
is not dressed up as a finding.
"""
import pytest

from biointel import core_blueprint as blueprint
from biointel import core_cell_locations as locations


@pytest.fixture(autouse=True)
def temporary_cache(monkeypatch, tmp_path):
    monkeypatch.setenv("BIOINTELLIGENCE_DATA_DIR", str(tmp_path))


def ontology_fetcher(label="macrophage", ontology="cl",
                     term_id="CL:0000235"):
    def fetcher(url, **kwargs):
        return {"data": {"_embedded": {"terms": [
            {"obo_id": term_id, "label": label,
             "ontology_name": ontology}]}}}
    return fetcher


def go_answer(*rows, total=None):
    body = {"results": list(rows)}
    if total is not None:
        body["pageInfo"] = {"total": total}
    return {"data": body, "release": "2026-11-01"}


def go_row(symbol="EGFR", accession="P00533", evidence="IDA",
           go_id="GO:0005886", name="Epidermal growth factor receptor"):
    return {"geneProductId": f"UniProtKB:{accession}", "symbol": symbol,
            "goEvidence": evidence, "goId": go_id, "name": name}


def census_reader(cells=1000, mean_counts=((0, 5.0),), genes=("EGFR",),
                  datasets=4):
    def read(organism_name, term_id, symbols, **kwargs):
        return {"cells": cells, "genes": list(genes), "feature_ids": {},
                "datasets": datasets, "chunks": [list(mean_counts)],
                "release": "stable"}
    return read


# =========================================================== the blueprint

def test_a_blueprint_lists_every_compartment_without_loading_any_proteins():
    """Cheap by design: this is what keeps local storage small."""
    report = blueprint.blueprint("human", "CL:0000235",
                                 ontology_fetcher=ontology_fetcher())
    assert report["ok"] is True
    assert report["compartment_count"] == len(locations.SITES)
    assert all(item["proteins_loaded"] is False
               for item in report["compartments"])
    assert all("nothing is fetched until then" in item["load_hint"]
               for item in report["compartments"])


def test_the_compartments_come_out_from_the_surface_inwards():
    report = blueprint.blueprint("human", "CL:0000235",
                                 ontology_fetcher=ontology_fetcher())
    seen = []
    for item in report["compartments"]:
        if item["layer"] not in seen:
            seen.append(item["layer"])
    assert seen == list(locations.LAYERS)


def test_every_compartment_carries_a_go_identifier():
    report = blueprint.blueprint("human", "CL:0000235",
                                 ontology_fetcher=ontology_fetcher())
    for item in report["compartments"]:
        assert item["go_id"].startswith("GO:")


def test_an_organism_without_measured_data_is_warned_about_up_front():
    report = blueprint.blueprint("rabbit", "CL:0000235",
                                 ontology_fetcher=ontology_fetcher())
    assert report["measured_expression_available"] is False
    warnings = " ".join(report["manifest"]["warnings"])
    assert "No measured expression source covers Rabbit" in warnings
    assert "not a measurement here" in warnings


def test_human_and_mouse_are_not_warned_about():
    for organism in ("human", "mouse"):
        report = blueprint.blueprint(organism, "CL:0000235",
                                     ontology_fetcher=ontology_fetcher())
        assert report["measured_expression_available"] is True
        assert not any("No measured expression source" in text
                       for text in report["manifest"]["warnings"])


def test_a_provisional_cell_type_is_flagged_on_the_blueprint():
    report = blueprint.blueprint("human", "PCL:0017000",
                                 ontology_fetcher=ontology_fetcher(
                                     ontology="pcl", term_id="PCL:0017000"))
    assert report["provisional_term"] is True
    assert any("Provisional" in text
               for text in report["manifest"]["warnings"])


def test_a_cell_type_that_cannot_be_resolved_still_gives_a_blueprint():
    """Losing the label must not lose the compartment map."""
    def broken(url, **kwargs):
        raise RuntimeError("OLS is down")

    report = blueprint.blueprint("human", "CL:0000235",
                                 ontology_fetcher=broken)
    assert report["ok"] is True
    assert report["cell_type_label"] == "CL:0000235"
    assert any("could not be resolved" in text
               for text in report["manifest"]["warnings"])


def test_a_bad_cell_type_identifier_is_refused():
    report = blueprint.blueprint("human", "macrophage")
    assert report["ok"] is False
    assert "CL:0000235" in report["error"]


def test_an_unknown_organism_is_refused_with_the_known_ones_listed():
    report = blueprint.blueprint("dragon", "CL:0000235")
    assert report["ok"] is False
    assert "human" in report["error"]


def test_the_blueprint_says_it_is_not_a_simulation():
    text = blueprint.blueprint("human", "CL:0000235",
                               ontology_fetcher=ontology_fetcher()
                               )["limitations"]
    assert "not a simulation of a" in text
    assert "nothing here models anything" in text
    assert "never evidence that the fact is false" in text


# ==================================================== proteins per compartment

def test_a_compartments_proteins_come_back_as_curated_tier_b():
    report = blueprint.compartment_proteins(
        "GO:0005886", fetcher=lambda url, **k: go_answer(go_row()))
    assert report["ok"] is True
    assert report["tier"] == "B"
    row = report["proteins"][0]
    assert row["symbol"] == "EGFR"
    assert row["accession"] == "P00533"
    assert row["placement"]["tier"] == "B"
    assert "MEASURED" not in row["placement"]["badge"]


def test_the_query_is_scoped_to_the_organisms_own_taxon():
    seen = []

    def fetcher(url, **kwargs):
        seen.append(url)
        return go_answer(go_row())

    blueprint.compartment_proteins("GO:0005886", species="rabbit",
                                   fetcher=fetcher)
    assert "taxonId=9986" in seen[0]
    assert "taxonUsage=exact" in seen[0]


def test_descendant_terms_are_included_so_a_parent_is_not_empty():
    seen = []

    def fetcher(url, **kwargs):
        seen.append(url)
        return go_answer(go_row())

    blueprint.compartment_proteins("GO:0005739", fetcher=fetcher)
    assert "goUsage=descendants" in seen[0]


def test_several_annotations_of_one_protein_become_one_row_with_both_codes():
    report = blueprint.compartment_proteins(
        "GO:0005886", fetcher=lambda url, **k: go_answer(
            go_row(evidence="IDA"), go_row(evidence="IBA")))
    assert report["count"] == 1
    assert report["proteins"][0]["evidence_codes"] == ["IBA", "IDA"]


def test_a_page_says_it_is_a_page_rather_than_the_whole_compartment():
    manifest = blueprint.Manifest()
    report = blueprint.compartment_proteins(
        "GO:0005737", page_size=2, manifest=manifest,
        fetcher=lambda url, **k: go_answer(go_row("A"), go_row("B"),
                                           total=14000))
    assert report["is_a_page"] is True
    assert report["total_available"] == 14000
    assert any("is a page, not the compartment" in text
               for text in manifest.warnings)


def test_experimental_only_narrows_the_query_rather_than_the_result():
    """Filtering afterwards would make the page counts wrong."""
    seen = []

    def fetcher(url, **kwargs):
        seen.append(url)
        return go_answer(go_row())

    blueprint.compartment_proteins("GO:0005886", experimental_only=True,
                                   fetcher=fetcher)
    assert "evidenceCode=ECO:0000006" in seen[0]


def test_an_empty_compartment_is_reported_as_unannotated_not_as_empty():
    report = blueprint.compartment_proteins(
        "GO:0005886", species="guinea_pig",
        fetcher=lambda url, **k: go_answer())
    assert report["ok"] is True and report["count"] == 0
    assert "nothing has been annotated" in report["nothing_found"]
    assert "not that the" in report["nothing_found"]


def test_an_unreadable_go_answer_is_an_api_change_not_an_empty_compartment():
    report = blueprint.compartment_proteins(
        "GO:0005886", fetcher=lambda url, **k: {"data": {"wrong": 1}})
    assert report["ok"] is False
    assert "API change, not an empty compartment" in report["error"]


def test_the_protein_list_admits_go_does_not_annotate_cell_types():
    """The easiest wrong claim in the blueprint, said out loud instead."""
    report = blueprint.compartment_proteins(
        "GO:0005886", fetcher=lambda url, **k: go_answer(go_row()))
    text = report["limitations"]
    assert "not to cell types" in text
    assert "for the organism, not for the cell type you chose" in text
    assert "Nothing here is a measurement" in text


def test_offline_with_nothing_cached_does_not_say_the_compartment_is_empty():
    report = blueprint.compartment_proteins("GO:0005886", offline=True)
    assert report["ok"] is False
    assert "not evidence the compartment is empty" in report["error"]


def test_a_protein_list_is_cached_and_reused():
    calls = []

    def fetcher(url, **kwargs):
        calls.append(url)
        return go_answer(go_row())

    blueprint.compartment_proteins("GO:0005886", fetcher=fetcher)
    second = blueprint.compartment_proteins("GO:0005886", fetcher=fetcher)
    assert len(calls) == 1
    assert second["from_cache"] is True


# ======================================================= expression overlay

def test_expression_is_a_separate_column_with_its_own_tier():
    proteins = blueprint.compartment_proteins(
        "GO:0005886", fetcher=lambda url, **k: go_answer(go_row()))
    report = blueprint.with_expression(proteins, "CL:0000235",
                                       census_reader=census_reader())
    row = report["proteins"][0]
    assert row["placement"]["tier"] == "B"
    assert row["expression"]["tier"] == "A"
    assert row["expression"]["mean"] == 0.005
    assert row["expression"]["datasets"] == 4
    assert "mRNA, not protein abundance" in report["expression_note"]


def test_an_organism_with_no_measured_source_gets_an_unavailable_column():
    """Not a number borrowed from human. This is the whole point."""
    proteins = blueprint.compartment_proteins(
        "GO:0005886", species="rabbit",
        fetcher=lambda url, **k: go_answer(go_row()))
    manifest = blueprint.Manifest()
    report = blueprint.with_expression(proteins, "CL:0000235",
                                       species="rabbit", manifest=manifest,
                                       census_reader=census_reader())
    row = report["proteins"][0]
    assert report["expression_tier"] == "D"
    assert row["expression"]["tier"] == "D"
    assert row["expression"]["value"] is None
    assert "rather than filled from another organism" in \
        report["expression_note"]
    assert any("no measured source exists" in text
               for text in manifest.warnings)


def test_a_failed_expression_query_leaves_the_column_unavailable():
    proteins = blueprint.compartment_proteins(
        "GO:0005886", fetcher=lambda url, **k: go_answer(go_row()))

    def broken(*args, **kwargs):
        raise RuntimeError("Census unreachable")

    report = blueprint.with_expression(proteins, "CL:0000235",
                                       census_reader=broken)
    assert report["expression_tier"] == "D"
    assert report["proteins"][0]["expression"]["value"] is None
    assert "failure to fetch" in report["expression_note"]


def test_only_the_visible_page_is_queried_and_the_rest_says_why():
    rows = [go_row(f"GENE{n}", f"P{n:05d}") for n in range(5)]
    proteins = blueprint.compartment_proteins(
        "GO:0005886", fetcher=lambda url, **k: go_answer(*rows))
    report = blueprint.with_expression(
        proteins, "CL:0000235", limit=2,
        census_reader=census_reader(genes=("GENE0", "GENE1"),
                                    mean_counts=((0, 5.0), (1, 2.0))))
    assert report["proteins"][0]["expression"]["tier"] == "A"
    tail = report["proteins"][4]["expression"]
    assert tail["tier"] == "D"
    assert "only the first 2" in tail["why"]


def test_a_cell_type_with_no_cells_does_not_become_an_expression_of_zero():
    proteins = blueprint.compartment_proteins(
        "GO:0005886", fetcher=lambda url, **k: go_answer(go_row()))
    report = blueprint.with_expression(
        proteins, "CL:0000235",
        census_reader=census_reader(cells=0, mean_counts=(), datasets=0))
    row = report["proteins"][0]
    assert row["expression"]["tier"] == "D"
    assert row["expression"]["value"] is None


def test_nothing_to_overlay_is_not_an_error():
    report = blueprint.with_expression({"proteins": []}, "CL:0000235")
    assert "No proteins to overlay" in report["expression_note"]


# ===================================================== comparing species

def homology_fetcher(*targets):
    rows = []
    for species_name, kind, identity, symbol in targets:
        rows.append({
            "type": kind, "method_link_type": "ENSEMBL_ORTHOLOGUES",
            "taxonomy_level": "Boreoeutheria",
            "source": {"species": "homo_sapiens", "id": "ENSG00000146648",
                       "perc_id": 90.0},
            "target": {"species": species_name, "id": f"ENS_{species_name}",
                       "gene_symbol": symbol, "perc_id": identity}})

    def fetcher(url, **kwargs):
        return {"data": {"data": [{"id": "ENSG00000146648",
                                   "homologies": rows}]}}
    return fetcher


def test_a_comparison_measures_where_it_can_and_infers_where_it_must():
    report = blueprint.species_comparison(
        "EGFR", ["human", "mouse", "rabbit"],
        cell_type_term_id="CL:0000235",
        homology_fetcher=homology_fetcher(
            ("mus_musculus", "ortholog_one2one", 88.0, "Egfr"),
            ("oryctolagus_cuniculus", "ortholog_one2one", 84.0, "EGFR")),
        census_reader=census_reader())
    assert report["ok"] is True
    by_species = {row["species"]: row for row in report["rows"]}
    assert by_species["human"]["expression"]["tier"] == "A"
    assert by_species["mouse"]["expression"]["tier"] == "A"
    assert by_species["rabbit"]["expression"]["tier"] == "D"
    assert "Rabbit" in report["inferred_only"]


def test_human_expression_never_appears_under_another_organisms_name():
    """The comparison's whole temptation, asserted directly."""
    report = blueprint.species_comparison(
        "EGFR", ["human", "guinea_pig"], cell_type_term_id="CL:0000235",
        homology_fetcher=homology_fetcher(
            ("cavia_porcellus", "ortholog_one2one", 80.0, "EGFR")),
        census_reader=census_reader())
    human = [r for r in report["rows"] if r["species"] == "human"][0]
    guinea = [r for r in report["rows"] if r["species"] == "guinea_pig"][0]
    assert human["expression"]["mean"] is not None
    assert guinea["expression"]["mean"] is None
    assert guinea["expression"]["mean"] != human["expression"]["mean"]
    assert "No measured expression source covers Guinea pig" in \
        guinea["expression"]["why"]


def test_the_source_organism_is_marked_and_not_given_an_ortholog_note():
    report = blueprint.species_comparison(
        "EGFR", ["human", "rat"],
        homology_fetcher=homology_fetcher(
            ("rattus_norvegicus", "ortholog_one2one", 86.0, "Egfr")))
    human = [r for r in report["rows"] if r["species"] == "human"][0]
    assert human["is_source"] is True
    assert "reference organism" in human["ortholog_note"]
    assert human["ambiguous_ortholog"] is False


def test_an_ambiguous_ortholog_is_flagged_on_the_comparison_row():
    report = blueprint.species_comparison(
        "EGFR", ["rabbit"],
        homology_fetcher=homology_fetcher(
            ("oryctolagus_cuniculus", "ortholog_one2many", 70.0, "EGFR-a"),
            ("oryctolagus_cuniculus", "ortholog_one2many", 65.0, "EGFR-b")))
    row = report["rows"][0]
    assert row["ambiguous_ortholog"] is True
    assert len(row["ortholog_alternatives"]) == 1
    assert "this choice is yours" in row["ortholog_note"]


def test_an_organism_with_no_ortholog_call_still_gets_a_row():
    report = blueprint.species_comparison(
        "EGFR", ["rabbit"], homology_fetcher=homology_fetcher())
    row = report["rows"][0]
    assert row["ortholog"] is None
    assert row["expression"]["tier"] == "D"


def test_a_comparison_without_a_cell_type_does_not_invent_expression():
    report = blueprint.species_comparison(
        "EGFR", ["human"], homology_fetcher=homology_fetcher())
    assert report["rows"][0]["expression"]["tier"] == "D"
    assert "No cell type was chosen" in report["rows"][0]["expression"]["why"]


def test_an_empty_gene_or_species_list_is_refused():
    assert "Name a gene" in blueprint.species_comparison("", ["human"])["error"]
    assert "registry" in blueprint.species_comparison(
        "EGFR", ["nothing_like_this"])["error"]


def test_the_comparison_says_the_numbers_are_not_comparable_as_absolutes():
    report = blueprint.species_comparison(
        "EGFR", ["human", "mouse"], cell_type_term_id="CL:0000235",
        homology_fetcher=homology_fetcher(
            ("mus_musculus", "ortholog_one2one", 88.0, "Egfr")),
        census_reader=census_reader())
    text = report["limitations"]
    assert "never shown under another organism's name" in text
    assert "not comparable between organisms as absolute numbers" in text


# ========================================================== the manifest

def test_the_manifest_records_every_query_with_its_resource_and_release():
    manifest = blueprint.Manifest(species="human", cell_type="CL:0000235")
    blueprint.compartment_proteins(
        "GO:0005886", manifest=manifest,
        fetcher=lambda url, **k: go_answer(go_row()))
    held = manifest.as_dict()
    assert held["query_count"] == 1
    row = held["queries"][0]
    assert row["resource"] == "go"
    assert row["release"] == "2026-11-01"
    assert row["tier"] == "B"
    assert row["url"].startswith("https://www.ebi.ac.uk/QuickGO/")
    assert row["at"].endswith("+00:00")


def test_the_manifest_names_the_application_version_and_the_tiers_used():
    from biointel.version import APP_VERSION

    manifest = blueprint.Manifest(species="human")
    manifest.record(what="x", resource="census", tier="A", release="stable")
    manifest.record(what="y", resource="ensembl", tier="C")
    held = manifest.as_dict()
    assert APP_VERSION in held["application"]
    assert held["tiers_used"] == ["A", "C"]
    assert held["releases"]["census"] == "stable"
    assert "Ensembl Compara" in held["ortholog_method"]


def test_a_release_that_was_not_published_is_recorded_as_unrecorded():
    manifest = blueprint.Manifest()
    manifest.record(what="x", resource="pdb")
    assert manifest.as_dict()["releases"]["pdb"] == "unrecorded"


def test_the_manifest_counts_what_came_from_the_cache():
    manifest = blueprint.Manifest()
    manifest.record(what="a", resource="go", from_cache=True)
    manifest.record(what="b", resource="go", from_cache=False)
    assert manifest.as_dict()["served_from_cache"] == 1


def test_a_warning_is_recorded_once_however_often_it_is_raised():
    manifest = blueprint.Manifest()
    for _ in range(3):
        manifest.warn("the same problem")
    assert manifest.as_dict()["warnings"] == ["the same problem"]


def test_the_manifest_carries_the_limitations_into_an_export():
    held = blueprint.Manifest().as_dict()
    assert "not a simulation" in held["limitations"]
    assert "No claim is made about the effect of any drug or particle" in \
        held["limitations"]


def test_ortholog_method_says_not_used_when_no_ortholog_was_looked_up():
    manifest = blueprint.Manifest()
    manifest.record(what="x", resource="go", tier="B")
    assert manifest.as_dict()["ortholog_method"] == "not used"
