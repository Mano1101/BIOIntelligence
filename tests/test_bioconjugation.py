"""Choosing a chemistry to put an aptamer on a nanoparticle.

Asked "I have a nanoparticle and want to attach an aptamer", EXPERIMENT AI
matched only `drug_delivery` and offered liposome preparation -- how to make a
liposome, not how to attach anything. The missing-information list asked for
reagents and equipment, not for the two facts that actually decide the
chemistry: what group is on the particle surface, and how the aptamer is
modified.

The planner is keyed on those two groups and not on what the particle is made
of, because the chemistry does not depend on the material. The case that
matters most is the one that is easiest to get wrong: an amine surface and an
amine-modified aptamer cannot be coupled directly.
"""
import pytest

from biointel import core_bioconjugation as bc
from biointel import core_experiment as exp

ROUTE_IDS = [f"{r['surface']}+{r['probe']}" for r in bc.COUPLING_ROUTES]


# -- the case that is easy to get wrong -------------------------------------

def test_two_amines_are_not_offered_as_a_direct_coupling():
    plan = bc.plan_conjugation("amine", "amine")
    assert plan["direct_routes"] == [], \
        "an amine surface and an amine probe were offered as a direct coupling"


def test_two_amines_get_a_crosslinker_route_and_a_reason():
    plan = bc.plan_conjugation("amine", "amine")
    assert plan["indirect_routes"], "no bridging route offered for amine + amine"
    assert "nucleophile" in plan["explanation"].lower()
    assert {r["method"] for r in plan["indirect_routes"]} == {
        "spdp_thiolation", "bs3_amine_amine"}


def test_two_amines_are_told_what_to_change_instead():
    """Changing one side is usually cleaner than bridging two like groups."""
    plan = bc.plan_conjugation("amine", "amine")
    pairs = {(r["surface"], r["probe"]) for r in plan["alternatives"]}
    assert ("carboxyl", "amine") in pairs


@pytest.mark.parametrize("surface,probe", [
    ("amine", "amine"), ("thiol", "thiol"), ("biotin", "biotin"),
    ("hydroxyl", "amine"),
])
def test_pairs_that_cannot_react_are_never_direct(surface, probe):
    assert bc.plan_conjugation(surface, probe)["direct_routes"] == [], \
        f"{surface} + {probe} must not be offered as a direct coupling"


@pytest.mark.parametrize("surface,probe", [
    ("carboxyl", "amine"), ("maleimide", "thiol"), ("bare_gold", "thiol"),
    ("streptavidin", "biotin"), ("azide", "alkyne"),
])
def test_pairs_that_do_react_are_offered(surface, probe):
    assert bc.plan_conjugation(surface, probe)["direct_routes"], \
        f"{surface} + {probe} is a standard coupling and should be offered"


# -- the vocabulary a user actually types -----------------------------------

@pytest.mark.parametrize("written", ["amine", "NH2", "-NH2", "amino", "  AMINE  ",
                                     "primary amine"])
def test_a_surface_group_is_recognised_however_it_is_written(written):
    assert bc.plan_conjugation(written, "carboxyl")["surface_group"] == "amine"


@pytest.mark.parametrize("written,expected", [
    ("COOH", "carboxyl"), ("-SH", "thiol"), ("gold", "bare_gold"),
    ("neutravidin", "streptavidin"), ("OH", "hydroxyl"),
])
def test_common_spellings_map_to_the_right_group(written, expected):
    assert bc.plan_conjugation(written, "amine")["surface_group"] == expected


def test_an_unknown_group_is_refused_with_the_list_of_known_ones():
    with pytest.raises(ValueError, match="Unrecognised"):
        bc.plan_conjugation("unobtainium", "amine")


def test_no_group_on_either_side_asks_for_it_rather_than_guessing():
    plan = bc.plan_conjugation("none", "none")
    assert plan["blocked"] is True
    assert "both sides" in plan["explanation"]


# -- routes are honest about what is recorded -------------------------------

@pytest.mark.parametrize("route", bc.COUPLING_ROUTES, ids=ROUTE_IDS)
def test_every_route_names_known_groups_and_a_real_method(route):
    assert route["surface"] in bc.SURFACE_GROUPS
    assert route["probe"] in bc.PROBE_MODIFICATIONS
    assert route["summary"]
    if route["method"] is not None:
        assert route["method"] in exp.METHODS, \
            f"{route['method']} is not a method in the library"


@pytest.mark.parametrize("route", [r for r in bc.COUPLING_ROUTES if r["method"] is None],
                         ids=[f"{r['surface']}+{r['probe']}" for r in bc.COUPLING_ROUTES
                              if r["method"] is None])
def test_a_route_without_a_protocol_says_so(route):
    """Listing it is useful; pretending there is a recipe would not be."""
    assert "no protocol" in bc.describe_route(route)


# -- the methods themselves -------------------------------------------------

@pytest.mark.parametrize("key", sorted(bc.CONJUGATION_METHODS))
def test_method_record_is_complete_and_cited(key):
    method = bc.CONJUGATION_METHODS[key]
    for field in ("name", "categories", "principle", "reagents", "equipment",
                  "steps", "conditions", "controls", "validation", "limitations",
                  "reference"):
        assert method[field], f"{key}.{field} is empty"
    reference = method["reference"]
    assert reference.get("doi") or reference.get("pmid"), \
        f"{key}: the reference cannot be looked up"
    for step in method["steps"]:
        assert step["source"] in {"published", "general-practice"}


@pytest.mark.parametrize("key", sorted(bc.CONJUGATION_METHODS))
def test_every_method_requires_a_non_specific_binding_control(key):
    """Oligonucleotides adsorb without chemistry, so loading alone proves nothing.

    The control takes one of two forms. Where there is a coupling reagent, it
    is omitted. Chemisorption on gold has no reagent to omit, so the control
    is the same oligonucleotide without its thiol: it still adsorbs, which is
    exactly the background being measured.
    """
    controls = " ".join(bc.CONJUGATION_METHODS[key]["controls"]).lower()
    assert "omitted" in controls or "no thiol" in controls, \
        f"{key} has no control for probe that binds without the chemistry"
    limitations = bc.CONJUGATION_METHODS[key]["limitations"].lower()
    assert "adsorb" in limitations, \
        f"{key} does not warn that the probe can adsorb without coupling"


def test_the_planner_states_what_it_does_not_decide():
    plan = bc.plan_conjugation("carboxyl", "amine")
    for expected in ("folding", "adsorb", "ratios"):
        assert expected in plan["limitations"].lower(), \
            f"the limitations do not mention {expected}"


# -- it reaches the user through EXPERIMENT AI ------------------------------

def test_the_request_that_failed_now_finds_a_conjugation_method():
    intent = exp.read_request(
        "I have a carbon nanoparticle with surface amine groups and I want to "
        "attach a 5-prime amine modified aptamer to it", [])
    assert "nanoparticle_conjugation" in intent["categories"]
    ranked = exp.rank_methods(intent)["ranked"]
    top_two = {row["method_key"] for row in ranked[:2]}
    assert top_two & {"edc_nhs_amide", "bs3_amine_amine"}, \
        f"ranked {[r['method_key'] for r in ranked[:3]]} instead of a coupling method"


def test_liposome_preparation_is_no_longer_the_answer_to_a_conjugation_request():
    """It is how to make a liposome, not how to attach anything to one."""
    intent = exp.read_request("attach an aptamer to my nanoparticle", [])
    ranked = exp.rank_methods(intent)["ranked"]
    assert ranked[0]["method_key"] != "liposome_thin_film"


def test_the_conjugation_methods_are_merged_into_the_library():
    for key in bc.CONJUGATION_METHODS:
        assert key in exp.METHODS
    for name in bc.CONJUGATION_MATERIALS:
        assert exp.material_record(name) is not None


@pytest.mark.parametrize("key", sorted(bc.CONJUGATION_METHODS))
def test_a_protocol_can_be_built_for_each(key):
    intent = exp.read_request("attach an aptamer to my nanoparticle", [])
    markdown = exp.protocol_markdown(exp.build_protocol(key, intent))
    assert bc.CONJUGATION_METHODS[key]["name"] in markdown
    assert "role not recorded" not in markdown


# -- batch: gold and SPDP ---------------------------------------------------

def test_thiol_gold_has_a_protocol_now():
    plan = bc.plan_conjugation("bare_gold", "thiol")
    assert plan["direct_routes"][0]["method"] == "thiol_gold"
    assert "no protocol" not in bc.describe_route(plan["direct_routes"][0])


def test_salt_ageing_is_described_as_gradual():
    """Adding the salt at once aggregates the particles irreversibly."""
    conditions = bc.CONJUGATION_METHODS["thiol_gold"]["conditions"].lower()
    assert "gradually" in conditions
    assert "aggregat" in conditions


def test_the_gold_method_warns_that_the_bond_is_displaceable():
    limitations = bc.CONJUGATION_METHODS["thiol_gold"]["limitations"].lower()
    assert "glutathione" in limitations or "displaced" in limitations


def test_amine_plus_amine_now_offers_the_heterobifunctional_route_first():
    """SPDP's two ends differ, so neither side crosslinks to itself."""
    routes = bc.plan_conjugation("amine", "amine")["indirect_routes"]
    assert routes[0]["method"] == "spdp_thiolation", \
        f"ranked {[r['method'] for r in routes]}"


def test_both_amine_routes_are_offered_with_their_trade_off():
    routes = bc.plan_conjugation("amine", "amine")["indirect_routes"]
    assert {r["method"] for r in routes} == {"spdp_thiolation", "bs3_amine_amine"}
    bs3 = [r for r in routes if r["method"] == "bs3_amine_amine"][0]
    assert "self-crosslinking" in bs3["summary"] or "cannot tell" in bs3["summary"]


def test_the_spdp_bridge_is_declared_reducible():
    """A disulphide is cleaved by glutathione in a cell; that must be stated."""
    limitations = bc.CONJUGATION_METHODS["spdp_thiolation"]["limitations"].lower()
    assert "disulphide" in limitations and "glutathione" in limitations


def test_the_spdp_method_counts_what_it_made():
    """Pyridine-2-thione release is what makes this route quantifiable."""
    method = bc.CONJUGATION_METHODS["spdp_thiolation"]
    text = (method["validation"] + " ".join(s["text"] for s in method["steps"])).lower()
    assert "pyridine-2-thione" in text
