"""Live Cell View: the allowlist, the placement, the evidence, the routes.

Three properties matter more than the features. A pasted link must never be
followed to a host that is not on the list. A location this build does not
recognise must be reported, not placed somewhere approximate. And a predicted
location must never read as an experimental one.
"""
import json
from pathlib import Path

import pytest

from biointel import core_cell_locations as locations
from biointel import core_cell_protein as cell_protein
from biointel import core_db_links as links
from biointel import core_particle_route as routes

FIXTURE = Path(__file__).resolve().parent / "data" / "cellview" / "uniprot_P00533.json"


@pytest.fixture(scope="module")
def entry():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


# --------------------------------------------------------- the allowlist

@pytest.mark.parametrize("url,source,identifier", [
    ("https://www.uniprot.org/uniprotkb/P00533/entry", "uniprot", "P00533"),
    ("https://rest.uniprot.org/uniprotkb/P00533.json", "uniprot", "P00533"),
    ("https://alphafold.ebi.ac.uk/entry/P00533", "alphafold", "P00533"),
    ("https://www.rcsb.org/structure/1M17", "pdb", "1M17"),
    ("https://reactome.org/content/detail/R-HSA-177929", "reactome", "R-HSA-177929"),
    ("https://reactome.org/PathwayBrowser/#/R-HSA-177929", "reactome", "R-HSA-177929"),
    ("https://www.ebi.ac.uk/QuickGO/term/GO:0005886", "go", "GO:0005886"),
    ("https://www.ensembl.org/Homo_sapiens/Gene/Summary?g=ENSG00000146648",
     "ensembl", "ENSG00000146648"),
    ("https://www.proteinatlas.org/ENSG00000146648-EGFR", "hpa", "ENSG00000146648"),
    ("https://platform.opentargets.org/target/ENSG00000146648",
     "opentargets", "ENSG00000146648"),
    ("https://pubmed.ncbi.nlm.nih.gov/12345678/", "pubmed", "12345678"),
    ("https://www.ebi.ac.uk/chembl/compound_report_card/CHEMBL941/",
     "chembl", "CHEMBL941"),
])
def test_a_supported_link_yields_its_identifier(url, source, identifier):
    reference = links.resolve_url(url)
    assert reference.source == source
    assert reference.identifier == identifier
    assert reference.api_url and reference.licence


def test_an_unknown_host_is_refused_and_not_fetched():
    """The security boundary: a link is checked, never followed blindly."""
    with pytest.raises(links.UnsupportedLink) as problem:
        links.resolve_url("https://evil.example.com/uniprotkb/P00533")
    message = str(problem.value)
    assert "not one of the databases" in message
    assert "UniProt" in message, "the message should name what is supported"


@pytest.mark.parametrize("bad", [
    "ftp://uniprot.org/P00533",
    "file:///etc/passwd",
    "javascript:alert(1)",
    "not a link at all",
    "",
])
def test_anything_that_is_not_an_http_database_link_is_refused(bad):
    with pytest.raises(links.UnsupportedLink):
        links.resolve_url(bad)


def test_a_supported_host_with_no_identifier_says_so():
    with pytest.raises(links.UnsupportedLink) as problem:
        links.resolve_url("https://www.uniprot.org/help/about")
    assert "names no identifier" in str(problem.value)


def test_a_bare_accession_offers_every_database_it_could_belong_to():
    """P00533 is a UniProt accession and an AlphaFold entry; both are offered
    rather than one being chosen silently."""
    found = links.resolve_identifier("P00533")
    assert [r.source for r in found][:2] == ["uniprot", "alphafold"]
    gene = links.resolve_identifier("ENSG00000146648")
    assert {"ensembl", "hpa", "opentargets"} <= {r.source for r in gene}


def test_a_gene_symbol_is_searched_not_fetched():
    reference = links.gene_symbol_query("EGFR")
    assert "gene_exact:EGFR" in reference.api_url
    assert "organism_id:9606" in reference.api_url
    assert "reviewed:true" in reference.api_url
    assert "not unique across organisms" in reference.note


def test_nonsense_is_not_turned_into_an_accession():
    with pytest.raises(links.UnsupportedLink):
        links.resolve_identifier("!!!")


def test_every_supported_source_is_described_for_the_interface():
    rows = links.supported()
    assert len(rows) == len(links.SOURCES)
    for row in rows:
        assert row["hosts"] and row["licence"]


# ------------------------------------------------- compartments and evidence

@pytest.mark.parametrize("stated,site,go_id", [
    ("Cell membrane", "Plasma membrane", "GO:0005886"),
    ("Cell membrane; Single-pass type I membrane protein", "Plasma membrane",
     "GO:0005886"),
    ("Mitochondrion inner membrane", "Mitochondrial inner membrane", "GO:0005743"),
    ("Mitochondrion", "Mitochondrion", "GO:0005739"),
    ("trans-Golgi network", "trans-Golgi network", "GO:0005802"),
    ("Nuclear pore complex", "Nuclear pore complex", "GO:0005643"),
    ("Membrane raft", "Lipid raft", "GO:0045121"),
    ("Nucleolus", "Nucleolus", "GO:0005730"),
    ("Secreted", "Extracellular matrix", "GO:0031012"),
])
def test_each_source_phrase_maps_to_one_go_identified_site(stated, site, go_id):
    found = locations.match_location(stated)
    assert found is not None, stated
    assert found.name == site
    assert found.go_id == go_id


def test_the_most_specific_site_wins():
    """"Mitochondrion inner membrane" must not collapse to "Mitochondrion":
    the specific part is the part that matters."""
    assert locations.match_location("Mitochondrion inner membrane").go_id \
        == "GO:0005743"
    assert locations.match_location("Mitochondrion").go_id == "GO:0005739"


def test_an_unrecognised_location_returns_nothing_rather_than_a_guess():
    assert locations.match_location("Flagellar pocket") is None
    assert locations.match_location("") is None
    assert locations.match_location("a place that does not exist") is None


def test_every_site_carries_a_go_identifier_and_a_layer():
    for site in locations.SITES:
        assert site.go_id.startswith("GO:") and len(site.go_id) == 10, site.name
        assert site.layer in locations.LAYERS, site.name
    assert len({s.go_id for s in locations.SITES}) > 30


@pytest.mark.parametrize("codes,kind,predicted", [
    (["ECO:0000269"], "experimental", False),
    (["ECO:0000314"], "experimental", False),
    (["ECO:0000250"], "curated", True),
    (["ECO:0000256"], "ml-predicted", True),
    (["ECO:0000256", "ECO:0000269"], "experimental", False),
    ([], "unstated", True),
    (["ECO:9999999"], "unknown", True),
])
def test_evidence_codes_are_classified_as_the_ontology_has_them(codes, kind,
                                                                predicted):
    found = locations.classify_evidence(codes)
    assert found["kind"] == kind
    assert found["predicted"] is predicted


def test_an_unknown_evidence_code_is_not_promoted_to_experimental():
    """Guessing would either promote a prediction or demote a measurement."""
    found = locations.classify_evidence(["ECO:0000000"])
    assert found["kind"] == "unknown"
    assert found["predicted"] is True


# --------------------------------------------------------- the placement

def test_the_fixture_places_the_protein_where_uniprot_says(entry):
    placed, unmatched = cell_protein.parse_uniprot_locations(entry)
    sites = {p.site.name for p in placed}
    assert {"Plasma membrane", "Endoplasmic reticulum", "Golgi apparatus",
            "Nuclear envelope", "Late endosome"} <= sites
    assert len(placed) == 6


def test_a_location_this_build_does_not_know_is_reported_not_dropped(entry):
    placed, unmatched = cell_protein.parse_uniprot_locations(entry)
    assert [u["stated_as"] for u in unmatched] == ["Flagellar pocket"]
    assert "rather than placed" in unmatched[0]["why"]


def test_predicted_and_experimental_locations_stay_apart(entry):
    placed, _ = cell_protein.parse_uniprot_locations(entry)
    summary = locations.summarise(placed)
    assert summary["experimental_count"] == 3
    assert summary["predicted_count"] == 3
    experimental = {row["site"] for row in summary["placements"]
                    if not row["predicted"]}
    predicted = {row["site"] for row in summary["placements"]
                 if row["predicted"]}
    assert "Plasma membrane" in experimental
    assert "Extracellular matrix" in predicted
    assert not experimental & predicted


def test_placements_are_grouped_outside_in(entry):
    placed, _ = cell_protein.parse_uniprot_locations(entry)
    summary = locations.summarise(placed)
    order = [layer for layer in locations.LAYERS if layer in summary["by_layer"]]
    assert order == list(summary["by_layer"]), "layers must stay outside-in"


def test_topology_comes_from_the_features_not_from_the_location(entry):
    assert "transmembrane" in cell_protein._topology(entry)
    assert cell_protein._topology({"features": []}).startswith("soluble")
    assert "signal" in cell_protein._topology(
        {"features": [{"type": "Signal"}]})


def test_sources_that_disagree_are_both_reported():
    """Merging them would hide the question."""
    membrane = locations.match_location("Cell membrane")
    nucleus = locations.match_location("Nucleus")
    placements = [
        locations.Placement(membrane, "Cell membrane", "UniProt", "",
                            locations.classify_evidence(["ECO:0000269"])),
        locations.Placement(nucleus, "Nucleus", "Human Protein Atlas", "",
                            locations.classify_evidence(["ECO:0000269"])),
    ]
    rows = locations.disagreements(placements)
    assert len(rows) == 2
    reported = {row["source"]: row["sites_only_this_source_reports"]
                for row in rows}
    assert reported["UniProt"] == ["Plasma membrane"]
    assert reported["Human Protein Atlas"] == ["Nucleus"]


def test_one_source_alone_is_not_a_disagreement():
    site = locations.match_location("Nucleus")
    one = [locations.Placement(site, "Nucleus", "UniProt", "", {})]
    assert locations.disagreements(one) == []


def test_the_summary_refuses_to_claim_a_measurement(entry):
    placed, _ = cell_protein.parse_uniprot_locations(entry)
    text = locations.summarise(placed)["limitations"].lower()
    assert "not merged across sources" in text
    assert "not a measurement in the user's own cells" in text \
        or "a measurement in the user's own cells" in text


# ------------------------------------------------------ cache and offline

def test_offline_with_nothing_cached_says_so_rather_than_failing(monkeypatch,
                                                                tmp_path):
    monkeypatch.setenv("BIOINTELLIGENCE_DATA_DIR", str(tmp_path))
    answer = cell_protein.fetch_json(
        "https://rest.uniprot.org/uniprotkb/P99999.json", offline=True)
    assert answer["ok"] is False
    assert "not in the cache" in answer["error"]


def test_a_cached_answer_is_labelled_as_cached(monkeypatch, tmp_path, entry):
    monkeypatch.setenv("BIOINTELLIGENCE_DATA_DIR", str(tmp_path))
    url = "https://rest.uniprot.org/uniprotkb/P00533.json"
    cell_protein._cache_path(url).write_text(json.dumps({
        "ok": True, "url": url, "status": 200, "data": entry,
        "retrieved": "2026-11-20T10:00:00+00:00", "sha256": "fixture"}),
        encoding="utf-8")
    answer = cell_protein.fetch_json(url, offline=True)
    assert answer["from_cache"] is True
    assert "2026-11-20" in answer["note"]


def test_the_card_carries_its_source_date_and_hash(monkeypatch, tmp_path, entry):
    monkeypatch.setenv("BIOINTELLIGENCE_DATA_DIR", str(tmp_path))
    url = "https://rest.uniprot.org/uniprotkb/P00533.json"
    cell_protein._cache_path(url).write_text(json.dumps({
        "ok": True, "url": url, "status": 200, "data": entry,
        "retrieved": "2026-11-20T10:00:00+00:00", "sha256": "abc123"}),
        encoding="utf-8")
    card = cell_protein.locate("P00533", offline=True)
    assert card["ok"]
    assert card["accession"] == "P00533"
    assert card["reviewed"] is True
    assert card["licence"] and card["retrieved"] and card["api_url"]
    assert card["from_cache"] is True
    assert card["source_url"].startswith("https://www.uniprot.org/")
    assert any("AlphaFold" in link["what"] for link in card["links"])
    assert any("predicted, not experimental" in link["what"]
               for link in card["links"])


def test_an_unreviewed_entry_is_flagged_as_largely_automatic(monkeypatch,
                                                             tmp_path, entry):
    monkeypatch.setenv("BIOINTELLIGENCE_DATA_DIR", str(tmp_path))
    unreviewed = dict(entry, entryType="UniProtKB unreviewed (TrEMBL)")
    url = "https://rest.uniprot.org/uniprotkb/P00533.json"
    cell_protein._cache_path(url).write_text(json.dumps({
        "ok": True, "url": url, "status": 200, "data": unreviewed,
        "retrieved": "2026-11-20T10:00:00+00:00"}), encoding="utf-8")
    card = cell_protein.locate("P00533", offline=True)
    assert card["reviewed"] is False
    assert "read as predicted" in card["limitations"]


def test_a_link_to_the_wrong_database_is_explained(monkeypatch, tmp_path):
    monkeypatch.setenv("BIOINTELLIGENCE_DATA_DIR", str(tmp_path))
    card = cell_protein.locate("https://www.rcsb.org/structure/1M17",
                               offline=True)
    assert card["ok"] is False
    assert "UniProt" in card["error"]


# -------------------------------------------------------- the gene overlay

def _write_list(path, rows, header="gene"):
    path.write_text(header + "\n" + "\n".join(rows) + "\n", encoding="utf-8")
    return str(path)


def test_the_identifier_column_is_found_by_its_heading(tmp_path):
    path = _write_list(tmp_path / "hits.csv", ["EGFR", "TP53"], "gene_symbol")
    values, how = cell_protein._read_identifier_column(path)
    assert values == ["EGFR", "TP53"]
    assert "gene_symbol" in how


def test_without_a_heading_the_first_column_is_used_and_said_so(tmp_path):
    path = tmp_path / "plain.csv"
    path.write_text("EGFR,1.2\nTP53,0.4\n", encoding="utf-8")
    values, how = cell_protein._read_identifier_column(str(path))
    assert values == ["EGFR", "TP53"]
    assert "no heading named" in how


def test_duplicates_are_collapsed_and_blanks_skipped(tmp_path):
    path = _write_list(tmp_path / "dupes.csv", ["EGFR", "egfr", "", "TP53"])
    values, _ = cell_protein._read_identifier_column(path)
    assert values == ["EGFR", "TP53"]


def test_an_empty_table_is_refused(tmp_path):
    path = tmp_path / "empty.csv"
    path.write_text("", encoding="utf-8")
    with pytest.raises(ValueError):
        cell_protein._read_identifier_column(str(path))


def test_the_overlay_counts_placements_and_admits_it(monkeypatch, tmp_path,
                                                     entry):
    monkeypatch.setenv("BIOINTELLIGENCE_DATA_DIR", str(tmp_path))
    url = "https://rest.uniprot.org/uniprotkb/P00533.json"
    cell_protein._cache_path(url).write_text(json.dumps({
        "ok": True, "url": url, "status": 200, "data": entry,
        "retrieved": "2026-11-20T10:00:00+00:00"}), encoding="utf-8")
    path = _write_list(tmp_path / "de.csv", ["P00533", "P99999"], "accession")
    result = cell_protein.overlay_list(path, offline=True)
    assert result["placed"] == 1
    assert result["per_compartment"]["plasma_membrane"] == 1
    assert [row["identifier"] for row in result["not_found"]] == ["P99999"]
    text = result["limitations"].lower()
    assert "placements are counted, not proteins" in text
    assert "not an enrichment test" in text


# ----------------------------------------------------- the particle routes

def test_a_bacterium_at_a_macrophage_is_phagocytosed():
    report = routes.walk(routes.Particle(kind="bacterium", size_nm=2000,
                                         cell="macrophage"))
    assert [r["key"] for r in report["routes"]] == ["phagocytosis"]
    assert "professional phagocyte" in report["cell_note"]


def test_a_large_particle_at_a_non_phagocyte_says_not_to_assume_it():
    report = routes.walk(routes.Particle(kind="nanoparticle", size_nm=2000,
                                         cell="epithelial cell"))
    against = report["routes"][0]["arguments_against"]
    assert "non-phagocytic" in against or "not be assumed" in against
    assert "is not a professional phagocyte" in report["cell_note"]


def test_a_ligand_opens_the_receptor_route():
    with_ligand = routes.walk(routes.Particle(kind="nanoparticle", size_nm=60,
                                              coating="transferrin"))
    without = routes.walk(routes.Particle(kind="nanoparticle", size_nm=60))
    assert "clathrin" in [r["key"] for r in with_ligand["routes"]]
    assert "clathrin" not in [r["key"] for r in without["routes"]]
    assert "macropinocytosis" in [r["key"] for r in without["routes"]]


def test_a_small_molecule_does_not_get_endosomes():
    report = routes.walk(routes.Particle(kind="small molecule", size_nm=1))
    assert [r["key"] for r in report["routes"]] == ["direct"]
    names = {stage["name"] for stage in report["routes"][0]["stages"]}
    assert not any("endosome" in name.lower() for name in names)


def test_more_than_one_route_is_offered_because_a_cell_has_more_than_one():
    report = routes.walk(routes.Particle(kind="nanoparticle", size_nm=60,
                                         coating="antibody"))
    assert report["route_count"] >= 2


def test_an_empty_form_still_produces_a_walkthrough_and_names_the_gaps():
    report = routes.walk(routes.Particle())
    assert report["route_count"] >= 1
    assert set(report["unspecified"]) >= {"kind", "size_nm", "charge"}
    assert "unspecified" in report["limitations"]


def test_every_stage_names_proteins_a_compartment_and_its_doubts():
    report = routes.walk(routes.Particle(kind="nanoparticle", size_nm=60,
                                         coating="antibody"))
    for route in report["routes"]:
        assert route["stages"]
        for stage in route["stages"]:
            assert stage["proteins"], stage["name"]
            assert stage["compartment"], stage["name"]
            assert stage["conditions"] or stage["uncertainty"], stage["name"]


def test_endosomal_escape_is_marked_a_hypothesis():
    report = routes.walk(routes.Particle(kind="nanoparticle", size_nm=60,
                                         coating="antibody"))
    escape = [stage for route in report["routes"] for stage in route["stages"]
              if "escape" in stage["name"].lower()]
    assert escape
    assert "HYPOTHESIS" in escape[0]["uncertainty"]
    assert "contested" in escape[0]["uncertainty"]


def test_no_effect_is_among_the_possible_outcomes():
    report = routes.walk(routes.Particle(kind="nanoparticle", size_nm=60))
    outcomes = [stage for route in report["routes"] for stage in route["stages"]
                if stage["name"].startswith("Possible outcomes")]
    assert outcomes
    assert any("no detectable effect" in p for p in outcomes[0]["proteins"])


def test_the_walkthrough_never_claims_a_fate():
    report = routes.walk(routes.Particle(kind="nanoparticle", size_nm=60,
                                         coating="antibody"))
    assert "CONCEPTUAL ROUTE" in report["label"]
    assert "is a prediction for this particle" in report["label"]
    text = report["limitations"].lower()
    assert "not a model" in text
    assert "no toxicity, pathogenicity or therapeutic conclusion" in text


def test_the_corona_is_raised_for_a_synthetic_particle():
    report = routes.walk(routes.Particle(kind="nanoparticle", size_nm=60))
    first = report["routes"][0]["stages"][0]
    assert "corona" in first["uncertainty"].lower()
    assert any("corona" in protein for protein in first["proteins"])


def test_every_citation_key_a_stage_uses_has_a_full_citation():
    """A dangling key would print an empty source line, which looks like no
    source rather than a missing one."""
    for kind in routes.PARTICLE_KINDS:
        for size in (1, 60, 2000):
            report = routes.walk(routes.Particle(kind=kind, size_nm=size))
            for route in report["routes"]:
                for stage in route["stages"]:
                    for citation in stage["sources"]:
                        assert citation.strip()
    assert all(entry["citation"] and entry["doi"]
               for entry in routes.SOURCES.values())


# --------------------------------------------------------------- the GUI

@pytest.fixture
def panel(qapp):
    from biointel.mod_cell_viewer import CellViewerPanel
    return CellViewerPanel(None)


def test_the_tabs_are_inside_cell_viewer_not_a_new_page(panel):
    """The placement rule: this belongs in the module that already draws the
    cell, not in a module of its own."""
    labels = [panel.views.tabText(i) for i in range(panel.views.count())]
    assert "Find a protein" in labels
    assert "Particle scenario" in labels
    assert labels[0] == "2D", "the drawing stays the first thing you see"

    from biointel import shell as shell_module
    assert "Live Cell View" not in shell_module.NAV_ITEMS


def test_the_controls_are_connected(panel):
    for button in (panel.btn_protein_find, panel.btn_protein_overlay,
                   panel.btn_protein_export, panel.btn_protein_sources,
                   panel.btn_particle_run, panel.btn_particle_export):
        assert button.receivers("2clicked()") > 0, button.text()
    assert not panel.protein_query.text(), "there is no default query"


def test_the_canvas_can_light_up_several_compartments_at_once(panel):
    panel.canvas.set_highlights({"nucleus", "mitochondrion", "plasma_membrane"})
    assert panel.canvas.highlights == {"nucleus", "mitochondrion",
                                       "plasma_membrane"}
    panel.canvas.set_highlights(set())
    assert panel.canvas.highlights == set()


def test_a_lookup_fills_the_table_and_lights_the_cell(panel, entry,
                                                      monkeypatch, tmp_path):
    monkeypatch.setenv("BIOINTELLIGENCE_DATA_DIR", str(tmp_path))
    url = "https://rest.uniprot.org/uniprotkb/P00533.json"
    cell_protein._cache_path(url).write_text(json.dumps({
        "ok": True, "url": url, "status": 200, "data": entry,
        "retrieved": "2026-11-20T10:00:00+00:00"}), encoding="utf-8")
    panel._protein_found(cell_protein.locate("P00533", offline=True))
    assert panel.protein_table.rowCount() == 6
    badges = {panel.protein_table.item(row, 4).text()
              for row in range(panel.protein_table.rowCount())}
    assert badges == {"evidence", "PREDICTED"}
    assert "plasma_membrane" in panel.canvas.highlights
    assert "nuclear_envelope" in panel.canvas.highlights
    assert "reviewed" in panel.protein_status.text()


def test_a_failed_lookup_does_not_read_as_an_absence_of_locations(panel):
    panel._protein_found({"ok": False, "query": "ZZZZZZ",
                          "error": "nothing came back",
                          "method": "m", "limitations": "l"})
    assert panel.protein_table.rowCount() == 0
    assert panel.canvas.highlights == set()
    assert "not evidence the protein has no recorded location" \
        in panel.protein_status.text()


def test_an_empty_query_is_refused_with_a_reason(panel, monkeypatch):
    shown = {}
    from PySide6.QtWidgets import QMessageBox
    monkeypatch.setattr(QMessageBox, "information",
                        lambda *args, **kwargs: shown.update(message=args[2]))
    panel.protein_query.setText("")
    panel.find_protein()
    assert "gene symbol" in shown["message"]


def test_the_particle_tab_builds_a_tree_and_lights_a_stage(panel):
    panel.particle_kind.setCurrentText("nanoparticle")
    panel.particle_size.setValue(60.0)
    panel.particle_coating.setText("transferrin")
    panel.particle_cell.setCurrentText("epithelial cell")
    panel.run_particle()
    assert panel.particle_tree.topLevelItemCount() >= 2
    first = panel.particle_tree.topLevelItem(0)
    assert first.childCount() >= 5
    from PySide6.QtCore import Qt
    assert first.child(0).data(0, Qt.UserRole) == "plasma_membrane"
    assert "CONCEPTUAL ROUTE" in panel.particle_status.text()


def test_the_size_box_offers_unspecified_rather_than_zero(panel):
    assert panel.particle_size.specialValueText() == "unspecified"
    assert panel.particle_size.value() == 0.0
    panel.run_particle()
    assert "size_nm" in getattr(panel, "_particle_report")["unspecified"]


def test_exporting_before_running_says_so(panel, monkeypatch):
    shown = {}
    from PySide6.QtWidgets import QMessageBox
    monkeypatch.setattr(QMessageBox, "information",
                        lambda *args, **kwargs: shown.update(message=args[2]))
    panel.export_particle()
    assert "walkthrough" in shown["message"].lower()


def test_the_supported_database_list_is_reachable_from_the_interface(panel):
    panel.show_supported_sources()
    text = panel.detail.toPlainText()
    assert "uniprot" in text.lower()
    assert "never read as HTML" in text or "refused rather than fetched" in text


# --------------------------------------------------- the blueprint tab

@pytest.fixture
def blueprint_panel(qapp, monkeypatch, tmp_path):
    monkeypatch.setenv("BIOINTELLIGENCE_DATA_DIR", str(tmp_path))
    from biointel.mod_cell_viewer import CellViewerPanel
    return CellViewerPanel(None)


def test_the_blueprint_tab_sits_with_the_other_cell_views(blueprint_panel):
    labels = [blueprint_panel.views.tabText(i)
              for i in range(blueprint_panel.views.count())]
    assert "Cell blueprint" in labels
    from biointel import shell as shell_module
    assert "Cell blueprint" not in shell_module.NAV_ITEMS


def test_every_blueprint_control_is_connected(blueprint_panel):
    for button in (blueprint_panel.btn_bp_search,
                   blueprint_panel.btn_bp_build,
                   blueprint_panel.btn_bp_compare,
                   blueprint_panel.btn_bp_health,
                   blueprint_panel.btn_bp_cache,
                   blueprint_panel.btn_bp_export):
        assert button.receivers("2clicked()") > 0, button.text()


def test_the_species_selector_marks_the_ones_without_measured_data(
        blueprint_panel):
    """A user picking rabbit should see the limit before they pick it, not
    after they wonder why the expression column is empty."""
    labels = {blueprint_panel.bp_species.itemText(index)
              for index in range(blueprint_panel.bp_species.count())}
    assert "Human" in labels
    assert "Mouse" in labels
    assert any("Rabbit" in text and "no measured expression" in text
               for text in labels)
    assert not any(text.startswith("Human") and "no measured" in text
                   for text in labels)


def test_the_selector_carries_registry_keys_not_display_names(blueprint_panel):
    keys = {blueprint_panel.bp_species.itemData(index)
            for index in range(blueprint_panel.bp_species.count())}
    assert {"human", "mouse", "rabbit", "guinea_pig"} <= keys


def test_building_a_blueprint_lays_out_the_compartments_by_layer(
        blueprint_panel):
    from biointel import core_cell_locations as cell_locations

    blueprint_panel.bp_cell_type.setText("CL:0000235")
    blueprint_panel.build_blueprint()
    assert blueprint_panel.bp_tree.topLevelItemCount() == \
        len(cell_locations.LAYERS)
    assert blueprint_panel.bp_table.rowCount() == 0, \
        "nothing should be loaded until a compartment is opened"
    assert "none loaded yet" in blueprint_panel.bp_status.text()


def test_a_compartment_carries_its_go_id_for_the_click_to_use(
        blueprint_panel):
    from PySide6.QtCore import Qt

    blueprint_panel.bp_cell_type.setText("CL:0000235")
    blueprint_panel.build_blueprint()
    first_layer = blueprint_panel.bp_tree.topLevelItem(0)
    child = first_layer.child(0)
    assert str(child.data(0, Qt.UserRole)).startswith("GO:")


def test_building_without_a_cell_type_asks_for_one(blueprint_panel,
                                                   monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    shown = {}
    monkeypatch.setattr(QMessageBox, "information",
                        lambda *a, **k: shown.update(message=a[2]))
    blueprint_panel.bp_cell_type.setText("")
    blueprint_panel.build_blueprint()
    assert "Cell Ontology identifier rather than a name" in shown["message"]


def test_searching_without_a_name_asks_for_one(blueprint_panel, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    shown = {}
    monkeypatch.setattr(QMessageBox, "information",
                        lambda *a, **k: shown.update(message=a[2]))
    blueprint_panel.bp_cell_type.setText("   ")
    blueprint_panel.search_cell_types()
    assert "CL:0000235" in shown["message"]


def test_a_rabbit_blueprint_warns_before_anything_is_loaded(blueprint_panel):
    index = next(i for i in range(blueprint_panel.bp_species.count())
                 if blueprint_panel.bp_species.itemData(i) == "rabbit")
    blueprint_panel.bp_species.setCurrentIndex(index)
    blueprint_panel.bp_cell_type.setText("CL:0000235")
    blueprint_panel.build_blueprint()
    text = blueprint_panel.bp_status.text()
    assert "No measured expression" in text


def test_opening_a_compartment_fills_the_table_with_tiers(blueprint_panel,
                                                          monkeypatch):
    from biointel import core_blueprint as core

    def proteins(go_id, **kwargs):
        return {"ok": True, "go_id": go_id, "compartment": "Plasma membrane",
                "species": "human", "count": 1, "total_available": 1,
                "proteins": [{"symbol": "EGFR", "accession": "P00533",
                              "evidence_codes": ["IDA"],
                              "placement": {"tier": "B",
                                            "badge": "B CURATED",
                                            "why": "curated"},
                              "expression": {}}],
                "is_a_page": False, "nothing_found": ""}

    def overlay(report, cell_type, **kwargs):
        rows = report["proteins"]
        rows[0]["expression"] = {"tier": "A", "badge": "A MEASURED · 4 dataset(s)",
                                 "mean": 3.25, "percent_expressing": 88.0,
                                 "why": "", "caution": ""}
        return dict(report, proteins=rows, expression_note="mRNA, not protein")

    monkeypatch.setattr(core, "compartment_proteins", proteins)
    monkeypatch.setattr(core, "with_expression", overlay)

    blueprint_panel.bp_cell_type.setText("CL:0000235")
    blueprint_panel.build_blueprint()
    blueprint_panel.load_compartment("GO:0005886")

    assert blueprint_panel.bp_table.rowCount() == 1
    assert blueprint_panel.bp_table.item(0, 0).text() == "EGFR"
    assert blueprint_panel.bp_table.item(0, 2).text() == "B CURATED"
    assert "3.25" in blueprint_panel.bp_table.item(0, 4).text()
    assert "88.0% of cells" in blueprint_panel.bp_table.item(0, 4).text()
    assert "A MEASURED" in blueprint_panel.bp_table.item(0, 5).text()


def test_an_unavailable_expression_shows_a_dash_and_not_a_zero(
        blueprint_panel, monkeypatch):
    """A zero in that cell would read as "not expressed"."""
    from biointel import core_blueprint as core

    monkeypatch.setattr(core, "compartment_proteins", lambda go_id, **k: {
        "ok": True, "go_id": go_id, "species": "rabbit", "count": 1,
        "compartment": "Plasma membrane", "total_available": 1,
        "is_a_page": False, "nothing_found": "",
        "proteins": [{"symbol": "EGFR", "accession": "", "evidence_codes": [],
                      "placement": {"tier": "B", "badge": "B CURATED"},
                      "expression": {}}]})
    monkeypatch.setattr(core, "with_expression", lambda report, ct, **k: dict(
        report, expression_note="no measured source",
        proteins=[dict(report["proteins"][0],
                       expression={"tier": "D", "badge": "D UNAVAILABLE",
                                   "mean": None,
                                   "why": "no measured source for Rabbit"})]))

    blueprint_panel.bp_cell_type.setText("CL:0000235")
    blueprint_panel.build_blueprint()
    blueprint_panel.load_compartment("GO:0005886")

    cell = blueprint_panel.bp_table.item(0, 4)
    assert cell.text() == "—"
    assert "0" not in cell.text()
    assert "D UNAVAILABLE" in blueprint_panel.bp_table.item(0, 5).text()
    assert "no measured source for Rabbit" in \
        blueprint_panel.bp_table.item(0, 5).toolTip()


def test_opening_a_compartment_before_building_says_so(blueprint_panel,
                                                       monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    shown = {}
    monkeypatch.setattr(QMessageBox, "information",
                        lambda *a, **k: shown.update(message=a[2]))
    blueprint_panel.load_compartment("GO:0005886")
    assert "Build a blueprint first" in shown["message"]


def test_a_page_of_a_large_compartment_says_it_is_a_page(blueprint_panel,
                                                         monkeypatch):
    from biointel import core_blueprint as core

    monkeypatch.setattr(core, "compartment_proteins", lambda go_id, **k: {
        "ok": True, "go_id": go_id, "species": "human", "count": 2,
        "compartment": "Cytoplasm", "total_available": 14000,
        "is_a_page": True, "nothing_found": "",
        "proteins": [{"symbol": s, "accession": "", "evidence_codes": [],
                      "placement": {"tier": "B", "badge": "B CURATED"},
                      "expression": {}} for s in ("A", "B")]})
    monkeypatch.setattr(core, "with_expression",
                        lambda report, ct, **k: dict(report,
                                                     expression_note=""))

    blueprint_panel.bp_cell_type.setText("CL:0000235")
    blueprint_panel.build_blueprint()
    blueprint_panel.load_compartment("GO:0005737")
    assert "page, not the whole compartment" in blueprint_panel.bp_detail.text()


def test_comparing_without_a_gene_asks_for_one(blueprint_panel, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    shown = {}
    monkeypatch.setattr(QMessageBox, "information",
                        lambda *a, **k: shown.update(message=a[2]))
    blueprint_panel.bp_compare_gene.setText("")
    blueprint_panel.compare_species()
    assert "EGFR" in shown["message"]


def test_a_comparison_shows_every_organism_and_marks_the_inferred_ones(
        blueprint_panel, monkeypatch):
    from biointel import core_blueprint as core

    monkeypatch.setattr(core, "species_comparison", lambda gene, keys, **k: {
        "ok": True, "gene": gene, "count": 2,
        "measured_in": ["Human"], "inferred_only": ["Rabbit"],
        "limitations": "never shown under another organism's name",
        "rows": [
            {"species": "human", "common_name": "Human", "is_source": True,
             "ortholog": None, "ortholog_alternatives": [],
             "ortholog_note": "the reference organism",
             "ambiguous_ortholog": False, "measured_available": True,
             "expression": {"tier": "A", "badge": "A MEASURED", "mean": 4.0}},
            {"species": "rabbit", "common_name": "Rabbit", "is_source": False,
             "ortholog": {"target_symbol": "EGFR",
                          "ortholog_type": "ortholog_one2one",
                          "identity": 84.0},
             "ortholog_alternatives": [], "ortholog_note": "one to one",
             "ambiguous_ortholog": False, "measured_available": False,
             "expression": {"tier": "D", "badge": "D UNAVAILABLE",
                            "mean": None,
                            "why": "no measured source for Rabbit"}}]})

    blueprint_panel.bp_compare_gene.setText("EGFR")
    blueprint_panel.compare_species()

    assert blueprint_panel.bp_table.rowCount() == 2
    assert blueprint_panel.bp_table.item(0, 1).text() == "(reference)"
    assert blueprint_panel.bp_table.item(1, 3).text() == "84%"
    assert blueprint_panel.bp_table.item(0, 4).text() == "4"
    assert blueprint_panel.bp_table.item(1, 4).text() == "—"
    detail = blueprint_panel.bp_detail.text()
    assert "Measured expression: Human" in detail
    assert "No measured source: Rabbit" in detail


def test_exporting_before_building_says_so(blueprint_panel, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    shown = {}
    monkeypatch.setattr(QMessageBox, "information",
                        lambda *a, **k: shown.update(message=a[2]))
    blueprint_panel.export_blueprint()
    assert "nothing" in shown["message"].lower()


def test_an_export_carries_the_manifest_and_the_tier_legend(
        blueprint_panel, monkeypatch, tmp_path):
    from PySide6.QtWidgets import QFileDialog

    target = tmp_path / "blueprint.json"
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        lambda *a, **k: (str(target), ""))
    blueprint_panel.bp_cell_type.setText("CL:0000235")
    blueprint_panel.build_blueprint()
    blueprint_panel.export_blueprint()

    held = json.loads(target.read_text(encoding="utf-8"))
    assert held["blueprint"]["cell_type"] == "CL:0000235"
    assert held["manifest"]["application"].startswith("BIOINTELLIGENCE")
    assert set(held["tier_legend"]) == {"A", "B", "C", "D"}
    assert "not a simulation" in held["manifest"]["limitations"]
    assert not any(key.startswith("_") for key in held["blueprint"]), \
        "the live manifest object must not be serialised into the export"


def test_the_source_check_reports_into_the_detail_pane(blueprint_panel,
                                                       monkeypatch):
    from biointel import core_resources as resources

    monkeypatch.setattr(resources, "health_report", lambda **k: {
        "checked": "2026-11-26T12:00:00+00:00", "answering": 1, "total": 2,
        "resources": [{"name": "UniProt", "ok": True, "release": "2026_03",
                       "detail": "answered HTTP 200"},
                      {"name": "OLS", "ok": False, "release": "",
                       "detail": "could not be reached"}],
        "limitations": "No live call has been made from the build environment."})
    blueprint_panel.check_sources()
    text = blueprint_panel.detail.toPlainText()
    assert "1 of 2 answering" in text
    assert "UniProt" in text and "2026_03" in text
    assert "could not be reached" in text
    assert "No live call has been made" in text


def test_the_cache_panel_offers_to_clear_and_does_nothing_on_no(
        blueprint_panel, monkeypatch):
    from PySide6.QtWidgets import QMessageBox

    from biointel import core_cache as cache

    cache.write("https://rest.uniprot.org/x", {"n": 1}, resource="uniprot")
    monkeypatch.setattr(QMessageBox, "question",
                        lambda *a, **k: QMessageBox.No)
    blueprint_panel.show_cache()
    assert cache.status()["entries"] == 1


def test_the_cache_panel_clears_on_yes(blueprint_panel, monkeypatch):
    from PySide6.QtWidgets import QMessageBox

    from biointel import core_cache as cache

    cache.write("https://rest.uniprot.org/x", {"n": 1}, resource="uniprot")
    monkeypatch.setattr(QMessageBox, "question",
                        lambda *a, **k: QMessageBox.Yes)
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: None)
    blueprint_panel.show_cache()
    assert cache.status()["entries"] == 0
