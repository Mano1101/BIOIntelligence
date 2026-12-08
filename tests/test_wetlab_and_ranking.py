"""Cell-culture assays, stains, inorganic synthesis — and how a request is ranked.

Adding these exposed that the ranker could not tell what a request was *for*.
"Is my nanoparticle toxic to cells" ranked liposome preparation first, because
the word nanoparticle matched `drug_delivery` and nothing weighed that against
the cytotoxicity assay. "Test the cytotoxicity of my conjugate" ranked a
coupling chemistry first, on the noun "conjugate". "Quantify protein with
Bradford" ranked the BCA assay first: both quantify protein and nothing
noticed one had been asked for by name.
"""
import pytest

from biointel import core_experiment as exp
from biointel import core_wetlab as wet

METHOD_IDS = sorted(wet.WETLAB_METHODS)
MATERIAL_IDS = sorted(wet.WETLAB_MATERIALS)


# -- the records ------------------------------------------------------------

@pytest.mark.parametrize("key", METHOD_IDS)
def test_method_is_complete_and_cited(key):
    method = wet.WETLAB_METHODS[key]
    for field in ("name", "categories", "principle", "starting_material", "product",
                  "reagents", "equipment", "steps", "conditions", "controls",
                  "validation", "cost", "purity", "time_hours", "limitations",
                  "reference"):
        assert method[field] not in ("", [], None), f"{key}.{field} is empty"
    reference = method["reference"]
    assert reference.get("doi") or reference.get("pmid"), \
        f"{key}: the reference cannot be looked up"
    assert isinstance(reference["year"], int)
    for step in method["steps"]:
        assert step["source"] in {"published", "general-practice"}, \
            f"{key}: step source {step['source']!r} is not allowed"


@pytest.mark.parametrize("key", METHOD_IDS)
def test_limitations_are_substantial(key):
    assert len(wet.WETLAB_METHODS[key]["limitations"]) > 120


@pytest.mark.parametrize("key", MATERIAL_IDS)
def test_material_is_complete(key):
    record = wet.WETLAB_MATERIALS[key]
    for field in ("role", "hazard", "handling", "incompatible_with", "storage",
                  "alternatives"):
        assert field in record, f"{key} has no {field!r}"
    for alternative in record["alternatives"]:
        assert isinstance(alternative, dict) and alternative.get("evidence")


def test_every_reagent_in_the_whole_library_has_a_material_record():
    unknown = sorted({reagent for method in exp.METHODS.values()
                      for reagent in method["reagents"]
                      if exp.material_record(reagent) is None})
    assert not unknown, f"no material record for: {unknown}"


# -- what each method must warn about ---------------------------------------

def test_mtt_warns_that_it_measures_metabolism_not_cell_number():
    limitations = wet.WETLAB_METHODS["mtt_assay"]["limitations"].lower()
    assert "not cell number" in limitations
    assert "without changing viability" in limitations


def test_mtt_requires_an_interference_control_for_coloured_test_articles():
    """Nanoparticles absorb and scatter; without this control the read is wrong."""
    controls = " ".join(wet.WETLAB_METHODS["mtt_assay"]["controls"]).lower()
    assert "but no cells" in controls
    assert "nanoparticle" in wet.WETLAB_METHODS["mtt_assay"]["limitations"].lower()


def test_the_gold_synthesis_insists_on_cleanliness():
    method = wet.WETLAB_METHODS["citrate_gold_synthesis"]
    assert "clean" in " ".join(s["text"] for s in method["steps"]).lower()
    assert "contamination" in method["limitations"].lower()


def test_the_gold_synthesis_does_not_claim_a_plasmon_band_proves_monodispersity():
    assert "alone does not establish monodispersity" in \
        wet.WETLAB_METHODS["citrate_gold_synthesis"]["limitations"]


def test_the_myelin_stain_states_where_it_does_not_work():
    """It cannot discern myelination in the peripheral nervous system."""
    limitations = wet.WETLAB_METHODS["luxol_fast_blue"]["limitations"].lower()
    assert "peripheral nervous system" in limitations


def test_the_myelin_stain_declares_differentiation_subjective():
    method = wet.WETLAB_METHODS["luxol_fast_blue"]
    assert "subjective" in method["limitations"].lower()
    assert "blind" in method["validation"].lower(), \
        "a subjective step needs blinded scoring when it is quantified"


# -- the merge --------------------------------------------------------------

def test_all_libraries_are_merged():
    for key in METHOD_IDS:
        assert key in exp.METHODS


def test_no_library_shadows_another():
    """A duplicate key would make one method unreachable; the merge raises."""
    seen = {}
    for _name, methods, materials, _categories in exp._LIBRARIES:
        for key in methods:
            assert key not in seen, f"{key} is defined in two libraries"
            seen[key] = _name


# -- ranking ----------------------------------------------------------------

ROUTING = [
    ("is my nanoparticle toxic to cells", "mtt_assay"),
    ("test cytotoxicity of my conjugate on cells", "mtt_assay"),
    ("is my aptamer conjugate safe for cells", "mtt_assay"),
    ("MTT assay for cell viability", "mtt_assay"),
    ("synthesise gold nanoparticles by citrate reduction", "citrate_gold_synthesis"),
    ("make graphene oxide from graphite", "hummers_graphene_oxide"),
    ("get carboxyl groups on my carbon particle", "hummers_graphene_oxide"),
    ("synthesise silica nanoparticles", "stober_silica"),
    ("prepare silica spheres by the Stöber process", "stober_silica"),
    ("stain myelin in brain sections", "luxol_fast_blue"),
    ("attach an aptamer to my nanoparticle", "edc_nhs_amide"),
    ("conjugate my aptamer to the carboxyl particle", "edc_nhs_amide"),
    ("bioconjugation of an amine aptamer to a carboxyl particle", "edc_nhs_amide"),
    ("attach a thiol aptamer to bare gold nanoparticles", "thiol_gold"),
    ("label a protein with an azide using click chemistry", "cuaac_click"),
    ("click chemistry to attach a dye to my azide-labelled peptide", "cuaac_click"),
    ("couple an aryl bromide with a boronic acid", "suzuki_miyaura"),
    ("oxidise a primary alcohol to the aldehyde", "swern_oxidation"),
    ("purify my product by column chromatography", "flash_chromatography"),
    ("extract total RNA from tissue", "rna_trizol"),
    ("run a western blot", "western_blot"),
]


@pytest.mark.parametrize("request_text,expected", ROUTING,
                         ids=[r[:40] for r, _ in ROUTING])
def test_a_request_reaches_the_right_method(request_text, expected):
    ranked = exp.rank_methods(exp.read_request(request_text, []))["ranked"]
    assert ranked, f"{request_text!r} matched nothing"
    assert ranked[0]["method_key"] == expected, \
        f"ranked {[r['method_key'] for r in ranked[:3]]}"


@pytest.mark.parametrize("named,expected", [
    ("quantify protein with Bradford", "bradford_assay"),
    ("quantify protein with BCA", "bca_assay"),
    ("do a Swern oxidation", "swern_oxidation"),
    ("Sonogashira coupling of an iodoarene", "sonogashira"),
    ("Suzuki coupling", "suzuki_miyaura"),
])
def test_naming_a_method_outranks_a_sibling_that_does_the_same_job(named, expected):
    ranked = exp.rank_methods(exp.read_request(named, []))["ranked"]
    assert ranked[0]["method_key"] == expected, \
        f"ranked {[r['method_key'] for r in ranked[:3]]}"


def test_the_objective_outweighs_the_subject_area():
    """A method that does not do the thing asked for scores nothing for fit."""
    intent = exp.read_request("is my nanoparticle toxic to cells", [])
    ranked = exp.rank_methods(intent)["ranked"]
    scores = {row["method_key"]: next(
        e["points"] for e in row["explanation"]
        if e["criterion"] == "Fit to the objective") for row in ranked}
    assert scores["mtt_assay"] > scores.get("liposome_thin_film", 0)


def test_every_candidate_shows_what_it_scored_and_why():
    ranked = exp.rank_methods(exp.read_request("stain myelin", []))["ranked"]
    criteria = {e["criterion"] for e in ranked[0]["explanation"]}
    assert {"Fit to the objective", "Named in the request", "Reagents on hand",
            "Equipment available"} <= criteria


def test_a_noun_does_not_decide_the_objective():
    """"My conjugate" is what the user has; "conjugate X to Y" is what they want."""
    has_one = exp.read_request("is my aptamer conjugate safe for cells", [])
    wants_one = exp.read_request("conjugate my aptamer to the particle", [])
    assert "nanoparticle_conjugation" not in has_one["categories"]
    assert "nanoparticle_conjugation" in wants_one["categories"]


def test_no_keyword_contains_an_unescaped_escape_sequence():
    """A literal \\u00f6 was written into a keyword and matched nothing."""
    broken = [word for words in exp.CATEGORY_KEYWORDS.values() for word in words
              if "\\u" in word or "\\x" in word]
    assert not broken, f"these keywords contain a literal escape: {broken}"


def test_a_nonsense_request_still_matches_nothing():
    intent = exp.read_request("I want to bake a cake", [])
    assert not intent["categories"]


# -- end to end -------------------------------------------------------------

@pytest.mark.parametrize("key", METHOD_IDS)
def test_a_protocol_can_be_built_and_rendered(key):
    intent = exp.read_request("run this method", [])
    markdown = exp.protocol_markdown(exp.build_protocol(key, intent))
    method = wet.WETLAB_METHODS[key]
    assert method["name"] in markdown
    assert str(method["reference"]["year"]) in markdown
    assert "role not recorded" not in markdown


@pytest.mark.parametrize("key", METHOD_IDS)
def test_safety_review_finds_the_hazards(key):
    review = exp.safety_review(key)
    assert review["hazards"], f"{key}: no hazard reached the safety review"
    assert review["blocked"] is False
