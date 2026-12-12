"""Gene to pathways: type one gene, pick from what contains it, compare picks.

This is the membership half of the Pathways module. The enrichment tabs next
door need a gene list and answer "which pathways are over-represented in my
results?". This tab needs one gene and answers "which pathways is my gene
in?", which no statistical test can do with a single identifier.

The three panes correspond to the three steps the question actually takes:
look the gene up, choose which of the hits matter, then find out how much the
chosen ones overlap -- because curated pathways nest, and a selection that
looks like five findings is often one finding at five levels of detail.
"""
from __future__ import annotations

import csv
import os
import webbrowser

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
    QFileDialog, QFormLayout, QGroupBox, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QMessageBox, QProgressBar, QPushButton, QSpinBox, QSplitter,
    QTableWidget, QTableWidgetItem, QTextBrowser, QVBoxLayout, QWidget,
)

from . import core_gene_ids as gene_ids
from . import core_pathway_db as pdb
from . import core_pathway_download as pdl
from . import core_pathway_pack as pack
from . import core_kegg as kegg
from . import services
from .widgets import JobMixin, explain_error
from .ui_tabs import ScrollTabWidget, ScrollSplitter

LOCAL_SOURCES = ("Reactome", "WikiPathways", "GO")


def _item(text, align_right=False):
    cell = QTableWidgetItem("" if text is None else str(text))
    cell.setFlags(cell.flags() & ~Qt.ItemIsEditable)
    if align_right:
        cell.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
    return cell


class GeneToPathwayTab(QWidget, JobMixin):
    """One gene in, the pathways containing it out, with overlap on request."""

    def __init__(self, shell=None, store_path: str | None = None):
        super().__init__()
        self.shell = shell
        self.store_path = store_path or pdb.default_database_path()
        self.ids_path = os.path.join(
            os.path.dirname(os.path.abspath(self.store_path)),
            "gene_identifiers.sqlite")
        self.store: pdb.PathwayStore | None = None
        self.hits: list[pdb.PathwayRecord] = []
        self.kegg_hits: list[dict] = []
        self.resolution: dict | None = None
        self._build()
        self._open_store()

    # -- construction ------------------------------------------------------

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        title = QLabel("Gene to pathways")
        title.setObjectName("h1")
        root.addWidget(title)
        hint = QLabel(
            "Type one gene and see every curated pathway that contains it. "
            "Tick the pathways you care about, then open the overlap tab to "
            "see which of your picks are the same biology counted twice. "
            "This is a membership lookup from the curated databases, not an "
            "enrichment test — nothing here produces a p-value.")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        root.addWidget(hint)

        split = ScrollSplitter(Qt.Horizontal)
        split.addWidget(self._query_side())
        split.addWidget(self._result_side())
        split.setStretchFactor(0, 0)
        split.setStretchFactor(1, 1)
        split.setSizes([360, 820])
        root.addWidget(split, 1)

    def _query_side(self) -> QWidget:
        side = QWidget()
        lay = QVBoxLayout(side)
        lay.setContentsMargins(0, 8, 10, 0)

        box = QGroupBox("Look up a gene")
        form = QFormLayout(box)
        self.gene = QLineEdit()
        self.gene.setPlaceholderText("TP53, or 7157, or P04637")
        self.gene.setToolTip(
            "A gene symbol, an NCBI gene id or a UniProt accession. Which one "
            "works depends on the identifier the loaded database uses; the "
            "status panel below says which that is.")
        self.gene.returnPressed.connect(self.look_up)
        form.addRow("Gene", self.gene)

        self.species = QComboBox()
        self.species.setToolTip(
            "Filtered against the species each database itself records.")
        form.addRow("Species", self.species)

        self.min_size = QSpinBox()
        self.min_size.setRange(0, 10000)
        self.min_size.setSpecialValueText("no minimum")
        self.min_size.setToolTip("Hide pathways with fewer genes than this.")
        form.addRow("Smallest pathway", self.min_size)

        self.max_size = QSpinBox()
        self.max_size.setRange(0, 10000)
        self.max_size.setSpecialValueText("no maximum")
        self.max_size.setValue(0)
        self.max_size.setToolTip(
            "Hide umbrella pathways. 'Metabolism' holds thousands of genes "
            "and says almost nothing about any one of them.")
        form.addRow("Largest pathway", self.max_size)
        lay.addWidget(box)

        sources = QGroupBox("Databases to search")
        slay = QVBoxLayout(sources)
        self.source_boxes: dict[str, QCheckBox] = {}
        for name in LOCAL_SOURCES:
            check = QCheckBox(name)
            check.setChecked(True)
            self.source_boxes[name] = check
            slay.addWidget(check)
        self.use_kegg = QCheckBox("KEGG (online, nothing stored)")
        self.use_kegg.setToolTip(
            "KEGG is not a public database and cannot be held on disk, so it "
            "is queried live. This is the only source that needs the internet.")
        slay.addWidget(self.use_kegg)
        lay.addWidget(sources)

        self.btn_look = QPushButton("Find pathways for this gene")
        self.btn_look.setObjectName("primary")
        self.btn_look.setMinimumHeight(36)
        self.btn_look.clicked.connect(self.look_up)
        lay.addWidget(self.btn_look)

        row = QHBoxLayout()
        self.btn_all = QPushButton("Tick all")
        self.btn_all.clicked.connect(lambda: self._set_all(True))
        row.addWidget(self.btn_all)
        self.btn_none = QPushButton("Clear ticks")
        self.btn_none.clicked.connect(lambda: self._set_all(False))
        row.addWidget(self.btn_none)
        lay.addLayout(row)

        self.btn_compare = QPushButton("Compare ticked pathways")
        self.btn_compare.setMinimumHeight(32)
        self.btn_compare.clicked.connect(self.compare)
        lay.addWidget(self.btn_compare)

        self.btn_export = QPushButton("Export the pathway list...")
        self.btn_export.clicked.connect(self.export_hits)
        lay.addWidget(self.btn_export)

        status = QGroupBox("Local databases")
        stat = QVBoxLayout(status)
        self.status = QTextBrowser()
        self.status.setOpenExternalLinks(True)
        self.status.setMinimumHeight(160)
        stat.addWidget(self.status)
        self.btn_manage = QPushButton("Download or update databases...")
        self.btn_manage.clicked.connect(self.manage)
        stat.addWidget(self.btn_manage)
        lay.addWidget(status, 1)
        return side

    def _result_side(self) -> QWidget:
        side = QWidget()
        lay = QVBoxLayout(side)
        lay.setContentsMargins(0, 8, 0, 0)

        self.summary = QLabel("Type a gene and press Find.")
        self.summary.setObjectName("hint")
        self.summary.setWordWrap(True)
        lay.addWidget(self.summary)
        self.btn_get_data = QPushButton("Open the data manager to download "
                                        "the pathway databases")
        self.btn_get_data.setObjectName("primary")
        self.btn_get_data.setVisible(False)
        self.btn_get_data.clicked.connect(self._open_data_manager)
        lay.addWidget(self.btn_get_data)

        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(
            ["Use", "Database", "Pathway", "Genes", "Level", "Evidence", "ID"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        head = self.table.horizontalHeader()
        head.setSectionResizeMode(2, QHeaderView.Stretch)
        self.table.setColumnWidth(0, 44)
        self.table.itemSelectionChanged.connect(self._show_selected_detail)
        self.table.cellDoubleClicked.connect(self._open_pathway_page)
        lay.addWidget(self.table, 3)

        self.tabs = ScrollTabWidget()
        self.detail = QTextBrowser()
        self.detail.setOpenExternalLinks(True)
        self.tabs.addTab(self.detail, "Pathway detail")

        self.overlap_view = QTextBrowser()
        self.overlap_view.setOpenExternalLinks(True)
        self.tabs.addTab(self.overlap_view, "Overlap between ticked pathways")

        self.overlap_table = QTableWidget(0, 8)
        self.overlap_table.setHorizontalHeaderLabels(
            ["Pathway A", "Pathway B", "Shared", "Only in A", "Only in B",
             "Jaccard", "Containment", "Overlap is"])
        self.overlap_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.overlap_table.verticalHeader().setVisible(False)
        self.overlap_table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.Stretch)
        self.overlap_table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.Stretch)
        self.tabs.addTab(self.overlap_table, "Overlap table")

        notes = QTextBrowser()
        notes.setHtml(_HOW_TO_READ)
        self.tabs.addTab(notes, "How to read this")
        lay.addWidget(self.tabs, 2)
        return side

    # -- store -------------------------------------------------------------

    def _open_store(self):
        try:
            self.store = pdb.PathwayStore(self.store_path)
        except Exception as exc:                      # a corrupt or locked file
            self.store = None
            self.status.setHtml(
                f"<p style='color:#b00'>The pathway database at "
                f"{self.store_path} could not be opened: {explain_error(exc)}</p>")
            return
        self._refresh_status()

    def _refresh_status(self):
        if self.store is None:
            return
        rows = self.store.sources()
        parts = []
        if not rows:
            parts.append(
                "<p><b>No pathway database is loaded yet.</b> Press "
                "<i>Download or update databases</i> to fetch Reactome, "
                "WikiPathways and the Gene Ontology. They are kept on this "
                "computer, so lookups work with no internet afterwards.</p>")
        else:
            for row in rows:
                parts.append(
                    f"<p style='margin:0 0 6px 0'><b>{row['name']}</b> "
                    f"&mdash; {row['n_pathways']:,} pathways, "
                    f"{row['n_links']:,} memberships<br>"
                    f"<span style='color:#667'>release "
                    f"{row['version'] or 'unknown'}, loaded "
                    f"{(row['retrieved_utc'] or '')[:10]} &middot; "
                    f"{row['licence']}</span></p>")
            parts.append(
                f"<p style='color:#667'>On disk: "
                f"{pdl.human_bytes(self.store.size_on_disk())} at "
                f"{self.store_path}</p>")
        parts.append(self._identifier_status())
        parts.append(
            "<p style='color:#667'>KEGG is never stored here: bulk KEGG "
            "distribution needs a licence arranged through Pathway "
            "Solutions, so the KEGG option queries it live instead.</p>")
        self.status.setHtml("".join(parts))

        current = self.species.currentText()
        self.species.clear()
        self.species.addItem("any species", "")
        for name in self.store.species_available():
            self.species.addItem(name, name)
        if current:
            index = self.species.findText(current)
            if index >= 0:
                self.species.setCurrentIndex(index)

        for name, box in self.source_boxes.items():
            loaded = any(r["name"] == name for r in rows)
            was_available = box.isEnabled()
            box.setEnabled(loaded)
            box.setToolTip("" if loaded else
                           f"{name} is not downloaded yet.")
            if not loaded:
                box.setChecked(False)
            elif not was_available:
                # It has just arrived -- from a download, a folder import or
                # a restored pack. Leaving it unticked would show an empty
                # result for a database that is sitting right there.
                box.setChecked(True)

    def _identifier_status(self) -> str:
        """Whether a typed symbol can reach the id-keyed databases."""
        if not os.path.exists(self.ids_path):
            return ("<p style='color:#b00'>The NCBI gene table is not "
                    "downloaded, so a typed symbol cannot be translated into "
                    "the gene ids Reactome is keyed on. Symbol searches will "
                    "only reach WikiPathways and GO.</p>")
        try:
            with gene_ids.IdentifierIndex(self.ids_path) as index:
                rows = index.sources()
        except Exception as exc:
            return (f"<p style='color:#b00'>The gene identifier table could "
                    f"not be read: {explain_error(exc)}</p>")
        if not rows:
            return ""
        species = ", ".join(
            f"taxon {r['taxon']} ({r['n_genes']:,} genes)" for r in rows)
        return (f"<p style='margin:0 0 6px 0'><b>NCBI gene table</b> &mdash; "
                f"{species}<br><span style='color:#667'>Typed symbols are "
                f"translated to gene ids and accessions before the "
                f"search.</span></p>")

    # -- the lookup --------------------------------------------------------

    def look_up(self):
        gene = self.gene.text().strip()
        if not gene:
            QMessageBox.information(
                self, "BIOINTELLIGENCE",
                "Type a gene symbol, an NCBI gene id or a UniProt accession.")
            return
        wanted = [n for n, b in self.source_boxes.items() if b.isChecked()]
        use_kegg = self.use_kegg.isChecked()
        if not wanted and not use_kegg:
            QMessageBox.information(
                self, "BIOINTELLIGENCE",
                "Tick at least one database to search.")
            return
        if self.store is None and wanted:
            QMessageBox.warning(self, "BIOINTELLIGENCE",
                                "The local pathway database is not open.")
            return

        self.run_job(
            lambda: run_lookup(
                self.store_path, self.ids_path, gene,
                species=self.species.currentData() or "",
                sources=wanted, min_size=self.min_size.value(),
                max_size=self.max_size.value(),
                taxon=_taxon_for(self.species.currentData() or ""),
                use_kegg=use_kegg),
            on_done=self._show_hits, busy=f"Looking up {gene}...",
            buttons=[self.btn_look, self.btn_compare])

    def _show_hits(self, result):
        self.hits = result["local"]
        self.kegg_hits = result["kegg"]
        self.resolution = result.get("resolution")
        gene = result["gene"]
        self.table.setRowCount(0)
        rows = [(h, False) for h in self.hits] + \
               [(h, True) for h in self.kegg_hits]
        self.table.setRowCount(len(rows))
        for r, (hit, online) in enumerate(rows):
            check = QTableWidgetItem()
            check.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled
                           | Qt.ItemIsSelectable)
            check.setCheckState(Qt.Unchecked)
            if online:
                check.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                check.setToolTip(
                    "KEGG pathways cannot join the overlap comparison: their "
                    "gene lists are not held locally.")
            self.table.setItem(r, 0, check)
            if online:
                self.table.setItem(r, 1, _item("KEGG (online)"))
                self.table.setItem(r, 2, _item(hit["name"]))
                self.table.setItem(r, 3, _item("", True))
                self.table.setItem(r, 4, _item(""))
                self.table.setItem(r, 5, _item(""))
                self.table.setItem(r, 6, _item(hit["id"]))
            else:
                self.table.setItem(r, 1, _item(hit.source))
                self.table.setItem(r, 2, _item(hit.name))
                self.table.setItem(r, 3, _item(hit.size, True))
                self.table.setItem(r, 4, _item(
                    "top" if hit.depth == 0 else
                    ("" if hit.depth is None else hit.depth)))
                self.table.setItem(r, 5, _item(hit.evidence))
                self.table.setItem(r, 6, _item(hit.pid))

        counts = {}
        for hit in self.hits:
            counts[hit.source] = counts.get(hit.source, 0) + 1
        if self.kegg_hits:
            counts["KEGG"] = len(self.kegg_hits)
        resolution = result.get("resolution")
        if not rows and not result.get("sources_loaded"):
            # The commonest reason for an empty table is that no database has
            # been downloaded yet. Saying "not found" there is wrong: nothing
            # was searched. This has to be the first thing checked, because
            # every other explanation assumes data that is not present.
            self.summary.setText(
                "<b>No pathway database is installed yet.</b> Nothing was "
                "searched, so this is not a result about " + gene + ".<br>"
                "Open <b>Research Hub &rarr; Data packs</b>, choose a folder "
                "and press <i>Download this profile now</i>. Reactome, GO and "
                "WikiPathways together are about 260 MB. The button below "
                "takes you there.")
            self.detail.setHtml("")
            self.overlap_view.setHtml("")
            self.btn_get_data.setVisible(True)
            return
        self.btn_get_data.setVisible(False)
        if not rows:
            if resolution is None:
                reason = (
                    "That can mean the gene has no curated pathway yet, or "
                    "that the loaded database is keyed on an identifier this "
                    "text is not — Reactome's mapping files use NCBI "
                    "gene ids and UniProt accessions, WikiPathways and GO "
                    "use symbols. Download the NCBI gene table in <i>Download "
                    "or update databases</i> and the translation happens "
                    "automatically.")
            else:
                reason = (f"Searched as: {', '.join(result['queries'])}. No "
                          f"pathway in the selected databases lists any of "
                          f"them.")
            message = (f"<b>{gene}</b> was not found. " + reason +
                       " No symbol is guessed at, because quietly matching a "
                       "similar one would put another gene's pathways on "
                       "screen with nothing to show it had happened.")
        else:
            breakdown = ", ".join(f"{n} from {s}" for s, n in
                                  sorted(counts.items()))
            smallest = min((h.size for h in self.hits if h.size), default=0)
            message = (f"<b>{gene}</b> is in {len(rows)} "
                       f"pathway{'' if len(rows) == 1 else 's'} "
                       f"({breakdown}). The most specific has {smallest} "
                       f"gene{'' if smallest == 1 else 's'}; pathways are "
                       f"listed smallest first because a small pathway says "
                       f"more about one gene than a large one does.")
        lab = result.get("lab_name")
        if lab:
            colour = "#b00" if lab.get("ambiguous") else "#667"
            message += (f"<br><span style='color:{colour}'>"
                        f"{lab['note'] or ''} Searched as "
                        f"{', '.join(lab['symbols'])}.</span>")
        # The resolution note belongs outside the found/not-found branch: an
        # ambiguous query is a caution either way.
        if resolution and resolution["note"]:
            uncertain = bool(resolution.get("ambiguous")
                             or (resolution.get("aliases")
                                 and not resolution.get("official")))
            note = resolution["note"]
            if rows and resolution.get("official") and not uncertain:
                note += f" Searched as {', '.join(result['queries'])}."
            message += (f"<br><span style='color:"
                        f"{'#b00' if uncertain else '#667'}'>{note}</span>")
        if result["problems"]:
            message += "<br><span style='color:#b00'>" + \
                " &middot; ".join(result["problems"]) + "</span>"
        self.summary.setText(message)
        self.detail.setHtml(
            "<p>Click a row to see the pathway, its place in the hierarchy "
            "and its gene list.</p>" if rows else "")
        self.overlap_view.setHtml("")
        self.overlap_table.setRowCount(0)
        if self.shell:
            self.shell.set_status(f"{len(rows)} pathways for {gene}.")

    # -- detail ------------------------------------------------------------

    def _open_data_manager(self):
        shell = getattr(self, "shell", None)
        if shell is None or not hasattr(shell, "go"):
            return
        from . import shell as shell_module
        shell.go(shell_module.PAGE_INDEX["Research Hub"])
        hub = getattr(shell, "research_hub_panel", None)
        if hub is not None and hasattr(hub, "tabs"):
            for i in range(hub.tabs.count()):
                if "data" in hub.tabs.tabText(i).lower():
                    hub.tabs.setCurrentIndex(i)
                    break

    def _row_record(self, row):
        if row < 0 or row >= len(self.hits):
            return None
        return self.hits[row]

    def _show_selected_detail(self):
        rows = {i.row() for i in self.table.selectedIndexes()}
        if len(rows) != 1:
            return
        row = rows.pop()
        record = self._row_record(row)
        if record is None:
            if row - len(self.hits) < len(self.kegg_hits):
                entry = self.kegg_hits[row - len(self.hits)]
                self.detail.setHtml(
                    f"<h3>{entry['name']}</h3>"
                    f"<p>KEGG {entry['id']} &middot; "
                    f"<a href='{entry['url']}'>open at kegg.jp</a></p>"
                    f"<p style='color:#667'>{entry['licence']}</p>"
                    f"<p>KEGG gene lists are not held on this computer, so "
                    f"this pathway cannot take part in the overlap "
                    f"comparison. Its members can be read on the KEGG page.</p>")
            return
        self.detail.setHtml(self._detail_html(record))

    def _detail_html(self, record):
        store = self.store
        parts = [f"<h3>{record.name}</h3>",
                 f"<p>{record.source} {record.pid}"]
        if record.species:
            parts.append(f" &middot; {record.species}")
        if record.url:
            parts.append(f" &middot; <a href='{record.url}'>open the source page</a>")
        parts.append(f"</p><p><b>{record.size}</b> "
                     f"gene{'' if record.size == 1 else 's'}.</p>")

        if store is not None:
            routes = store.path_to_top(record.source, record.pid)
            if routes and len(routes[0]) > 1:
                parts.append("<p><b>Where it sits</b><br>")
                parts.append(" &larr; ".join(routes[0]))
                parts.append("</p>")
                if len(routes) > 1:
                    parts.append(
                        f"<p style='color:#667'>It has {len(routes)} routes to "
                        f"the top of the {record.source} hierarchy, so it is "
                        f"reached from more than one branch.</p>")
            labels = store.gene_labels(record.source, record.pid)
            shown = sorted(labels.values())
            parts.append("<p><b>Genes</b><br>")
            parts.append(", ".join(shown[:400]))
            if len(shown) > 400:
                parts.append(f" &hellip; and {len(shown) - 400} more")
            parts.append("</p>")
        parts.append(
            "<p style='color:#667'>Membership is curation. A gene missing "
            "from this list means no curator has placed it here, not that it "
            "has no role.</p>")
        return "".join(parts)

    def _open_pathway_page(self, row, _column):
        record = self._row_record(row)
        url = record.url if record else (
            self.kegg_hits[row - len(self.hits)]["url"]
            if row - len(self.hits) < len(self.kegg_hits) else "")
        if url:
            webbrowser.open(url)

    # -- selection and comparison -----------------------------------------

    def _set_all(self, on):
        for row in range(min(self.table.rowCount(), len(self.hits))):
            item = self.table.item(row, 0)
            if item is not None and item.flags() & Qt.ItemIsUserCheckable:
                item.setCheckState(Qt.Checked if on else Qt.Unchecked)

    def ticked(self) -> list[tuple[str, str]]:
        out = []
        for row in range(min(self.table.rowCount(), len(self.hits))):
            item = self.table.item(row, 0)
            if item is not None and item.checkState() == Qt.Checked:
                record = self.hits[row]
                out.append((record.source, record.pid))
        return out

    def compare(self):
        picks = self.ticked()
        if len(picks) < 2:
            QMessageBox.information(
                self, "BIOINTELLIGENCE",
                "Tick at least two pathways in the Use column, then compare. "
                "Overlap is a comparison, so one pathway is not enough.")
            return
        store_path = self.store_path

        def work():
            with pdb.PathwayStore(store_path) as store:
                return pdb.overlap_report(store, picks)

        self.run_job(work, on_done=self._show_overlap,
                     busy="Comparing pathways...",
                     buttons=[self.btn_look, self.btn_compare])

    def _show_overlap(self, report):
        pairs = report["pairs"]
        self.overlap_table.setRowCount(len(pairs))
        for r, pair in enumerate(pairs):
            self.overlap_table.setItem(r, 0, _item(f"{pair.a_name} ({pair.a_source})"))
            self.overlap_table.setItem(r, 1, _item(f"{pair.b_name} ({pair.b_source})"))
            self.overlap_table.setItem(r, 2, _item(pair.shared, True))
            self.overlap_table.setItem(r, 3, _item(pair.a_only, True))
            self.overlap_table.setItem(r, 4, _item(pair.b_only, True))
            self.overlap_table.setItem(r, 5, _item(f"{pair.jaccard:.3f}", True))
            self.overlap_table.setItem(r, 6, _item(f"{pair.containment:.3f}", True))
            self.overlap_table.setItem(r, 7, _item(pair.reason))

        parts = [f"<h3>{len(report['pathways'])} pathways compared</h3>"]
        parts.append(
            f"<p>Their gene counts add up to <b>{report['sum_of_sizes']}</b>, "
            f"but only <b>{report['union_size']}</b> distinct genes are "
            f"involved — <b>{report['double_counted']}</b> are counted "
            f"more than once.</p>")
        common = report["in_every_selected_pathway"]
        if common:
            parts.append(
                f"<p><b>In every pathway you ticked:</b> "
                f"{', '.join(common[:80])}"
                f"{' &hellip;' if len(common) > 80 else ''}</p>")

        groups = report["redundancy_groups"]
        if groups:
            parts.append("<h4>Picks that say the same thing</h4><ul>")
            for group in groups:
                parts.append(
                    f"<li>Keep <b>{group['keep']}</b>; "
                    f"{', '.join(group['redundant_with_it'])} "
                    f"{'adds' if len(group['redundant_with_it']) == 1 else 'add'} "
                    f"no independent evidence.<br>"
                    f"<span style='color:#667'>{group['why']}</span></li>")
            parts.append("</ul>")
        else:
            parts.append(
                "<p>No pick is substantially contained in another, so each "
                "one is carrying its own information.</p>")

        by_reason: dict[str, list] = {}
        for pair in pairs:
            by_reason.setdefault(pair.reason, []).append(pair)
        titles = {
            "hierarchy": "Overlap that is just the hierarchy",
            "cross-database": "The same biology from two databases",
            "crosstalk": "Genuinely shared components",
            "none": "No shared genes",
        }
        for reason in ("crosstalk", "hierarchy", "cross-database", "none"):
            group = by_reason.get(reason)
            if not group:
                continue
            parts.append(f"<h4>{titles[reason]}</h4><ul>")
            for pair in group[:40]:
                parts.append(
                    f"<li><b>{pair.a_name}</b> and <b>{pair.b_name}</b> share "
                    f"{pair.shared} gene{'' if pair.shared == 1 else 's'} "
                    f"({pair.containment:.0%} of the smaller one).<br>"
                    f"<span style='color:#667'>{pair.detail}</span>")
                if pair.shared_genes:
                    parts.append(
                        f"<br><span style='color:#667'>Shared: "
                        f"{', '.join(pair.shared_genes)}</span>")
                parts.append("</li>")
            parts.append("</ul>")

        parts.append(f"<h4>Method</h4><p>{report['method']}</p>")
        parts.append("<h4>Limitations</h4><ul>")
        for limit in report["limitations"]:
            parts.append(f"<li>{limit}</li>")
        parts.append("</ul>")
        self.overlap_view.setHtml("".join(parts))
        self.tabs.setCurrentWidget(self.overlap_view)
        if self.shell:
            self.shell.set_status(
                f"{report['double_counted']} genes counted more than once "
                f"across {len(report['pathways'])} pathways.")

    # -- export and database management -----------------------------------

    def export_hits(self):
        if not self.hits and not self.kegg_hits:
            QMessageBox.information(self, "BIOINTELLIGENCE",
                                    "Look a gene up first.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Save the pathway list", "pathways.csv", "CSV (*.csv)")
        if not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["source", "id", "pathway", "genes_in_pathway",
                                 "hierarchy_depth", "evidence", "species",
                                 "url"])
                for hit in self.hits:
                    writer.writerow([hit.source, hit.pid, hit.name, hit.size,
                                     "" if hit.depth is None else hit.depth,
                                     hit.evidence, hit.species, hit.url])
                for hit in self.kegg_hits:
                    writer.writerow(["KEGG", hit["id"], hit["name"], "", "",
                                     "", hit.get("organism", ""), hit["url"]])
        except OSError as exc:
            self.show_error(explain_error(exc))
            return
        if self.shell:
            self.shell.set_status(f"Saved {os.path.basename(path)}.")

    def manage(self):
        # Close this tab's connection before the dialog can restore or
        # rebuild the database. Windows will not replace a file that another
        # connection still has open, so restoring a pack failed there with
        # "Access is denied" while the same steps worked on Linux.
        if self.store is not None:
            self.store.close()
            self.store = None
        dialog = DatabaseManagerDialog(self, self.store_path)
        dialog.exec()
        self._open_store()


def run_lookup(store_path, ids_path, gene, species="", sources=(),
               min_size=0, max_size=0, taxon=9606, use_kegg=False) -> dict:
    """One gene to its pathways. Runs on the thread pool, so it opens its own
    connections: sqlite3 objects belong to the thread that made them.

    Reactome's membership files are keyed on gene ids and accessions, so a
    typed symbol is translated before the search. The identifier index is
    optional -- without it the text is used as typed, which still reaches the
    symbol-keyed sources, and the panel says that is what happened.
    """
    problems = []
    resolution = None
    queries = [gene]
    lab = None
    # A lab types pJNK and cFos, which are not gene symbols. Translate before
    # searching, and keep the note so the screen says what was searched.
    try:
        from . import core_lab_names
        lab = core_lab_names.resolve(gene)
        if lab["symbols"]:
            for symbol in lab["symbols"]:
                if symbol not in queries:
                    queries.append(symbol)
    except Exception:
        lab = None
    if ids_path and os.path.exists(ids_path):
        try:
            with gene_ids.IdentifierIndex(ids_path) as index:
                resolution = index.resolve(gene, taxon)
            for value in resolution["identifiers"]:
                if value not in queries:
                    queries.append(value)
        except Exception as exc:
            problems.append(f"Identifier lookup: {explain_error(exc)}")

    local: list[pdb.PathwayRecord] = []
    if sources:
        seen = set()
        with pdb.PathwayStore(store_path) as store:
            for query in queries:
                for hit in store.pathways_for_gene(
                        query, species=species, sources=list(sources),
                        min_size=min_size, max_size=max_size):
                    key = (hit.source, hit.pid)
                    if key not in seen:
                        seen.add(key)
                        local.append(hit)
        local.sort(key=lambda p: (p.size, p.name.lower()))

    online: list[dict] = []
    if use_kegg:
        organism = kegg.ORGANISM_BY_TAXON.get(taxon, "hsa")
        try:
            online = kegg.lookup(gene, organism).get("pathways", [])
        except Exception as exc:
            problems.append(f"KEGG: {explain_error(exc)}")
    # Whether anything was searched at all. An empty table means something
    # different when no database is loaded than when one is, so the two are
    # not allowed to look the same on screen.
    loaded = False
    try:
        with pdb.PathwayStore(store_path) as probe:
            loaded = bool(probe.sources())
    except Exception:
        loaded = False
    return {"local": local, "kegg": online, "problems": problems,
            "gene": gene, "resolution": resolution, "queries": queries,
            "sources_loaded": loaded or bool(use_kegg),
            "lab_name": lab if (lab and lab.get("symbols")) else None}


def _taxon_for(species_name: str) -> int:
    """Best-effort NCBI taxon for a species string a database printed."""
    text = (species_name or "").strip().lower()
    for label, taxon in services.COMMON_SPECIES:
        latin = label.split(" (")[0].lower()
        if text and (text in latin or latin in text):
            return taxon
    return 9606


_HOW_TO_READ = """
<h3>What this tab does</h3>
<p>It asks the curated databases a membership question: which pathways list
this gene as a participant. That is a lookup, so the answer is as complete as
the curation behind it and no more. There is no statistic involved and no
p-value, because a single gene gives nothing to test.</p>

<h3>Why pathways overlap</h3>
<p>Curated databases are hierarchies. In Reactome, a gene annotated to
"p53-Dependent G1 DNA Damage Response" is also annotated to the DNA damage
branch above it and to "Cell Cycle" above that. So three hits can be one
annotation seen at three zoom levels. The overlap tab separates:</p>
<ul>
<li><b>hierarchy</b> &mdash; one pathway contains the other. Expected, and not
a result.</li>
<li><b>cross-database</b> &mdash; two databases curate the same biology. One
finding with two names.</li>
<li><b>crosstalk</b> &mdash; neither contains the other, yet they share
components. This is the overlap worth reading.</li>
</ul>

<h3>Containment, not just Jaccard</h3>
<p>A 20-gene pathway sitting entirely inside a 400-gene one has a Jaccard
index of 0.05, which looks like near-independence and is the opposite of the
truth. Containment (shared divided by the smaller pathway) is what flags a
redundant pick, so that is what the grouping uses.</p>

<h3>Identifiers</h3>
<p>Each source is keyed on what it publishes: Reactome's mapping files on
NCBI gene ids and UniProt accessions, WikiPathways and GO on symbols. A
symbol that misses in Reactome is reported as a miss rather than guessed at
&mdash; mapping a similar symbol onto a different gene would be a silent
error, which is worse than an empty table.</p>

<h3>Where the data comes from</h3>
<p>Reactome, WikiPathways and the Gene Ontology publish open bulk downloads,
so they are held on this computer and work offline. KEGG does not: bulk
distribution requires a licence arranged through Pathway Solutions, and KEGG
states it is not a public database. KEGG is therefore queried live and never
stored, and it is the only part of this tab that needs the internet.</p>
"""


class DatabaseManagerDialog(QDialog, JobMixin):
    """Download the pathway databases that may be kept on disk."""

    def __init__(self, parent=None, store_path: str | None = None):
        super().__init__(parent)
        self.shell = getattr(parent, "shell", None)
        self.store_path = store_path or pdb.default_database_path()
        self.folder = os.path.join(
            os.path.dirname(os.path.abspath(self.store_path)), "downloads")
        self.ids_path = getattr(parent, "ids_path", None) or os.path.join(
            os.path.dirname(os.path.abspath(self.store_path)),
            "gene_identifiers.sqlite")
        self.setWindowTitle("Pathway databases")
        self.resize(720, 560)
        self._build()

    def _build(self):
        lay = QVBoxLayout(self)
        intro = QLabel(
            "These databases publish open bulk downloads, so a copy is kept "
            "on this computer and every lookup afterwards works without the "
            "internet. Each file's size is reported by its own server as the "
            "transfer starts rather than guessed here. For planning: the "
            "downloads are a few hundred megabytes in total, mostly "
            "Reactome's two membership files, and the database built from "
            "them is of the same order again. Allow about 1 GB and there "
            "will be room to spare.")
        intro.setWordWrap(True)
        lay.addWidget(intro)

        form = QFormLayout()
        self.folder_label = QLineEdit(self.folder)
        self.folder_label.setReadOnly(True)
        pick = QPushButton("Change...")
        pick.clicked.connect(self._pick_folder)
        row = QHBoxLayout()
        row.addWidget(self.folder_label, 1)
        row.addWidget(pick)
        holder = QWidget()
        holder.setLayout(row)
        form.addRow("Downloads folder", holder)

        self.wp_species = QComboBox()
        for name in pdl.WIKIPATHWAYS_SPECIES:
            self.wp_species.addItem(name.replace("_", " "), name)
        form.addRow("WikiPathways species", self.wp_species)

        self.taxon = QComboBox()
        for label, value in services.COMMON_SPECIES:
            self.taxon.addItem(label, value)
        self.taxon.setToolTip(
            "Which species' NCBI gene table to fetch. Identifier translation "
            "is per species: human TP53 and mouse Trp53 are different genes.")
        form.addRow("Gene table species", self.taxon)

        self.gaf_name = QLineEdit("HUMAN-uniprot.gaf.gz")
        self.gaf_name.setToolTip(
            "Checked against the Gene Ontology's own listing before any "
            "download starts; if the name has changed, the error names the "
            "files that are actually there.")
        form.addRow("GO annotation file", self.gaf_name)
        lay.addLayout(form)

        self.want_reactome = QCheckBox(
            "Reactome — pathways, hierarchy and gene membership")
        self.want_reactome.setChecked(True)
        self.want_wiki = QCheckBox(
            "WikiPathways — community-curated pathways for one species")
        self.want_wiki.setChecked(True)
        self.want_go = QCheckBox(
            "Gene Ontology — biological process terms with evidence codes")
        self.want_ids = QCheckBox(
            "NCBI gene table — lets a typed symbol reach Reactome")
        self.want_ids.setChecked(True)
        self.want_ids.setToolTip(
            "Reactome's membership files are keyed on NCBI gene ids and "
            "UniProt accessions. Without this table, typing TP53 finds "
            "nothing in Reactome even though gene 7157 is in three of its "
            "pathways.")
        for box in (self.want_reactome, self.want_wiki, self.want_go,
                    self.want_ids):
            lay.addWidget(box)

        self.weak_evidence = QCheckBox(
            "Include GO annotations inferred electronically (IEA)")
        self.weak_evidence.setToolTip(
            "IEA annotations are transferred by machine with no curator "
            "statement about this gene. They are the bulk of GO and are left "
            "out by default so a lookup is not dominated by them.")
        lay.addWidget(self.weak_evidence)

        self.space = QLabel("")
        self.space.setObjectName("hint")
        lay.addWidget(self.space)
        self._show_space()

        self.bar = QProgressBar()
        self.bar.setVisible(False)
        lay.addWidget(self.bar)
        self.log = QTextBrowser()
        lay.addWidget(self.log, 1)

        offline = QGroupBox("No internet here, or keeping a copy")
        olay = QVBoxLayout(offline)
        note = QLabel(
            "The data does not have to come from this computer's internet "
            "connection, and once built it never has to be built again.")
        note.setWordWrap(True)
        note.setObjectName("hint")
        olay.addWidget(note)
        row = QHBoxLayout()
        self.btn_folder = QPushButton("Import from files I already have...")
        self.btn_folder.setToolTip(
            "Point at a folder of files downloaded any way at all — a "
            "browser, a colleague, a USB stick. Each file is recognised by "
            "what is inside it, not by its name, so renamed downloads still "
            "work. Nothing is fetched.")
        self.btn_folder.clicked.connect(self.import_folder)
        row.addWidget(self.btn_folder)
        self.btn_save = QPushButton("Save a copy I can keep...")
        self.btn_save.setToolTip(
            "Write the finished databases into one file with a manifest and "
            "checksums. Copy it anywhere; restore it on any machine, any "
            "time, with no internet.")
        self.btn_save.clicked.connect(self.save_pack)
        row.addWidget(self.btn_save)
        self.btn_load = QPushButton("Restore a saved copy...")
        self.btn_load.clicked.connect(self.load_pack)
        row.addWidget(self.btn_load)
        olay.addLayout(row)
        lay.addWidget(offline)

        buttons = QDialogButtonBox()
        self.btn_go = buttons.addButton("Download and import",
                                        QDialogButtonBox.AcceptRole)
        self.btn_go.clicked.connect(self.start)
        close = buttons.addButton(QDialogButtonBox.Close)
        close.clicked.connect(self.reject)
        lay.addWidget(buttons)

    # -- offline paths -----------------------------------------------------

    def _all_buttons(self):
        return [self.btn_go, self.btn_folder, self.btn_save, self.btn_load]

    def import_folder(self):
        folder = QFileDialog.getExistingDirectory(
            self, "Which folder holds the downloaded files?", self.folder)
        if not folder:
            return
        try:
            found = pack.survey(folder)
        except pack.PackError as exc:
            QMessageBox.warning(self, "BIOINTELLIGENCE", explain_error(exc))
            return
        usable = [f for f in found if f["format"]]
        if not usable:
            QMessageBox.information(
                self, "BIOINTELLIGENCE",
                f"None of the {len(found)} file(s) in that folder was "
                f"recognised as pathway data. Expected Reactome mapping or "
                f"hierarchy files, a GMT, a GAF, go-basic.obo or an NCBI "
                f"gene_info file — under any name, plain or gzipped.")
            return
        listing = "\n".join(
            f"  {f['name']}  —  {f['description']}" for f in usable)
        skipped = [f["name"] for f in found if not f["format"]]
        if skipped:
            listing += ("\n\nNot recognised, and will be left alone:\n  "
                        + ", ".join(skipped))
        answer = QMessageBox.question(
            self, "BIOINTELLIGENCE",
            f"Import these {len(usable)} file(s)?\n\n{listing}\n\n"
            f"This replaces whatever is currently loaded for those databases.",
            QMessageBox.Yes | QMessageBox.No)
        if answer != QMessageBox.Yes:
            return
        self.bar.setVisible(True)
        self.bar.setRange(0, 0)
        store_path, ids_path = self.store_path, self.ids_path
        taxon = self.taxon.currentData()
        weak = self.weak_evidence.isChecked()
        self.run_job(
            lambda: pack.import_folder(folder, store_path, ids_path,
                                       taxon=taxon,
                                       include_weak_evidence=weak),
            on_done=self._folder_done, busy="Importing from files...",
            buttons=self._all_buttons())

    def _folder_done(self, report):
        self.bar.setVisible(False)
        for line in report["log"]:
            self._say(line)
        if report["unrecognised"]:
            self._say("<p style='color:#667'>Left alone (not recognised): "
                      + ", ".join(report["unrecognised"]) + "</p>")
        if report["errors"]:
            self._say("<p style='color:#b00'><b>Problems</b><br>"
                      + "<br>".join(report["errors"]) + "</p>")
        self._say(f"<p>Database now "
                  f"{pdl.human_bytes(report['database_bytes'])}.</p>")

    def save_pack(self):
        target, _ = QFileDialog.getSaveFileName(
            self, "Save the databases",
            os.path.join(self.folder, "BIOINTELLIGENCE_pathways.zip"),
            "Pathway pack (*.zip)")
        if not target:
            return
        store_path, ids_path = self.store_path, self.ids_path
        self.bar.setVisible(True)
        self.bar.setRange(0, 0)
        self.run_job(
            lambda: pack.export_pack(target, store_path, ids_path),
            on_done=self._save_done, busy="Writing the pack...",
            buttons=self._all_buttons())

    def _save_done(self, result):
        self.bar.setVisible(False)
        self._say(f"<p>Saved {pdl.human_bytes(result['bytes'])} to "
                  f"{result['path']}<br><span style='color:#667'>Keep this "
                  f"file. Restoring it needs no internet and no download, "
                  f"however long from now.</span></p>")

    def load_pack(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Which saved copy?", self.folder, "Pathway pack (*.zip)")
        if not path:
            return
        try:
            manifest = pack.read_manifest(path)
        except pack.PackError as exc:
            QMessageBox.warning(self, "BIOINTELLIGENCE", explain_error(exc))
            return
        answer = QMessageBox.question(
            self, "BIOINTELLIGENCE",
            f"Restore this pack? It replaces the databases currently "
            f"loaded.\n\n{pack.describe_pack(manifest)}",
            QMessageBox.Yes | QMessageBox.No)
        if answer != QMessageBox.Yes:
            return
        store_path, ids_path = self.store_path, self.ids_path
        self.bar.setVisible(True)
        self.bar.setRange(0, 0)
        self.run_job(
            lambda: pack.import_pack(path, store_path, ids_path),
            on_done=self._load_done, busy="Restoring...",
            buttons=self._all_buttons())

    def _load_done(self, result):
        self.bar.setVisible(False)
        self._say("<p>Restored:<br>"
                  + "<br>".join(pack.describe_pack(result["manifest"])
                                .splitlines()) + "</p>")

    def _pick_folder(self):
        chosen = QFileDialog.getExistingDirectory(
            self, "Where should the downloads be kept?", self.folder)
        if chosen:
            self.folder = chosen
            self.folder_label.setText(chosen)
            self._show_space()

    def _show_space(self):
        free = pdl.free_space(self.folder)
        self.space.setText(
            f"{pdl.human_bytes(free)} free where the downloads will go."
            if free else "")

    def _say(self, line):
        self.log.append(line)

    def start(self):
        if not (self.want_reactome.isChecked() or self.want_wiki.isChecked()
                or self.want_go.isChecked() or self.want_ids.isChecked()):
            QMessageBox.information(self, "BIOINTELLIGENCE",
                                    "Tick at least one database.")
            return
        self.btn_go.setEnabled(False)
        self.bar.setVisible(True)
        self.bar.setRange(0, 0)
        folder = self.folder
        store_path = self.store_path
        want = {"reactome": self.want_reactome.isChecked(),
                "wiki": self.want_wiki.isChecked(),
                "go": self.want_go.isChecked(),
                "ids": self.want_ids.isChecked()}
        species = self.wp_species.currentData()
        gaf = self.gaf_name.text().strip()
        weak = self.weak_evidence.isChecked()
        taxon = self.taxon.currentData()
        ids_path = self.ids_path

        def work():
            return _download_and_import(folder, store_path, want, species,
                                        gaf, weak, ids_path, taxon)

        self.run_job(work, on_done=self._finished,
                     busy="Downloading pathway databases...",
                     buttons=[self.btn_go])

    def _finished(self, report):
        self.bar.setVisible(False)
        self.btn_go.setEnabled(True)
        for line in report["log"]:
            self._say(line)
        if report["errors"]:
            self._say("<p style='color:#b00'><b>Problems</b><br>"
                      + "<br>".join(report["errors"]) + "</p>")
        self._show_space()


def _download_and_import(folder, store_path, want, species, gaf_name,
                         include_weak, ids_path=None, taxon=9606):
    """Fetch and import, off the UI thread. Returns a log rather than raising,
    so one failed source does not discard the ones that worked."""
    log = []
    errors = []
    os.makedirs(folder, exist_ok=True)
    with pdb.PathwayStore(store_path) as store:
        if want.get("reactome"):
            try:
                plan = pdl.reactome_plan()
                paths = {}
                for item in plan:
                    target = os.path.join(folder, item["name"])
                    got = pdl.download(item["url"], target)
                    paths[item["kind"]] = paths.get(item["kind"], [])
                    paths[item["kind"]].append((item, target))
                    log.append(f"Reactome {item['name']}: "
                               f"{pdl.human_bytes(got['bytes'])} in "
                               f"{got['seconds']}s")
                store.drop_source("Reactome")
                for item, target in paths.get("pathways", []):
                    with pdl.open_maybe_gzip(target) as handle:
                        n = pdb.import_reactome_pathways(store, handle)
                    log.append(f"Reactome: {n:,} pathway names")
                for item, target in paths.get("relations", []):
                    with pdl.open_maybe_gzip(target) as handle:
                        n = pdb.import_reactome_relations(store, handle)
                    log.append(f"Reactome: {n:,} parent/child links")
                for item, target in paths.get("mapping", []):
                    with pdl.open_maybe_gzip(target) as handle:
                        result = pdb.import_reactome_mapping(
                            store, handle, id_type=item["identifier"])
                    log.append(f"Reactome {item['identifier']}: "
                               f"{result['rows_kept']:,} memberships "
                               f"(columns read as {result['layout']})")
                store.record_source("Reactome", version="current",
                                    url=pdl.REACTOME_BASE)
            except Exception as exc:
                errors.append(f"Reactome: {explain_error(exc)}")

        if want.get("wiki"):
            try:
                item = pdl.wikipathways_plan(species)
                target = os.path.join(folder, item["name"])
                got = pdl.download(item["url"], target)
                log.append(f"WikiPathways {item['name']}: "
                           f"{pdl.human_bytes(got['bytes'])}")
                store.drop_source("WikiPathways")
                with pdl.open_maybe_gzip(target) as handle:
                    result = pdb.import_gmt(store, handle)
                log.append(f"WikiPathways: {result['pathways']:,} pathways, "
                           f"{result['links']:,} memberships")
                store.record_source("WikiPathways", version=item["version"],
                                    url=item["url"])
            except Exception as exc:
                errors.append(f"WikiPathways: {explain_error(exc)}")

        if want.get("go"):
            try:
                plan = pdl.go_plan(gaf_name or "HUMAN-uniprot.gaf.gz")
                files = {}
                for item in plan:
                    target = os.path.join(folder, item["name"])
                    got = pdl.download(item["url"], target)
                    files[item["kind"]] = target
                    log.append(f"GO {item['name']}: "
                               f"{pdl.human_bytes(got['bytes'])}")
                store.drop_source("GO")
                parsed = {"names": {}, "relations": []}
                if "obo" in files:
                    with pdl.open_maybe_gzip(files["obo"]) as handle:
                        parsed = pdb.parse_obo(handle)
                    pdb.import_obo_relations(store, parsed)
                    log.append(f"GO: {len(parsed['names']):,} term names, "
                               f"{len(parsed['relations']):,} hierarchy links")
                if "gaf" in files:
                    with pdl.open_maybe_gzip(files["gaf"]) as handle:
                        result = pdb.import_gaf(
                            store, handle, obo_names=parsed["names"],
                            include_weak_evidence=include_weak)
                    log.append(
                        f"GO: {result['pathways']:,} biological process terms, "
                        f"{result['links']:,} memberships "
                        f"({result['dropped_negative']:,} NOT-qualified and "
                        f"{result['dropped_weak_evidence']:,} machine-inferred "
                        f"annotations left out)")
                store.record_source("GO", version="current", url=pdl.GO_OBO)
            except Exception as exc:
                errors.append(f"Gene Ontology: {explain_error(exc)}")

        log.append(f"Database now {pdl.human_bytes(store.size_on_disk())} "
                   f"at {store_path}")

    if want.get("ids") and ids_path:
        try:
            item = pdl.gene_info_plan(taxon)
            target = os.path.join(folder, item["name"])
            got = pdl.download(item["url"], target)
            log.append(f"NCBI {item['name']}: "
                       f"{pdl.human_bytes(got['bytes'])}")
            with gene_ids.IdentifierIndex(ids_path) as index:
                with pdl.open_maybe_gzip(target) as handle:
                    result = index.load_gene_info(handle, taxon,
                                                  file_name=item["name"])
            log.append(f"NCBI gene table: {result['genes']:,} genes for "
                       f"taxon {taxon}. Typed symbols now reach the "
                       f"id-keyed databases.")
        except Exception as exc:
            errors.append(f"NCBI gene table: {explain_error(exc)}")
    return {"log": log, "errors": errors}
