"""Chassis, parts, compatibility checking and biosynthetic routes.

The compatibility rules are what this module is for, so most of these
tests are failure cases: a T7 promoter in a host with no T7 polymerase, a
chloramphenicol marker in a host whose own plasmid already uses it,
ampicillin selection in a fermenter. Each is a real and common design
error, and a rule that does not fire on it is worthless.

The route tests include the refusal, because a catalogue that quietly
invented a pathway to a molecule nobody has made would produce something
indistinguishable from a real route.
"""
import pytest

from biointel import core_strain_engineering as se


# --------------------------------------------------------------------------
# the catalogues
# --------------------------------------------------------------------------

def test_the_catalogues_are_big_enough_to_be_useful():
    stats = se.statistics()
    assert stats["chassis"] >= 20
    assert stats["parts"] >= 30
    assert stats["routes"] >= 10
    assert len(stats["chassis_by_type"]) >= 5, \
        "bacterial, yeast, fungal, mammalian and more should be represented"
    assert set(stats["parts_by_kind"]) >= {"promoter", "origin", "marker",
                                           "terminator", "tag", "signal"}


@pytest.mark.parametrize("key", sorted(se.CHASSIS))
def test_every_chassis_states_what_it_is_for_and_its_catch(key):
    chassis = se.CHASSIS[key]
    assert len(chassis.used_for) > 20
    assert chassis.features, f"{chassis.name} lists no features"
    assert len(chassis.caution) > 50, \
        f"{chassis.name}: the caution has to say something specific"
    assert chassis.kind in ("bacterial", "yeast", "fungal", "mammalian",
                           "insect", "phototroph")


@pytest.mark.parametrize("key", sorted(se.PARTS))
def test_every_part_states_where_it_works_and_what_goes_wrong(key):
    part = se.PARTS[key]
    assert part.host_types, f"{part.name} works nowhere"
    assert len(part.description) > 20
    assert len(part.caution) > 30, f"{part.name}: the caution says nothing"


def test_the_hosts_that_carry_t7_polymerase_are_marked():
    assert se.get_chassis("BL21(DE3)").t7_polymerase is True
    assert se.get_chassis("Rosetta(DE3)").t7_polymerase is True
    assert se.get_chassis("DH5a").t7_polymerase is False
    assert se.get_chassis("MG1655").t7_polymerase is False
    assert se.get_chassis("CHO-K1").t7_polymerase is False


def test_chassis_and_parts_resolve_by_alias():
    assert se.get_chassis("Pichia").key == "p_pastoris"
    assert se.get_chassis("CHO").key == "cho_k1"
    assert se.get_part("pBAD").key == "arabad"
    assert se.get_part("AmpR").key == "amp"
    assert se.get_part("2 micron").key == "two_micron"


def test_parts_can_be_listed_for_one_host_type():
    yeast = se.parts_of_kind("promoter", "yeast")
    assert yeast and all("yeast" in p.host_types for p in yeast)
    assert any(p.key == "gal1" for p in yeast)
    assert not any(p.key == "t7" for p in yeast)


# --------------------------------------------------------------------------
# the rules that catch real mistakes
# --------------------------------------------------------------------------

def test_a_t7_construct_in_a_cloning_strain_is_blocked():
    """The commonest first-week result in a molecular biology lab."""
    result = se.check_design("DH5a", ["T7 promoter", "pUC", "KanR"])
    assert result["verdict"] == "blocked"
    assert any("T7 RNA polymerase" in b for b in result["blocks"])
    assert any("DE3 lysogen" in b for b in result["blocks"])


def test_the_same_construct_in_bl21_de3_is_not_blocked():
    result = se.check_design("BL21(DE3)", ["T7 promoter", "pUC", "KanR"])
    assert result["blocks"] == []


def test_a_yeast_promoter_in_a_bacterium_is_blocked():
    result = se.check_design("BL21(DE3)", ["GAL1 promoter", "pUC", "KanR"])
    assert any("yeast" in b and "bacterial" in b for b in result["blocks"])


def test_chloramphenicol_collides_with_the_hosts_own_plasmid():
    result = se.check_design("BL21(DE3) pLysS",
                             ["T7 promoter", "pUC", "CmR"])
    assert any("chloramphenicol" in b.lower() for b in result["blocks"])
    # And the same marker is fine in a host that does not use it.
    clean = se.check_design("BL21(DE3)", ["T7 promoter", "pUC", "CmR"])
    assert not any("chloramphenicol" in b.lower() for b in clean["blocks"])


def test_ampicillin_at_fermenter_scale_is_warned_about():
    result = se.check_design("BL21(DE3)", ["tac promoter", "pUC", "AmpR"],
                             scale="fermenter")
    assert any("beta-lactamase" in w for w in result["warnings"])
    flask = se.check_design("BL21(DE3)", ["tac promoter", "pUC", "AmpR"])
    assert not any("beta-lactamase" in w for w in flask["warnings"])


def test_a_constitutive_promoter_with_a_toxic_product_is_blocked():
    result = se.check_design("BL21(DE3)",
                             ["Constitutive synthetic promoter (J23 family)",
                              "pSC101", "KanR"],
                             product_is_toxic=True)
    assert any("constitutive" in b and "toxic" in b for b in result["blocks"])


def test_a_leaky_promoter_with_a_toxic_product_is_warned_about():
    result = se.check_design("BL21(DE3)", ["T7 promoter", "pSC101", "KanR"],
                             product_is_toxic=True)
    assert any("leaky" in w for w in result["warnings"])
    assert any("araBAD" in w or "pLysS" in w for w in result["warnings"])


def test_a_high_copy_origin_with_a_toxic_product_is_warned_about():
    result = se.check_design("BL21(DE3)", ["araBAD promoter", "pUC", "KanR"],
                             product_is_toxic=True)
    assert any("high-copy" in w for w in result["warnings"])


def test_a_missing_marker_or_origin_is_noticed():
    result = se.check_design("BL21(DE3)", ["T7 promoter"])
    joined = " ".join(result["warnings"])
    assert "selection marker" in joined
    assert "origin" in joined


def test_methanol_induction_is_flagged_as_a_process_problem():
    result = se.check_design("Pichia", ["AOX1 promoter", "URA3",
                                        "alpha-factor signal"])
    assert any("methanol" in n for n in result["notes"])
    assert any("explosion" in n for n in result["notes"])


def test_galactose_induction_warns_about_glucose_repression():
    result = se.check_design("BY4741", ["GAL1 promoter", "CEN", "URA3"])
    assert any("glucose-repressed" in n or "raffinose" in n
               for n in result["notes"])


def test_secretion_from_a_yeast_warns_about_glycosylation():
    result = se.check_design("Pichia", ["AOX1 promoter", "URA3",
                                        "alpha-factor signal"])
    assert any("hyperglycosylat" in n or "glycosylation" in n.lower()
               for n in result["notes"])


def test_an_unknown_part_is_reported_rather_than_silently_ignored():
    result = se.check_design("BL21(DE3)",
                             ["T7 promoter", "pUC", "KanR", "pFlibbertigibbet"])
    assert "pFlibbertigibbet" in result["unknown_parts"]
    assert any("nothing was checked" in w for w in result["warnings"])


def test_an_unknown_chassis_lists_what_is_available():
    with pytest.raises(ValueError) as caught:
        se.check_design("E. coli Hogwarts", ["T7 promoter"])
    assert "BL21(DE3)" in str(caught.value)


def test_a_clean_result_is_not_called_a_guarantee():
    result = se.check_design("BL21(DE3)",
                             ["tac promoter", "p15A", "KanR", "His6 tag"])
    assert result["verdict"] in ("plausible", "check")
    joined = " ".join(result["limitations"])
    assert "not that the construct will work" in joined
    assert "does not simulate expression" in result["method"]


# --------------------------------------------------------------------------
# routes
# --------------------------------------------------------------------------

@pytest.mark.parametrize("key", sorted(se.ROUTES))
def test_every_route_names_its_precursor_steps_and_bottleneck(key):
    route = se.ROUTES[key]
    assert route.precursor and len(route.steps) >= 2
    assert len(route.bottleneck) > 40, f"{route.product}: vague bottleneck"
    assert route.hosts, f"{route.product}: no host reported"
    for host in route.hosts:
        assert host in se.CHASSIS, \
            f"{route.product} names chassis {host!r}, which is not in the catalogue"


def test_a_target_resolves_through_its_common_name():
    assert se.routes_to("isoprenoid")
    assert se.routes_to("PHB")
    assert se.routes_to("lysine")
    assert se.routes_to("monoclonal")


def test_the_route_for_butanol_names_toxicity_as_the_limit():
    plan = se.design_pathway("butanol")
    assert plan["routes"]
    assert "toxicity" in plan["routes"][0]["bottleneck"].lower()


def test_a_chassis_outside_the_reported_hosts_is_flagged_not_blocked():
    plan = se.design_pathway("butanol", chassis="c_glutamicum")
    assert plan["routes"]
    assert "chassis_warning" in plan
    assert "not a block" in plan["chassis_warning"]


def test_a_chassis_the_route_was_built_in_is_not_flagged():
    plan = se.design_pathway("butanol", chassis="MG1655")
    assert "chassis_warning" not in plan


def test_an_unheld_target_is_refused_rather_than_invented():
    plan = se.design_pathway("unobtainium")
    assert plan["routes"] == []
    assert "does not invent routes" in plan["note"]
    assert "indistinguishable from a real one" in plan["note"]
    # and it says what it does hold, so the refusal is actionable
    assert "L-lysine" in plan["note"]


def test_a_plan_says_no_flux_was_calculated():
    plan = se.design_pathway("PHB")
    assert "No flux is calculated" in plan["method"] or \
        "no flux" in plan["method"].lower()
    assert "run_fba" in plan["method"]
    joined = " ".join(plan["limitations"])
    assert "no predicted titre" in joined


def test_the_flux_solver_it_points_at_exists():
    from biointel import core_metabolic
    assert hasattr(core_metabolic, "run_fba")
