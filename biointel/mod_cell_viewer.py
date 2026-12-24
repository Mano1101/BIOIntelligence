"""An interactive cell you can click, drawn inside the application.

The existing 3D scene writes an HTML file, opens an external browser and
pulls Three.js from a content delivery network, so it shows nothing when
the machine is offline — in an application built around working offline.
This draws the cell in the window, from the atlas, with no network and no
external process, and every compartment is clickable.

Clicking an organelle gives what it does, the markers used to label it, the
molecular machinery in it, and the techniques in this build's catalogue
that actually visualise or measure it. That last list is what separates
this from a diagram: a mitochondrion that answers "TMRM, Seahorse, TEM"
points at the next experiment.

Rendering goes through the atlas's SVG so the exported file and the
on-screen drawing come from one description. Two descriptions drift, and
the drift is invisible until someone compares an export with a screenshot.
"""
from __future__ import annotations

import html
import json
import math
import os

from PySide6.QtCore import QByteArray, QPointF, QRectF, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QPainter, QPixmap, QImage
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout,
    QGroupBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox,
    QPushButton, QSizePolicy, QSplitter, QTableWidget, QTableWidgetItem,
    QTextBrowser, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from . import core_blueprint as blueprint
from . import core_cell_atlas as atlas
from . import core_cell_locations as cell_locations
from . import core_cell_ontology as cell_ontology
from . import core_cell_protein as cell_protein
from . import core_db_links as db_links
from . import core_particle_route as particle_route
from . import core_species as species_registry
from . import core_tiers as data_tiers
from . import core_cell_3d as cell3d
from .widgets import resource_path
from .ui_tabs import ScrollTabWidget, ScrollSplitter
from .widgets import JobMixin, explain_error

SCENE_W, SCENE_H = 1000.0, 700.0


class CellCanvas(QWidget):
    """Draws the cell and reports which compartment was clicked."""

    clicked = Signal(str)

    def __init__(self, morphology: str = "generic", dark: bool = False):
        super().__init__()
        self.morphology = morphology
        self.dark = dark
        self.selected = ""
        #: Compartments lit up by a lookup rather than by a click. A protein
        #: recorded in four places has to show in four places; one selection
        #: would make the answer look narrower than it is.
        self.highlights: set[str] = set()
        self._renderer = QSvgRenderer()
        self.setMinimumSize(420, 300)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.reload()

    def reload(self):
        svg = atlas.to_svg(self.morphology, dark=self.dark)
        self._renderer.load(QByteArray(svg.encode("utf-8")))
        self.update()

    def set_morphology(self, name: str):
        self.morphology = name
        self.selected = ""
        self.reload()

    def set_dark(self, dark: bool):
        self.dark = bool(dark)
        self.reload()

    # -- geometry ----------------------------------------------------------

    def _viewport(self) -> QRectF:
        """Where the 1000x700 scene lands inside this widget, keeping aspect."""
        scale = min(self.width() / SCENE_W, self.height() / SCENE_H)
        w, h = SCENE_W * scale, SCENE_H * scale
        return QRectF((self.width() - w) / 2, (self.height() - h) / 2, w, h)

    def _to_scene(self, point) -> QPointF:
        box = self._viewport()
        if box.width() <= 0 or box.height() <= 0:
            return QPointF(-1, -1)
        return QPointF((point.x() - box.x()) * SCENE_W / box.width(),
                       (point.y() - box.y()) * SCENE_H / box.height())

    def compartment_at(self, scene_point: QPointF) -> str:
        """Which compartment is under a scene coordinate.

        Smallest hit wins. The cytoplasm and the matrix cover almost the
        whole frame, so a nearest-centre or first-match rule would make
        every click land on them and nothing else would ever be selectable.
        """
        best = ""
        best_area = float("inf")
        for shape in atlas.get_morphology(self.morphology).shapes:
            if shape.kind == "line":
                continue
            rx = max(shape.rx, 6.0)
            ry = max(shape.ry, 6.0)
            dx = scene_point.x() - shape.x
            dy = scene_point.y() - shape.y
            if shape.rotation:
                angle = math.radians(-shape.rotation)
                dx, dy = (dx * math.cos(angle) - dy * math.sin(angle),
                          dx * math.sin(angle) + dy * math.cos(angle))
            if (dx / rx) ** 2 + (dy / ry) ** 2 <= 1.0:
                area = rx * ry
                if area < best_area:
                    best, best_area = shape.compartment, area
        return best

    # -- painting ----------------------------------------------------------

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        box = self._viewport()
        self._renderer.render(painter, box)
        lit = set(self.highlights) | ({self.selected} if self.selected else set())
        if lit:
            painter.setPen(Qt.NoPen)
            for shape in atlas.get_morphology(self.morphology).shapes:
                if shape.compartment not in lit or shape.kind == "line":
                    continue
                scale_x = box.width() / SCENE_W
                scale_y = box.height() / SCENE_H
                painter.save()
                painter.translate(box.x() + shape.x * scale_x,
                                  box.y() + shape.y * scale_y)
                if shape.rotation:
                    painter.rotate(shape.rotation)
                pen = painter.pen()
                painter.setPen(Qt.NoPen)
                colour = Qt.yellow if self.dark else Qt.red
                painter.setOpacity(0.22)
                painter.setBrush(colour)
                painter.drawEllipse(QPointF(0, 0),
                                    max(shape.rx, 8) * scale_x + 4,
                                    max(shape.ry, 8) * scale_y + 4)
                painter.setOpacity(1.0)
                painter.setPen(pen)
                painter.restore()
        painter.end()

    def set_highlights(self, keys):
        """Light up a set of compartments, replacing any previous set."""
        self.highlights = {str(key) for key in (keys or set()) if key}
        self.update()

    def mousePressEvent(self, event):
        hit = self.compartment_at(self._to_scene(event.position()))
        if hit:
            self.selected = hit
            self.update()
            self.clicked.emit(hit)

    def mouseMoveEvent(self, event):
        hit = self.compartment_at(self._to_scene(event.position()))
        compartment = atlas.get_compartment(hit) if hit else None
        self.setToolTip(compartment.name if compartment else "")

    def export_image(self, path: str, width: int = 2000):
        height = int(width * SCENE_H / SCENE_W)
        if path.lower().endswith(".svg"):
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(atlas.to_svg(self.morphology, dark=self.dark,
                                          width=width, height=height))
            return path
        image = QImage(width, height, QImage.Format_ARGB32)
        image.fill(Qt.transparent)
        painter = QPainter(image)
        painter.setRenderHint(QPainter.Antialiasing)
        self._renderer.render(painter, QRectF(0, 0, width, height))
        painter.end()
        image.save(path)
        return path


class Cell3DView(QWidget):
    """The cell in three dimensions, rendered inside the application.

    Three.js ships with the build, so this needs no internet. If the web
    engine is missing -- it is excluded from some builds -- the widget says
    so and points at the 2D tab rather than showing an empty rectangle.

    Clicks arrive as a document title change. A QWebChannel would need a
    transport injected before the page's scripts run, which is fragile from
    a file URL in a frozen build; a title change is an ordinary Qt signal.
    """

    clicked = Signal(str)

    def __init__(self, morphology: str = "generic", dark: bool = True):
        super().__init__()
        self.morphology = morphology
        self.dark = dark
        self.web = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        try:
            from PySide6.QtWebEngineWidgets import QWebEngineView
        except Exception as exc:        # pragma: no cover - build dependent
            message = QLabel(
                "The 3D view needs Qt WebEngine, which this build does not "
                f"include ({exc}). The 2D tab shows the same compartments "
                "and needs nothing extra.")
            message.setWordWrap(True)
            layout.addWidget(message)
            return
        if not cell3d.three_js_available():
            message = QLabel(
                "The bundled 3D library is missing from this installation, "
                "so the 3D view cannot start. The 2D tab is unaffected.")
            message.setWordWrap(True)
            layout.addWidget(message)
            return
        self.web = QWebEngineView()
        self.web.titleChanged.connect(self._title_changed)
        layout.addWidget(self.web)
        self.reload()

    def reload(self):
        if self.web is None:
            return
        from PySide6.QtCore import QUrl
        html = cell3d.render_html(self.morphology, dark=self.dark)
        # A base URL inside the package, so the page's relative reference to
        # the bundled library resolves and nothing is fetched remotely.
        base = QUrl.fromLocalFile(resource_path("assets") + os.sep)
        self.web.setHtml(html, base)

    def set_morphology(self, name: str):
        self.morphology = name
        self.reload()

    def set_dark(self, dark: bool):
        self.dark = bool(dark)
        self.reload()

    def _title_changed(self, title: str):
        if title.startswith("BIOINTEL3D:ERROR:"):
            return
        if title.startswith("BIOINTEL3D:"):
            self.clicked.emit(title.split(":", 1)[1])


class CellViewerPanel(QWidget, JobMixin):
    """The cell view with its detail pane."""

    TITLE = "Cell Viewer"

    def __init__(self, shell=None):
        super().__init__()
        self.shell = shell
        self._build()
        self._show_overview()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        title = QLabel("Cell Viewer")
        title.setObjectName("h1")
        root.addWidget(title)
        hint = QLabel(
            "Click any compartment. You get what it does, the markers used "
            "to label it, what lives in it, and the techniques in this "
            "build's catalogue that actually show it. Drawn in the window "
            "with no internet and no external viewer.")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        root.addWidget(hint)

        bar = QHBoxLayout()
        bar.addWidget(QLabel("Cell type"))
        self.morphology = QComboBox()
        for key, shape_set in atlas.MORPHOLOGIES.items():
            self.morphology.addItem(shape_set.name, key)
        self.morphology.currentIndexChanged.connect(self._change_morphology)
        bar.addWidget(self.morphology, 1)
        self.btn_overview = QPushButton("Show every compartment")
        self.btn_overview.clicked.connect(self._show_overview)
        bar.addWidget(self.btn_overview)
        self.btn_export = QPushButton("Export the drawing...")
        self.btn_export.clicked.connect(self.export)
        bar.addWidget(self.btn_export)
        root.addLayout(bar)

        split = ScrollSplitter(Qt.Horizontal)
        dark = bool(getattr(self.shell, "dark", False))
        self.views = ScrollTabWidget()
        self.canvas = CellCanvas(self.morphology.currentData() or "generic",
                                 dark=dark)
        self.canvas.clicked.connect(self.show_compartment)
        self.views.addTab(self.canvas, "2D")
        self.view3d = Cell3DView(self.morphology.currentData() or "generic",
                                 dark=dark)
        self.view3d.clicked.connect(self.show_compartment)
        self.views.addTab(self.view3d, "3D")
        self.views.addTab(self._protein_tab(), "Find a protein")
        self.views.addTab(self._blueprint_tab(), "Cell blueprint")
        self.views.addTab(self._particle_tab(), "Particle scenario")
        self.views.addTab(self._datasets_tab(), "Real images (datasets)")
        split.addWidget(self.views)
        self.detail = QTextBrowser()
        self.detail.setOpenExternalLinks(True)
        self.detail.setMinimumWidth(320)
        split.addWidget(self.detail)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        split.setChildrenCollapsible(False)
        root.addWidget(split, 1)

        self.evidence = QLabel(
            "SIMULATED — this is drawn geometry, not a micrograph. It is here "
            "to orient you, and it is not evidence of anything. Real images "
            "live in the repositories listed under Real images (datasets).")
        self.evidence.setWordWrap(True)
        self.evidence.setStyleSheet(
            "background:#fff4e5;border:1px solid #e0a96d;color:#7a4b10;"
            "padding:6px;border-radius:4px")
        root.addWidget(self.evidence)

        self.caption = QLabel(atlas.GEOMETRY_NOTE)
        self.caption.setObjectName("hint")
        self.caption.setWordWrap(True)
        root.addWidget(self.caption)

    # -- behaviour ---------------------------------------------------------

    # ------------------------------------------------------- find a protein
    def _protein_tab(self):
        """Put a protein on the cell, with the evidence for where it sits."""
        page = QWidget()
        lay = QVBoxLayout(page)
        intro = QLabel(
            "Type a gene symbol or an accession, or paste a database page "
            "link. The link is not read as a web page: the identifier is "
            "taken out of it and the record is fetched from that database's "
            "own interface, so what you get carries a licence and a "
            "retrieval date. Curated, experimental and predicted locations "
            "are kept visibly apart, and where sources disagree both are "
            "shown.")
        intro.setWordWrap(True)
        intro.setObjectName("hint")
        lay.addWidget(intro)

        row = QHBoxLayout()
        self.protein_query = QLineEdit()
        self.protein_query.setPlaceholderText(
            "EGFR   ·   P00533   ·   https://www.uniprot.org/uniprotkb/P00533/entry")
        self.protein_query.returnPressed.connect(self.find_protein)
        row.addWidget(self.protein_query, 1)
        self.btn_protein_find = QPushButton("Place it in the cell")
        self.btn_protein_find.setObjectName("primary")
        self.btn_protein_find.clicked.connect(self.find_protein)
        row.addWidget(self.btn_protein_find)
        lay.addLayout(row)

        options = QHBoxLayout()
        self.protein_offline = QCheckBox("Use the cache only (offline)")
        self.protein_offline.setToolTip(
            "Answers come from records already fetched, labelled with the "
            "date they were fetched. Nothing is requested.")
        options.addWidget(self.protein_offline)
        self.protein_refresh = QCheckBox("Fetch again, ignoring the cache")
        options.addWidget(self.protein_refresh)
        options.addStretch(1)
        self.btn_protein_sources = QPushButton("Which databases are supported?")
        self.btn_protein_sources.clicked.connect(self.show_supported_sources)
        options.addWidget(self.btn_protein_sources)
        lay.addLayout(options)

        self.protein_status = QLabel(
            "Nothing looked up yet. A gene symbol is searched in UniProt, "
            "reviewed entries first.")
        self.protein_status.setWordWrap(True)
        self.protein_status.setObjectName("hint")
        lay.addWidget(self.protein_status)

        self.protein_table = QTableWidget(0, 6)
        self.protein_table.setHorizontalHeaderLabels(
            ["Where in the cell", "GO term", "Layer", "Evidence", "Shown as",
             "Said by"])
        self.protein_table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.Stretch)
        self.protein_table.horizontalHeader().setSectionResizeMode(
            3, QHeaderView.Stretch)
        self.protein_table.setMinimumHeight(170)
        self.protein_table.itemSelectionChanged.connect(self._protein_row_chosen)
        lay.addWidget(self.protein_table, 2)

        hand_off = QHBoxLayout()
        self.btn_protein_open = QPushButton("Open the source record")
        self.btn_protein_open.clicked.connect(self.open_protein_source)
        self.btn_protein_overlay = QPushButton("Overlay a gene list (CSV)...")
        self.btn_protein_overlay.clicked.connect(self.overlay_gene_list)
        self.btn_protein_export = QPushButton("Export this placement...")
        self.btn_protein_export.clicked.connect(self.export_placement)
        for button in (self.btn_protein_open, self.btn_protein_overlay,
                       self.btn_protein_export):
            hand_off.addWidget(button)
        hand_off.addStretch(1)
        lay.addLayout(hand_off)
        return page

    def _protein_row_chosen(self):
        """Highlight the compartment of whichever placement is selected."""
        rows = {item.row() for item in self.protein_table.selectedItems()}
        card = getattr(self, "_protein_card", None)
        if not card or not rows:
            return
        placements = card["locations"]["placements"]
        keys = {placements[row]["compartment"] for row in rows
                if row < len(placements)}
        self.canvas.set_highlights(keys)
        for row in sorted(rows):
            if row < len(placements):
                self.show_compartment(placements[row]["compartment"])
                break

    def find_protein(self):
        query = self.protein_query.text().strip()
        if not query:
            QMessageBox.information(
                self, "BIOINTELLIGENCE",
                "Type a gene symbol, an accession, or paste a database link.")
            return
        offline = self.protein_offline.isChecked()
        refresh = self.protein_refresh.isChecked()

        def work():
            return cell_protein.locate(query, offline=offline, refresh=refresh)

        self.protein_status.setText(f"Looking up {query}...")
        self.run_job(work, (), self._protein_found,
                     busy="Asking the database...",
                     buttons=(self.btn_protein_find,))

    def _protein_found(self, card):
        self._protein_card = card
        if not card.get("ok"):
            self.protein_table.setRowCount(0)
            self.canvas.set_highlights(set())
            self.protein_status.setText(
                f"Nothing was retrieved: {card.get('error', 'unknown reason')}. "
                "That is not evidence the protein has no recorded location.")
            self.detail.setHtml(self._cell_html({
                "query": card.get("query"),
                "error": card.get("error"),
                "method": card.get("method", ""),
                "limitations": card.get("limitations", ""),
            }))
            return
        placements = card["locations"]["placements"]
        self.protein_table.setRowCount(len(placements))
        for index, row in enumerate(placements):
            badge = "PREDICTED" if row["predicted"] else "evidence"
            values = [row["site"], row["go_id"], row["layer"],
                      row["evidence"].get("summary", ""), badge, row["source"]]
            for column, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                if row["predicted"]:
                    item.setForeground(Qt.darkYellow)
                self.protein_table.setItem(index, column, item)
        self.canvas.set_highlights({row["compartment"] for row in placements})

        summary = card["locations"]
        reviewed = "reviewed" if card.get("reviewed") else "UNREVIEWED"
        cached = (f" Cached on {card.get('retrieved')}."
                  if card.get("from_cache") else
                  f" Retrieved {card.get('retrieved')}.")
        self.protein_status.setText(
            f"{card.get('name')} ({', '.join(card.get('genes') or []) or card['accession']}) "
            f"— {reviewed} {card.get('source')} entry, {card.get('organism')}. "
            f"{summary['placement_count']} location(s): "
            f"{summary['experimental_count']} with experimental evidence, "
            f"{summary['predicted_count']} shown as predicted."
            + (f" {len(card['locations_not_recognised'])} location(s) this "
               "build does not recognise are listed in the panel."
               if card.get("locations_not_recognised") else "")
            + cached)
        self.detail.setHtml(self._cell_html({
            "protein": {k: card[k] for k in
                        ("accession", "name", "genes", "organism", "reviewed",
                         "entry_type", "length", "mass_da", "topology")
                        if k in card},
            "function": card.get("function"),
            "locations": {k: summary[k] for k in
                          ("by_layer", "disagreements", "sites")},
            "locations_not_recognised": card.get("locations_not_recognised"),
            "domains": card.get("domains", [])[:12],
            "modifications": card.get("ptms", [])[:12],
            "where_to_go_next": card.get("links"),
            "licence": card.get("licence"),
            "retrieved": card.get("retrieved"),
            "response_sha256": card.get("response_sha256"),
            "method": card.get("method"),
            "limitations": card.get("limitations"),
            "reference": card.get("reference"),
        }))
        if self.shell and getattr(self.shell, "project", None):
            self.shell.project.log_analysis(
                "Cell Viewer",
                f"Live Cell View placement: {card.get('name')}",
                subject=card["accession"],
                params={"query": card.get("query"),
                        "offline": self.protein_offline.isChecked(),
                        "api_url": card.get("api_url")},
                result={"sites": summary["sites"],
                        "experimental": summary["experimental_count"],
                        "predicted": summary["predicted_count"],
                        "unrecognised": [u["stated_as"] for u in
                                         card.get("locations_not_recognised", [])]},
                provenance=(f"{card.get('source')} entry retrieved "
                            f"{card.get('retrieved')}, licence "
                            f"{card.get('licence')}, response SHA-256 "
                            f"{card.get('response_sha256')}."))
            self.shell.refresh_history()
        if self.shell:
            self.shell.set_status(
                f"{card['accession']}: {summary['placement_count']} locations")

    def show_supported_sources(self):
        self.detail.setHtml(self._cell_html({
            "supported_databases": db_links.supported(),
            "method": ("A pasted link is matched against this list by host. "
                       "An unknown host is refused rather than fetched, and "
                       "the page is never read as HTML: the identifier is "
                       "extracted and the record comes from the database's "
                       "own interface."),
            "limitations": ("A link to a supported database that names no "
                            "identifier this build recognises is refused "
                            "with a message, not guessed at."),
            "reference": db_links.reference(),
        }))

    def open_protein_source(self):
        card = getattr(self, "_protein_card", None)
        if not card or not card.get("ok"):
            QMessageBox.information(self, "BIOINTELLIGENCE",
                                    "Look a protein up first.")
            return
        QDesktopServices.openUrl(QUrl(card["source_url"]))

    def overlay_gene_list(self):
        """Colour the cell by a gene list of the user's own."""
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose a gene or protein list", "",
            "Tables (*.csv *.tsv *.txt *.xlsx);;All files (*)")
        if not isinstance(path, str) or not path:
            return
        offline = self.protein_offline.isChecked()

        def work():
            return cell_protein.overlay_list(path, offline=offline)

        self.protein_status.setText("Placing the list in the cell...")
        self.run_job(work, (), self._overlay_done,
                     busy="Looking each one up...",
                     buttons=(self.btn_protein_overlay,))

    def _overlay_done(self, result):
        self._overlay = result
        counts = result["per_compartment"]
        self.canvas.set_highlights(set(counts))
        self.protein_status.setText(
            f"{result['placed']} of {result['requested']} entries placed"
            + (f"; {len(result['not_found'])} not found"
               if result["not_found"] else "")
            + (f"; {len(result['unmatched_locations'])} location(s) "
               "unrecognised" if result["unmatched_locations"] else "")
            + ". " + result["heaviest"])
        self.detail.setHtml(self._cell_html({
            "per_compartment": counts,
            "placed": result["placed"],
            "requested": result["requested"],
            "not_found": result["not_found"][:40],
            "unmatched_locations": result["unmatched_locations"][:20],
            "method": result["method"],
            "limitations": result["limitations"],
        }))

    def export_placement(self):
        card = getattr(self, "_protein_card", None)
        overlay = getattr(self, "_overlay", None)
        if not card and not overlay:
            QMessageBox.information(self, "BIOINTELLIGENCE",
                                    "Look a protein up, or overlay a list, first.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export the placement", "cell_placement.json",
            "JSON manifest (*.json);;CSV of locations (*.csv)")
        if not isinstance(path, str) or not path:
            return
        import csv
        import json
        if path.lower().endswith(".csv"):
            rows = (card["locations"]["placements"] if card else
                    [{"compartment": key, "count": value}
                     for key, value in (overlay or {}).get(
                         "per_compartment", {}).items()])
            fields = sorted({key for row in rows for key in row
                             if not isinstance(row.get(key), (dict, list))})
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=fields,
                                        extrasaction="ignore", restval="")
                writer.writeheader()
                writer.writerows(rows)
        else:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump({"protein": card, "overlay": overlay}, handle,
                          indent=1, default=str)
        if self.shell:
            self.shell.set_status(f"Placement written to {path}")

    # ----------------------------------------------------- particle scenario
    # ---------------------------------------------------- cell blueprint

    def _blueprint_tab(self):
        """A species and a cell type, then compartments loaded on demand."""
        page = QWidget()
        lay = QVBoxLayout(page)
        intro = QLabel(
            "Choose an organism and a cell type, and the cell is laid out "
            "compartment by compartment. Nothing is downloaded until you open "
            "a compartment, and no database is copied onto this machine. "
            "Every number carries a tier: A measured, B curated, C inferred "
            "from another organism, D unavailable. Measured expression exists "
            "for human and mouse only \u2014 for every other organism the "
            "expression column stays unavailable rather than being filled in "
            "from human.")
        intro.setWordWrap(True)
        intro.setObjectName("hint")
        lay.addWidget(intro)

        chooser = QHBoxLayout()
        chooser.addWidget(QLabel("Organism"))
        self.bp_species = QComboBox()
        for row in species_registry.table()["species"]:
            label = row["common_name"]
            if not row["measured_expression"]:
                label += "  (no measured expression)"
            self.bp_species.addItem(label, row["key"])
        chooser.addWidget(self.bp_species, 1)

        chooser.addWidget(QLabel("Cell type"))
        self.bp_cell_type = QLineEdit()
        self.bp_cell_type.setPlaceholderText(
            "macrophage   \u00b7   hepatocyte   \u00b7   CL:0000235")
        self.bp_cell_type.returnPressed.connect(self.search_cell_types)
        chooser.addWidget(self.bp_cell_type, 1)
        self.btn_bp_search = QPushButton("Find cell type")
        self.btn_bp_search.clicked.connect(self.search_cell_types)
        chooser.addWidget(self.btn_bp_search)
        lay.addLayout(chooser)

        second = QHBoxLayout()
        second.addWidget(QLabel("Tissue (optional)"))
        self.bp_tissue = QLineEdit()
        self.bp_tissue.setPlaceholderText("lung, liver, blood \u2026")
        second.addWidget(self.bp_tissue, 1)
        self.bp_provisional = QCheckBox("Include provisional (PCL) terms")
        self.bp_provisional.setToolTip(
            "Provisional Cell Ontology terms are usable but not settled. "
            "They are flagged wherever they appear.")
        second.addWidget(self.bp_provisional)
        self.bp_offline = QCheckBox("Use the cache only (offline)")
        second.addWidget(self.bp_offline)
        second.addStretch(1)
        self.btn_bp_build = QPushButton("Build the blueprint")
        self.btn_bp_build.setObjectName("primary")
        self.btn_bp_build.clicked.connect(self.build_blueprint)
        second.addWidget(self.btn_bp_build)
        lay.addLayout(second)

        self.bp_status = QLabel(
            "Nothing built yet. A cell type is matched to a Cell Ontology "
            "identifier, which is what the expression data is filtered on \u2014 "
            "a name is never matched approximately.")
        self.bp_status.setWordWrap(True)
        self.bp_status.setObjectName("hint")
        lay.addWidget(self.bp_status)

        split = QSplitter(Qt.Horizontal)
        self.bp_tree = QTreeWidget()
        self.bp_tree.setHeaderLabels(["Compartment", "GO ID"])
        self.bp_tree.setColumnWidth(0, 240)
        self.bp_tree.itemClicked.connect(self._blueprint_compartment_chosen)
        split.addWidget(self.bp_tree)

        right = QWidget()
        right_lay = QVBoxLayout(right)
        right_lay.setContentsMargins(0, 0, 0, 0)
        self.bp_table = QTableWidget(0, 6)
        self.bp_table.setHorizontalHeaderLabels(
            ["Protein", "Accession", "Placement", "Evidence",
             "Expression", "Expression tier"])
        self.bp_table.horizontalHeader().setStretchLastSection(True)
        right_lay.addWidget(self.bp_table, 1)
        self.bp_detail = QLabel("Open a compartment on the left.")
        self.bp_detail.setWordWrap(True)
        self.bp_detail.setObjectName("hint")
        right_lay.addWidget(self.bp_detail)
        split.addWidget(right)
        split.setSizes([300, 700])
        lay.addWidget(split, 1)

        actions = QHBoxLayout()
        self.bp_experimental = QCheckBox("Experimental evidence only")
        actions.addWidget(self.bp_experimental)
        actions.addWidget(QLabel("Compare gene across species"))
        self.bp_compare_gene = QLineEdit()
        self.bp_compare_gene.setPlaceholderText("EGFR")
        actions.addWidget(self.bp_compare_gene)
        self.btn_bp_compare = QPushButton("Compare")
        self.btn_bp_compare.clicked.connect(self.compare_species)
        actions.addWidget(self.btn_bp_compare)
        actions.addStretch(1)
        self.btn_bp_health = QPushButton("Check the data sources")
        self.btn_bp_health.clicked.connect(self.check_sources)
        actions.addWidget(self.btn_bp_health)
        self.btn_bp_cache = QPushButton("Cache\u2026")
        self.btn_bp_cache.clicked.connect(self.show_cache)
        actions.addWidget(self.btn_bp_cache)
        self.btn_bp_export = QPushButton("Export with manifest")
        self.btn_bp_export.clicked.connect(self.export_blueprint)
        actions.addWidget(self.btn_bp_export)
        lay.addLayout(actions)
        return page

    def _chosen_species(self):
        data = self.bp_species.currentData()
        return str(data or "human")

    def search_cell_types(self):
        """Resolve what was typed to a Cell Ontology identifier."""
        text = self.bp_cell_type.text().strip()
        if not text:
            QMessageBox.information(
                self, "Cell type",
                "Type a cell-type name, such as macrophage, or an identifier "
                "such as CL:0000235.")
            return
        try:
            report = cell_ontology.search(
                text, include_provisional=self.bp_provisional.isChecked(),
                offline=self.bp_offline.isChecked())
        except Exception as error:               # pragma: no cover - defensive
            self.bp_status.setText(explain_error(error))
            return

        if not report.get("ok"):
            self.bp_status.setText(report.get("error", "Nothing came back."))
            return
        rows = report.get("results") or []
        if not rows:
            self.bp_status.setText(report.get("nothing_found", ""))
            return
        if len(rows) == 1:
            self._use_cell_type(rows[0])
            return

        names = [f"{row['label']}  ({row['term_id']})"
                 + ("  \u2014 PROVISIONAL" if row["provisional"] else "")
                 for row in rows[:25]]
        from PySide6.QtWidgets import QInputDialog
        chosen, accepted = QInputDialog.getItem(
            self, "Which cell type?",
            f"{len(rows)} terms match {text!r}. Nothing was matched "
            f"approximately, so pick the one you mean:", names, 0, False)
        if accepted and chosen in names:
            self._use_cell_type(rows[names.index(chosen)])

    def _use_cell_type(self, row):
        self.bp_cell_type.setText(row["term_id"])
        badge = f"  \u2014 {row['badge']}" if row.get("badge") else ""
        definition = row.get("definition") or "no definition recorded"
        self.bp_status.setText(
            f"{row['label']} ({row['term_id']}){badge}. {definition}")

    def build_blueprint(self):
        text = self.bp_cell_type.text().strip()
        if not text:
            QMessageBox.information(
                self, "Cell type",
                "Find a cell type first, so the blueprint is built for a "
                "Cell Ontology identifier rather than a name.")
            return
        try:
            report = blueprint.blueprint(
                self._chosen_species(), text,
                tissue=self.bp_tissue.text().strip(),
                offline=self.bp_offline.isChecked())
        except Exception as error:               # pragma: no cover - defensive
            self.bp_status.setText(explain_error(error))
            return
        if not report.get("ok"):
            self.bp_status.setText(report.get("error", "Nothing came back."))
            return
        self._blueprint = report
        self._blueprint_manifest = report.get("_manifest")
        self._blueprint_rows = {}

        self.bp_tree.clear()
        by_layer = {}
        for item in report["compartments"]:
            by_layer.setdefault(item["layer"], []).append(item)
        for layer in report["layers"]:
            if layer not in by_layer:
                continue
            parent = QTreeWidgetItem([layer.replace("_", " ").title(), ""])
            for item in by_layer[layer]:
                child = QTreeWidgetItem([item["name"], item["go_id"]])
                child.setData(0, Qt.UserRole, item["go_id"])
                parent.addChild(child)
            self.bp_tree.addTopLevelItem(parent)
            parent.setExpanded(layer in ("surface", "membrane"))

        warnings = report["manifest"].get("warnings") or []
        tier_note = ("Measured expression is available for this organism."
                     if report["measured_expression_available"] else
                     "No measured expression for this organism: the "
                     "expression column will stay unavailable.")
        self.bp_status.setText(
            f"{report['cell_type_label']} ({report['cell_type']}) in "
            f"{report['species_name']}, tissue: {report['tissue']}. "
            f"{report['compartment_count']} compartments, none loaded yet. "
            f"{tier_note}"
            + (("  " + "  ".join(warnings)) if warnings else ""))
        self.bp_table.setRowCount(0)
        self.bp_detail.setText(
            "Open a compartment to load the proteins annotated to it. The "
            "list is GO annotation for the organism, which is not specific "
            "to the cell type chosen.")

    def _blueprint_compartment_chosen(self, item, column):
        go_id = item.data(0, Qt.UserRole)
        if not go_id:
            return
        self.load_compartment(str(go_id))

    def load_compartment(self, go_id):
        """Fetch the proteins for one compartment, then overlay expression."""
        report = getattr(self, "_blueprint", None)
        if not report:
            QMessageBox.information(
                self, "Blueprint", "Build a blueprint first.")
            return
        manifest = getattr(self, "_blueprint_manifest", None)
        try:
            proteins = blueprint.compartment_proteins(
                go_id, species=report["species"],
                experimental_only=self.bp_experimental.isChecked(),
                offline=self.bp_offline.isChecked(), manifest=manifest)
        except Exception as error:               # pragma: no cover - defensive
            self.bp_detail.setText(explain_error(error))
            return

        if not proteins.get("ok"):
            self.bp_table.setRowCount(0)
            self.bp_detail.setText(proteins.get("error", "Nothing came back."))
            return

        with_expression = blueprint.with_expression(
            proteins, report["cell_type"], species=report["species"],
            tissue=report.get("tissue", "") if report.get("tissue") != "any"
            else "", offline=self.bp_offline.isChecked(), manifest=manifest)
        self._blueprint_rows[go_id] = with_expression
        self._fill_blueprint_table(with_expression)

    def _fill_blueprint_table(self, report):
        rows = report.get("proteins") or []
        self.bp_table.setRowCount(len(rows))
        for index, row in enumerate(rows):
            expression = row.get("expression") or {}
            mean = expression.get("mean")
            shown = "" if mean is None else f"{mean:.4g}"
            if shown and expression.get("percent_expressing") is not None:
                shown += f"  ({expression['percent_expressing']}% of cells)"
            cells = [row.get("symbol", ""), row.get("accession", ""),
                     (row.get("placement") or {}).get("badge", ""),
                     ", ".join(row.get("evidence_codes") or []),
                     shown or "\u2014",
                     expression.get("badge", "")]
            for column, text in enumerate(cells):
                cell = QTableWidgetItem(str(text))
                tip = ((row.get("placement") or {}).get("why", "")
                       if column == 2 else
                       expression.get("why") or expression.get("caution", "")
                       if column in (4, 5) else "")
                if tip:
                    cell.setToolTip(str(tip))
                self.bp_table.setItem(index, column, cell)

        note = report.get("expression_note", "")
        page = ("" if not report.get("is_a_page") else
                f"  Showing {report.get('count', 0)} of "
                f"{report.get('total_available', 0)} annotated proteins: this "
                f"is a page, not the whole compartment.")
        self.bp_detail.setText(
            f"{report.get('compartment') or report.get('go_id')}: "
            f"{report.get('count', 0)} protein(s), curated annotation "
            f"(tier B) for {report.get('species', '')}."
            f"{page}  {note}  {report.get('nothing_found', '')}")

    def compare_species(self):
        """One gene across every organism in the registry."""
        gene = self.bp_compare_gene.text().strip()
        if not gene:
            QMessageBox.information(
                self, "Compare", "Name a gene, such as EGFR.")
            return
        report = getattr(self, "_blueprint", None)
        cell_type = report["cell_type"] if report else ""
        keys = [self.bp_species.itemData(index)
                for index in range(self.bp_species.count())]
        try:
            comparison = blueprint.species_comparison(
                gene, keys, cell_type_term_id=cell_type,
                offline=self.bp_offline.isChecked(),
                manifest=getattr(self, "_blueprint_manifest", None))
        except Exception as error:               # pragma: no cover - defensive
            self.bp_detail.setText(explain_error(error))
            return
        if not comparison.get("ok"):
            self.bp_detail.setText(comparison.get("error", ""))
            return
        self._blueprint_comparison = comparison

        rows = comparison["rows"]
        self.bp_table.setRowCount(len(rows))
        self.bp_table.setHorizontalHeaderLabels(
            ["Organism", "Ortholog", "Type", "Identity", "Expression",
             "Expression tier"])
        for index, row in enumerate(rows):
            ortholog = row.get("ortholog") or {}
            expression = row.get("expression") or {}
            mean = expression.get("mean")
            cells = [
                row["common_name"],
                ortholog.get("target_symbol") or ortholog.get("target_id")
                or ("(reference)" if row["is_source"] else "\u2014"),
                ortholog.get("ortholog_type", "\u2014"),
                ("\u2014" if ortholog.get("identity") is None
                 else f"{ortholog['identity']:.0f}%"),
                "\u2014" if mean is None else f"{mean:.4g}",
                expression.get("badge", ""),
            ]
            for column, text in enumerate(cells):
                cell = QTableWidgetItem(str(text))
                tip = (row.get("ortholog_note", "") if column in (1, 2, 3)
                       else expression.get("why", "") if column in (4, 5)
                       else "")
                if tip:
                    cell.setToolTip(str(tip))
                self.bp_table.setItem(index, column, cell)

        measured = ", ".join(comparison["measured_in"]) or "none"
        inferred = ", ".join(comparison["inferred_only"]) or "none"
        self.bp_detail.setText(
            f"{gene} across {comparison['count']} organism(s). Measured "
            f"expression: {measured}. No measured source: {inferred}. "
            f"{comparison['limitations']}")

    def check_sources(self):
        """Ask every registered resource whether it is answering."""
        from . import core_resources as resources
        report = resources.health_report()
        lines = [f"Checked {report['checked']}",
                 f"{report['answering']} of {report['total']} answering", ""]
        for row in report["resources"]:
            mark = "ok  " if row["ok"] else "no  "
            release = f"  [{row['release']}]" if row.get("release") else ""
            lines.append(f"{mark}{row['name']}{release}")
            lines.append(f"      {row['detail']}")
        lines += ["", report["limitations"]]
        self.detail.setPlainText("\n".join(lines))
        self.views.setCurrentIndex(0)

    def show_cache(self):
        """What is cached, and an offer to clear it."""
        from . import core_cache as cache
        report = cache.status()
        answer = QMessageBox.question(
            self, "Cached online answers",
            f"{report['entries']} cached answer(s), {report['megabytes']} MB "
            f"of a {report['limit_megabytes']} MB limit, "
            f"{report['stale']} past the {report['ttl_days']}-day limit.\n\n"
            f"Folder: {report['folder']}\n\n"
            f"{report['limitations']}\n\nDelete every cached answer?",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if answer == QMessageBox.Yes:
            cleared = cache.clear()
            QMessageBox.information(
                self, "Cache cleared",
                f"{cleared['removed']} answer(s) deleted, "
                f"{cleared['megabytes_freed']} MB freed.\n\n"
                f"{cleared['note']}")

    def export_blueprint(self):
        """Export what is loaded, with the manifest that justifies it."""
        report = getattr(self, "_blueprint", None)
        if not report:
            QMessageBox.information(
                self, "Export", "Build a blueprint first; there is nothing "
                "to export yet.")
            return
        manifest = getattr(self, "_blueprint_manifest", None)
        path, _ = QFileDialog.getSaveFileName(
            self, "Export blueprint",
            f"blueprint_{report['species']}_"
            f"{report['cell_type'].replace(':', '_')}.json",
            "JSON (*.json)")
        if not path:
            return
        payload = {
            "blueprint": {key: value for key, value in report.items()
                          if not key.startswith("_")},
            "compartments_loaded": getattr(self, "_blueprint_rows", {}),
            "species_comparison": getattr(self, "_blueprint_comparison", None),
            "manifest": (manifest.as_dict() if manifest is not None
                         else report.get("manifest")),
            "tier_legend": {tier: data_tiers.EXPLANATION[tier]
                            for tier in data_tiers.TIERS},
        }
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, indent=2, default=str)
        except OSError as error:
            QMessageBox.warning(self, "Export", explain_error(error))
            return
        self.bp_detail.setText(
            f"Written to {path}. The manifest records every query, the "
            f"resource and release each answer came from, which tiers were "
            f"used and every warning raised.")

    def _particle_tab(self):
        """Walk a foreign particle through the cell as a conceptual route."""
        page = QWidget()
        lay = QVBoxLayout(page)
        intro = QLabel(
            "A walkthrough of the routes a cell has for taking something in, "
            "which stages each passes through, and which proteins act at "
            "each stage. It is a way of thinking a scenario through with the "
            "literature's vocabulary and finding what to stain next. It is "
            "<b>not</b> a prediction of what a particular particle will do: "
            "route depends on the corona the particle acquires, the cell "
            "type, the dose and the time, and published work on the same "
            "material in different cells reports different routes.")
        intro.setWordWrap(True)
        intro.setObjectName("hint")
        lay.addWidget(intro)

        box = QGroupBox("The particle — every field may be left unknown")
        form = QFormLayout(box)
        form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        self.particle_kind = QComboBox()
        self.particle_kind.addItem("unspecified")
        for kind in particle_route.PARTICLE_KINDS:
            self.particle_kind.addItem(kind)
        form.addRow("What it is", self.particle_kind)

        self.particle_size = QDoubleSpinBox()
        self.particle_size.setRange(0.0, 100000.0)
        self.particle_size.setDecimals(1)
        self.particle_size.setSuffix(" nm")
        self.particle_size.setSpecialValueText("unspecified")
        self.particle_size.setValue(0.0)
        self.particle_size.setToolTip(
            "The ~500 nm line between engulfment and the smaller endocytic "
            "routes is a convention, not a threshold a cell measures.")
        form.addRow("Size", self.particle_size)

        self.particle_charge = QComboBox()
        self.particle_charge.addItems(["unspecified", "positive", "negative",
                                       "neutral"])
        form.addRow("Surface charge", self.particle_charge)
        self.particle_shape = QLineEdit()
        self.particle_shape.setPlaceholderText("sphere, rod, sheet...")
        form.addRow("Shape", self.particle_shape)
        self.particle_coating = QLineEdit()
        self.particle_coating.setPlaceholderText(
            "antibody, transferrin, PEG, folate, none...")
        form.addRow("Coating or ligand", self.particle_coating)
        self.particle_corona = QComboBox()
        self.particle_corona.addItems(
            ["unspecified", "serum corona assumed", "serum-free, no corona",
             "corona composition unknown"])
        form.addRow("Protein corona", self.particle_corona)
        self.particle_dose = QLineEdit()
        self.particle_dose.setPlaceholderText("e.g. 50 µg/mL")
        form.addRow("Concentration", self.particle_dose)
        self.particle_time = QLineEdit()
        self.particle_time.setPlaceholderText("e.g. 4 h")
        form.addRow("Exposure", self.particle_time)
        self.particle_cell = QComboBox()
        for context in particle_route.CELL_CONTEXTS:
            self.particle_cell.addItem(context)
        form.addRow("Cell", self.particle_cell)
        lay.addWidget(box)

        actions = QHBoxLayout()
        self.btn_particle_run = QPushButton("Walk it through the cell")
        self.btn_particle_run.setObjectName("primary")
        self.btn_particle_run.clicked.connect(self.run_particle)
        self.btn_particle_export = QPushButton("Export the walkthrough...")
        self.btn_particle_export.clicked.connect(self.export_particle)
        actions.addWidget(self.btn_particle_run)
        actions.addWidget(self.btn_particle_export)
        actions.addStretch(1)
        lay.addLayout(actions)

        self.particle_status = QLabel(
            "Fill in what you know and run it. Unknown fields widen the set "
            "of routes rather than narrowing it.")
        self.particle_status.setWordWrap(True)
        self.particle_status.setObjectName("hint")
        lay.addWidget(self.particle_status)

        self.particle_tree = QTreeWidget()
        self.particle_tree.setHeaderLabels(
            ["Stage", "Where", "Proteins", "What to be careful of"])
        self.particle_tree.setColumnWidth(0, 230)
        self.particle_tree.setMinimumHeight(220)
        self.particle_tree.itemSelectionChanged.connect(self._particle_stage_chosen)
        lay.addWidget(self.particle_tree, 3)
        return page

    def _particle_stage_chosen(self):
        """Highlight the compartment the selected stage happens in."""
        items = self.particle_tree.selectedItems()
        if not items:
            return
        key = items[0].data(0, Qt.UserRole)
        if key:
            self.canvas.set_highlights({key})
            self.show_compartment(key)

    def run_particle(self):
        kind = self.particle_kind.currentText()
        size = self.particle_size.value()
        particle = particle_route.Particle(
            kind=kind,
            size_nm=size if size > 0 else None,
            charge=self.particle_charge.currentText(),
            shape=self.particle_shape.text().strip() or "unspecified",
            coating=self.particle_coating.text().strip() or "unspecified",
            corona=self.particle_corona.currentText(),
            concentration=self.particle_dose.text().strip() or "unspecified",
            exposure=self.particle_time.text().strip() or "unspecified",
            cell=self.particle_cell.currentText())
        report = particle_route.walk(particle)
        self._particle_report = report

        self.particle_tree.clear()
        for route in report["routes"]:
            parent = QTreeWidgetItem([route["name"], "", "",
                                      route["arguments_against"]])
            parent.setToolTip(0, route["why_offered"])
            parent.setFirstColumnSpanned(False)
            for stage in route["stages"]:
                child = QTreeWidgetItem([
                    f"{stage['number']}. {stage['name']}",
                    stage["compartment"],
                    "; ".join(stage["proteins"]),
                    " ".join(filter(None, (stage["conditions"],
                                           stage["uncertainty"])))])
                child.setData(0, Qt.UserRole,
                              self._compartment_for(stage["compartment"]))
                child.setToolTip(2, "\n".join(stage["proteins"]))
                parent.addChild(child)
            self.particle_tree.addTopLevelItem(parent)
            parent.setExpanded(True)

        self.particle_status.setText(
            f"{report['route_count']} conceptual route(s) for what was "
            f"specified. {report['cell_note']} {report['label']}")
        self.detail.setHtml(self._cell_html({
            "what_was_specified": report["particle"],
            "left_unspecified": report["unspecified"],
            "cell_context": report["cell_context"],
            "routes_offered": [r["name"] for r in report["routes"]],
            "label": report["label"],
            "method": report["method"],
            "limitations": report["limitations"],
            "reference": report["sources"],
        }))
        if self.shell and getattr(self.shell, "project", None):
            self.shell.project.log_analysis(
                "Cell Viewer",
                f"Live Cell View particle walkthrough: {kind}",
                params=report["particle"],
                result={"routes": [r["name"] for r in report["routes"]],
                        "unspecified": report["unspecified"]},
                provenance=("Rule-based conceptual walkthrough. "
                            + report["label"]))
            self.shell.refresh_history()
        if self.shell:
            self.shell.set_status(
                f"{report['route_count']} conceptual route(s)")

    @staticmethod
    def _compartment_for(name):
        """The atlas compartment a stage's location belongs to, if any."""
        site = cell_locations.match_location(str(name).split("/")[0])
        return site.key if site else ""

    def export_particle(self):
        report = getattr(self, "_particle_report", None)
        if not report:
            QMessageBox.information(self, "BIOINTELLIGENCE",
                                    "Run a walkthrough first.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export the walkthrough", "particle_walkthrough.json",
            "JSON (*.json);;CSV of stages (*.csv)")
        if not isinstance(path, str) or not path:
            return
        import csv
        import json
        if path.lower().endswith(".csv"):
            rows = [{"route": route["name"], "stage": stage["number"],
                     "stage_name": stage["name"],
                     "compartment": stage["compartment"],
                     "proteins": "; ".join(stage["proteins"]),
                     "conditions": stage["conditions"],
                     "uncertainty": stage["uncertainty"],
                     "sources": " | ".join(stage["sources"])}
                    for route in report["routes"] for stage in route["stages"]]
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)
        else:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(report, handle, indent=1, default=str)
        if self.shell:
            self.shell.set_status(f"Walkthrough written to {path}")

    @staticmethod
    def _cell_html(payload):
        """Render a result with the method, the limits and the sources last."""
        head = {k: v for k, v in payload.items()
                if k not in ("method", "limitations", "reference")}
        parts = [f"<pre style='white-space:pre-wrap'>"
                 f"{html.escape(json.dumps(head, indent=1, default=str))}</pre>"]
        for key in ("method", "limitations"):
            if payload.get(key):
                parts.append(f"<p><b>{key.capitalize()}:</b> "
                             f"{html.escape(str(payload[key]))}</p>")
        sources = payload.get("reference") or []
        if sources:
            items = []
            for entry in sources:
                if not isinstance(entry, dict):
                    items.append(f"<li>{html.escape(str(entry))}</li>")
                    continue
                text = entry.get("citation") or entry.get("name", "")
                what = entry.get("what", "")
                doi = entry.get("doi", "")
                items.append("<li>"
                             + (f"<i>{html.escape(str(what))}</i>: " if what else "")
                             + html.escape(str(text))
                             + (f" doi:{html.escape(str(doi))}" if doi else "")
                             + "</li>")
            parts.append("<p style='color:#667'><b>Sources</b></p>"
                         f"<ul style='color:#667'>{''.join(items)}</ul>")
        return "".join(parts)

    def _change_morphology(self):
        key = self.morphology.currentData() or "generic"
        self.canvas.set_morphology(key)
        self.view3d.set_morphology(key)
        self._show_overview()

    def refresh_theme(self):
        """Called when the application theme changes."""
        dark = bool(getattr(self.shell, "dark", False))
        self.canvas.set_dark(dark)
        self.view3d.set_dark(dark)

    def _show_overview(self):
        key = self.morphology.currentData() or "generic"
        shape_set = atlas.get_morphology(key)
        compartments = atlas.compartments_in(key)
        parts = [f"<h3>{shape_set.name}</h3>",
                 f"<p>{shape_set.description}</p>",
                 f"<p><b>{len(compartments)} compartments.</b> "
                 f"Click one in the drawing, or read the list:</p><ul>"]
        for compartment in compartments:
            parts.append(f"<li><b>{compartment.name}</b> &mdash; "
                         f"{compartment.function}</li>")
        parts.append("</ul>")
        if shape_set.absent:
            missing = ", ".join(
                atlas.COMPARTMENTS[k].name for k in shape_set.absent
                if k in atlas.COMPARTMENTS)
            parts.append(f"<p><b>Not drawn for this cell type:</b> {missing}</p>")
        if shape_set.note:
            parts.append(f"<p style='color:#667'>{shape_set.note}</p>")
        self.detail.setHtml("".join(parts))

    def _datasets_tab(self):
        """Where real images of this cell type actually come from.

        The drawing on the other two tabs is a diagram. This tab is the index
        of public repositories that hold microscopy, so the two are never
        confused -- and so a cell type with no listed source says so rather
        than showing a picture that looks like evidence.
        """
        from PySide6.QtWidgets import QFormLayout, QGroupBox, QSpinBox
        from . import core_cell_datasets as datasets

        w = QWidget()
        lay = QVBoxLayout(w)
        intro = QLabel(
            "No image data ships with this application. This is an index of "
            "public repositories and a planner that writes the download "
            "commands, so you fetch the few gigabytes you need instead of "
            "mirroring a collection that runs to hundreds of terabytes.")
        intro.setWordWrap(True)
        intro.setObjectName("hint")
        lay.addWidget(intro)

        box = QGroupBox("Cell type")
        form = QFormLayout(box)
        form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        self.ds_category = QComboBox()
        self.ds_category.addItem("every category", "")
        for name in datasets.CATEGORIES:
            self.ds_category.addItem(name, name)
        self.ds_category.currentIndexChanged.connect(self._ds_fill_cells)
        self.ds_cell = QComboBox()
        self.ds_budget = QSpinBox()
        self.ds_budget.setRange(1, 20000)
        self.ds_budget.setValue(20)
        self.ds_budget.setSuffix(" GB")
        form.addRow("Category", self.ds_category)
        form.addRow("Cell type", self.ds_cell)
        form.addRow("Disk you will allow", self.ds_budget)
        lay.addWidget(box)

        row = QHBoxLayout()
        for label, slot in (("What exists for this cell?", self._ds_coverage),
                            ("Plan a download", self._ds_plan),
                            ("List the repositories", self._ds_repositories)):
            btn = QPushButton(label)
            btn.clicked.connect(slot)
            row.addWidget(btn)
        row.addStretch(1)
        lay.addLayout(row)
        self.ds_out = QTextBrowser()
        self.ds_out.setOpenExternalLinks(True)
        self.ds_out.setMinimumHeight(260)
        lay.addWidget(self.ds_out, 1)
        self._ds_fill_cells()
        return w

    def _ds_fill_cells(self):
        from . import core_cell_datasets as datasets
        wanted = self.ds_category.currentData() or ""
        self.ds_cell.clear()
        for cell in datasets.CELL_LIBRARY:
            if not wanted or cell.category == wanted:
                self.ds_cell.addItem(f"{cell.name}  ({cell.category})", cell.name)

    def _ds_show(self, payload):
        import html
        import json
        self.ds_out.setHtml(
            f"<pre>{html.escape(json.dumps(payload, indent=2, default=str))}</pre>")

    def _ds_coverage(self):
        from . import core_cell_datasets as datasets
        try:
            self._ds_show(datasets.coverage(self.ds_cell.currentData() or ""))
        except Exception as exc:
            self.ds_out.setHtml(f"<p style='color:#b00020'>{explain_error(exc)}</p>")

    def _ds_plan(self):
        from . import core_cell_datasets as datasets
        try:
            self._ds_show(datasets.plan_download(
                [self.ds_cell.currentData() or ""],
                ("raw_image", "volume", "segmentation", "perturbation",
                 "molecular", "reference"),
                budget_gb=float(self.ds_budget.value())))
        except Exception as exc:
            self.ds_out.setHtml(f"<p style='color:#b00020'>{explain_error(exc)}</p>")

    def _ds_repositories(self):
        from . import core_cell_datasets as datasets
        self._ds_show({"summary": datasets.summary(),
                       "repositories": [r.as_row()
                                        for r in datasets.REPOSITORIES.values()]})

    def show_compartment(self, key: str):
        compartment = atlas.get_compartment(key)
        if compartment is None:
            return
        parts = [f"<h3>{compartment.name}</h3>",
                 f"<p>{compartment.function}</p>",
                 "<p><b>Markers</b><br>" + ", ".join(compartment.markers) + "</p>",
                 "<p><b>What is in it</b><br>"
                 + ", ".join(compartment.residents) + "</p>"]
        try:
            rows = atlas.techniques_for(compartment.key)
        except Exception as exc:
            rows = []
            parts.append(f"<p style='color:#b00'>{explain_error(exc)}</p>")
        if rows:
            parts.append("<p><b>How you would actually see it</b></p><ul>")
            for row in rows:
                if row["in_catalogue"]:
                    parts.append(
                        f"<li><b>{row['technique']}</b> &mdash; "
                        f"{row['measures']}<br>"
                        f"<span style='color:#667'>{row['limitation']}</span></li>")
                else:
                    parts.append(f"<li>{row['technique']}</li>")
            parts.append("</ul>")
        parts.append(f"<p style='color:#667'><b>Worth knowing.</b> "
                     f"{compartment.note}</p>")
        parts.append(f"<p style='color:#667'>{atlas.GEOMETRY_NOTE}</p>")
        self.detail.setHtml("".join(parts))
        if self.shell:
            self.shell.set_status(compartment.name)

    def export(self):
        key = self.morphology.currentData() or "cell"
        in_3d = self.views.currentIndex() == 1
        path, _ = QFileDialog.getSaveFileName(
            self, "Save the cell",
            f"{key}_cell." + ("html" if in_3d else "svg"),
            "Interactive 3D page (*.html);;SVG (*.svg);;PNG (*.png)"
            if in_3d else "SVG (*.svg);;PNG (*.png);;Interactive 3D page (*.html)")
        if not path:
            return
        try:
            if path.lower().endswith(".html"):
                # Standalone: Three.js is inlined so the file opens anywhere,
                # not only next to this installation.
                cell3d.write_html(path, key,
                                  dark=bool(getattr(self.shell, "dark", False)),
                                  standalone=True)
            else:
                self.canvas.export_image(path)
        except Exception as exc:
            QMessageBox.warning(self, "Cell Viewer", explain_error(exc))
            return
        if self.shell:
            self.shell.set_status(f"Saved {os.path.basename(path)}.")
