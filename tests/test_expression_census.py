"""Measured expression: the arithmetic, and the four ways it can be absent.

No test opens the Census. The slice reader is injected, which is what lets the
arithmetic be checked against a hand-worked example instead of against
whatever the Census happens to return today.
"""
import pytest

from biointel import core_expression_census as census


@pytest.fixture(autouse=True)
def temporary_cache(monkeypatch, tmp_path):
    monkeypatch.setenv("BIOINTELLIGENCE_DATA_DIR", str(tmp_path))


def reader(cells, chunks, genes=("EGFR", "TP53"), datasets=3,
           feature_ids=None, release="stable"):
    def read(organism_name, term_id, symbols, **kwargs):
        return {"cells": cells, "genes": list(genes),
                "feature_ids": feature_ids or {},
                "datasets": datasets, "chunks": chunks, "release": release}
    return read


# ===================================================== the arithmetic

def test_the_mean_and_the_fraction_are_worked_out_over_every_selected_cell():
    """Hand-worked: 10 cells selected. EGFR has counts 4 and 6 in two cells,
    so the mean is 10/10 = 1.0 and the fraction is 2/10 = 0.2."""
    found = census.summarise_counts(
        [[(0, 4.0)], [(0, 6.0)]], genes=["EGFR"], cells=10, datasets=2)
    assert found[0].mean == pytest.approx(1.0)
    assert found[0].fraction_expressing == pytest.approx(0.2)
    assert found[0].cells_expressing == 2
    assert found[0].cells == 10


def test_cells_with_no_count_are_part_of_the_mean():
    """Excluding them would turn "expressed in a few cells" into "highly
    expressed", which is the single most misleading thing this could do."""
    over_all = census.summarise_counts([[(0, 100.0)]], genes=["X"], cells=1000)
    over_expressing = census.summarise_counts([[(0, 100.0)]], genes=["X"],
                                              cells=1)
    assert over_all[0].mean == pytest.approx(0.1)
    assert over_expressing[0].mean == pytest.approx(100.0)


def test_a_gene_with_no_counts_reads_as_zero_not_as_missing():
    found = census.summarise_counts([[(0, 5.0)]], genes=["EGFR", "TP53"],
                                    cells=10)
    assert found[1].symbol == "TP53"
    assert found[1].mean == 0.0
    assert found[1].cells_expressing == 0


def test_zero_counts_in_the_stream_are_not_counted_as_detections():
    found = census.summarise_counts([[(0, 0.0), (0, 0.0)]], genes=["X"],
                                    cells=10)
    assert found[0].cells_expressing == 0
    assert found[0].fraction_expressing == 0.0


def test_an_empty_slice_does_not_divide_by_zero():
    found = census.summarise_counts([], genes=["X"], cells=0)
    assert found[0].mean == 0.0
    assert found[0].fraction_expressing == 0.0


def test_a_gene_index_outside_the_query_is_a_changed_api_not_a_result():
    with pytest.raises(census.CensusUnavailable) as problem:
        census.summarise_counts([[(7, 1.0)]], genes=["X"], cells=5)
    assert "outside the 1 genes asked for" in str(problem.value)
    assert "not a result" in str(problem.value)


def test_more_detections_than_cells_is_refused_rather_than_shown():
    """A fraction above 100% would be nonsense on screen; better to stop."""
    with pytest.raises(census.CensusUnavailable) as problem:
        census.summarise_counts([[(0, 1.0)]] * 6, genes=["X"], cells=5)
    assert "cannot be right" in str(problem.value)
    assert "above 100%" in str(problem.value)


def test_a_negative_cell_count_is_not_a_slice():
    with pytest.raises(ValueError):
        census.summarise_counts([], genes=["X"], cells=-1)


def test_several_chunks_add_up_the_same_as_one():
    one = census.summarise_counts([[(0, 1.0), (0, 2.0), (0, 3.0)]],
                                  genes=["X"], cells=100)
    many = census.summarise_counts([[(0, 1.0)], [(0, 2.0)], [(0, 3.0)]],
                                   genes=["X"], cells=100)
    assert one[0].mean == pytest.approx(many[0].mean)
    assert one[0].cells_expressing == many[0].cells_expressing


# ===================================================== the tier

def test_a_real_slice_is_tier_a_and_names_its_dataset_count():
    report = census.expression(["EGFR"], "CL:0000235",
                               reader=reader(1000, [[(0, 5.0)]],
                                             genes=("EGFR",), datasets=7))
    assert report["ok"] is True
    assert report["tier"] == "A"
    row = report["genes"][0]
    assert "A MEASURED" in row["badge"]
    assert "7 dataset(s)" in row["badge"]
    assert report["datasets"] == 7


def test_a_gene_detected_in_very_few_cells_carries_a_caution():
    report = census.expression(["EGFR"], "CL:0000235",
                               reader=reader(1000, [[(0, 50.0)]],
                                             genes=("EGFR",)))
    row = report["genes"][0]
    assert row["percent_expressing"] == 0.1
    assert "easy to over-read" in row["caution"]


def test_a_widely_expressed_gene_carries_no_caution():
    chunks = [[(0, 2.0)] * 90]
    report = census.expression(["EGFR"], "CL:0000235",
                               reader=reader(100, chunks, genes=("EGFR",)))
    assert "caution" not in report["genes"][0]
    assert report["genes"][0]["percent_expressing"] == 90.0


# ===================================== the four ways there is no measurement

def test_an_organism_the_census_does_not_hold_is_told_the_truth():
    for organism in ("rat", "rabbit", "guinea_pig", "zebrafish"):
        report = census.expression(["EGFR"], "CL:0000235", organism=organism)
        assert report["ok"] is False
        assert report["tier"] == "D"
        assert "human and mouse only" in report["error"]
        assert "not measurements" in report["error"]


def test_a_cell_type_with_no_cells_is_not_reported_as_unexpressed():
    report = census.expression(["EGFR"], "CL:0000235",
                               reader=reader(0, [], genes=("EGFR",),
                                             datasets=0))
    assert report["ok"] is True
    assert report["tier"] == "D"
    assert report["genes"] == []
    assert "nothing measured to show" in report["nothing_measured"]
    assert "not the same as the genes not being expressed" in \
        report["nothing_measured"]


def test_a_failure_to_read_the_census_is_not_an_absence_of_expression():
    def broken(*args, **kwargs):
        raise RuntimeError("S3 timed out")

    report = census.expression(["EGFR"], "CL:0000235", reader=broken)
    assert report["ok"] is False
    assert "failure to fetch, not an absence of expression" in report["error"]


def test_offline_with_nothing_cached_is_not_a_measurement_of_zero():
    report = census.expression(["EGFR"], "CL:0000235", offline=True)
    assert report["ok"] is False
    assert "not a measurement of zero" in report["error"]


def test_a_missing_package_says_what_still_works():
    import builtins

    real = builtins.__import__

    def no_census(name, *args, **kwargs):
        if name == "cellxgene_census":
            raise ImportError("no module named cellxgene_census")
        return real(name, *args, **kwargs)

    builtins.__import__ = no_census
    try:
        ready = census.available()
        report = census.expression(["EGFR"], "CL:0000235")
    finally:
        builtins.__import__ = real

    assert ready["ok"] is False and ready["reason"] == "missing_package"
    assert report["reason"] == "missing_package"
    assert "ortholog transfer still work" in report["error"]


# ===================================================== queries and caching

def test_a_gene_the_census_has_no_feature_for_is_named_not_dropped():
    report = census.expression(["EGFR", "NOTAGENE"], "CL:0000235",
                               reader=reader(100, [[(0, 1.0)]],
                                             genes=("EGFR",)))
    assert report["not_in_census"] == ["NOTAGENE"]
    assert "not evidence it is unexpressed" in report["not_in_census_note"]


def test_the_cell_type_must_be_an_ontology_identifier():
    report = census.expression(["EGFR"], "macrophage")
    assert report["ok"] is False
    assert "CL:0000235" in report["error"]


def test_no_genes_asks_for_one():
    assert "at least one gene" in census.expression([], "CL:0000235")["error"]


def test_a_result_is_cached_and_served_again_without_a_second_read():
    calls = []

    def counting(organism_name, term_id, symbols, **kwargs):
        calls.append(term_id)
        return {"cells": 10, "genes": ["EGFR"], "datasets": 1,
                "chunks": [[(0, 1.0)]], "release": "stable",
                "feature_ids": {}}

    first = census.expression(["EGFR"], "CL:0000235", reader=counting)
    second = census.expression(["EGFR"], "CL:0000235", reader=counting)
    assert first["genes"][0]["mean"] == second["genes"][0]["mean"]
    assert len(calls) == 1
    assert second["from_cache"] is True


def test_a_different_gene_set_is_a_different_question():
    calls = []

    def counting(organism_name, term_id, symbols, **kwargs):
        calls.append(tuple(symbols))
        return {"cells": 10, "genes": list(symbols), "datasets": 1,
                "chunks": [], "release": "stable", "feature_ids": {}}

    census.expression(["EGFR"], "CL:0000235", reader=counting)
    census.expression(["TP53"], "CL:0000235", reader=counting)
    assert len(calls) == 2


def test_a_different_tissue_is_a_different_question():
    calls = []

    def counting(organism_name, term_id, symbols, **kwargs):
        calls.append(kwargs.get("tissue"))
        return {"cells": 10, "genes": ["EGFR"], "datasets": 1,
                "chunks": [], "release": "stable", "feature_ids": {}}

    census.expression(["EGFR"], "CL:0000235", reader=counting)
    census.expression(["EGFR"], "CL:0000235", tissue="lung", reader=counting)
    assert calls == ["", "lung"]


def test_the_release_is_pinned_so_a_result_can_be_reproduced():
    assert census.DEFAULT_VERSION == "stable"
    report = census.expression(["EGFR"], "CL:0000235",
                               reader=reader(10, [], genes=("EGFR",)))
    assert report["release"] == "stable"


# ============================================== offering a cell type at all

def test_cell_types_with_no_cells_can_be_found_before_they_are_offered():
    def counting(organism_name, term_id, symbols, **kwargs):
        return {"cells": 500 if term_id == "CL:0000235" else 0,
                "genes": [], "datasets": 1, "chunks": []}

    report = census.cell_type_counts(["CL:0000235", "CL:0000001"],
                                     reader=counting)
    assert report["with_cells"] == ["CL:0000235"]
    assert report["without_cells"] == ["CL:0000001"]
    assert "not that the cell type does not exist" in report["limitations"]


def test_a_count_for_an_unsupported_organism_is_refused():
    assert census.cell_type_counts(["CL:0000235"], organism="rat")["ok"] is False


def test_one_bad_term_does_not_lose_the_rest_of_the_counts():
    def counting(organism_name, term_id, symbols, **kwargs):
        return {"cells": 5, "genes": [], "datasets": 1, "chunks": []}

    report = census.cell_type_counts(["CL:0000235", "not an id"],
                                     reader=counting)
    assert report["counts"] == {"CL:0000235": 5}
    assert "not an id" in report["problems"]


# ===================================================== what it does not claim

def test_the_limitations_say_this_is_mrna_and_not_protein():
    text = census.LIMITATIONS
    assert "not protein abundance" in text
    assert "not protein activity" in text
    assert "own definition of" in text
    assert "No statistical test" in text
    assert "Human and mouse only" in text


def test_the_method_says_the_matrix_is_streamed_not_loaded():
    assert "streamed in chunks" in census.METHOD
    assert "One organism per query" in census.METHOD


def test_the_status_reports_whether_the_package_is_there():
    report = census.status()
    assert sorted(report["organisms"]) == ["human", "mouse"]
    assert isinstance(report["package_ready"], bool)
    assert "CC BY 4.0" in report["licence"]
