"""The local pathway store: membership lookup, hierarchy, and overlap.

The fixtures below are written in the publishers' own formats. Reactome does
not document the column order of its mapping files, so the importer sniffs it
and the tests check the sniffing both ways round -- a file with the columns
moved must still import, and a file that is not Reactome at all must be
refused rather than half-read.
"""
import gzip
import tokenize
import io

import pytest

from biointel import core_pathway_db as pdb
from biointel import core_pathway_download as pdl


# --------------------------------------------------------------------------
# fixtures in the real file formats
# --------------------------------------------------------------------------

# NCBI2Reactome_All_Levels.txt, as Reactome publishes it: identifier, stable
# id, browser URL, pathway name, evidence code, species.
REACTOME_MAPPING = """\
7157\tR-HSA-69563\thttps://reactome.org/PathwayBrowser/#/R-HSA-69563\tp53-Dependent G1 DNA Damage Response\tTAS\tHomo sapiens
7157\tR-HSA-69481\thttps://reactome.org/PathwayBrowser/#/R-HSA-69481\tG2/M Checkpoints\tTAS\tHomo sapiens
7157\tR-HSA-1640170\thttps://reactome.org/PathwayBrowser/#/R-HSA-1640170\tCell Cycle\tTAS\tHomo sapiens
4193\tR-HSA-69563\thttps://reactome.org/PathwayBrowser/#/R-HSA-69563\tp53-Dependent G1 DNA Damage Response\tTAS\tHomo sapiens
4193\tR-HSA-1640170\thttps://reactome.org/PathwayBrowser/#/R-HSA-1640170\tCell Cycle\tTAS\tHomo sapiens
1026\tR-HSA-69563\thttps://reactome.org/PathwayBrowser/#/R-HSA-69563\tp53-Dependent G1 DNA Damage Response\tTAS\tHomo sapiens
1026\tR-HSA-1640170\thttps://reactome.org/PathwayBrowser/#/R-HSA-1640170\tCell Cycle\tTAS\tHomo sapiens
581\tR-HSA-109581\thttps://reactome.org/PathwayBrowser/#/R-HSA-109581\tApoptosis\tTAS\tHomo sapiens
581\tR-HSA-1640170\thttps://reactome.org/PathwayBrowser/#/R-HSA-1640170\tCell Cycle\tIEA\tHomo sapiens
836\tR-HSA-109581\thttps://reactome.org/PathwayBrowser/#/R-HSA-109581\tApoptosis\tTAS\tHomo sapiens
842\tR-HSA-109581\thttps://reactome.org/PathwayBrowser/#/R-HSA-109581\tApoptosis\tTAS\tHomo sapiens
7157\tR-MMU-69563\thttps://reactome.org/PathwayBrowser/#/R-MMU-69563\tp53-Dependent G1 DNA Damage Response\tIEA\tMus musculus
"""

# The same content with the columns in a different order, to prove nothing
# depends on a position.
REACTOME_MAPPING_REORDERED = """\
7157\tp53-Dependent G1 DNA Damage Response\tHomo sapiens\tR-HSA-69563\tTAS\thttps://reactome.org/content/detail/R-HSA-69563
4193\tp53-Dependent G1 DNA Damage Response\tHomo sapiens\tR-HSA-69563\tTAS\thttps://reactome.org/content/detail/R-HSA-69563
1026\tCell Cycle\tHomo sapiens\tR-HSA-1640170\tTAS\thttps://reactome.org/content/detail/R-HSA-1640170
581\tApoptosis\tHomo sapiens\tR-HSA-109581\tTAS\thttps://reactome.org/content/detail/R-HSA-109581
"""

REACTOME_PATHWAYS = """\
R-HSA-69563\tp53-Dependent G1 DNA Damage Response\tHomo sapiens
R-HSA-69481\tG2/M Checkpoints\tHomo sapiens
R-HSA-1640170\tCell Cycle\tHomo sapiens
R-HSA-109581\tApoptosis\tHomo sapiens
R-HSA-8953897\tCellular responses to stimuli\tHomo sapiens
R-HSA-73857\tRNA Polymerase II Transcription\tHomo sapiens
"""

# Parent, child. Cell Cycle contains the checkpoints; the p53 response sits
# under G1/S, which sits under Cell Cycle Checkpoints.
REACTOME_RELATIONS = """\
R-HSA-1640170\tR-HSA-69481
R-HSA-1640170\tR-HSA-69620
R-HSA-69620\tR-HSA-69563
R-HSA-8953897\tR-HSA-109581
"""

# WikiPathways GMT: name, then a %-separated description holding the name,
# the release tag, the WP id and the species, then the member symbols.
WIKIPATHWAYS_GMT = """\
Apoptosis\tApoptosis%WikiPathways_20261110%WP254%Homo sapiens\tTP53\tBAX\tCASP3\tCASP9\tBCL2\tAPAF1
Cell cycle\tCell cycle%WikiPathways_20261110%WP179%Homo sapiens\tTP53\tMDM2\tCDKN1A\tCCNE1\tCDK2\tRB1\tE2F1
DNA damage response\tDNA damage response%WikiPathways_20261110%WP707%Homo sapiens\tTP53\tATM\tCHEK2\tMDM2\tCDKN1A
Empty pathway\tEmpty%WikiPathways_20261110%WP999%Homo sapiens
"""

# GAF 2.2. Column 3 symbol, 4 relation, 5 GO id, 7 evidence, 9 aspect,
# 13 taxon. The NOT row and the IEA row must not become membership.
GAF = """\
!gaf-version: 2.2
!generated-by: GOC
UniProtKB\tP04637\tTP53\tinvolved_in\tGO:0006915\tPMID:1\tIDA\t\tP\tCellular tumor antigen p53\tp53\tprotein\ttaxon:9606\t20240101\tUniProt\t\t
UniProtKB\tP04637\tTP53\tinvolved_in\tGO:0006977\tPMID:2\tIMP\t\tP\tCellular tumor antigen p53\tp53\tprotein\ttaxon:9606\t20240101\tUniProt\t\t
UniProtKB\tP04637\tTP53\tNOT|involved_in\tGO:0007049\tPMID:3\tIDA\t\tP\tCellular tumor antigen p53\tp53\tprotein\ttaxon:9606\t20240101\tUniProt\t\t
UniProtKB\tP04637\tTP53\tinvolved_in\tGO:0008219\tGO_REF:1\tIEA\t\tP\tCellular tumor antigen p53\tp53\tprotein\ttaxon:9606\t20240101\tUniProt\t\t
UniProtKB\tP04637\tTP53\tenables\tGO:0003677\tPMID:4\tIDA\t\tF\tCellular tumor antigen p53\tp53\tprotein\ttaxon:9606\t20240101\tUniProt\t\t
UniProtKB\tQ00987\tMDM2\tinvolved_in\tGO:0006915\tPMID:5\tIMP\t\tP\tE3 ubiquitin-protein ligase Mdm2\t\tprotein\ttaxon:9606\t20240101\tUniProt\t\t
UniProtKB\tP42574\tCASP3\tinvolved_in\tGO:0006915\tPMID:6\tIDA\t\tP\tCaspase-3\t\tprotein\ttaxon:9606\t20240101\tUniProt\t\t
UniProtKB\tP02340\tTp53\tinvolved_in\tGO:0006915\tPMID:7\tIDA\t\tP\tp53 mouse\t\tprotein\ttaxon:10090\t20240101\tMGI\t\t
"""

OBO = """\
format-version: 1.2
ontology: go

[Term]
id: GO:0008150
name: biological_process
namespace: biological_process

[Term]
id: GO:0006915
name: apoptotic process
namespace: biological_process
is_a: GO:0012501 ! programmed cell death

[Term]
id: GO:0012501
name: programmed cell death
namespace: biological_process
is_a: GO:0008150 ! biological_process

[Term]
id: GO:0006977
name: DNA damage response, signal transduction by p53 class mediator resulting in cell cycle arrest
namespace: biological_process
relationship: part_of GO:0006915 ! apoptotic process

[Term]
id: GO:0000000
name: an obsolete term
namespace: biological_process
is_obsolete: true
is_a: GO:0008150 ! biological_process

[Typedef]
id: part_of
name: part of
"""


def lines(text):
    return text.splitlines()


@pytest.fixture
def store(tmp_path):
    with pdb.PathwayStore(str(tmp_path / "p.sqlite")) as s:
        yield s


@pytest.fixture
def reactome(store):
    pdb.import_reactome_pathways(store, lines(REACTOME_PATHWAYS))
    pdb.import_reactome_relations(store, lines(REACTOME_RELATIONS))
    pdb.import_reactome_mapping(store, lines(REACTOME_MAPPING),
                                id_type="NCBI Gene ID")
    store.record_source("Reactome", version="test")
    return store


# --------------------------------------------------------------------------
# column sniffing
# --------------------------------------------------------------------------

def test_sniffing_finds_each_reactome_column():
    layout = pdb.sniff_reactome_mapping(lines(REACTOME_MAPPING))
    assert layout["identifier"] == 0
    assert layout["stable_id"] == 1
    assert layout["url"] == 2
    assert layout["name"] == 3
    assert layout["evidence"] == 4
    assert layout["species"] == 5


def test_sniffing_follows_the_columns_when_they_move():
    layout = pdb.sniff_reactome_mapping(lines(REACTOME_MAPPING_REORDERED))
    assert layout["stable_id"] == 3
    assert layout["evidence"] == 4
    assert layout["url"] == 5
    # The pathway name is the longest free text; species is what is left.
    assert layout["name"] == 1
    assert layout["species"] == 2


def test_a_file_without_reactome_identifiers_is_refused():
    not_reactome = "gene\tpathway\tscore\nTP53\tapoptosis\t0.9\nBAX\tapoptosis\t0.8\n"
    with pytest.raises(pdb.PathwayDataError) as caught:
        pdb.sniff_reactome_mapping(lines(not_reactome))
    assert "R-HSA" in str(caught.value)


def test_reordered_file_imports_to_the_same_memberships(tmp_path):
    with pdb.PathwayStore(str(tmp_path / "a.sqlite")) as first:
        pdb.import_reactome_mapping(first, lines(REACTOME_MAPPING_REORDERED),
                                    id_type="NCBI Gene ID")
        got = {(p.pid, p.name) for p in first.pathways_for_gene("7157")}
    assert got == {("R-HSA-69563", "p53-Dependent G1 DNA Damage Response")}


# --------------------------------------------------------------------------
# the question the module exists to answer
# --------------------------------------------------------------------------

def test_one_gene_returns_every_pathway_that_contains_it(reactome):
    hits = reactome.pathways_for_gene("7157", species="Homo sapiens")
    assert {h.pid for h in hits} == {"R-HSA-69563", "R-HSA-69481",
                                     "R-HSA-1640170"}
    assert all(h.source == "Reactome" for h in hits)


def test_species_filter_keeps_the_mouse_entry_out(reactome):
    human = reactome.pathways_for_gene("7157", species="Homo sapiens")
    assert "R-MMU-69563" not in {h.pid for h in human}
    mouse = reactome.pathways_for_gene("7157", species="Mus musculus")
    assert {h.pid for h in mouse} == {"R-MMU-69563"}


def test_specific_pathways_are_listed_before_broad_ones(reactome):
    hits = reactome.pathways_for_gene("7157", species="Homo sapiens")
    sizes = [h.size for h in hits]
    assert sizes == sorted(sizes), "a 3-gene pathway says more than Cell Cycle"
    assert hits[-1].name == "Cell Cycle"


def test_each_hit_carries_its_pathway_size_and_depth(reactome):
    hits = {h.pid: h for h in reactome.pathways_for_gene("7157")}
    assert hits["R-HSA-1640170"].size == 4   # 7157, 4193, 1026, 581
    assert hits["R-HSA-1640170"].depth == 0  # top of the hierarchy
    assert hits["R-HSA-69563"].depth == 2    # under G1/S, under Cell Cycle


def test_an_unknown_gene_is_an_empty_result_not_a_guess(reactome):
    assert reactome.pathways_for_gene("NOT_A_GENE") == []


def test_a_blank_gene_is_rejected(reactome):
    with pytest.raises(ValueError):
        reactome.pathways_for_gene("   ")


def test_size_filters_narrow_the_list(reactome):
    small = reactome.pathways_for_gene("7157", max_size=3)
    assert all(h.size <= 3 for h in small)
    assert "R-HSA-1640170" not in {h.pid for h in small}


def test_pathways_can_be_found_by_name(reactome):
    hits = reactome.find_pathways("apopt")
    assert [h.name for h in hits] == ["Apoptosis"]


# --------------------------------------------------------------------------
# hierarchy
# --------------------------------------------------------------------------

def test_ancestors_climb_the_whole_branch(reactome):
    assert reactome.ancestors("Reactome", "R-HSA-69563") == {
        "R-HSA-69620", "R-HSA-1640170"}


def test_descendants_walk_down(reactome):
    assert "R-HSA-69563" in reactome.descendants("Reactome", "R-HSA-1640170")


def test_a_cycle_in_the_relations_does_not_hang_the_walk(store):
    store.add_relations("X", [("A", "B"), ("B", "C"), ("C", "A")])
    store.commit()
    assert store.ancestors("X", "B") == {"A", "C"}


def test_path_to_top_is_named_not_numbered(reactome):
    routes = reactome.path_to_top("Reactome", "R-HSA-69563")
    assert routes
    assert routes[0][0] == "p53-Dependent G1 DNA Damage Response"
    assert routes[0][-1] == "Cell Cycle"


# --------------------------------------------------------------------------
# overlap -- the point of the exercise
# --------------------------------------------------------------------------

def test_parent_and_child_overlap_is_reported_as_hierarchy(reactome):
    report = pdb.overlap_report(reactome, [("Reactome", "R-HSA-69563"),
                                           ("Reactome", "R-HSA-1640170")])
    pair = report["pairs"][0]
    assert pair.reason == "hierarchy"
    assert "contains" in pair.detail
    assert pair.shared == 3
    assert pair.containment == 1.0


def test_two_unrelated_pathways_are_reported_as_crosstalk(reactome):
    # Apoptosis and the p53 G1 response share no gene in this fixture, so
    # add one that sits in both and check the reason, not just the count.
    reactome.add_memberships("Reactome", [
        {"pid": "R-HSA-109581", "gene": "7157", "label": "7157"}])
    reactome.commit()
    report = pdb.overlap_report(reactome, [("Reactome", "R-HSA-109581"),
                                           ("Reactome", "R-HSA-69563")])
    pair = report["pairs"][0]
    assert pair.reason == "crosstalk"
    assert pair.shared == 1


def test_the_same_biology_from_two_databases_is_flagged_as_duplication(store):
    pdb.import_gmt(store, lines(WIKIPATHWAYS_GMT))
    store.add_pathways("Reactome", [
        {"pid": "R-HSA-109581", "name": "Apoptosis", "species": "Homo sapiens"}])
    store.add_memberships("Reactome", [
        {"pid": "R-HSA-109581", "gene": g, "label": g}
        for g in ("TP53", "BAX", "CASP3", "CASP9", "BCL2")])
    store.commit()
    report = pdb.overlap_report(store, [("Reactome", "R-HSA-109581"),
                                        ("WikiPathways", "WP254")])
    pair = report["pairs"][0]
    assert pair.reason == "cross-database"
    assert "one pathway with two annotations" in pair.detail


def test_double_counting_is_quantified(reactome):
    report = pdb.overlap_report(reactome, [("Reactome", "R-HSA-69563"),
                                           ("Reactome", "R-HSA-1640170")])
    assert report["sum_of_sizes"] == 7      # 3 + 4
    assert report["union_size"] == 4
    assert report["double_counted"] == 3


def test_genes_shared_by_every_selected_pathway_are_listed(reactome):
    report = pdb.overlap_report(reactome, [("Reactome", "R-HSA-69563"),
                                           ("Reactome", "R-HSA-69481")])
    assert report["in_every_selected_pathway"] == ["7157"]


def test_a_small_pathway_inside_a_big_one_is_called_redundant(reactome):
    """Jaccard would score this 0.75 and miss the point in the real data;
    containment is what makes a nested pick redundant."""
    report = pdb.overlap_report(reactome, [("Reactome", "R-HSA-69563"),
                                           ("Reactome", "R-HSA-1640170")])
    groups = report["redundancy_groups"]
    assert len(groups) == 1
    assert groups[0]["keep"].startswith("Cell Cycle")
    assert any("p53-Dependent" in r for r in groups[0]["redundant_with_it"])


def test_pathways_that_merely_touch_are_not_called_redundant(store):
    store.add_pathways("S", [{"pid": "A", "name": "Alpha"},
                             {"pid": "B", "name": "Beta"}])
    store.add_memberships("S", [{"pid": "A", "gene": g, "label": g}
                                for g in "CDEFGHIJ"]
                          + [{"pid": "A", "gene": "X", "label": "X"}]
                          + [{"pid": "B", "gene": g, "label": g}
                             for g in "KLMNOPQR"]
                          + [{"pid": "B", "gene": "X", "label": "X"}])
    store.commit()
    report = pdb.overlap_report(store, [("S", "A"), ("S", "B")])
    assert report["pairs"][0].shared == 1
    assert report["redundancy_groups"] == []


def test_one_pathway_cannot_be_compared_with_itself(reactome):
    with pytest.raises(ValueError):
        pdb.overlap_report(reactome, [("Reactome", "R-HSA-69563")])


def test_a_pathway_that_is_not_loaded_is_named_in_the_error(reactome):
    with pytest.raises(ValueError) as caught:
        pdb.overlap_report(reactome, [("Reactome", "R-HSA-69563"),
                                      ("Reactome", "R-HSA-999999")])
    assert "R-HSA-999999" in str(caught.value)


def test_the_report_states_its_method_and_limits(reactome):
    report = pdb.overlap_report(reactome, [("Reactome", "R-HSA-69563"),
                                           ("Reactome", "R-HSA-1640170")])
    assert "no statistical test" in report["method"]
    assert len(report["limitations"]) >= 3


def test_nothing_in_the_module_reports_a_p_value():
    """Membership lookup is not enrichment. If a p-value ever appears here it
    would be a number with no test behind it.

    Only names in the code are inspected. The module's own prose explains at
    length why enrichment is the wrong tool for a single gene, so scanning
    the whole file would fail on its own documentation.
    """
    names = set()
    with open(pdb.__file__, "rb") as handle:
        for token in tokenize.tokenize(handle.readline):
            if token.type == tokenize.NAME:
                names.add(token.string.lower())
    for banned in ("p_value", "pvalue", "fdr", "enrichment", "enrich"):
        assert banned not in names, \
            f"{banned} suggests a statistic this module does not compute"


# --------------------------------------------------------------------------
# GMT
# --------------------------------------------------------------------------

def test_gmt_import_reads_the_wikipathways_description(store):
    result = pdb.import_gmt(store, lines(WIKIPATHWAYS_GMT))
    assert result["pathways"] == 3
    assert result["rows_skipped"] == 1          # the member-less pathway
    record = store.pathway("WikiPathways", "WP254")
    assert record.name == "Apoptosis"
    assert record.species == "Homo sapiens"
    assert record.url == "https://www.wikipathways.org/pathways/WP254"
    assert record.size == 6


def test_gmt_membership_answers_a_gene_query(store):
    pdb.import_gmt(store, lines(WIKIPATHWAYS_GMT))
    hits = store.pathways_for_gene("TP53")
    assert {h.pid for h in hits} == {"WP254", "WP179", "WP707"}


def test_gene_symbols_match_whatever_the_case(store):
    pdb.import_gmt(store, lines(WIKIPATHWAYS_GMT))
    assert store.pathways_for_gene("tp53")
    assert store.pathways_for_gene("Tp53")


def test_the_databases_own_spelling_is_kept_for_display(store):
    pdb.import_gmt(store, lines(WIKIPATHWAYS_GMT))
    labels = store.gene_labels("WikiPathways", "WP254")
    assert labels["TP53"] == "TP53"


# --------------------------------------------------------------------------
# GAF and OBO
# --------------------------------------------------------------------------

def test_gaf_import_keeps_biological_process_only(store):
    parsed = pdb.parse_obo(lines(OBO))
    result = pdb.import_gaf(store, lines(GAF), obo_names=parsed["names"])
    # GO:0003677 is a molecular function and must not be loaded.
    assert store.pathway("GO", "GO:0003677") is None
    assert store.pathway("GO", "GO:0006915") is not None
    assert result["pathways"] == 2


def test_a_not_qualified_annotation_never_becomes_membership(store):
    result = pdb.import_gaf(store, lines(GAF))
    assert result["dropped_negative"] == 1
    assert store.pathway("GO", "GO:0007049") is None


def test_machine_transferred_evidence_is_excluded_by_default(store):
    result = pdb.import_gaf(store, lines(GAF))
    assert result["dropped_weak_evidence"] == 1
    assert store.pathway("GO", "GO:0008219") is None


def test_machine_transferred_evidence_can_be_asked_for(store):
    pdb.import_gaf(store, lines(GAF), include_weak_evidence=True)
    assert store.pathway("GO", "GO:0008219") is not None


def test_gaf_taxon_filter_separates_the_mouse_annotation(store):
    pdb.import_gaf(store, lines(GAF), taxon_filter="taxon:9606")
    assert not store.pathways_for_gene("Tp53", sources=["GO"]) or \
        all(h.species == "taxon:9606"
            for h in store.pathways_for_gene("TP53", sources=["GO"]))


def test_go_terms_get_their_names_from_the_ontology(store):
    parsed = pdb.parse_obo(lines(OBO))
    pdb.import_gaf(store, lines(GAF), obo_names=parsed["names"])
    assert store.pathway("GO", "GO:0006915").name == "apoptotic process"


def test_obo_parsing_reads_names_is_a_and_part_of():
    parsed = pdb.parse_obo(lines(OBO))
    assert parsed["names"]["GO:0012501"] == "programmed cell death"
    assert ("GO:0012501", "GO:0006915") in parsed["relations"]   # is_a
    assert ("GO:0006915", "GO:0006977") in parsed["relations"]   # part_of


def test_obsolete_go_terms_are_skipped():
    parsed = pdb.parse_obo(lines(OBO))
    assert "GO:0000000" not in parsed["names"]
    assert all(child != "GO:0000000" for _, child in parsed["relations"])


def test_go_hierarchy_supports_the_ancestor_walk(store):
    parsed = pdb.parse_obo(lines(OBO))
    pdb.import_obo_relations(store, parsed)
    assert store.ancestors("GO", "GO:0006915") == {"GO:0012501", "GO:0008150"}


# --------------------------------------------------------------------------
# bookkeeping
# --------------------------------------------------------------------------

def test_a_source_records_what_was_loaded_and_under_what_licence(reactome):
    entry = {s["name"]: s for s in reactome.sources()}["Reactome"]
    assert entry["n_pathways"] >= 4
    assert entry["n_links"] >= 10
    assert "Creative Commons" in entry["licence"]
    assert entry["retrieved_utc"].endswith("Z")


def test_dropping_a_source_leaves_nothing_behind(reactome):
    reactome.drop_source("Reactome")
    assert reactome.is_empty()
    assert reactome.sources() == []
    assert reactome.pathways_for_gene("7157") == []


def test_re_importing_does_not_duplicate_memberships(store):
    for _ in range(2):
        pdb.import_gmt(store, lines(WIKIPATHWAYS_GMT))
    assert store.pathway("WikiPathways", "WP254").size == 6


def test_two_sources_coexist_and_can_be_filtered_apart(store):
    pdb.import_gmt(store, lines(WIKIPATHWAYS_GMT))
    pdb.import_reactome_mapping(store, lines(REACTOME_MAPPING),
                                id_type="NCBI Gene ID")
    assert {h.source for h in store.pathways_for_gene("TP53")} == {"WikiPathways"}
    assert {h.source for h in store.pathways_for_gene("7157")} == {"Reactome"}
    only_wp = store.pathways_for_gene("TP53", sources=["WikiPathways"])
    assert only_wp and all(h.source == "WikiPathways" for h in only_wp)


def test_kegg_is_never_written_into_the_store():
    """KEGG's licence forbids holding its content, so no importer may exist."""
    source = open(pdb.__file__, encoding="utf-8").read()
    assert "import_kegg" not in source
    plan_source = open(pdl.__file__, encoding="utf-8").read()
    assert "rest.kegg.jp" not in plan_source
    assert "kegg" not in {name.lower() for name in pdb.LICENCES}


# --------------------------------------------------------------------------
# downloads
# --------------------------------------------------------------------------

LISTING = """<html><body>
<a href="wikipathways-20261010-gmt-Homo_sapiens.gmt">old human</a>
<a href="wikipathways-20261110-gmt-Homo_sapiens.gmt">human</a>
<a href="wikipathways-20261110-gmt-Mus_musculus.gmt">mouse</a>
<a href="wikipathways-20261110-gmt-Danio_rerio.gmt">zebrafish</a>
</body></html>"""


def test_the_current_wikipathways_files_are_read_from_the_listing():
    names = pdl.wikipathways_gmt_names(LISTING)
    assert names == ["wikipathways-20261110-gmt-Danio_rerio.gmt",
                     "wikipathways-20261110-gmt-Homo_sapiens.gmt",
                     "wikipathways-20261110-gmt-Mus_musculus.gmt"]
    assert pdl.wikipathways_release(names) == "20261110"


def test_an_unrecognisable_listing_is_an_error_not_a_guessed_filename():
    with pytest.raises(pdl.DownloadError) as caught:
        pdl.wikipathways_gmt_names("<html>nothing here</html>")
    assert "may have changed" in str(caught.value)


def test_gaf_names_come_from_the_listing():
    listing = '<a href="goa_human.gaf.gz">x</a> <a href="HUMAN-uniprot.gaf.gz">y</a>'
    assert pdl.go_gaf_names(listing) == ["HUMAN-uniprot.gaf.gz",
                                         "goa_human.gaf.gz"]


def test_the_reactome_plan_covers_names_hierarchy_and_membership():
    kinds = {item["kind"] for item in pdl.reactome_plan()}
    assert kinds == {"pathways", "relations", "mapping"}
    assert all(item["url"].startswith("https://reactome.org/download/current/")
               for item in pdl.reactome_plan())


def test_gzipped_and_plain_files_both_open(tmp_path):
    plain = tmp_path / "a.gaf"
    plain.write_text("hello\n", encoding="utf-8")
    zipped = tmp_path / "b.gaf.gz"
    with gzip.open(zipped, "wt", encoding="utf-8") as handle:
        handle.write("hello\n")
    for path in (plain, zipped):
        with pdl.open_maybe_gzip(str(path)) as handle:
            assert handle.read() == "hello\n"


def test_a_gzipped_file_served_undecompressed_still_opens(tmp_path):
    """Named .gz but holding plain text -- the magic number decides, not the
    extension, because a proxy that decompresses on the fly keeps the name."""
    path = tmp_path / "c.gaf.gz"
    path.write_text("plain text\n", encoding="utf-8")
    with pdl.open_maybe_gzip(str(path)) as handle:
        assert handle.read() == "plain text\n"


def test_byte_counts_are_shown_in_units_a_person_reads():
    assert pdl.human_bytes(512) == "512 B"
    assert pdl.human_bytes(1536) == "1.5 KB"
    assert pdl.human_bytes(5 * 1024 ** 3) == "5.0 GB"
    assert pdl.human_bytes(None) == "unknown size"


def test_no_download_entry_claims_a_file_size():
    """A hard-coded size goes stale every release; the server is asked instead."""
    for item in pdl.reactome_plan():
        assert not any(key in item for key in ("size", "bytes", "mb"))


class _Response:
    def __init__(self, blocks, headers=None, status=200):
        self.blocks = blocks
        self.headers = headers or {}
        self.status_code = status

    def raise_for_status(self):
        pass

    def iter_content(self, chunk_size=None):
        return iter(self.blocks)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _Session:
    def __init__(self, response):
        self.response = response
        self.headers = {}

    def get(self, url, **kw):
        return self.response


def test_a_download_reports_progress_and_renames_into_place(tmp_path):
    seen = []
    target = tmp_path / "out.txt"
    session = _Session(_Response([b"abc", b"de"], {"Content-Length": "5"}))
    result = pdl.download("https://example.org/f", str(target), session=session,
                          progress=lambda done, total: seen.append((done, total)))
    assert target.read_bytes() == b"abcde"
    assert result["bytes"] == 5
    assert seen[0] == (0, 5) and seen[-1] == (5, 5)
    assert not (tmp_path / "out.txt.part").exists()


def test_an_empty_download_is_refused_and_leaves_no_part_file(tmp_path):
    target = tmp_path / "empty.txt"
    session = _Session(_Response([]))
    with pytest.raises(pdl.DownloadError) as caught:
        pdl.download("https://example.org/f", str(target), session=session)
    assert "empty" in str(caught.value)
    assert not target.exists()
    assert not (tmp_path / "empty.txt.part").exists()


def test_free_space_is_a_number_for_a_real_folder(tmp_path):
    assert pdl.free_space(str(tmp_path)) > 0
    assert pdl.free_space(str(tmp_path / "nope" / "deeper")) > 0


# --------------------------------------------------------------------------
# a realistic end-to-end pass
# --------------------------------------------------------------------------

def test_reactome_and_wikipathways_together_answer_one_gene(tmp_path):
    with pdb.PathwayStore(str(tmp_path / "both.sqlite")) as store:
        pdb.import_reactome_pathways(store, lines(REACTOME_PATHWAYS))
        pdb.import_reactome_relations(store, lines(REACTOME_RELATIONS))
        pdb.import_reactome_mapping(store, lines(REACTOME_MAPPING),
                                    id_type="NCBI Gene ID")
        store.record_source("Reactome", version="test")
        pdb.import_gmt(store, lines(WIKIPATHWAYS_GMT))
        store.record_source("WikiPathways", version="20261110")

        # The Reactome mapping is keyed on NCBI gene ids, WikiPathways on
        # symbols, so the same gene is two queries -- which is exactly the
        # identifier limitation the report has to state.
        by_id = store.pathways_for_gene("7157", species="Homo sapiens")
        by_symbol = store.pathways_for_gene("TP53")
        assert len(by_id) == 3 and len(by_symbol) == 3

        report = pdb.overlap_report(store, [("WikiPathways", "WP254"),
                                            ("WikiPathways", "WP179"),
                                            ("WikiPathways", "WP707")])
        assert report["in_every_selected_pathway"] == ["TP53"]
        assert report["double_counted"] > 0
        assert any("identifier" in limit for limit in report["limitations"])
        assert {s["name"] for s in store.sources()} == {"Reactome",
                                                        "WikiPathways"}


def test_the_default_go_annotation_file_is_the_one_the_consortium_lists():
    """The Gene Ontology's download table lists HUMAN-uniprot.gaf.gz for
    human and no MOD-centric file. A stale default would 404 on first use."""
    import inspect
    signature = inspect.signature(pdl.go_plan)
    assert signature.parameters["gaf_name"].default == "HUMAN-uniprot.gaf.gz"


def test_a_stale_gaf_name_names_the_human_files_that_do_exist(monkeypatch):
    listing = ('<a href="HUMAN-uniprot.gaf.gz">a</a>'
               '<a href="MOUSE-uniprot.gaf.gz">b</a>')
    monkeypatch.setattr(pdl, "fetch_text", lambda *a, **k: listing)
    with pytest.raises(pdl.DownloadError) as caught:
        pdl.go_plan("goa_human.gaf.gz")
    message = str(caught.value)
    assert "HUMAN-uniprot.gaf.gz" in message
    assert "MOUSE" not in message.split("All files:")[0]
