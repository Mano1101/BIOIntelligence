"""The gene-to-pathway panel, driven the way a user drives it.

The panel runs its lookups on the thread pool, so these tests call the work
directly where a click would queue it: what is being checked is that the
panel builds, fills its table from a real store, and turns an overlap report
into text that names the reason for every pair.
"""
import os

import pytest

from biointel import core_pathway_db as pdb
from test_pathway_db import (
    REACTOME_MAPPING, REACTOME_PATHWAYS, REACTOME_RELATIONS,
    WIKIPATHWAYS_GMT, lines)


@pytest.fixture
def store_path(tmp_path):
    path = str(tmp_path / "panel.sqlite")
    with pdb.PathwayStore(path) as store:
        pdb.import_reactome_pathways(store, lines(REACTOME_PATHWAYS))
        pdb.import_reactome_relations(store, lines(REACTOME_RELATIONS))
        pdb.import_reactome_mapping(store, lines(REACTOME_MAPPING),
                                    id_type="NCBI Gene ID")
        store.record_source("Reactome", version="test")
        pdb.import_gmt(store, lines(WIKIPATHWAYS_GMT))
        store.record_source("WikiPathways", version="20261110")
    return path


@pytest.fixture
def panel(qapp, store_path):
    from biointel.mod_pathway_lookup import GeneToPathwayTab
    widget = GeneToPathwayTab(shell=None, store_path=store_path)
    yield widget
    if widget.store is not None:
        widget.store.close()
    widget.deleteLater()


def _look_up(panel, gene):
    """Run exactly what the Find button queues, on this thread."""
    from biointel.mod_pathway_lookup import run_lookup, _taxon_for

    panel.gene.setText(gene)
    species = panel.species.currentData() or ""
    result = run_lookup(
        panel.store_path, panel.ids_path, gene, species=species,
        sources=[n for n, b in panel.source_boxes.items() if b.isChecked()],
        min_size=panel.min_size.value(), max_size=panel.max_size.value(),
        taxon=_taxon_for(species), use_kegg=False)
    panel._show_hits(result)
    return result["local"]


def test_the_panel_opens_and_reports_what_is_loaded(panel):
    text = panel.status.toPlainText()
    assert "Reactome" in text and "WikiPathways" in text
    assert "pathways" in text
    assert "KEGG is never stored here" in text


def test_the_species_menu_offers_what_the_databases_recorded(panel):
    options = [panel.species.itemText(i) for i in range(panel.species.count())]
    assert options[0] == "any species"
    assert "Homo sapiens" in options


def test_a_database_that_is_not_loaded_cannot_be_ticked(qapp, tmp_path):
    from biointel.mod_pathway_lookup import GeneToPathwayTab
    empty = GeneToPathwayTab(shell=None, store_path=str(tmp_path / "e.sqlite"))
    try:
        assert "No pathway database is loaded yet" in empty.status.toPlainText()
        for box in empty.source_boxes.values():
            assert not box.isEnabled() and not box.isChecked()
    finally:
        if empty.store is not None:
            empty.store.close()
        empty.deleteLater()


def test_looking_a_gene_up_fills_the_table(panel):
    hits = _look_up(panel, "TP53")
    assert panel.table.rowCount() == len(hits) == 3
    names = {panel.table.item(r, 2).text() for r in range(3)}
    assert names == {"Apoptosis", "Cell cycle", "DNA damage response"}
    assert {panel.table.item(r, 1).text() for r in range(3)} == {"WikiPathways"}


def test_every_row_can_be_ticked_for_comparison(panel):
    _look_up(panel, "TP53")
    panel._set_all(True)
    assert len(panel.ticked()) == 3
    panel._set_all(False)
    assert panel.ticked() == []


def test_the_summary_explains_the_ordering(panel):
    _look_up(panel, "TP53")
    text = panel.summary.text()
    assert "TP53" in text and "3 pathways" in text
    assert "smallest first" in text


def test_a_miss_explains_the_identifier_problem_rather_than_guessing(panel):
    _look_up(panel, "NOT_A_GENE")
    assert panel.table.rowCount() == 0
    text = panel.summary.text()
    assert "NCBI gene ids and UniProt accessions" in text
    assert "No symbol is guessed at" in text


def test_the_detail_pane_shows_the_hierarchy_route(panel, store_path):
    panel.source_boxes["WikiPathways"].setChecked(False)
    _look_up(panel, "7157")
    record = {h.pid: h for h in panel.hits}["R-HSA-69563"]
    html = panel._detail_html(record)
    assert "p53-Dependent G1 DNA Damage Response" in html
    assert "Where it sits" in html
    assert "Cell Cycle" in html
    assert "Membership is curation" in html


def test_comparing_fewer_than_two_pathways_is_refused(panel, monkeypatch):
    asked = []
    monkeypatch.setattr(
        "biointel.mod_pathway_lookup.QMessageBox.information",
        lambda *a, **k: asked.append(a[-1]))
    _look_up(panel, "TP53")
    panel.compare()
    assert asked and "at least two" in asked[0]


def test_the_overlap_view_names_the_reason_for_each_pair(panel):
    _look_up(panel, "TP53")
    with pdb.PathwayStore(panel.store_path) as store:
        report = pdb.overlap_report(store, [("WikiPathways", "WP254"),
                                            ("WikiPathways", "WP179"),
                                            ("WikiPathways", "WP707")])
    panel._show_overlap(report)
    text = panel.overlap_view.toPlainText()
    assert "counted more than once" in text
    assert "In every pathway you ticked:" in text and "TP53" in text
    assert "Limitations" in text
    assert panel.overlap_table.rowCount() == len(report["pairs"])
    reasons = {panel.overlap_table.item(r, 7).text()
               for r in range(panel.overlap_table.rowCount())}
    assert reasons and reasons <= {"hierarchy", "cross-database", "crosstalk"}


def test_a_nested_pick_is_called_out_in_the_overlap_view(panel):
    panel.source_boxes["WikiPathways"].setChecked(False)
    _look_up(panel, "7157")
    with pdb.PathwayStore(panel.store_path) as store:
        report = pdb.overlap_report(store, [("Reactome", "R-HSA-69563"),
                                            ("Reactome", "R-HSA-1640170")])
    panel._show_overlap(report)
    text = panel.overlap_view.toPlainText()
    assert "Picks that say the same thing" in text
    assert "Cell Cycle" in text
    assert "no independent evidence" in text


def test_the_panel_never_offers_a_p_value(panel):
    _look_up(panel, "TP53")
    for widget in (panel.summary, ):
        assert "p-value" not in widget.text() or "not an enrichment" in widget.text()
    headers = [panel.overlap_table.horizontalHeaderItem(c).text().lower()
               for c in range(panel.overlap_table.columnCount())]
    assert not any(h in {"p", "p value", "fdr", "q"} for h in headers)


def test_the_how_to_read_tab_explains_containment_against_jaccard(panel):
    from biointel.mod_pathway_lookup import _HOW_TO_READ
    assert "Jaccard" in _HOW_TO_READ
    assert "Containment" in _HOW_TO_READ
    assert "Pathway Solutions" in _HOW_TO_READ


def test_exporting_writes_the_columns_a_spreadsheet_needs(panel, tmp_path,
                                                          monkeypatch):
    _look_up(panel, "TP53")
    target = tmp_path / "out.csv"
    monkeypatch.setattr(
        "biointel.mod_pathway_lookup.QFileDialog.getSaveFileName",
        lambda *a, **k: (str(target), "CSV (*.csv)"))
    panel.export_hits()
    rows = target.read_text(encoding="utf-8").splitlines()
    assert rows[0].split(",")[:4] == ["source", "id", "pathway",
                                      "genes_in_pathway"]
    assert len(rows) == 4


def test_the_pathways_module_puts_the_lookup_first(qapp, monkeypatch):
    """The membership question is the commoner one, so it is the tab a user
    lands on."""
    from biointel.mod_pathway import PathwayPanel
    panel = PathwayPanel(shell=None)
    try:
        assert panel.mode_tabs.tabText(0).startswith("Gene → pathways")
        assert "enrichment" in panel.mode_tabs.tabText(1)
        assert panel.mode_tabs.currentIndex() == 0
    finally:
        if panel.lookup.store is not None:
            panel.lookup.store.close()
        panel.deleteLater()


def test_the_enrichment_tab_points_single_gene_users_next_door(qapp):
    from biointel.mod_pathway import PathwayPanel
    panel = PathwayPanel(shell=None)
    try:
        hints = [w.text() for w in panel.findChildren(type(panel.count_label))
                 if "single" in w.text()]
        assert hints and "Gene → pathways tab" in hints[0]
    finally:
        if panel.lookup.store is not None:
            panel.lookup.store.close()
        panel.deleteLater()


# --------------------------------------------------------------------------
# the translation that lets a typed symbol reach Reactome
# --------------------------------------------------------------------------

@pytest.fixture
def panel_with_ids(qapp, store_path, tmp_path):
    """A panel whose NCBI gene table is loaded, as it is after a download."""
    from biointel import core_gene_ids as gene_ids
    from biointel.mod_pathway_lookup import GeneToPathwayTab
    from test_gene_ids import GENE_INFO

    folder = os.path.dirname(store_path)
    with gene_ids.IdentifierIndex(
            os.path.join(folder, "gene_identifiers.sqlite")) as index:
        index.load_gene_info(GENE_INFO.splitlines(), taxon=9606,
                             file_name="Homo_sapiens.gene_info.gz")
    widget = GeneToPathwayTab(shell=None, store_path=store_path)
    yield widget
    if widget.store is not None:
        widget.store.close()
    widget.deleteLater()


def _pick_species(panel, name):
    index = panel.species.findText(name)
    assert index >= 0, f"{name} is not in the species menu"
    panel.species.setCurrentIndex(index)


def test_a_typed_symbol_reaches_the_id_keyed_database(panel_with_ids):
    """Reactome's mapping is keyed on 7157. Typing TP53 must still find it,
    and must find it through NCBI's own table rather than a guess."""
    panel_with_ids.source_boxes["WikiPathways"].setChecked(False)
    _pick_species(panel_with_ids, "Homo sapiens")
    hits = _look_up(panel_with_ids, "TP53")
    assert {h.pid for h in hits} == {"R-HSA-69563", "R-HSA-69481",
                                     "R-HSA-1640170"}
    assert all(h.source == "Reactome" for h in hits)


def test_both_databases_answer_one_typed_symbol(panel_with_ids):
    _pick_species(panel_with_ids, "Homo sapiens")
    hits = _look_up(panel_with_ids, "TP53")
    assert {h.source for h in hits} == {"Reactome", "WikiPathways"}
    assert len(hits) == 6


def test_any_species_really_does_mean_any(panel_with_ids):
    """The default filter is deliberately not human-only, so the mouse
    Reactome entry for the same gene id shows up and is visibly mouse."""
    panel_with_ids.source_boxes["WikiPathways"].setChecked(False)
    hits = _look_up(panel_with_ids, "TP53")
    assert "R-MMU-69563" in {h.pid for h in hits}
    mouse = [h for h in hits if h.pid == "R-MMU-69563"][0]
    assert mouse.species == "Mus musculus"


def test_the_same_pathway_is_not_listed_twice_for_two_identifiers(panel_with_ids):
    hits = _look_up(panel_with_ids, "TP53")
    keys = [(h.source, h.pid) for h in hits]
    assert len(keys) == len(set(keys))


def test_the_summary_says_which_identifiers_were_searched(panel_with_ids):
    _look_up(panel_with_ids, "TP53")
    text = panel_with_ids.summary.text()
    assert "official symbol for gene 7157" in text
    assert "Searched as TP53, 7157, P04637" in text


def test_an_ambiguous_alias_is_flagged_in_red_above_the_results(panel_with_ids):
    """PAP names two different genes. The results must carry the warning, not
    look like a settled answer."""
    _look_up(panel_with_ids, "PAP")
    text = panel_with_ids.summary.text()
    assert "2 different genes" in text
    assert "the pathways differ" in text
    assert "color:#b00" in text


def test_the_status_panel_reports_the_gene_table(panel_with_ids):
    text = panel_with_ids.status.toPlainText()
    assert "NCBI gene table" in text
    assert "6 genes" in text


def test_without_the_gene_table_the_panel_says_what_is_missing(panel):
    text = panel.status.toPlainText()
    assert "NCBI gene table is not downloaded" in text
    assert "only reach WikiPathways and GO" in text


def test_without_the_gene_table_a_symbol_still_finds_the_symbol_keyed_source(panel):
    hits = _look_up(panel, "TP53")
    assert {h.source for h in hits} == {"WikiPathways"}


# --------------------------------------------------------------------------
# the database manager's offline paths
# --------------------------------------------------------------------------

@pytest.fixture
def manager(qapp, store_path):
    from biointel.mod_pathway_lookup import DatabaseManagerDialog
    dialog = DatabaseManagerDialog(parent=None, store_path=store_path)
    yield dialog
    dialog.deleteLater()


def test_the_manager_offers_a_route_that_needs_no_internet(manager):
    assert manager.btn_folder.isEnabled()
    assert "recognised by what is inside it" in manager.btn_folder.toolTip()
    assert "Nothing is fetched" in manager.btn_folder.toolTip()


def test_the_manager_offers_saving_and_restoring_a_copy(manager):
    assert manager.btn_save.isEnabled() and manager.btn_load.isEnabled()
    assert "any time, with no internet" in manager.btn_save.toolTip()


def test_a_folder_with_nothing_usable_is_refused_before_any_work(
        manager, tmp_path, monkeypatch):
    empty = tmp_path / "empty_folder"
    empty.mkdir()
    (empty / "notes.txt").write_text("hello\n", encoding="utf-8")
    said = []
    monkeypatch.setattr(
        "biointel.mod_pathway_lookup.QFileDialog.getExistingDirectory",
        lambda *a, **k: str(empty))
    monkeypatch.setattr(
        "biointel.mod_pathway_lookup.QMessageBox.information",
        lambda *a, **k: said.append(a[-1]))
    manager.import_folder()
    assert said and "was recognised as pathway data" in said[0]
    assert "any name, plain or gzipped" in said[0]


def test_restoring_something_that_is_not_a_pack_warns(manager, tmp_path,
                                                      monkeypatch):
    bogus = tmp_path / "holiday.zip"
    bogus.write_text("not a zip at all", encoding="utf-8")
    warned = []
    monkeypatch.setattr(
        "biointel.mod_pathway_lookup.QFileDialog.getOpenFileName",
        lambda *a, **k: (str(bogus), ""))
    monkeypatch.setattr(
        "biointel.mod_pathway_lookup.QMessageBox.warning",
        lambda *a, **k: warned.append(a[-1]))
    manager.load_pack()
    assert warned


def test_a_pack_is_described_before_the_user_commits_to_restoring(
        manager, tmp_path, monkeypatch):
    from biointel import core_pathway_pack as pack
    target = tmp_path / "p.zip"
    pack.export_pack(str(target), manager.store_path)
    shown = []
    monkeypatch.setattr(
        "biointel.mod_pathway_lookup.QFileDialog.getOpenFileName",
        lambda *a, **k: (str(target), ""))

    def fake_question(parent, title, text, *a, **k):
        shown.append(text)
        from PySide6.QtWidgets import QMessageBox
        return QMessageBox.No

    monkeypatch.setattr(
        "biointel.mod_pathway_lookup.QMessageBox.question", fake_question)
    manager.load_pack()
    assert shown
    assert "Reactome" in shown[0] and "WikiPathways" in shown[0]
    assert "replaces the databases currently loaded" in shown[0]


def test_the_round_trip_restores_onto_a_panel_that_had_nothing(
        qapp, store_path, tmp_path):
    """The whole point: build once, keep the file, use it anywhere."""
    from biointel import core_pathway_pack as pack
    from biointel.mod_pathway_lookup import GeneToPathwayTab

    target = str(tmp_path / "carry.zip")
    pack.export_pack(target, store_path)

    fresh = tmp_path / "another_pc"
    fresh.mkdir()
    empty = GeneToPathwayTab(shell=None,
                             store_path=str(fresh / "pathways.sqlite"))
    try:
        assert "No pathway database is loaded yet" in empty.status.toPlainText()
        # As manage() does: the tab lets go of the file first, because
        # Windows cannot replace a database that is still open.
        empty.store.close()
        empty.store = None
        pack.import_pack(target, empty.store_path, empty.ids_path)
        empty._open_store()
        text = empty.status.toPlainText()
        assert "Reactome" in text and "WikiPathways" in text
        hits = _look_up(empty, "TP53")
        assert hits
    finally:
        if empty.store is not None:
            empty.store.close()
        empty.deleteLater()


def test_a_newly_arrived_database_is_ticked_so_the_search_can_see_it(
        qapp, store_path, tmp_path):
    """A restored pack that leaves every box unticked looks identical to a
    failed restore: the user searches and gets nothing."""
    from biointel import core_pathway_pack as pack
    from biointel.mod_pathway_lookup import GeneToPathwayTab

    target = str(tmp_path / "carry2.zip")
    pack.export_pack(target, store_path)
    fresh = tmp_path / "pc2"
    fresh.mkdir()
    panel = GeneToPathwayTab(shell=None,
                             store_path=str(fresh / "pathways.sqlite"))
    try:
        assert not any(b.isChecked() for b in panel.source_boxes.values())
        # As manage() does: the tab lets go of the file first, because
        # Windows cannot replace a database that is still open.
        panel.store.close()
        panel.store = None
        pack.import_pack(target, panel.store_path, panel.ids_path)
        panel._open_store()
        assert panel.source_boxes["Reactome"].isChecked()
        assert panel.source_boxes["WikiPathways"].isChecked()
        assert not panel.source_boxes["GO"].isChecked(), \
            "a database that is still absent must stay unticked"
    finally:
        if panel.store is not None:
            panel.store.close()
        panel.deleteLater()
