import pytest
from biointel.core_evidence_network import (
    parse_evidence_table, summarise_evidence, simulation_ready_regulations
)

def test_distinguishes_physical_association_from_regulation():
    rows = parse_evidence_table(
        "source,target,relation,evidence_type,source_database\n"
        "TP53,MDM2,physical_interaction,coimmunoprecipitation,BioGRID\n"
        "MDM2,TP53,inhibition,curated assertion,Reactome\n"
        "TP53,CDKN1A,functional_association,computational,STRING\n"
    )
    assert rows[0]["sign"] is None
    assert rows[1]["sign"] == -1
    assert rows[2]["sign"] is None
    summary = summarise_evidence(rows)
    assert summary["n_nodes"] == 3
    assert summary["signed_directed_regulations"] == 1
    assert len(simulation_ready_regulations(rows)) == 1

def test_retains_provenance_and_pubmed():
    rows = parse_evidence_table(
        "source,target,relation,source_database,source_id,source_url,pmid,species,experimental\n"
        "A,B,activation,Reactome,R-HSA-1,https://example.org,12345,9606,true\n"
    )
    row = rows[0]
    assert row["source_id"] == "R-HSA-1"
    assert row["pmid"] == "12345"
    assert row["experimental"] == "true"

def test_rejects_unknown_relation():
    with pytest.raises(ValueError, match="Unknown relation"):
        parse_evidence_table("source,target,relation\nA,B,magic")

def test_rejects_bad_confidence():
    with pytest.raises(ValueError, match="between 0 and 1"):
        parse_evidence_table("source,target,confidence\nA,B,1.4")

def test_rejects_missing_columns():
    with pytest.raises(ValueError, match="source,target"):
        parse_evidence_table("gene,partner\nA,B")

def test_unsigned_edges_not_simulation_ready():
    rows = parse_evidence_table(
        "source,target,relation,direction\nA,B,physical_interaction,undirected\n"
        "C,D,functional_association,undirected\n"
    )
    assert simulation_ready_regulations(rows) == []

def test_phosphorylation_is_not_assumed_to_be_activating():
    rows = parse_evidence_table("source,target,relation\nA,B,phosphorylation")
    assert rows[0]["sign"] is None
    assert simulation_ready_regulations(rows) == []
