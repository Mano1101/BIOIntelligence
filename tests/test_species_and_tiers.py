"""The species registry and the tier labeller.

The tier tests are the important ones. "Never present Tier C as measured" is
the rule the whole blueprint rests on, and these are what hold it: each one
takes a case where a mislabel would be easy and asserts the label is right.
"""
import json

import pytest

from biointel import core_species as species
from biointel import core_tiers as tiers


@pytest.fixture(autouse=True)
def temporary_registry(monkeypatch, tmp_path):
    monkeypatch.setenv("BIOINTELLIGENCE_DATA_DIR", str(tmp_path))
    return tmp_path


# ===========================================================================
# tiers
# ===========================================================================

def test_a_census_answer_with_datasets_is_measured():
    tier = tiers.classify("census", organism="human", datasets=12)
    assert tier.tier == "A"
    assert tier.is_measured is True
    assert "12 dataset(s)" in tier.badge()


def test_a_curated_annotation_is_not_called_measured():
    tier = tiers.classify("uniprot", organism="rabbit",
                          evidence_codes=("ECO:0000269",))
    assert tier.tier == "B"
    assert tier.is_measured is False
    assert tier.evidence_codes == ("ECO:0000269",)


def test_an_ortholog_transfer_is_inferred_and_names_where_it_came_from():
    """The rule the module exists for."""
    tier = tiers.classify("uniprot", organism="rabbit",
                          transferred_from="human",
                          ortholog_type="ortholog_one2one",
                          ortholog_identity=84.2)
    assert tier.tier == "C"
    assert tier.is_measured is False
    badge = tier.badge()
    assert "INFERRED" in badge
    assert "from human" in badge
    assert "one2one" in badge
    assert "84% identity" in badge


def test_a_curated_source_does_not_launder_a_transfer_into_tier_b():
    """A human UniProt annotation shown for rabbit is still an inference.

    UniProt never said it about rabbit, so reading it out of UniProt does not
    make it curated *for rabbit* -- the mistake that would make the whole
    species comparison dishonest.
    """
    transferred = tiers.classify("uniprot", organism="rabbit",
                                 transferred_from="human")
    native = tiers.classify("uniprot", organism="rabbit")
    assert transferred.tier == "C"
    assert native.tier == "B"


def test_a_transfer_within_the_same_organism_is_not_a_transfer():
    tier = tiers.classify("uniprot", organism="human",
                          transferred_from="human")
    assert tier.tier == "B"


def test_a_prediction_source_is_inferred_whatever_else_is_said():
    for source in ("alphafold", "interpro", "ensembl_homology"):
        assert tiers.classify(source, organism="human").tier == "C"


def test_a_measured_source_with_no_datasets_is_unavailable_not_zero():
    """An absence of data is not a measurement of zero expression."""
    tier = tiers.classify("census", organism="rat", datasets=0)
    assert tier.tier == "D"
    assert "not a measurement of zero" in tier.why


def test_a_cell_type_the_dataset_does_not_annotate_is_not_measured():
    tier = tiers.classify("census", organism="human", datasets=5,
                          cell_type_matched=False)
    assert tier.tier == "D"
    assert "no cells annotated as this cell type" in tier.why


def test_an_unknown_source_is_not_quietly_promoted():
    tier = tiers.classify("some_blog_post", organism="human")
    assert tier.tier == "D"
    assert "not a source this build knows how to rank" in tier.why


def test_an_empty_source_gets_no_tier():
    assert tiers.classify("").tier == "D"


def test_every_badge_is_readable_without_colour():
    """Colour alone would vanish in a print export and for a colour-blind
    reader, which is where a mislabelled number does the most damage."""
    made = (tiers.classify("census", organism="human", datasets=3),
            tiers.classify("uniprot", organism="human"),
            tiers.classify("alphafold", organism="human"),
            tiers.unavailable("hpa", "rat"))
    for tier in made:
        assert tiers.MEANING[tier.tier].upper() in tier.badge().upper()


def test_every_tier_explains_itself():
    for tier in tiers.TIERS:
        assert len(tiers.EXPLANATION[tier]) > 60
    assert "not the same as protein abundance" in tiers.EXPLANATION["A"]
    assert "not evidence in this organism" in tiers.EXPLANATION["C"]
    assert "not evidence that it is absent" in tiers.EXPLANATION["D"]


def test_a_value_cannot_be_shown_without_a_tier():
    with pytest.raises(tiers.TierError) as problem:
        tiers.labelled(4.2, None)
    assert "cannot be displayed without a tier" in str(problem.value)


def test_tier_d_refuses_to_carry_a_value():
    """If no source holds it, there is no number to print."""
    with pytest.raises(tiers.TierError) as problem:
        tiers.labelled(0.0, tiers.unavailable("census", "rat"))
    assert "no value to show" in str(problem.value)
    assert tiers.labelled(None, tiers.unavailable("census", "rat"))["value"] is None


def test_a_labelled_value_carries_its_whole_provenance():
    row = tiers.labelled(3.7, tiers.classify("census", organism="mouse",
                                             datasets=4))
    assert row["value"] == 3.7
    assert row["tier"] == "A"
    assert row["meaning"] == "measured"
    assert row["datasets"] == 4
    assert row["why"]


def test_the_strongest_provenance_wins_a_collapsed_row():
    made = (tiers.classify("alphafold", organism="human"),
            tiers.classify("uniprot", organism="human"),
            tiers.classify("census", organism="human", datasets=2))
    assert tiers.best(made).tier == "A"
    assert tiers.best((tiers.classify("alphafold", organism="human"),
                       tiers.classify("uniprot", organism="human"))).tier == "B"
    assert tiers.best(()).tier == "D"


def test_a_summary_counts_the_tiers_and_refuses_to_rank_them_by_confidence():
    made = (tiers.classify("census", organism="human", datasets=2),
            tiers.classify("uniprot", organism="human"),
            tiers.classify("uniprot", organism="rabbit",
                           transferred_from="human"),
            tiers.unavailable("census", "rabbit"))
    report = tiers.summarise(made)
    assert report["counts"] == {"A": 1, "B": 1, "C": 1, "D": 1}
    assert report["has_measured"] is True
    assert "1 measured" in report["summary"]
    assert "not how strong it is" in report["limitations"]
    assert "not evidence of absence" in report["limitations"]


def test_a_summary_of_nothing_does_not_claim_a_measurement():
    report = tiers.summarise(())
    assert report["has_measured"] is False
    assert report["summary"] == "nothing found"


# ===========================================================================
# species
# ===========================================================================

def test_the_built_in_species_are_all_loadable():
    found = species.load()
    for key in ("human", "mouse", "rat", "rabbit", "guinea_pig"):
        assert key in found, key
    assert found["human"].taxon_id == 9606
    assert found["mouse"].ensembl_name == "mus_musculus"


def test_only_human_and_mouse_have_measured_expression():
    """The audit's central finding. If this ever passes for rat, either a new
    source was added or something is being mislabelled."""
    found = species.load()
    measured = {key for key, item in found.items()
                if item.has_measured_expression()}
    assert measured == {"human", "mouse"}


def test_the_human_protein_atlas_is_not_offered_for_other_species():
    assert species.MEASURED_EXPRESSION["hpa"] == ("human",)
    assert "hpa" not in species.get("mouse").measured_sources()


def test_a_species_without_measured_data_says_which_tiers_it_has():
    tier_map = species.get("rabbit").tiers()
    assert tier_map["A_measured"]["available"] is False
    assert "no resource in this build holds" in tier_map["A_measured"]["why"]
    assert tier_map["B_curated"]["available"] is True
    assert tier_map["C_inferred"]["available"] is True


def test_nothing_is_transferred_to_the_reference_organism():
    assert species.get("human").tiers()["C_inferred"]["available"] is False


def test_no_proteome_accession_is_hard_coded():
    """An accession written from memory would be a fabricated database entry.
    They are resolved at runtime instead, and show as unresolved until then.
    """
    for item in species.BUILT_IN:
        assert item.proteome_id == "", item.key
    assert species.table()["species"][0]["proteome_id"] == "not resolved yet"


def test_nothing_claims_to_be_verified_until_it_has_been():
    for item in species.BUILT_IN:
        assert item.verified is False, item.key


def test_a_species_can_be_found_by_any_name_it_goes_by():
    for name in ("human", "Human", "homo_sapiens", "Homo sapiens", "9606"):
        assert species.get(name).key == "human"
    assert species.get("guinea pig").key == "guinea_pig"
    assert species.get("Guinea-Pig").key == "guinea_pig"


def test_an_unknown_species_lists_what_is_known():
    with pytest.raises(KeyError) as problem:
        species.get("tardigrade")
    assert "human" in str(problem.value)
    assert "add_species" in str(problem.value)


# ------------------------------------------------------- adding and removing

def test_a_user_can_add_a_species_and_it_survives_a_reload():
    added = species.add_species("ferret", "Ferret", "Mustela putorius furo",
                                9669, note="added for a collaboration")
    assert added.origin == "added by user"
    assert added.verified is False
    reloaded = species.load()["ferret"]
    assert reloaded.scientific_name == "Mustela putorius furo"
    assert reloaded.ensembl_name == "mustela_putorius_furo"
    assert reloaded.tiers()["A_measured"]["available"] is False


def test_an_added_species_appears_in_the_selector():
    species.add_species("ferret", "Ferret", "Mustela putorius furo", 9669)
    assert "ferret" in {row["key"] for row in species.table()["species"]}


@pytest.mark.parametrize("bad", [
    {"key": "", "scientific_name": "X y", "taxon_id": 1},
    {"key": "x", "scientific_name": "", "taxon_id": 1},
    {"key": "x", "scientific_name": "X y", "taxon_id": 0},
    {"key": "x", "scientific_name": "X y", "taxon_id": -5},
    {"key": "x", "scientific_name": "X y", "taxon_id": "not a number"},
])
def test_an_incomplete_species_is_refused_with_a_reason(bad):
    with pytest.raises(ValueError):
        species.add_species(common_name="X", **bad)


def test_a_correction_to_a_built_in_species_is_kept():
    species.add_species("rabbit", "Rabbit", "Oryctolagus cuniculus", 9986,
                        ensembl_name="oryctolagus_cuniculus_corrected")
    assert species.get("rabbit").ensembl_name == \
        "oryctolagus_cuniculus_corrected"


def test_a_user_species_can_be_removed_but_a_built_in_one_cannot():
    species.add_species("ferret", "Ferret", "Mustela putorius furo", 9669)
    assert species.remove_species("ferret") is True
    assert "ferret" not in species.load()
    with pytest.raises(ValueError) as problem:
        species.remove_species("human")
    assert "ships with the application" in str(problem.value)
    assert species.remove_species("nothing_like_this") is False


def test_the_registry_only_stores_what_differs_from_the_build():
    """Writing the built-ins back would freeze them: a later build that
    corrects an Ensembl name would be overridden by the old copy on disk."""
    species.add_species("ferret", "Ferret", "Mustela putorius furo", 9669)
    held = json.loads(species.registry_path().read_text(encoding="utf-8"))
    assert [row["key"] for row in held["species"]] == ["ferret"]


def test_a_damaged_registry_does_not_lose_the_built_in_species():
    species.registry_path().write_text("{ not json", encoding="utf-8")
    assert "human" in species.load()


def test_one_bad_row_does_not_lose_the_others():
    species.registry_path().write_text(json.dumps({
        "schema": species.SCHEMA,
        "species": [{"key": "broken"},
                    {"key": "ferret", "common_name": "Ferret",
                     "scientific_name": "Mustela putorius furo",
                     "taxon_id": 9669}]}), encoding="utf-8")
    found = species.load()
    assert "ferret" in found and "broken" not in found


# ---------------------------------------------------- resolving and verifying

def test_a_proteome_is_resolved_from_uniprot_and_then_remembered():
    calls = []

    def fetcher(url, **kwargs):
        calls.append(url)
        return {"data": {"results": [{"id": "UP000001811"}]},
                "release": "2026_03"}

    first = species.resolve_proteome("rabbit", fetcher=fetcher)
    assert first["ok"] is True
    assert first["proteome_id"] == "UP000001811"
    assert "organism_id:9986" in calls[0]

    again = species.resolve_proteome("rabbit", fetcher=fetcher)
    assert again["from"] == "registry"
    assert len(calls) == 1, "it must not ask twice"


def test_a_species_with_no_reference_proteome_is_told_apart_from_a_failure():
    def empty(url, **kwargs):
        return {"data": {"results": []}, "release": ""}

    species.add_species("ferret", "Ferret", "Mustela putorius furo", 9669)
    report = species.resolve_proteome("ferret", fetcher=empty)
    assert report["ok"] is False
    assert "lists no reference proteome" in report["error"]
    assert "may still exist" in report["error"]


def test_an_api_change_is_not_reported_as_a_missing_proteome():
    def changed(url, **kwargs):
        return {"data": {"results": [{"unexpected": "shape"}]}, "release": ""}

    report = species.resolve_proteome("rat", fetcher=changed)
    assert report["ok"] is False
    assert "API change, not a missing proteome" in report["error"]


def test_offline_resolution_says_unresolved_not_absent():
    report = species.resolve_proteome("rat", offline=True)
    assert report["ok"] is False
    assert "unresolved, not absent" in report["error"]


def test_a_network_failure_while_resolving_is_reported_as_such():
    from biointel import core_resources as resources

    def broken(url, **kwargs):
        raise resources.Offline("no network", url=url)

    report = species.resolve_proteome("rat", fetcher=broken)
    assert report["ok"] is False
    assert report["kind"] == "offline"


def test_verification_confirms_an_ensembl_name_and_marks_the_record():
    def fetcher(url, **kwargs):
        return {"data": {"species": [
            {"name": "mus_musculus", "taxon_id": "10090",
             "assembly": "GRCm39"}]}}

    report = species.verify("mouse", fetcher=fetcher)
    assert report["ok"] is True and report["verified"] is True
    assert report["assembly"] == "GRCm39"
    assert species.get("mouse").verified is True


def test_a_name_ensembl_does_not_list_is_reported_with_suggestions():
    def fetcher(url, **kwargs):
        return {"data": {"species": [
            {"name": "mustela_putorius_furo", "taxon_id": "9669"}]}}

    species.add_species("ferret", "Ferret", "Mustela putorius furo", 9669,
                        ensembl_name="ferret_wrong_name")
    report = species.verify("ferret", fetcher=fetcher)
    assert report["ok"] is False
    assert "will return nothing" in report["error"]
    assert "mustela_putorius_furo" in report["did_you_mean"]


def test_a_taxon_id_that_disagrees_with_ensembl_is_not_assumed_right():
    def fetcher(url, **kwargs):
        return {"data": {"species": [
            {"name": "rattus_norvegicus", "taxon_id": "99999"}]}}

    report = species.verify("rat", fetcher=fetcher)
    assert report["ok"] is False
    assert report["verified"] is False
    assert "One of them is wrong" in report["error"]
    assert species.get("rat").verified is False


# ------------------------------------------------------------------ the table

def test_the_table_puts_the_organisms_with_real_data_first():
    rows = species.table()["species"]
    assert rows[0]["measured_expression"] is True
    assert rows[-1]["measured_expression"] is False


def test_the_table_states_how_few_species_have_measured_data():
    report = species.table()
    assert report["with_measured_expression"] == 2
    text = report["limitations"]
    assert "2 of" in text
    assert "Human" in text and "Mouse" in text
    assert "human and mouse only" in text
    assert "never hard-coded" in text
