import math
import pytest
from biointel import core_molecular_assays as a


def test_qpcr_ddct_and_technical_replicates():
    rows = [
        {"sample_id":"C1","group":"Control","gene":"REF","ct":20},
        {"sample_id":"C1","group":"Control","gene":"REF","ct":20.2},
        {"sample_id":"C1","group":"Control","gene":"GENE","ct":25},
        {"sample_id":"C2","group":"Control","gene":"REF","ct":20},
        {"sample_id":"C2","group":"Control","gene":"GENE","ct":25},
        {"sample_id":"T1","group":"Treated","gene":"REF","ct":20},
        {"sample_id":"T1","group":"Treated","gene":"GENE","ct":23},
    ]
    out = a.qpcr_delta_delta_ct(rows, "REF", "Control")
    treated = next(x for x in out if x["sample_id"] == "T1")
    assert treated["delta_ct"] == pytest.approx(3)
    assert treated["delta_delta_ct"] == pytest.approx(-1.95)
    assert treated["fold_change"] == pytest.approx(2**1.95)


def test_qpcr_missing_reference_rejected():
    rows = [{"sample_id":"S1","group":"Control","gene":"G","ct":20}]
    with pytest.raises(ValueError, match="[Rr]eference"):
        a.qpcr_delta_delta_ct(rows, "REF", "Control")


def test_enzyme_kinetics_recovers_parameters():
    x = [0.5, 1, 2, 4, 8, 16]
    y = [100*v/(3+v) for v in x]
    r = a.enzyme_kinetics(x, y)
    assert r["vmax"] == pytest.approx(100, rel=1e-4)
    assert r["km"] == pytest.approx(3, rel=1e-4)
    assert r["r2"] > 0.99999


def test_specific_activity():
    assert a.specific_activity(20, 4) == pytest.approx(5)
    with pytest.raises(ValueError):
        a.specific_activity(20, 0)


def test_dose_response_recovers_midpoint():
    x = [0.01, 0.03, 0.1, 0.3, 1, 3, 10]
    y = [5 + 95/(1+(0.5/v)**1.2) for v in x]
    r = a.dose_response(x, y)
    assert r["ec50"] == pytest.approx(0.5, rel=1e-3)
    assert r["hill_slope"] == pytest.approx(1.2, rel=1e-3)
    assert r["r2"] > 0.99999


def test_dose_response_rejects_zero_concentrations():
    with pytest.raises(ValueError):
        a.dose_response([0, 0, 1, 2, 3], [1, 2, 3, 4, 5])
