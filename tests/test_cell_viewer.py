"""The interactive cell: the atlas behind it and the clicking.

The view it replaces wrote an HTML file, opened an external browser and
loaded Three.js from a content delivery network, so it drew nothing on an
offline machine. The first tests here are about that: no network, no
external process, and a drawing produced in the window.

The hit-testing tests matter because the cytoplasm and the matrix cover
almost the whole frame. A first-match or nearest-centre rule would make
every click land on one of those and nothing else would ever be
selectable, which is the kind of bug that leaves a feature looking
finished and being useless.
"""
import pytest

from PySide6.QtCore import QPointF

from biointel import core_cell_atlas as atlas
from biointel import core_techniques as ct


# --------------------------------------------------------------------------
# the atlas
# --------------------------------------------------------------------------

SPEC_LISTED = ["Plasma membrane", "Cytoplasm", "Nucleus", "Nuclear envelope",
               "Mitochondria", "Endoplasmic reticulum", "Golgi apparatus",
               "Lysosomes", "Peroxisomes", "Ribosomes", "Cytoskeleton",
               "Transport vesicles", "Cell junctions", "Extracellular matrix"]


@pytest.mark.parametrize("listed", SPEC_LISTED)
def test_every_compartment_the_specification_lists_is_present(listed):
    assert atlas.get_compartment(listed) is not None, f"{listed} is missing"


def test_the_atlas_goes_past_the_listed_compartments():
    assert len(atlas.COMPARTMENTS) > len(SPEC_LISTED)


@pytest.mark.parametrize("key", sorted(atlas.COMPARTMENTS))
def test_every_compartment_is_complete(key):
    compartment = atlas.COMPARTMENTS[key]
    assert len(compartment.function) > 40
    assert compartment.markers, f"{compartment.name} has no markers"
    assert compartment.residents, f"{compartment.name} has nothing in it"
    assert compartment.seen_by, f"{compartment.name} has no way to see it"
    assert len(compartment.note) > 50, \
        f"{compartment.name}: the note says nothing worth knowing"


@pytest.mark.parametrize("key", sorted(atlas.COMPARTMENTS))
def test_every_technique_named_resolves_in_the_catalogue(key):
    """A name that does not resolve would make the list silently shorter."""
    for row in atlas.techniques_for(key):
        assert row["in_catalogue"], (
            f"{key} names {row['technique']!r}, which is not in the "
            f"{len(ct.TECHNIQUES)}-entry technique catalogue")


def test_clicking_a_compartment_points_at_the_next_experiment():
    rows = atlas.techniques_for("mitochondrion")
    names = {r["technique"] for r in rows}
    assert "Seahorse extracellular flux analysis" in names
    assert "Mitochondrial membrane potential assay" in names
    assert all(r["measures"] and r["limitation"] for r in rows)


def test_an_unknown_compartment_is_refused():
    with pytest.raises(ValueError):
        atlas.techniques_for("flux capacitor")
    assert atlas.get_compartment("flux capacitor") is None


def test_compartments_resolve_by_alias_and_by_display_name():
    assert atlas.get_compartment("ER").key == "endoplasmic_reticulum"
    assert atlas.get_compartment("Mitochondria").key == "mitochondrion"
    assert atlas.get_compartment("cell membrane").key == "plasma_membrane"


# --------------------------------------------------------------------------
# morphologies
# --------------------------------------------------------------------------

def test_more_than_one_cell_shape_is_offered():
    assert set(atlas.MORPHOLOGIES) >= {"generic", "neuron", "epithelial"}


@pytest.mark.parametrize("key", sorted(atlas.MORPHOLOGIES))
def test_every_morphology_draws_real_compartments(key):
    shape_set = atlas.get_morphology(key)
    assert shape_set.shapes
    for shape in shape_set.shapes:
        assert shape.compartment in atlas.COMPARTMENTS, \
            f"{key} draws {shape.compartment!r}, which is not in the atlas"
    assert len(atlas.compartments_in(key)) >= 12


def test_a_neuron_does_not_draw_cell_junctions():
    drawn = {c.key for c in atlas.compartments_in("neuron")}
    assert "cell_junction" not in drawn
    assert "cell_junction" in {c.key for c in atlas.compartments_in("epithelial")}


def test_an_unknown_morphology_lists_the_ones_that_exist():
    with pytest.raises(ValueError) as caught:
        atlas.get_morphology("tardigrade")
    assert "generic" in str(caught.value) and "neuron" in str(caught.value)


def test_the_geometry_is_called_illustrative_everywhere_it_appears():
    assert "not to scale" in atlas.GEOMETRY_NOTE
    assert "not a tomographic reconstruction" in atlas.GEOMETRY_NOTE
    for key in atlas.MORPHOLOGIES:
        assert "illustrative" in atlas.to_svg(key)


# --------------------------------------------------------------------------
# the drawing
# --------------------------------------------------------------------------

@pytest.mark.parametrize("key", sorted(atlas.MORPHOLOGIES))
@pytest.mark.parametrize("dark", [False, True])
def test_the_svg_is_well_formed_in_both_themes(key, dark):
    import xml.etree.ElementTree as ET
    svg = atlas.to_svg(key, dark=dark)
    root = ET.fromstring(svg)
    assert root.tag.endswith("svg")
    assert len(list(root)) > 10


def test_no_fill_uses_an_eight_digit_hex():
    """Qt renders #RRGGBBAA as opaque black, which painted the nuclear
    envelope over the nucleus."""
    for key in atlas.MORPHOLOGIES:
        for dark in (False, True):
            svg = atlas.to_svg(key, dark=dark)
            assert "#00000000" not in svg
    for table in (atlas.PALETTE, atlas.DARK_PALETTE):
        for fill, stroke in table.values():
            assert not (fill.startswith("#") and len(fill) == 9), fill


def test_every_compartment_in_a_scene_is_labelled_or_deliberately_not():
    """Two are left unlabelled on purpose because their text landed on the
    organelles inside them; everything else must be named."""
    svg = atlas.to_svg("generic")
    silent = {"Cytoplasm", "Nuclear envelope"}
    for compartment in atlas.compartments_in("generic"):
        if compartment.name in silent:
            continue
        assert compartment.name in svg, f"{compartment.name} has no label"


def test_the_drawing_needs_no_network(monkeypatch):
    import requests

    def forbidden(*a, **k):
        raise AssertionError("the cell view must not touch the network")

    monkeypatch.setattr(requests, "get", forbidden)
    monkeypatch.setattr(requests.Session, "get", forbidden)
    svg = atlas.to_svg("generic")
    # The SVG namespace declaration is a URI, not a fetch. What must not
    # appear is anything the renderer would go and load.
    for remote in ("href=", "src=", "url(http", "@import", "<script"):
        assert remote not in svg, f"{remote!r} would make the drawing fetch something"


# --------------------------------------------------------------------------
# the panel
# --------------------------------------------------------------------------

@pytest.fixture
def panel(qapp):
    from biointel.mod_cell_viewer import CellViewerPanel
    widget = CellViewerPanel(shell=None)
    widget.resize(1280, 720)
    widget.show()
    qapp.processEvents()
    yield widget
    widget.deleteLater()


def test_the_panel_opens_on_an_overview_of_every_compartment(panel):
    text = panel.detail.toPlainText()
    assert "18 compartments" in text or "compartments." in text
    assert "Mitochondria" in text and "Lysosomes" in text


def test_clicking_an_organelle_selects_that_organelle_not_the_cytoplasm(panel):
    """The cytoplasm covers nearly the whole frame; smallest hit must win."""
    hit = panel.canvas.compartment_at(QPointF(760, 250))
    assert hit == "mitochondrion"
    assert panel.canvas.compartment_at(QPointF(470, 330)) in (
        "nucleus", "nucleolus", "nuclear_envelope")
    assert panel.canvas.compartment_at(QPointF(440, 315)) == "nucleolus"


def test_clicking_empty_cytoplasm_does_select_the_cytoplasm(panel):
    assert panel.canvas.compartment_at(QPointF(500, 620)) in (
        "cytoplasm", "plasma_membrane", "ecm")


def test_clicking_outside_the_cell_selects_nothing_or_the_matrix(panel):
    assert panel.canvas.compartment_at(QPointF(5, 5)) in ("", "ecm")


def test_the_detail_pane_names_the_techniques_for_the_clicked_part(panel):
    panel.show_compartment("mitochondrion")
    text = panel.detail.toPlainText()
    assert "Oxidative phosphorylation" in text
    assert "TOM20" in text
    assert "Seahorse" in text
    assert "How you would actually see it" in text
    assert "illustrative geometry" in text.lower()


def test_a_rotated_organelle_is_still_hit_where_it_is_drawn(panel):
    """The mitochondria are drawn at an angle; hit testing has to undo it."""
    assert panel.canvas.compartment_at(QPointF(250, 510)) == "mitochondrion"
    assert panel.canvas.compartment_at(QPointF(730, 470)) == "mitochondrion"


def test_switching_cell_type_redraws_and_resets(panel, qapp):
    index = panel.morphology.findData("neuron")
    assert index >= 0
    panel.morphology.setCurrentIndex(index)
    qapp.processEvents()
    assert panel.canvas.morphology == "neuron"
    assert panel.canvas.selected == ""
    assert "Neuron" in panel.detail.toPlainText()


def test_the_drawing_exports_as_svg_and_png(panel, tmp_path):
    svg = panel.canvas.export_image(str(tmp_path / "cell.svg"))
    png = panel.canvas.export_image(str(tmp_path / "cell.png"), width=800)
    assert open(svg, encoding="utf-8").read().startswith("<svg")
    assert (tmp_path / "cell.png").stat().st_size > 1000


def test_the_canvas_follows_the_application_theme(panel):
    panel.canvas.set_dark(True)
    assert panel.canvas.dark is True
    panel.canvas.set_dark(False)
    assert panel.canvas.dark is False


def test_the_panel_is_registered_in_the_shell():
    from biointel import shell
    assert "Cell Viewer" in shell.NAV_ITEMS
    assert hasattr(shell, "PAGE_CELL_VIEWER")
