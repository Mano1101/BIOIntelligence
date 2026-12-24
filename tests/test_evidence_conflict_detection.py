"""Conflict detection has to notice an actual contradiction.

Two bugs made it quietly report nothing. The polarity table held only noun
forms, so a record saying "activates" carried no sign and could not disagree
with one saying "inhibits". And the pair key read a record's "source" field
as the upstream entity, when in most feeds that field names the database --
so records were grouped by database, and two databases reporting opposite
signs for the same pair were never compared.
"""
import pytest

from biointel import core_evidence_assessment as ev


def record(relation, subject="TP53", obj="CDKN1A", source="BioGRID",
           evidence="co-immunoprecipitation", pmid=None):
    item = {"source": source, "relation": relation, "subject": subject,
            "object": obj, "evidence_type": evidence}
    if pmid:
        item["pmid"] = pmid
    return item


def test_opposite_claims_about_one_pair_are_reported_as_a_conflict():
    out = ev.assess_evidence_records([
        record("activates", source="BioGRID", pmid="1"),
        record("activates", source="IntAct", pmid="2"),
        record("inhibits", source="SIGNOR", evidence="prediction"),
    ])
    assert out["conflict_count"] == 1
    conflict = out["conflicts"][0]
    assert conflict["positive_records"] == 2
    assert conflict["negative_records"] == 1
    assert conflict["status"] == "conflicting_signed_evidence"
    assert "context" in conflict["warning"].lower()


def test_agreeing_records_are_not_called_a_conflict():
    out = ev.assess_evidence_records([
        record("activates", source="BioGRID"),
        record("upregulates", source="IntAct"),
        record("induces", source="SIGNOR"),
    ])
    assert out["conflict_count"] == 0


@pytest.mark.parametrize("positive,negative", [
    ("activates", "inhibits"),
    ("activation", "inhibition"),
    ("upregulates", "downregulates"),
    ("induces", "represses"),
    ("positively_regulates", "negatively_regulates"),
    ("promotes", "suppresses"),
    ("agonist", "antagonist"),
])
def test_the_same_claim_is_recognised_however_it_is_worded(positive, negative):
    """Different feeds word the same relation differently."""
    assert ev.RELATION_POLARITY[positive] == 1
    assert ev.RELATION_POLARITY[negative] == -1
    out = ev.assess_evidence_records([record(positive), record(negative)])
    assert out["conflict_count"] == 1, f"{positive} vs {negative} not caught"


def test_records_are_grouped_by_the_pair_not_by_the_database():
    """Two databases disagreeing about one pair is the case that matters."""
    out = ev.assess_evidence_records([
        record("activates", source="BioGRID"),
        record("inhibits", source="STRING"),
    ])
    assert out["conflict_count"] == 1
    keys = {tuple(r["pair_key"]) for r in out["records"] if r["pair_key"]}
    assert len(keys) == 1, "the two records should share one pair key"
    assert "biogrid" not in str(keys).lower()
    assert "tp53" in str(keys).lower()


def test_different_pairs_do_not_contaminate_each_other():
    out = ev.assess_evidence_records([
        record("activates", subject="TP53", obj="CDKN1A"),
        record("inhibits", subject="MDM2", obj="TP53"),
    ])
    assert out["conflict_count"] == 0


def test_a_record_naming_only_a_database_yields_no_pair():
    """Without two entities there is no claim to compare."""
    out = ev.assess_evidence_records([{"source": "BioGRID",
                                       "relation": "activates"}])
    assert out["records"][0]["pair_key"] is None
    assert out["conflict_count"] == 0


def test_an_unknown_source_name_can_still_be_the_upstream_entity():
    """Some feeds do put the entity in "source"; only database names are
    excluded."""
    out = ev.assess_evidence_records([
        {"source": "TP53", "object": "CDKN1A", "relation": "activates"},
        {"source": "TP53", "object": "CDKN1A", "relation": "inhibits"},
    ])
    assert out["conflict_count"] == 1


def test_an_explicit_subject_beats_the_source_field():
    out = ev.assess_evidence_records([
        {"source": "BioGRID", "subject": "AKT1", "object": "FOXO3",
         "relation": "inhibits"},
    ])
    assert out["records"][0]["pair_key"][:2] == ("akt1", "foxo3")


def test_the_assessment_states_what_it_is_not():
    out = ev.assess_evidence_records([record("activates")])
    limits = " ".join(out["limitations"]).lower()
    assert "not calibrated probabilities" in limits
    assert "context-specific" in limits
    for item in out["records"]:
        assert "not a probability" in item["warning"].lower()


def test_every_grade_in_the_published_scale_is_defined():
    from biointel import core_universal_research as research
    assert set(research.EVIDENCE_GRADES) == set("ABCDEFU")
    assert "Conflicting" in research.EVIDENCE_GRADES["F"]
