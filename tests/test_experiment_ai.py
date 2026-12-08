"""EXPERIMENT AI: the guarantees that matter more than the features.

The specification's rule 15 is the one worth testing hardest — never fabricate a
reference, never invent conditions, always separate what a published method says
from what the engine inferred. Most of these tests exist to make those failures
impossible rather than to check that the ranking produces a pleasing order.
"""
import re

import pytest

from biointel import core_experiment as ex


# ------------------------------------------------------------- the library
def test_every_method_carries_a_complete_citation():
    """A method with a half-written reference is worse than no method.

    Two real citation forms the first version of this test rejected: journals
    that number articles instead of pages (Cold Spring Harbor Protocols gives
    `pdb.prot4986`), and papers that predate DOIs entirely -- the Gram stain
    is from 1884 and the gold colloid synthesis from 1951. Both are allowed,
    but narrowly: an article identifier still has to look like one, and a
    reference with no DOI or PMID has to be old *and* carry a note saying so,
    which keeps the exception from becoming a way to skip verification.
    """
    for key, method in ex.METHODS.items():
        ref = method["reference"]
        for field in ("authors", "title", "journal", "year", "volume", "pages"):
            assert ref.get(field), f"{key} reference is missing {field}"
        assert isinstance(ref["year"], int) and 1800 <= ref["year"] <= 2026

        pages = str(ref["pages"]).replace("-", "–")
        numeric = re.fullmatch(r"\d+(–\d+)?", pages)
        article_id = re.fullmatch(r"[a-z]{2,}[a-z0-9.]*\d+", pages)
        assert numeric or article_id, f"{key} has unreadable pages {ref['pages']!r}"

        if not (ref.get("pmid") or ref.get("doi")):
            assert ref["year"] < 1950 and ref.get("note"), (
                f"{key} has neither a PMID nor a DOI. That is only acceptable for "
                f"a pre-1950 paper that says so in a note; this one is from "
                f"{ref['year']} and the note is {ref.get('note')!r}.")


def test_citations_are_not_placeholders():
    """Guards against a stub reference slipping in during an edit."""
    forbidden = ("et al. (year)", "TODO", "unknown", "n/a", "example", "lorem")
    for key, method in ex.METHODS.items():
        blob = " ".join(str(v) for v in method["reference"].values()).lower()
        for bad in forbidden:
            assert bad not in blob, f"{key} has a placeholder reference: {bad}"


def test_every_method_states_what_it_cannot_do():
    for key, method in ex.METHODS.items():
        assert method["limitations"].strip(), f"{key} claims no limitations"
        assert len(method["limitations"]) > 40, f"{key} limitations are too thin"


def test_every_method_has_steps_controls_and_a_validation_readout():
    for key, method in ex.METHODS.items():
        assert method["steps"], f"{key} has no steps"
        assert method["controls"], f"{key} names no controls"
        assert method["validation"].strip(), f"{key} names no way to check it worked"
        assert method["equipment"], f"{key} needs no equipment, which is unlikely"


def test_published_conditions_are_marked_as_published():
    """Rule 15: a condition is either in the cited source or it is labelled."""
    for key, method in ex.METHODS.items():
        for step in method["steps"]:
            assert step["source"] in ("published", "general-practice"), \
                f"{key} step {step['text'][:40]!r} has source {step['source']!r}"


def test_method_keys_and_names_are_unique():
    names = [m["name"] for m in ex.METHODS.values()]
    assert len(names) == len(set(names))


def test_materials_do_not_carry_invented_identifiers():
    """A wrong CAS number is worse than a missing one, so none are stored."""
    for key, material in ex.MATERIALS.items():
        assert "cas" not in material or material["cas"], \
            f"{key} has an empty CAS field rather than none at all"
        assert material["role"].strip(), f"{key} has no stated role"


# --------------------------------------------------------- intent parsing
def test_the_objective_is_read_from_the_user_text_not_guessed():
    intent = ex.read_request("I want to extract total RNA from mouse brain tissue",
                             materials=["TRIzol"], equipment=["centrifuge"])
    assert intent["objective"] == "I want to extract total RNA from mouse brain tissue"
    assert "rna_extraction" in intent["categories"]
    assert intent["interpretation_method"].startswith("keyword")


def test_the_parser_says_plainly_that_it_is_not_reading_intent():
    intent = ex.read_request("extract RNA", materials=[], equipment=[])
    low = intent["limitations"].lower()
    assert "keyword" in low or "not language understanding" in low
    assert "does not understand" in low or "not understand" in low


def test_an_unrecognised_objective_returns_no_category_rather_than_a_guess():
    intent = ex.read_request("make the thing work better", materials=[], equipment=[])
    assert intent["categories"] == []
    assert intent["unrecognised"] is True


def test_missing_information_is_listed_rather_than_filled_in():
    intent = ex.read_request("purify plasmid DNA", materials=[], equipment=[])
    assert "available materials" in " ".join(intent["missing_information"]).lower()
    assert "equipment" in " ".join(intent["missing_information"]).lower()


@pytest.mark.parametrize("text,category", [
    ("isolate total RNA from cells", "rna_extraction"),
    ("miniprep my plasmid from E. coli", "plasmid_extraction"),
    ("measure protein concentration in my lysate", "protein_quantification"),
    ("run a western blot for my target", "immunoblot"),
    ("amplify a 500 bp fragment by PCR", "pcr"),
    ("assemble three fragments into a vector", "cloning"),
    ("quantify gene expression by qPCR", "qpcr"),
    ("sequence my construct", "sequencing"),
    ("prepare liposomes to encapsulate a drug", "liposome"),
    ("set up an ELISA for IgG", "immunoassay"),
    ("separate proteins by size on a gel", "electrophoresis"),
])
def test_the_recognised_vocabulary_maps_to_the_right_category(text, category):
    assert category in ex.read_request(text, [], [])["categories"]


# -------------------------------------------------------------- matching
def test_a_method_the_user_can_actually_run_outranks_one_they_cannot():
    intent = ex.read_request("extract total RNA from tissue", [], [])
    equipped = ex.rank_methods(
        intent,
        materials=["guanidinium thiocyanate", "phenol", "chloroform", "isopropanol"],
        equipment=["microcentrifuge", "fume hood"])
    bare = ex.rank_methods(intent, materials=[], equipment=[])
    assert equipped["ranked"][0]["score"] > bare["ranked"][0]["score"]


def test_every_score_is_explained_by_its_parts():
    intent = ex.read_request("extract total RNA", ["phenol"], ["microcentrifuge"])
    result = ex.rank_methods(intent, ["phenol"], ["microcentrifuge"])
    for candidate in result["ranked"]:
        assert candidate["explanation"], "a score with no explanation is a black box"
        total = sum(part["points"] for part in candidate["explanation"])
        assert total == pytest.approx(candidate["score"], abs=1e-9), \
            "the score must be the sum of the parts shown to the user"
        for part in candidate["explanation"]:
            assert part["criterion"] and part["detail"]


def test_the_score_is_never_presented_as_a_probability_of_success():
    result = ex.rank_methods(ex.read_request("extract RNA", [], []), [], [])
    low = result["limitations"].lower()
    assert "not" in low and ("probability" in low or "success" in low)
    assert "heuristic" in low
    for candidate in result["ranked"]:
        assert 0.0 <= candidate["score"] <= 100.0
        # the label may name a probability only in order to deny being one
        label = candidate.get("score_label", "").lower()
        assert "heuristic" in label
        assert "not a measured probability" in label


def test_the_five_required_selections_are_returned():
    intent = ex.read_request("measure protein concentration", ["Coomassie G-250"], ["plate reader"])
    result = ex.rank_methods(intent, ["Coomassie G-250"], ["plate reader"])
    for bucket in ("best_overall", "best_low_cost", "best_high_purity",
                   "best_alternative", "not_recommended"):
        assert bucket in result, f"the specification requires {bucket}"
    assert result["best_overall"] is None or "method_key" in result["best_overall"]
    assert isinstance(result["not_recommended"], list)


def test_a_method_for_another_purpose_is_not_recommended_with_a_reason():
    intent = ex.read_request("extract total RNA from tissue", [], [])
    result = ex.rank_methods(intent, [], [])
    unsuitable = {item["method_key"]: item for item in result["not_recommended"]}
    assert unsuitable, "methods for other purposes must be named, not silently dropped"
    for item in unsuitable.values():
        assert item["reason"].strip()


def test_ranking_an_unrecognised_objective_recommends_nothing():
    intent = ex.read_request("improve the outcome", [], [])
    result = ex.rank_methods(intent, [], [])
    assert result["best_overall"] is None
    assert result["ranked"] == []
    assert "no method category was recognised" in result["limitations"].lower()
    # and the methods it holds are still named, with the reason they were not used
    assert result["not_recommended"]


# -------------------------------------------------- missing materials
def test_a_missing_reagent_is_named_with_its_role():
    gaps = ex.missing_materials("rna_trizol", available=["chloroform"])
    assert gaps["missing"], "something must be missing from a one-reagent bench"
    for item in gaps["missing"]:
        assert item["material"] and item["role"], "a gap without a role is not useful"


def test_a_substitution_is_only_offered_when_one_is_recorded():
    gaps = ex.missing_materials("rna_trizol", available=[])
    for item in gaps["missing"]:
        if item["alternatives"]:
            for alt in item["alternatives"]:
                assert alt["material"] and alt["evidence"], \
                    "an alternative needs its evidence, not just a name"
                assert alt["changes_to_method"], \
                    "a substitution that changes nothing is a claim, not a fact"
        else:
            assert item["no_alternative_reason"], \
                "when nothing is recorded, say so rather than leaving it blank"


def test_no_substitution_is_offered_on_chemical_similarity_alone():
    """Rule 8: superficial similarity is not evidence."""
    for key, material in ex.MATERIALS.items():
        for alt in material.get("alternatives", []):
            assert alt.get("evidence"), f"{key} offers {alt['material']} with no evidence"
            assert "similar" not in alt["evidence"].lower() or \
                   "structurally similar" not in alt["evidence"].lower()


def test_an_unknown_method_key_is_refused():
    with pytest.raises(KeyError):
        ex.missing_materials("no_such_method", available=[])


# ------------------------------------------------------------- protocol
def test_the_protocol_contains_every_required_section():
    protocol = ex.build_protocol("rna_trizol",
                                 ex.read_request("extract RNA from tissue", [], []),
                                 available=["guanidinium thiocyanate"])
    for section in ("title", "objective", "principle", "materials", "equipment",
                    "reagent_preparation", "steps", "conditions", "controls",
                    "expected_results", "quality_control", "troubleshooting",
                    "safety", "waste", "references"):
        assert section in protocol, f"the protocol has no {section}"
    assert protocol["references"], "a protocol with no reference cannot be checked"


def test_the_protocol_marks_which_steps_came_from_the_paper():
    protocol = ex.build_protocol("plasmid_alkaline_lysis",
                                 ex.read_request("purify plasmid", [], []),
                                 available=[])
    sources = {step["source"] for step in protocol["steps"]}
    assert sources <= {"published", "general-practice"}
    assert "published" in sources, "at least the core steps must come from the source"


def test_the_protocol_names_the_reagents_the_user_does_not_have():
    protocol = ex.build_protocol("rna_trizol",
                                 ex.read_request("extract RNA", [], []),
                                 available=["chloroform"])
    assert protocol["missing_materials"], "the gaps belong in the protocol, not beside it"


def test_the_protocol_requires_expert_review_before_use():
    protocol = ex.build_protocol("liposome_thin_film",
                                 ex.read_request("prepare liposomes", [], []),
                                 available=[])
    assert "review" in protocol["review_requirement"].lower()


def test_markdown_export_keeps_the_citations():
    protocol = ex.build_protocol("bradford_assay",
                                 ex.read_request("measure protein", [], []),
                                 available=[])
    text = ex.protocol_markdown(protocol)
    assert "## References" in text
    assert "Bradford" in text
    assert "1976" in text


# --------------------------------------------------------------- safety
def test_a_known_dangerous_combination_is_blocked_not_warned():
    """Guanidinium salts and bleach release hydrogen cyanide.

    This is the case where a warning is not enough: the engine has to refuse.
    """
    review = ex.safety_review("rna_trizol",
                              available=["guanidinium thiocyanate", "sodium hypochlorite"])
    assert review["blocked"] is True
    blockers = " ".join(review["blocking_reasons"]).lower()
    assert "cyanide" in blockers
    assert "hypochlorite" in blockers or "bleach" in blockers


def test_an_ordinary_bench_is_not_blocked():
    review = ex.safety_review("bradford_assay", available=["Coomassie G-250",
                                                           "phosphoric acid"])
    assert review["blocked"] is False


def test_hazardous_reagents_are_listed_with_their_handling():
    review = ex.safety_review("rna_trizol", available=["phenol", "chloroform"])
    hazards = {h["material"]: h for h in review["hazards"]}
    assert "phenol" in hazards
    assert hazards["phenol"]["handling"].strip()
    assert review["ppe"], "a method using phenol must state the protective equipment"


def test_waste_handling_is_stated_for_halogenated_solvent():
    review = ex.safety_review("rna_trizol", available=["chloroform"])
    assert any("halogenated" in w.lower() for w in review["waste"])


def test_safety_review_of_an_unknown_method_is_refused():
    with pytest.raises(KeyError):
        ex.safety_review("not_a_method", available=[])


# ------------------------------------------------------------ provenance
def test_every_public_result_states_its_method_and_limits():
    intent = ex.read_request("extract total RNA", ["phenol"], ["microcentrifuge"])
    results = [
        intent,
        ex.rank_methods(intent, ["phenol"], ["microcentrifuge"]),
        ex.missing_materials("rna_trizol", ["phenol"]),
        ex.build_protocol("rna_trizol", intent, ["phenol"]),
        ex.safety_review("rna_trizol", ["phenol"]),
    ]
    for result in results:
        assert result.get("method"), f"a result with no method: {sorted(result)[:4]}"
        assert result.get("limitations"), f"a result with no limitations: {sorted(result)[:4]}"


def test_nothing_in_the_engine_claims_to_guarantee_an_experiment():
    """Rule 15: computational matching never guarantees experimental success."""
    import inspect
    source = inspect.getsource(ex).lower()
    for phrase in ("will succeed", "guarantees success", "guaranteed to work",
                   "ensures the experiment"):
        assert phrase not in source, f"the engine claims {phrase!r} somewhere"


def test_the_alternative_serves_the_same_purpose_as_the_best_match():
    """An objective can name two techniques at once.

    "Extract total RNA ... for RT-qPCR" matches both extraction and qPCR
    vocabulary. The alternative to an extraction method must be another way of
    extracting, not the qPCR method that comes after it in the ranking.
    """
    intent = ex.read_request("Extract total RNA from mouse brain tissue for RT-qPCR",
                             [], [])
    assert {"rna_extraction", "qpcr"} <= set(intent["categories"])
    result = ex.rank_methods(intent, [], [])
    best = result["best_overall"]
    alternative = result["best_alternative"]
    if alternative is not None:
        shared = set(ex.METHODS[best["method_key"]]["categories"]) & \
                 set(ex.METHODS[alternative["method_key"]]["categories"])
        assert shared, (f"{alternative['method_key']} was offered as an "
                        f"alternative to {best['method_key']} but does a "
                        "different job")


def test_each_candidate_says_which_purpose_it_serves():
    intent = ex.read_request("extract RNA then run qPCR", [], [])
    result = ex.rank_methods(intent, [], [])
    for candidate in result["ranked"]:
        assert candidate["serves"], f"{candidate['method_key']} serves nothing"
        assert set(candidate["serves"]) <= set(intent["categories"])
