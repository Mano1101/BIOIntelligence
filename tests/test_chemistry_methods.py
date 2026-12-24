"""The synthetic-chemistry half of the EXPERIMENT AI method library.

EXPERIMENT AI only answered nucleic-acid and protein requests; a chemical
request matched nothing. core_chemistry adds cross-coupling, click chemistry,
oxidation and preparative purification in the same schema, merged into the
same tables so ranking, missing-material detection, safety review and protocol
building treat them identically.

The project rule is that a method is only in the library if its reference is
real and was checked, and that a condition is only stated if a source states
it. These tests hold that line mechanically.
"""
import re

import pytest

from biointel import core_chemistry as chem
from biointel import core_experiment as exp

METHOD_IDS = sorted(chem.CHEMISTRY_METHODS)
MATERIAL_IDS = sorted(chem.CHEMISTRY_MATERIALS)

# Fields core_experiment reads off every method; a chemistry record missing one
# would fail at the moment a user pressed a button, not here.
REQUIRED = ("name", "categories", "principle", "starting_material", "product",
            "reagents", "equipment", "steps", "conditions", "controls",
            "validation", "cost", "purity", "time_hours", "limitations",
            "reference")


# -- the records themselves -------------------------------------------------

@pytest.mark.parametrize("key", METHOD_IDS)
def test_method_has_every_field_the_engine_reads(key):
    method = chem.CHEMISTRY_METHODS[key]
    for field in REQUIRED:
        assert field in method, f"{key} has no {field!r}"
        assert method[field] not in ("", [], None), f"{key}.{field} is empty"


@pytest.mark.parametrize("key", METHOD_IDS)
def test_reference_is_specific_enough_to_look_up(key):
    """A citation without a locator cannot be checked, so it is not allowed."""
    reference = chem.CHEMISTRY_METHODS[key]["reference"]
    for field in ("authors", "title", "journal", "year"):
        assert reference.get(field), f"{key}: reference has no {field}"
    assert isinstance(reference["year"], int)
    assert 1900 <= reference["year"] <= 2026
    assert reference.get("doi") or reference.get("pmid"), \
        f"{key}: reference has neither a DOI nor a PMID, so it cannot be verified"


@pytest.mark.parametrize("key", METHOD_IDS)
def test_doi_is_well_formed(key):
    reference = chem.CHEMISTRY_METHODS[key]["reference"]
    doi = reference.get("doi", "")
    if doi:
        assert re.match(r"^10\.\d{4,9}/\S+$", doi), f"{key}: {doi!r} is not a DOI"


@pytest.mark.parametrize("key", METHOD_IDS)
def test_every_step_declares_where_it_came_from(key):
    """Published conditions and ordinary bench practice must stay separable."""
    for step in chem.CHEMISTRY_METHODS[key]["steps"]:
        assert step.get("text"), f"{key}: a step has no text"
        assert step.get("source") in {"published", "general-practice"}, \
            f"{key}: step source {step.get('source')!r} is not one of the two allowed values"


@pytest.mark.parametrize("key", METHOD_IDS)
def test_limitations_are_stated(key):
    """Scientific honesty: a method that claims no limitations is not finished."""
    assert len(chem.CHEMISTRY_METHODS[key]["limitations"]) > 80


@pytest.mark.parametrize("key", METHOD_IDS)
def test_no_numeric_condition_is_asserted_without_attribution(key):
    """A temperature or a time in `conditions` must be sourced, not invented."""
    conditions = chem.CHEMISTRY_METHODS[key]["conditions"]
    if re.search(r"\d+\s*(°C|C\b|min|hours?|equiv)", conditions):
        assert re.search(r"source|report|paper|describ|state|stated",
                         conditions, re.I), \
            f"{key}: conditions give numbers without saying who reported them"


# -- materials and safety ---------------------------------------------------

@pytest.mark.parametrize("key", MATERIAL_IDS)
def test_material_record_is_complete(key):
    record = chem.CHEMISTRY_MATERIALS[key]
    for field in ("role", "hazard", "handling", "incompatible_with", "storage",
                  "alternatives"):
        assert field in record, f"{key} has no {field!r}"
    assert record["role"] and record["hazard"] and record["handling"]


@pytest.mark.parametrize("key", MATERIAL_IDS)
def test_substitutions_carry_their_evidence(key):
    """A bare name is not a validated substitution; the library requires evidence."""
    for alternative in chem.CHEMISTRY_MATERIALS[key]["alternatives"]:
        assert isinstance(alternative, dict), \
            f"{key}: an alternative is a bare string with no evidence behind it"
        assert alternative.get("material") and alternative.get("evidence")


def test_every_reagent_named_by_a_method_has_a_material_record():
    """Otherwise its hazards never reach the safety review."""
    unknown = sorted({reagent for method in exp.METHODS.values()
                      for reagent in method["reagents"]
                      if exp.material_record(reagent) is None})
    assert not unknown, f"no material record for: {unknown}"


def test_azide_and_dichloromethane_are_refused_not_warned_about():
    """They form diazidomethane; a warning is not an adequate response."""
    review = exp.safety_review("cuaac_click", ["sodium azide", "dichloromethane"])
    assert review["blocked"] is True
    reasons = " ".join(review["blocking_reasons"]).lower()
    assert "diazidomethane" in reasons


def test_acidifying_an_azide_is_refused():
    review = exp.safety_review("cuaac_click", ["sodium azide", "strong acids"])
    assert review["blocked"] is True
    assert "hydrazoic" in " ".join(review["blocking_reasons"]).lower()


def test_a_safe_chemistry_combination_is_not_blocked():
    """The blocks must be specific, or the engine is useless."""
    review = exp.safety_review("suzuki_miyaura", ["sodium carbonate", "tetrahydrofuran"])
    assert review["blocked"] is False


@pytest.mark.parametrize("key", METHOD_IDS)
def test_safety_review_runs_and_finds_the_hazards(key):
    review = exp.safety_review(key)
    assert review["method_key"] == key
    assert review["hazards"], f"{key}: no hazard reached the safety review"


# -- the merge --------------------------------------------------------------

def test_chemistry_methods_are_merged_into_the_main_library():
    for key in METHOD_IDS:
        assert key in exp.METHODS, f"{key} did not reach core_experiment.METHODS"


def test_no_method_key_is_shadowed():
    """A clash would make one of the two methods unreachable."""
    assert not (set(chem.CHEMISTRY_METHODS) & set(chem.CHEMISTRY_MATERIALS))
    for key in METHOD_IDS:
        assert exp.METHODS[key] is chem.CHEMISTRY_METHODS[key]


def test_material_lookup_ignores_capitalisation():
    """Reagents are spelled as a chemist writes them; lookups lowercase them."""
    for spelling in ("copper(II) sulfate pentahydrate",
                     "COPPER(II) SULFATE PENTAHYDRATE",
                     "  copper(ii) sulfate pentahydrate  "):
        assert exp.material_record(spelling) is not None, spelling


def test_capitalised_reagents_in_the_original_library_resolve_too():
    """The same fault hid the hazards of EDTA, Taq polymerase and Coomassie."""
    for spelling in ("EDTA", "Taq polymerase", "Coomassie G-250", "Tris buffer"):
        assert exp.material_record(spelling) is not None, spelling


# -- routing a request ------------------------------------------------------

@pytest.mark.parametrize("request_text,expected", [
    ("I want to couple an aryl bromide with a boronic acid", "suzuki_miyaura"),
    ("Sonogashira coupling of an iodoarene with a terminal alkyne", "sonogashira"),
    ("click chemistry to attach a dye to my azide-labelled peptide", "cuaac_click"),
    ("oxidise a primary alcohol to the aldehyde", "swern_oxidation"),
    ("purify my crude product by flash column chromatography", "flash_chromatography"),
])
def test_a_chemical_request_reaches_the_right_method(request_text, expected):
    intent = exp.read_request(request_text, [])
    ranked = exp.rank_methods(intent)
    assert ranked["ranked"], f"{request_text!r} matched nothing at all"
    assert ranked["ranked"][0]["method_key"] == expected, (
        f"{request_text!r} ranked {ranked['ranked'][0]['method_key']} first, "
        f"not {expected}")


def test_a_biology_request_still_reaches_a_biology_method():
    """Adding chemistry must not pull molecular-biology requests off course."""
    intent = exp.read_request("extract total RNA from tissue", [])
    assert exp.rank_methods(intent)["ranked"][0]["method_key"] == "rna_trizol"


def test_an_unrelated_request_is_not_forced_into_a_chemistry_method():
    intent = exp.read_request("I want to bake a cake", [])
    ranked = exp.rank_methods(intent)
    assert not intent["categories"], \
        f"a nonsense request matched categories: {intent['categories']}"


# -- end to end -------------------------------------------------------------

@pytest.mark.parametrize("key", METHOD_IDS)
def test_a_protocol_can_be_built_and_rendered(key):
    intent = exp.read_request("run this reaction", [])
    protocol = exp.build_protocol(key, intent)
    markdown = exp.protocol_markdown(protocol)
    method = chem.CHEMISTRY_METHODS[key]
    assert method["name"] in markdown
    assert str(method["reference"]["year"]) in markdown
    assert "role not recorded" not in markdown, \
        f"{key}: a reagent has no material record, so the protocol cannot describe it"


@pytest.mark.parametrize("key", METHOD_IDS)
def test_reagents_on_hand_are_not_reported_as_missing(key):
    method = chem.CHEMISTRY_METHODS[key]
    intent = exp.read_request("run this reaction", method["reagents"])
    gaps = exp.missing_materials(key, method["reagents"])
    assert gaps["missing_count"] == 0, (
        f"{key}: {[g['material'] for g in gaps['missing']]} reported missing "
        f"though they were supplied")
