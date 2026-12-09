from biointel.core_evidence_assessment import (
    grade_evidence_record, assess_evidence_records
)

def test_direct_biochemical_with_citation_has_stronger_review_band():
    result = grade_evidence_record({
        "evidence_type":"direct_biochemical", "experimental":"true", "pmid":"123"
    })
    assert result["support_band"] == "stronger experimental support"
    assert result["review_weight"] == 4.0

def test_computational_evidence_is_not_upgraded_by_citation():
    result = grade_evidence_record({
        "evidence_type":"computational_prediction", "experimental":"false", "doi":"10.x/y"
    })
    assert result["support_band"] == "computational or weakly specified support"

def test_no_citation_reduces_review_weight():
    with_id = grade_evidence_record({"evidence_type":"pull_down","pmid":"1"})
    no_id = grade_evidence_record({"evidence_type":"pull_down"})
    assert no_id["review_weight"] < with_id["review_weight"]

def test_opposing_signed_claims_flagged_for_same_directed_pair():
    records = [
        {"source":"A","target":"B","relation":"activation","direction":"directed",
         "evidence_type":"genetic_perturbation","pmid":"1"},
        {"source":"A","target":"B","relation":"inhibition","direction":"directed",
         "evidence_type":"direct_biochemical","pmid":"2"},
    ]
    result = assess_evidence_records(records)
    assert result["conflict_count"] == 1
    conflict = result["conflicts"][0]
    assert conflict["positive_records"] == 1
    assert conflict["negative_records"] == 1

def test_reverse_direction_not_same_conflict():
    records = [
        {"source":"A","target":"B","relation":"activation","direction":"directed"},
        {"source":"B","target":"A","relation":"inhibition","direction":"directed"},
    ]
    assert assess_evidence_records(records)["conflict_count"] == 0

def test_contextual_warning_is_present():
    result = assess_evidence_records([
        {"source":"A","target":"B","relation":"activation","direction":"directed"}
    ])
    assert any("context" in x.lower() for x in result["limitations"])

def test_empty_records_rejected():
    import pytest
    with pytest.raises(ValueError, match="No evidence"):
        assess_evidence_records([])
