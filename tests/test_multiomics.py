import pytest
from biointel.core_multiomics import (
    parse_layer_table, integrate_layers, parse_identifier_map, flatten_integrated
)

def test_parse_transcriptomics_feature_table():
    result=parse_layer_table(
        "feature_id,effect,adjusted_p_value,condition\nTP53,1.5,0.001,treated\n",
        "transcriptomics")
    row=result["rows"][0]
    assert row["gene_id"]=="TP53"
    assert row["direction"]=="increase"
    assert row["adjusted_p_value"]==0.001

def test_rejects_missing_columns_and_invalid_padj():
    with pytest.raises(ValueError,match="Missing required"):
        parse_layer_table("gene,logfc\nTP53,1","transcriptomics")
    with pytest.raises(ValueError,match="between 0 and 1"):
        parse_layer_table("feature_id,effect,adjusted_p_value\nTP53,1,2","transcriptomics")

def test_identifier_map_rejects_ambiguous_mapping():
    with pytest.raises(ValueError,match="Ambiguous mapping"):
        parse_identifier_map("feature_id,gene_id\nP1,TP53\nP1,MDM2\n")

def test_cross_layer_join_and_direction_consensus():
    layers={
        "transcriptomics":parse_layer_table(
            "feature_id,effect,adjusted_p_value\nTP53,2,0.01\n","transcriptomics")["rows"],
        "proteomics":parse_layer_table(
            "feature_id,gene_id,effect,adjusted_p_value\nP53,TP53,1,0.04\n","proteomics")["rows"],
        "ptm":parse_layer_table(
            "feature_id,gene_id,effect,adjusted_p_value\nP53_S15,TP53,-0.5,0.2\n","ptm")["rows"],
    }
    result=integrate_layers(layers)
    assert result["n_integrated_ids"]==1
    row=result["features"][0]
    assert row["integration_id"]=="TP53"
    assert row["n_layers"]==3
    assert row["overall_direction_consensus"]=="increase"
    assert row["n_significant_features"]==2

def test_mapping_used_for_protein_without_gene_id():
    rows=parse_layer_table("feature_id,effect\nP12345,1.2\n","proteomics")["rows"]
    result=integrate_layers({"proteomics":rows},{"P12345":"TP53"})
    assert result["features"][0]["integration_id"]=="TP53"
    assert result["n_unmapped"]==0

def test_unmapped_rows_are_reported_not_guessed():
    rows=parse_layer_table("feature_id,effect\nP12345,1.2\n","proteomics")["rows"]
    result=integrate_layers({"proteomics":rows})
    assert result["n_integrated_ids"]==0
    assert result["n_unmapped"]==1

def test_flat_export_has_layer_fields():
    rows=parse_layer_table("feature_id,effect\nTP53,1\n","transcriptomics")["rows"]
    result=integrate_layers({"transcriptomics":rows})
    flat=flatten_integrated(result)
    assert flat[0]["transcriptomics_mean_effect"]==1.0

def test_invalid_threshold():
    with pytest.raises(ValueError,match="Significance threshold"):
        integrate_layers({},significance_threshold=0)
