"""The new connectors, tested against recorded responses.

None of these endpoints is reachable from the machine this was built on, so
the parsing is what can be tested here: given the response shape the service
documents, does the connector read it correctly, and does it stay quiet
rather than invent anything when the response is empty or malformed?
"""
import pytest

from biointel import core_universal_research as research


# ------------------------------------------------------------------ Ensembl
ENSEMBL_TP53 = {
    "id": "ENSG00000141510", "display_name": "TP53", "biotype": "protein_coding",
    "description": "tumor protein p53 [Source:HGNC Symbol;Acc:HGNC:11998]",
    "seq_region_name": "17", "start": 7668402, "end": 7687550, "strand": -1,
    "assembly_name": "GRCh38", "species": "homo_sapiens", "version": 20,
    "object_type": "Gene",
}


def test_ensembl_reads_the_gene_record():
    out = research.parse_ensembl(ENSEMBL_TP53, "TP53")
    assert len(out) == 1
    record = out[0]
    assert record["source_database"] == "Ensembl"
    assert record["source_record_id"] == "ENSG00000141510"
    assert record["url"].endswith("ENSG00000141510")
    assert record["data"]["biotype"] == "protein_coding"
    assert record["data"]["strand"] == -1
    assert record["evidence_grade"] == "D"


@pytest.mark.parametrize("payload", [{}, {"error": "not found"}, None, []])
def test_ensembl_returns_nothing_rather_than_a_guess(payload):
    assert research.parse_ensembl(payload, "NOTAGENE") == []


# ------------------------------------------------------------------- STRING
STRING_ROWS = [
    {"stringId_A": "9606.ENSP00000269305", "stringId_B": "9606.ENSP00000384849",
     "preferredName_A": "TP53", "preferredName_B": "MDM2", "ncbiTaxonId": 9606,
     "score": 0.999, "escore": 0.902, "dscore": 0.9, "tscore": 0.95,
     "ascore": 0.08},
    {"stringId_A": "9606.ENSP00000269305", "stringId_B": "9606.ENSP00000244741",
     "preferredName_A": "TP53", "preferredName_B": "CDKN1A", "ncbiTaxonId": 9606,
     "score": 0.98, "escore": 0.21, "dscore": 0.9, "tscore": 0.9, "ascore": 0.3},
]


def test_string_reads_each_partner_and_keeps_the_channels_apart():
    out = research.parse_string(STRING_ROWS, "TP53")
    assert [r["data"]["partner"] for r in out] == ["MDM2", "CDKN1A"]
    assert out[0]["data"]["experimental"] == 0.902
    assert out[0]["data"]["textmining"] == 0.95


def test_a_string_score_is_only_graded_experimental_when_that_channel_carries_it():
    """A combined score mixes prediction with experiment; the grade must not
    launder a text-mining score into experimental support."""
    strong, weak = research.parse_string(STRING_ROWS, "TP53")
    assert strong["evidence_grade"] == "B"      # escore 0.902
    assert weak["evidence_grade"] == "C"        # escore 0.21, combined 0.98


def test_string_records_carry_the_fields_conflict_detection_needs():
    from biointel import core_evidence_assessment as ev
    out = research.parse_string(STRING_ROWS, "TP53")
    assessed = ev.assess_evidence_records([r["data"] for r in out])
    assert all(r["pair_key"] is not None for r in assessed["records"])


@pytest.mark.parametrize("payload", [[], None, {}, [{"score": 0.9}]])
def test_string_skips_rows_it_cannot_read(payload):
    assert research.parse_string(payload, "TP53") == []


# ------------------------------------------------------------- Open Targets
OPEN_TARGETS = {
    "data": {"target": {
        "id": "ENSG00000141510", "approvedSymbol": "TP53",
        "biotype": "protein_coding",
        "associatedDiseases": {"count": 2, "rows": [
            {"disease": {"id": "EFO_0000311", "name": "cancer"}, "score": 0.81},
            {"disease": {"id": "EFO_0003060", "name": "lung carcinoma"},
             "score": 0.74}]}}}}


def test_open_targets_reads_the_target_and_its_diseases():
    out = research.parse_open_targets(OPEN_TARGETS, "TP53")
    assert len(out) == 1
    data = out[0]["data"]
    assert data["symbol"] == "TP53"
    assert data["disease_count"] == 2
    assert data["associated_diseases"][0]["disease"] == "cancer"
    assert data["associated_diseases"][0]["association_score"] == 0.81


def test_an_open_targets_score_is_an_aggregate_not_an_experiment():
    out = research.parse_open_targets(OPEN_TARGETS, "TP53")
    assert out[0]["evidence_grade"] == "D"


@pytest.mark.parametrize("payload", [
    {}, None, {"data": {}}, {"data": {"target": None}},
    {"errors": [{"message": "bad id"}]},
])
def test_open_targets_returns_nothing_on_an_empty_or_failed_response(payload):
    assert research.parse_open_targets(payload, "TP53") == []


# ----------------------------------------------------------------- registry
def test_every_connector_says_what_it_needs_and_what_it_costs():
    assert set(research.CONNECTORS) == set(research.CONNECTOR_NOTES)
    for name, note in research.CONNECTOR_NOTES.items():
        assert set(note) == {"key_required", "rate_limit", "licence"}, name
        assert isinstance(note["key_required"], bool), name
        assert note["rate_limit"] and note["licence"], name


def test_no_connector_in_this_build_requires_a_key():
    """A source needing a key the user does not have would fail silently on
    every run; those are left out until the key is asked for."""
    needing = [n for n, note in research.CONNECTOR_NOTES.items()
               if note["key_required"]]
    assert needing == []


def test_species_names_map_to_the_slugs_ensembl_expects():
    assert research._species_slug("human") == "homo_sapiens"
    assert research._species_slug("Mus musculus") == "mus_musculus"
    assert research._species_slug(None) == "homo_sapiens"
    assert research._species_slug("something unknown") == "homo_sapiens"
    assert research._TAXON["homo_sapiens"] == 9606
    assert research._TAXON["mus_musculus"] == 10090


def test_every_record_carries_its_source_and_a_grade():
    for payload, parse, query in (
            (ENSEMBL_TP53, research.parse_ensembl, "TP53"),
            (STRING_ROWS, research.parse_string, "TP53"),
            (OPEN_TARGETS, research.parse_open_targets, "TP53")):
        for record in parse(payload, query):
            assert record["source_database"]
            assert record["evidence_grade"] in research.EVIDENCE_GRADES
            assert record["url"].startswith("https://")
            assert record["conflict_status"] == "not_assessed"
