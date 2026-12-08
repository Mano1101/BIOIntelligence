"""MODULE 09 — Pathway, network and functional enrichment analysis (STRING)."""
from __future__ import annotations

import os
import numpy as np
import webbrowser
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QDoubleSpinBox, QFileDialog, QGridLayout, QHBoxLayout, QHeaderView, QLabel,
    QMessageBox, QPlainTextEdit, QPushButton, QSpinBox, QSplitter, QTableWidget,
    QTableWidgetItem, QTabWidget, QTextBrowser, QVBoxLayout, QWidget,
)

from . import core_data as cd
from . import services
from . import core_network_mechanism as mech
from . import core_reactome as reactome
from . import mod_pathway_lookup as pathway_lookup
from . import core_evidence_network as evidence_network
from . import core_literature as literature
from . import core_evidence_assessment as evidence_assessment
from . import core_mechanism_reconstruction as mechanism_reconstruction
from . import core_mechanism_validation as mechanism_validation
from . import core_multiomics as multiomics
from . import core_multiomics_network as multiomics_network
from . import core_ai_mechanism_discovery as ai_mechanism
from .widgets import JobMixin, Plot, explain_error
from .ui_tabs import ScrollTabWidget, ScrollSplitter


class PathwayPanel(QWidget, JobMixin):
    TITLE = "Pathways"

    def __init__(self, shell):
        super().__init__()
        self.shell = shell
        self.edges = []
        self.enrich = []
        self.mapped = []
        self.genes: list[str] = []
        self._build()

    def _build(self):
        """Two questions, two tabs.

        "Which pathways is my gene in?" and "which pathways are enriched in
        my gene list?" are different operations with different inputs, and
        sharing one input box made the first one impossible: enrichment on a
        single gene has nothing to over-represent. The membership lookup gets
        its own tab with its own single-gene field.
        """
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.mode_tabs = ScrollTabWidget()
        self.lookup = pathway_lookup.GeneToPathwayTab(self.shell)
        self.mode_tabs.addTab(self.lookup, "Gene → pathways")
        enrichment = QWidget()
        self.mode_tabs.addTab(enrichment, "Gene list → enrichment")
        outer.addWidget(self.mode_tabs, 1)
        self._build_enrichment(enrichment)

    def _build_enrichment(self, host):
        root = QVBoxLayout(host)
        root.setContentsMargins(14, 12, 14, 12)
        h = QLabel("Pathways & Networks")
        h.setObjectName("h1")
        root.addWidget(h)
        sub = QLabel("Give a gene list — from your DE results or typed by hand — and get the "
                     "protein interaction network plus GO, KEGG and Reactome enrichment from "
                     "STRING. This tab needs a list and an internet connection; for a single "
                     "gene use the Gene → pathways tab, which reads the databases held on "
                     "this computer.")
        sub.setObjectName("hint")
        sub.setWordWrap(True)
        root.addWidget(sub)

        split = ScrollSplitter(Qt.Horizontal)
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 8, 8, 0)
        ll.addWidget(QLabel("<b>Gene list</b> — one per line, or comma separated"))
        self.gene_text = QPlainTextEdit(
            "TP53\nMDM2\nCDKN1A\nBAX\nBCL2\nCASP3\nCASP9\nATM\nCHEK2\nRB1")
        self.gene_text.setStyleSheet("font-family: Consolas, 'DejaVu Sans Mono', monospace;")
        self.gene_text.textChanged.connect(self._count)
        ll.addWidget(self.gene_text, 1)
        self.count_label = QLabel("")
        self.count_label.setObjectName("hint")
        ll.addWidget(self.count_label)

        r = QHBoxLayout()
        r.addWidget(QLabel("Species"))
        self.species = QComboBox()
        for name, tax in services.COMMON_SPECIES:
            self.species.addItem(name, tax)
        r.addWidget(self.species, 1)
        ll.addLayout(r)
        r = QHBoxLayout()
        r.addWidget(QLabel("Min interaction score"))
        self.score = QSpinBox()
        self.score.setRange(0, 1000)
        self.score.setSingleStep(50)
        self.score.setValue(400)
        self.score.setToolTip("STRING combined score ×1000. 150 low · 400 medium · "
                              "700 high · 900 highest confidence")
        r.addWidget(self.score, 1)
        ll.addLayout(r)
        r = QHBoxLayout()
        r.addWidget(QLabel("Add interactors"))
        self.add_nodes = QSpinBox()
        self.add_nodes.setRange(0, 50)
        self.add_nodes.setValue(0)
        self.add_nodes.setToolTip("Pull in this many extra proteins that connect your list.")
        r.addWidget(self.add_nodes, 1)
        ll.addLayout(r)
        r = QHBoxLayout()
        r.addWidget(QLabel("FDR cut-off"))
        self.fdr = QDoubleSpinBox()
        self.fdr.setRange(0.0001, 1.0)
        self.fdr.setDecimals(4)
        self.fdr.setSingleStep(0.01)
        self.fdr.setValue(0.05)
        self.fdr.valueChanged.connect(self._fill_enrichment)
        r.addWidget(self.fdr, 1)
        ll.addLayout(r)

        self.btn_run = QPushButton("Analyse with STRING")
        self.btn_run.setObjectName("primary")
        self.btn_run.setMinimumHeight(36)
        self.btn_run.clicked.connect(self.run)
        ll.addWidget(self.btn_run)
        b = QPushButton("Load gene list from file...")
        b.clicked.connect(self.load_genes)
        ll.addWidget(b)
        self.map_out = QTextBrowser()
        self.map_out.setMaximumHeight(150)
        ll.addWidget(self.map_out)
        split.addWidget(left)

        self.tabs = ScrollTabWidget()
        nw = QWidget()
        nl = QVBoxLayout(nw)
        self.net_plot = Plot(height=4.0)
        nl.addWidget(self.net_plot, 1)
        self.net_info = QLabel("")
        self.net_info.setObjectName("hint")
        self.net_info.setWordWrap(True)
        nl.addWidget(self.net_info)
        self.tabs.addTab(nw, "Interaction network")

        ew = QWidget()
        el = QVBoxLayout(ew)
        er = QHBoxLayout()
        er.addWidget(QLabel("Category"))
        self.cat_box = QComboBox()
        self.cat_box.currentIndexChanged.connect(self._fill_enrichment)
        self.cat_box.setMinimumWidth(220)
        er.addWidget(self.cat_box)
        er.addWidget(QLabel("Show top"))
        self.top_n = QSpinBox()
        self.top_n.setRange(5, 60)
        self.top_n.setValue(15)
        self.top_n.valueChanged.connect(self._draw_enrichment)
        er.addWidget(self.top_n)
        er.addStretch(1)
        el.addLayout(er)
        self.enr_plot = Plot(height=3.4)
        el.addWidget(self.enr_plot, 1)
        self.enr_table = QTableWidget(0, 6)
        self.enr_table.setHorizontalHeaderLabels(
            ["Term", "Description", "Genes", "Background", "p", "FDR"])
        self.enr_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.enr_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.enr_table.verticalHeader().hide()
        self.enr_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.enr_table.cellClicked.connect(self._show_term_genes)
        el.addWidget(self.enr_table, 1)
        self.term_genes = QLabel("Click a row to see which of your genes are in that term.")
        self.term_genes.setObjectName("hint")
        self.term_genes.setWordWrap(True)
        el.addWidget(self.term_genes)
        self.tabs.addTab(ew, "STRING enrichment")
        self.tabs.addTab(self._reactome_tab(), "Reactome knowledge")
        self.tabs.addTab(self._evidence_tab(), "Evidence-based network")
        self.tabs.addTab(self._assessment_tab(), "Evidence grading && conflicts")
        self.tabs.addTab(self._reconstruction_tab(), "Mechanism reconstruction")
        self.tabs.addTab(self._validation_tab(), "Mechanism validation && experiments")
        self.tabs.addTab(self._multiomics_tab(), "Multi-omics integration")
        self.tabs.addTab(self._omics_network_tab(), "Multi-omics mechanism network")
        self.tabs.addTab(self._ai_mechanism_tab(), "AI-assisted mechanism discovery")
        self.tabs.addTab(self._literature_tab(), "Literature mining")

        self.hubs = QTextBrowser()
        self.tabs.addTab(self.hubs, "Hubs && clusters")
        self.tabs.addTab(self._mechanism_tab(), "Mechanism discovery")
        self.notes = QTextBrowser()
        self.notes.setHtml(_NOTES)
        self.tabs.addTab(self.notes, "How to read this")
        split.addWidget(self.tabs)
        split.setSizes([330, 960])
        split.setChildrenCollapsible(False)
        root.addWidget(split, 1)

        br = QHBoxLayout()
        b = QPushButton("Export enrichment (CSV)")
        b.clicked.connect(self.export_enrichment)
        br.addWidget(b)
        b = QPushButton("Export network edges (CSV)")
        b.clicked.connect(self.export_network)
        br.addWidget(b)
        b = QPushButton("Save plot")
        b.clicked.connect(self.save_plot)
        br.addWidget(b)
        br.addStretch(1)
        root.addLayout(br)
        self._count()

    # ----------------------------------------------------------------- input
    def _gene_list(self) -> list[str]:
        txt = self.gene_text.toPlainText()
        out, seen = [], set()
        for tok in txt.replace(",", "\n").replace("\t", "\n").split("\n"):
            g = tok.strip()
            if g and g.upper() not in seen:
                seen.add(g.upper())
                out.append(g)
        return out

    def _count(self):
        n = len(self._gene_list())
        warn = ""
        if n > 600:
            warn = " — STRING may refuse very long lists; consider the top few hundred."
        self.count_label.setText(f"{n} unique genes{warn}")

    def load_genes(self, path=None):
        if not isinstance(path, (str, list, tuple)):
            path, _ = QFileDialog.getOpenFileName(
                self, "Load gene list", "", "Text or table (*.txt *.csv *.tsv *.xlsx);;All files (*)")
        else:
            path = path
        if not path:
            return
        try:
            if path.lower().endswith((".csv", ".tsv", ".xlsx", ".xls")):
                df = cd.load_table(path)
                col = cd.text_columns(df)[0] if cd.text_columns(df) else df.columns[0]
                genes = df[col].astype(str).tolist()
            else:
                with open(path, encoding="utf-8", errors="replace") as fh:
                    genes = [l.strip() for l in fh if l.strip()]
        except Exception as e:
            QMessageBox.warning(self, "BIOINTELLIGENCE", f"Could not read the file:\n{e}")
            return
        self.gene_text.setPlainText("\n".join(genes))
        self.shell.set_status(f"Loaded {len(genes)} genes from {path}")

    def set_genes(self, genes: list[str]):
        self.gene_text.setPlainText("\n".join(genes))
        self._count()

    # ------------------------------------------------------------------ run
    def run(self):
        genes = self._gene_list()
        if len(genes) < 2:
            QMessageBox.information(self, "BIOINTELLIGENCE",
                                    "Enter at least 2 genes.")
            return
        self.genes = genes
        tax = self.species.currentData()
        self.run_job(self._fetch, (genes, tax, self.score.value(), self.add_nodes.value()),
                     self._got, f"Querying STRING for {len(genes)} genes...", (self.btn_run,))

    @staticmethod
    def _fetch(genes, tax, score, add_nodes):
        out = {"mapped": [], "edges": [], "enrich": [], "errors": []}
        try:
            out["mapped"] = services.string_map_ids(genes, tax)
        except Exception as e:
            out["errors"].append(f"Identifier mapping: {e}")
        try:
            out["edges"] = services.string_network(genes, tax, score, add_nodes)
        except Exception as e:
            out["errors"].append(f"Network: {e}")
        try:
            out["enrich"] = services.string_enrichment(genes, tax)
        except Exception as e:
            out["errors"].append(f"Enrichment: {e}")
        return out

    def _got(self, res):
        self.mapped, self.edges, self.enrich = res["mapped"], res["edges"], res["enrich"]
        self._show_mapping()
        self._draw_network()
        self._fill_categories()
        self._fill_enrichment()
        self._show_hubs()
        if res["errors"] and not (self.edges or self.enrich):
            QMessageBox.warning(self, "BIOINTELLIGENCE",
                                "STRING could not answer:\n\n" + "\n\n".join(res["errors"]))
            return
        if self.shell.project:
            sig = [e for e in self.enrich if e["fdr"] < self.fdr.value()]
            self.shell.project.log_analysis(
                "Pathways", f"STRING analysis of {len(self.genes)} genes",
                subject=f"{len(self.genes)} genes",
                params={"species": self.species.currentText(),
                        "required_score": self.score.value()},
                result={"n_edges": len(self.edges), "n_enriched_terms": len(sig),
                        "top_terms": [e["description"] for e in sig[:5]]},
                provenance=f"STRING (string-db.org) API, retrieved {services._today()}")
            self.shell.refresh_history()
        self.shell.set_status(f"{len(self.edges)} interactions, {len(self.enrich)} enriched terms")

    def _show_mapping(self):
        found = {m["query"].upper() for m in self.mapped if m.get("stringId")}
        missing = [g for g in self.genes if g.upper() not in found]
        h = [_CSS, f"<b>{len(found)}</b> of {len(self.genes)} genes mapped in STRING."]
        if missing:
            h.append("<br><span style='color:#fbbf24'>Not found: "
                     + ", ".join(missing[:25])
                     + (f" (+{len(missing) - 25} more)" if len(missing) > 25 else "")
                     + "</span><br><span class=hint>Check the species, and that these are "
                       "official gene symbols.</span>")
        self.map_out.setHtml("".join(h))

    # -------------------------------------------------------------- network
    def _draw_network(self):
        ax = self.net_plot.fresh()
        if not self.edges:
            self.net_plot.placeholder("No interactions at this confidence score.\n"
                                      "Try lowering the minimum score.")
            self.net_info.setText("")
            return
        import networkx as nx
        G = nx.Graph()
        for e in self.edges:
            if e["a"] and e["b"]:
                G.add_edge(e["a"], e["b"], weight=e["score"])
        if G.number_of_nodes() == 0:
            self.net_plot.placeholder("No interactions to draw.")
            return
        query = {g.upper() for g in self.genes}
        pos = nx.spring_layout(G, seed=7, k=1.6 / max(1, G.number_of_nodes() ** 0.5), iterations=120)
        deg = dict(G.degree())
        widths = [0.3 + 2.2 * G[u][v]["weight"] for u, v in G.edges()]
        nx.draw_networkx_edges(G, pos, ax=ax, width=widths, edge_color="#3b5a73", alpha=0.75)
        sizes = [140 + 85 * deg[n] for n in G.nodes()]
        colors = ["#22d3ee" if n.upper() in query else "#fbbf24" for n in G.nodes()]
        nx.draw_networkx_nodes(G, pos, ax=ax, node_size=sizes, node_color=colors,
                               edgecolors="#0b2033", linewidths=0.8)
        nx.draw_networkx_labels(G, pos, ax=ax, font_size=7, font_color="#06202e")
        ax.set_axis_off()
        extra = sum(1 for n in G.nodes() if n.upper() not in query)
        ax.set_title(f"STRING network — {G.number_of_nodes()} proteins, "
                     f"{G.number_of_edges()} interactions (score ≥ {self.score.value() / 1000:.2f})")
        self.net_plot.draw_idle()
        comp = list(nx.connected_components(G))
        self.net_info.setText(
            "Node size = number of interactions. Cyan = your genes"
            + (f", amber = {extra} added interactors" if extra else "")
            + f". {len(comp)} connected component(s); largest has {max(len(c) for c in comp)} "
              f"proteins. Edge thickness = STRING confidence.")
        self._graph = G

    def _show_hubs(self):
        G = getattr(self, "_graph", None)
        if G is None or G.number_of_nodes() == 0:
            self.hubs.setHtml("<p style='color:#8899aa'>No network to analyse.</p>")
            return
        import networkx as nx
        deg = dict(G.degree())
        btw = nx.betweenness_centrality(G) if G.number_of_nodes() <= 400 else {}
        order = sorted(deg, key=lambda n: deg[n], reverse=True)[:20]
        h = [_CSS, "<h2>Hub proteins</h2><p class=hint>Ranked by number of interactions inside "
             "this network. A hub here is a hub <i>of your gene list</i>, which is not the same "
             "as being biologically essential.</p>",
             "<table><tr><th>Protein</th><th>Interactions</th><th>Betweenness</th></tr>"]
        for n in order:
            b = f"{btw.get(n, float('nan')):.4f}" if btw else "—"
            h.append(f"<tr><td><b>{n}</b></td><td>{deg[n]}</td><td>{b}</td></tr>")
        h.append("</table>")
        try:
            communities = nx.community.greedy_modularity_communities(G)
            h.append(f"<h2>Clusters ({len(communities)})</h2>"
                     "<p class=hint>Greedy modularity communities — groups of proteins that "
                     "interact more with each other than with the rest.</p>")
            for i, c in enumerate(sorted(communities, key=len, reverse=True)[:8], 1):
                h.append(f"<p><b>Cluster {i}</b> ({len(c)}): {', '.join(sorted(c))}</p>")
        except Exception:
            pass
        iso = [n for n in G.nodes() if deg[n] == 0]
        if iso:
            h.append(f"<p class=hint>Not connected at this score: {', '.join(iso)}</p>")
        self.hubs.setHtml("".join(h))

    # ------------------------------------------------------------ enrichment
    def _fill_categories(self):
        cats = list(dict.fromkeys(e["category"] for e in self.enrich))
        cur = self.cat_box.currentData()
        self.cat_box.blockSignals(True)
        self.cat_box.clear()
        self.cat_box.addItem("All categories", None)
        for c in cats:
            n = sum(1 for e in self.enrich if e["category"] == c and e["fdr"] < self.fdr.value())
            self.cat_box.addItem(f"{services.STRING_CATEGORY_NAMES.get(c, c)}  ({n})", c)
        if cur:
            i = self.cat_box.findData(cur)
            if i >= 0:
                self.cat_box.setCurrentIndex(i)
        self.cat_box.blockSignals(False)

    def _current_terms(self):
        cat = self.cat_box.currentData()
        cut = self.fdr.value()
        return [e for e in self.enrich if e["fdr"] < cut and (cat is None or e["category"] == cat)]

    def _fill_enrichment(self):
        rows = self._current_terms()
        self.enr_table.setRowCount(len(rows))
        for i, e in enumerate(rows):
            vals = [e["term"], e["description"], str(e["n_genes"]), str(e["n_background"]),
                    f"{e['p']:.3g}", f"{e['fdr']:.3g}"]
            for c, v in enumerate(vals):
                it = QTableWidgetItem(v)
                it.setToolTip(", ".join(e["genes"]))
                self.enr_table.setItem(i, c, it)
        self.enr_table.resizeColumnsToContents()
        self.enr_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self._draw_enrichment()

    def _draw_enrichment(self):
        rows = self._current_terms()[:self.top_n.value()]
        ax = self.enr_plot.fresh()
        if not rows:
            self.enr_plot.placeholder(f"No terms below FDR {self.fdr.value():g}.\n"
                                      "Try a looser cut-off, or a larger gene list.")
            return
        rows = rows[::-1]
        labels = [(e["description"][:52] + "…") if len(e["description"]) > 52
                  else e["description"] for e in rows]
        with np.errstate(divide="ignore"):
            vals = [-np.log10(max(e["fdr"], 1e-300)) for e in rows]
        counts = [e["n_genes"] for e in rows]
        bars = ax.barh(labels, vals, color="#22d3ee")
        for bar, c in zip(bars, counts):
            ax.text(bar.get_width() * 1.01, bar.get_y() + bar.get_height() / 2, f" {c}",
                    va="center", fontsize=6, color="#9fb6c7")
        ax.set_xlabel("-log10 FDR   (number at the end of each bar = genes in that term)")
        cat = self.cat_box.currentText()
        ax.set_title(f"Enriched terms — {cat}")
        ax.tick_params(axis="y", labelsize=6)
        ax.grid(axis="x", alpha=0.3)
        self.enr_plot.draw_idle()

    def _show_term_genes(self, row, _col):
        rows = self._current_terms()
        if 0 <= row < len(rows):
            e = rows[row]
            self.term_genes.setText(f"<b>{e['description']}</b> ({e['term']}) — "
                                    f"{e['n_genes']} of your genes: {', '.join(e['genes'])}")

    # -------------------------------------------------- evidence network
    def _evidence_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        intro = QLabel(
            "Import curated molecular evidence as CSV/TSV. Keep physical interactions, "
            "functional associations and signed regulatory effects distinct. Required columns: "
            "source,target. Optional: relation, direction, confidence, evidence_type, "
            "source_database, source_id, source_url, pmid, species, experimental, description."
        )
        intro.setWordWrap(True)
        intro.setObjectName("hint")
        layout.addWidget(intro)
        bar = QHBoxLayout()
        self.evidence_load_btn = QPushButton("Load evidence table...")
        self.evidence_load_btn.clicked.connect(self._load_evidence_table)
        bar.addWidget(self.evidence_load_btn)
        self.evidence_export_btn = QPushButton("Export evidence summary CSV")
        self.evidence_export_btn.clicked.connect(self._export_evidence_table)
        bar.addWidget(self.evidence_export_btn)
        bar.addStretch(1)
        layout.addLayout(bar)
        self.evidence_summary = QLabel("No evidence table loaded.")
        self.evidence_summary.setWordWrap(True)
        layout.addWidget(self.evidence_summary)
        self.evidence_table = QTableWidget(0, 8)
        self.evidence_table.setHorizontalHeaderLabels(
            ["Source", "Target", "Relation", "Direction", "Sign", "Evidence type",
             "Database", "PMID / source ID"]
        )
        self.evidence_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.evidence_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.evidence_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.evidence_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.evidence_table.horizontalHeader().setSectionResizeMode(5, QHeaderView.Stretch)
        layout.addWidget(self.evidence_table, 1)
        note = QLabel(
            "Important: physical/functional associations are never assigned a regulatory sign. "
            "Only explicitly curated directed activation/inhibition-type records are listed as "
            "simulation-ready assertions. This does not create kinetic parameters or a validated model."
        )
        note.setWordWrap(True)
        note.setObjectName("hint")
        layout.addWidget(note)
        self.evidence_rows = []
        return page

    def _load_evidence_table(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Load molecular evidence table", "", "Tables (*.csv *.tsv *.txt);;All files (*)")
        if not path:
            return
        try:
            with open(path, encoding="utf-8-sig", errors="replace") as handle:
                rows = evidence_network.parse_evidence_table(handle.read())
            summary = evidence_network.summarise_evidence(rows)
        except Exception as exc:
            QMessageBox.warning(self, "BIOINTELLIGENCE", f"Could not load evidence table:\\n{exc}")
            return
        self.evidence_rows = rows
        self.evidence_table.setRowCount(len(rows))
        for i, row in enumerate(rows):
            values = [row["source"], row["target"], row["relation"], row["direction"],
                      ("activation +" if row["sign"] == 1 else
                       "inhibition −" if row["sign"] == -1 else "unsigned"),
                      row["evidence_type"], row["source_database"],
                      " / ".join(x for x in (row["pmid"], row["source_id"]) if x)]
            for j, value in enumerate(values):
                self.evidence_table.setItem(i, j, QTableWidgetItem(str(value)))
        self.evidence_summary.setText(
            f"{summary['n_nodes']} nodes · {summary['n_evidence_records']} evidence records · "
            f"{summary['signed_directed_regulations']} signed directed regulatory records · "
            f"{summary['unsigned_or_nonregulatory_records']} unsigned/non-regulatory records"
        )
        if self.shell.project:
            self.shell.project.log_analysis(
                "Pathways", "Evidence-based molecular network imported",
                subject=os.path.basename(path),
                params={"records": len(rows)},
                result={"nodes": summary["n_nodes"],
                        "relations": summary["relation_counts"],
                        "signed_directed_regulations": summary["signed_directed_regulations"]},
                provenance="User-supplied evidence table; source fields retained per record")
            self.shell.refresh_history()
        self.shell.set_status(f"Loaded {len(rows)} molecular evidence records")

    def _export_evidence_table(self):
        if not getattr(self, "evidence_rows", []):
            QMessageBox.information(self, "BIOINTELLIGENCE", "Load an evidence table first.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export evidence records", "molecular_evidence.csv", "CSV (*.csv)")
        if not path:
            return
        import csv
        fields = ["source", "target", "relation", "direction", "sign", "confidence",
                  "evidence_type", "source_database", "source_id", "source_url", "pmid",
                  "species", "experimental", "description"]
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=fields)
                writer.writeheader()
                writer.writerows(self.evidence_rows)
        except OSError as exc:
            QMessageBox.warning(self, "BIOINTELLIGENCE", f"Export failed:\\n{exc}")
            return
        self.shell.set_status(f"Exported molecular evidence to {path}")

    def _ai_mechanism_tab(self):
        page=QWidget()
        layout=QVBoxLayout(page)
        intro=QLabel(
            "Prioritise candidate signed regulatory paths using evidence metadata, citation "
            "traceability and multi-omics node coverage. The score is an explainable heuristic, "
            "not an AI probability or proof of mechanism."
        )
        intro.setWordWrap(True); intro.setObjectName("hint"); layout.addWidget(intro)
        row=QHBoxLayout()
        row.addWidget(QLabel("Maximum hypotheses"))
        self.ai_mech_max=QSpinBox(); self.ai_mech_max.setRange(1,200); self.ai_mech_max.setValue(50)
        row.addWidget(self.ai_mech_max)
        row.addWidget(QLabel("Maximum edges per path"))
        self.ai_mech_depth=QSpinBox(); self.ai_mech_depth.setRange(1,10); self.ai_mech_depth.setValue(6)
        row.addWidget(self.ai_mech_depth)
        self.ai_mech_run=QPushButton("Rank candidate mechanisms")
        self.ai_mech_run.setObjectName("primary")
        self.ai_mech_run.clicked.connect(self._run_ai_mechanism_discovery)
        row.addWidget(self.ai_mech_run)
        self.ai_mech_export=QPushButton("Export ranked hypotheses CSV")
        self.ai_mech_export.clicked.connect(self._export_ai_mechanisms)
        row.addWidget(self.ai_mech_export)
        row.addStretch(1); layout.addLayout(row)
        self.ai_mech_status=QLabel(
            "Load molecular evidence, run multi-omics integration and build the network overlay first.")
        self.ai_mech_status.setWordWrap(True); layout.addWidget(self.ai_mech_status)
        self.ai_mech_table=QTableWidget(0,8)
        self.ai_mech_table.setHorizontalHeaderLabels(
            ["Rank","Candidate path","Edges","Net effect","Priority score",
             "Omics coverage","Omics layers","PMIDs"])
        self.ai_mech_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.ai_mech_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.ai_mech_table.horizontalHeader().setSectionResizeMode(1,QHeaderView.Stretch)
        self.ai_mech_table.cellClicked.connect(self._show_ai_mechanism_detail)
        layout.addWidget(self.ai_mech_table,3)
        layout.addWidget(QLabel("Selected hypothesis evidence trace"))
        self.ai_mech_detail=QTextBrowser()
        layout.addWidget(self.ai_mech_detail,2)
        note=QLabel(
            "Ranking components: evidence support (45), omics node coverage (35), citation "
            "completeness (10), and conflict penalty (up to 20). A high score means higher "
            "review priority under this rubric, not a higher probability of biological truth."
        )
        note.setWordWrap(True); note.setObjectName("hint"); layout.addWidget(note)
        self.ai_mech_result=None
        return page

    def _run_ai_mechanism_discovery(self):
        evidence=getattr(self,"evidence_rows",[])
        overlay=getattr(self,"omics_network_result",None)
        if not evidence:
            QMessageBox.information(self,"BIOINTELLIGENCE","Load molecular evidence first."); return
        if not overlay:
            QMessageBox.information(self,"BIOINTELLIGENCE",
                                    "Build the Multi-omics mechanism network overlay first."); return
        assessed=getattr(self,"assessment_result",None)
        if assessed:
            evidence=assessed.get("records",evidence)
        try:
            result=ai_mechanism.rank_candidate_mechanisms(
                evidence,overlay,self.ai_mech_max.value(),self.ai_mech_depth.value())
        except Exception as exc:
            QMessageBox.warning(self,"BIOINTELLIGENCE",explain_error(exc)); return
        self.ai_mech_result=result
        rows=ai_mechanism.flatten_hypotheses(result)
        self.ai_mech_table.setRowCount(len(rows))
        for i,row in enumerate(rows):
            vals=[i+1,row["path"],row["edge_count"],row["net_effect"],
                  row["priority_score"],f"{row['omics_coverage']:.0%}",
                  row["omics_layers"],row["pmids"]]
            for j,value in enumerate(vals):
                self.ai_mech_table.setItem(i,j,QTableWidgetItem(str(value)))
        self.ai_mech_status.setText(
            f"{result['n_hypotheses']} candidate path(s) ranked from "
            f"{result['n_signed_directed_records']} signed directed evidence record(s). "
            f"Omics coverage gaps across candidate paths: {', '.join(result['omics_coverage_gaps']) or 'none identified'}."
        )
        self.ai_mech_detail.setText(
            "Select a candidate path to inspect supporting records, scoring components and validation needs."
        )
        if self.shell.project:
            self.shell.project.log_analysis(
                "Pathways","AI-assisted candidate mechanism prioritisation",
                subject=f"{result['n_hypotheses']} candidate paths",
                params={"max_hypotheses":self.ai_mech_max.value(),
                        "max_path_edges":self.ai_mech_depth.value()},
                result={"hypotheses":result["n_hypotheses"],
                        "signed_records":result["n_signed_directed_records"],
                        "omics_coverage_gaps":result["omics_coverage_gaps"]},
                provenance="User-supplied molecular evidence and multi-omics network overlay; heuristic ranking")
            self.shell.refresh_history()
        self.shell.set_status("Candidate mechanisms ranked")

    def _show_ai_mechanism_detail(self,row,column):
        result=getattr(self,"ai_mech_result",None)
        if not result or row>=len(result["hypotheses"]): return
        h=result["hypotheses"][row]
        import html
        lines=[
            f"<h3>{html.escape(' → '.join(h['nodes']))}</h3>",
            f"<p><b>Priority score:</b> {h['priority_score']}/100 (heuristic, not probability)</p>",
            f"<p><b>Net qualitative effect:</b> {html.escape(h['net_effect'])}</p>",
            f"<p><b>Omics layers:</b> {html.escape(', '.join(h['omics_layers_present']) or 'No matching omics layers')}</p>",
            f"<p><b>PMIDs:</b> {html.escape(', '.join(h['pmids']) or 'Not supplied')}</p>",
            "<h4>Score components</h4><ul>"
        ]
        for k,v in h["score_components"].items():
            lines.append(f"<li>{html.escape(k)}: {v}</li>")
        lines.append("</ul><h4>Edge-level evidence</h4>")
        for edge in h["edge_evidence"]:
            lines.append(f"<p><b>{html.escape(edge['source'])} → {html.escape(edge['target'])}</b></p><ul>")
            for record in edge["records"]:
                desc="; ".join(f"{k}={v}" for k,v in record.items() if v not in (None,""))
                lines.append(f"<li>{html.escape(desc or 'Evidence metadata not supplied')}</li>")
            lines.append("</ul>")
        if h["conflicting_edges"]:
            lines.append("<h4>Conflicting edges</h4><p>"+html.escape(", ".join(h["conflicting_edges"]))+"</p>")
        if h["uncovered_nodes"]:
            lines.append("<h4>Omics coverage gaps</h4><p>"+html.escape(", ".join(h["uncovered_nodes"]))+"</p>")
        lines.append("<h4>Suggested validation</h4><ul>")
        for item in h["validation_needed"]: lines.append(f"<li>{html.escape(item)}</li>")
        lines.append("</ul><p><b>Status:</b> candidate hypothesis, not validated.</p>")
        self.ai_mech_detail.setHtml("".join(lines))

    def _export_ai_mechanisms(self):
        result=getattr(self,"ai_mech_result",None)
        if not result:
            QMessageBox.information(self,"BIOINTELLIGENCE","Rank candidate mechanisms first."); return
        path,_=QFileDialog.getSaveFileName(
            self,"Export candidate mechanisms","ranked_mechanism_hypotheses.csv","CSV (*.csv)")
        if not path: return
        import csv
        rows=ai_mechanism.flatten_hypotheses(result)
        fields=list(rows[0].keys()) if rows else ["rank","path","priority_score"]
        try:
            with open(path,"w",newline="",encoding="utf-8") as handle:
                writer=csv.DictWriter(handle,fieldnames=fields)
                writer.writeheader(); writer.writerows(rows)
        except OSError as exc:
            QMessageBox.warning(self,"BIOINTELLIGENCE",f"Export failed:\\n{exc}"); return
        self.shell.set_status(f"Exported candidate mechanisms to {path}")

    def _omics_network_tab(self):
        page=QWidget()
        layout=QVBoxLayout(page)
        intro=QLabel(
            "Overlay integrated omics measurements onto the imported evidence network. "
            "Existing evidence records define all edges; omics results annotate matching nodes "
            "and do not create regulatory connections."
        )
        intro.setWordWrap(True); intro.setObjectName("hint"); layout.addWidget(intro)
        row=QHBoxLayout()
        self.omics_network_run_btn=QPushButton("Build multi-omics evidence overlay")
        self.omics_network_run_btn.setObjectName("primary")
        self.omics_network_run_btn.clicked.connect(self._run_omics_network)
        row.addWidget(self.omics_network_run_btn)
        self.omics_network_export_btn=QPushButton("Export overlaid network CSV")
        self.omics_network_export_btn.clicked.connect(self._export_omics_network)
        row.addWidget(self.omics_network_export_btn)
        row.addStretch(1); layout.addLayout(row)
        self.omics_network_status=QLabel(
            "Load evidence records and run Multi-omics integration first.")
        self.omics_network_status.setWordWrap(True); layout.addWidget(self.omics_network_status)
        layout.addWidget(QLabel("Evidence edges with omics coverage"))
        self.omics_network_edges=QTableWidget(0,8)
        self.omics_network_edges.setHorizontalHeaderLabels(
            ["Source","Target","Relation","Evidence type","Source omics",
             "Target omics","Coverage","Edge class"])
        self.omics_network_edges.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.omics_network_edges.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.omics_network_edges.horizontalHeader().setSectionResizeMode(3,QHeaderView.Stretch)
        layout.addWidget(self.omics_network_edges,3)
        layout.addWidget(QLabel("Multi-layer molecular nodes"))
        self.omics_network_nodes=QTableWidget(0,6)
        self.omics_network_nodes.setHorizontalHeaderLabels(
            ["Molecule","Layers present","Layer count","Direction consensus",
             "Features","Significant features"])
        self.omics_network_nodes.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.omics_network_nodes.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.omics_network_nodes.horizontalHeader().setSectionResizeMode(1,QHeaderView.Stretch)
        layout.addWidget(self.omics_network_nodes,2)
        note=QLabel(
            "A missing match may indicate different identifiers, not absence of biology. "
            "Only the source evidence determines relation, direction and sign. Network overlap "
            "is not causal proof."
        )
        note.setWordWrap(True); note.setObjectName("hint"); layout.addWidget(note)
        self.omics_network_result=None
        return page

    def _run_omics_network(self):
        evidence=getattr(self,"evidence_rows",[])
        integrated=getattr(self,"multiomics_result",None)
        if not evidence:
            QMessageBox.information(self,"BIOINTELLIGENCE",
                                    "Load evidence records in the Evidence-based network tab first.")
            return
        if not integrated:
            QMessageBox.information(self,"BIOINTELLIGENCE",
                                    "Run Multi-omics integration first.")
            return
        try:
            result=multiomics_network.integrate_multiomics_network(evidence,integrated)
        except Exception as exc:
            QMessageBox.warning(self,"BIOINTELLIGENCE",explain_error(exc)); return
        self.omics_network_result=result
        edges=result["edges"]
        self.omics_network_edges.setRowCount(len(edges))
        for i,row in enumerate(edges):
            vals=[row["source"],row["target"],row.get("relation",""),
                  row.get("evidence_type",""),
                  ", ".join(row["source_omics_layers"]),
                  ", ".join(row["target_omics_layers"]),
                  row["omics_coverage"],row["edge_relation_class"]]
            for j,value in enumerate(vals):
                item=QTableWidgetItem(str(value))
                item.setToolTip("Original evidence edge retained; omics only annotates endpoint nodes.")
                self.omics_network_edges.setItem(i,j,item)
        nodes=result["candidate_multilayer_nodes"]
        self.omics_network_nodes.setRowCount(len(nodes))
        for i,row in enumerate(nodes):
            vals=[row["node"],", ".join(row["layers_present"]),row["n_layers"],
                  row["direction_consensus"],row["n_features"],row["n_significant_features"]]
            for j,value in enumerate(vals):
                self.omics_network_nodes.setItem(i,j,QTableWidgetItem(str(value)))
        coverage=result["edge_coverage"]
        self.omics_network_status.setText(
            f"{result['n_nodes']} network nodes · {result['n_omics_matched_nodes']} matched to omics · "
            f"{result['n_edges']} evidence edges · coverage: {coverage}"
        )
        if self.shell.project:
            self.shell.project.log_analysis(
                "Pathways","Multi-omics evidence network overlay",
                subject=f"{result['n_omics_matched_nodes']} matched nodes",
                params={"multiomics_ids":integrated["n_integrated_ids"],
                        "evidence_records":len(evidence)},
                result={"matched_nodes":result["n_omics_matched_nodes"],
                        "edge_coverage":coverage},
                provenance="User-supplied molecular evidence and pre-analysed multi-omics tables")
            self.shell.refresh_history()
        self.shell.set_status("Multi-omics evidence overlay completed")

    def _export_omics_network(self):
        result=getattr(self,"omics_network_result",None)
        if not result:
            QMessageBox.information(self,"BIOINTELLIGENCE","Build the multi-omics evidence overlay first.")
            return
        path,_=QFileDialog.getSaveFileName(
            self,"Export overlaid evidence network","multiomics_evidence_network.csv","CSV (*.csv)")
        if not path: return
        import csv
        rows=multiomics_network.flatten_network_overlay(result)
        fields=list(rows[0].keys()) if rows else ["source","target"]
        try:
            with open(path,"w",newline="",encoding="utf-8") as handle:
                writer=csv.DictWriter(handle,fieldnames=fields)
                writer.writeheader()
                for row in rows:
                    writer.writerow({k:"; ".join(v) if isinstance(v,list) else v for k,v in row.items()})
        except OSError as exc:
            QMessageBox.warning(self,"BIOINTELLIGENCE",f"Export failed:\\n{exc}"); return
        self.shell.set_status(f"Exported multi-omics evidence network to {path}")

    def _multiomics_tab(self):
        page=QWidget()
        layout=QVBoxLayout(page)
        intro=QLabel(
            "Integrate pre-analysed genomics, transcriptomics, proteomics and PTM feature tables "
            "using gene identifiers. Inputs require feature_id and numeric effect columns. "
            "Optional adjusted_p_value and gene_id columns are supported."
        )
        intro.setWordWrap(True); intro.setObjectName("hint"); layout.addWidget(intro)
        self.multiomics_files={}
        self.multiomics_tables={}
        grid=QGridLayout()
        for i,layer in enumerate(("genomics","transcriptomics","proteomics","ptm")):
            label=QLabel(layer.title())
            path_label=QLabel("No file loaded"); path_label.setObjectName("hint")
            btn=QPushButton(f"Load {layer} CSV/TSV...")
            btn.clicked.connect(lambda checked=False,k=layer:self._load_multiomics_layer(k))
            grid.addWidget(label,i,0); grid.addWidget(btn,i,1); grid.addWidget(path_label,i,2)
            self.multiomics_files[layer]=path_label
        layout.addLayout(grid)
        maprow=QHBoxLayout()
        self.multiomics_map_btn=QPushButton("Load protein/feature → gene ID map (optional)")
        self.multiomics_map_btn.clicked.connect(self._load_multiomics_map)
        maprow.addWidget(self.multiomics_map_btn)
        self.multiomics_map_label=QLabel("No identifier map loaded")
        self.multiomics_map_label.setObjectName("hint"); maprow.addWidget(self.multiomics_map_label,1)
        layout.addLayout(maprow)
        runrow=QHBoxLayout()
        runrow.addWidget(QLabel("Adjusted p-value threshold"))
        self.multiomics_padj=QDoubleSpinBox()
        self.multiomics_padj.setRange(0.000001,1.0); self.multiomics_padj.setDecimals(4)
        self.multiomics_padj.setValue(0.05)
        runrow.addWidget(self.multiomics_padj)
        self.multiomics_run_btn=QPushButton("Integrate available layers")
        self.multiomics_run_btn.setObjectName("primary")
        self.multiomics_run_btn.clicked.connect(self._run_multiomics)
        runrow.addWidget(self.multiomics_run_btn)
        self.multiomics_export_btn=QPushButton("Export integrated CSV")
        self.multiomics_export_btn.clicked.connect(self._export_multiomics)
        runrow.addWidget(self.multiomics_export_btn)
        runrow.addStretch(1); layout.addLayout(runrow)
        self.multiomics_status=QLabel("Load at least one feature-level table.")
        self.multiomics_status.setWordWrap(True); layout.addWidget(self.multiomics_status)
        self.multiomics_table=QTableWidget(0,7)
        self.multiomics_table.setHorizontalHeaderLabels(
            ["Gene / integration ID","Layers","Layer count","Direction consensus",
             "Features","Significant features","Layer-level effects"])
        self.multiomics_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.multiomics_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.multiomics_table.horizontalHeader().setSectionResizeMode(6,QHeaderView.Stretch)
        layout.addWidget(self.multiomics_table,1)
        caveat=QLabel(
            "Important: This is identifier-based evidence integration, not a raw-data pipeline. "
            "Effect sizes from RNA, protein and PTM assays are not directly comparable. "
            "Review ambiguous mappings, sample/condition alignment and biological replicates."
        )
        caveat.setWordWrap(True); caveat.setObjectName("hint"); layout.addWidget(caveat)
        self.multiomics_mapping={}
        self.multiomics_result=None
        return page

    def _load_multiomics_layer(self,layer):
        path,_=QFileDialog.getOpenFileName(
            self,f"Load {layer} feature table","","CSV/TSV (*.csv *.tsv *.txt);;All files (*)")
        if not path: return
        try:
            with open(path,encoding="utf-8-sig",errors="replace") as handle:
                parsed=multiomics.parse_layer_table(handle.read(),layer)
        except Exception as exc:
            QMessageBox.warning(self,"BIOINTELLIGENCE",f"Could not load {layer}:\\n{exc}")
            return
        self.multiomics_tables[layer]=parsed["rows"]
        self.multiomics_files[layer].setText(f"{os.path.basename(path)} · {parsed['n_rows']} rows")
        self.multiomics_status.setText(f"Loaded {parsed['n_rows']} {layer} feature rows.")

    def _load_multiomics_map(self):
        path,_=QFileDialog.getOpenFileName(
            self,"Load identifier map","","CSV/TSV (*.csv *.tsv *.txt);;All files (*)")
        if not path: return
        try:
            with open(path,encoding="utf-8-sig",errors="replace") as handle:
                mapping=multiomics.parse_identifier_map(handle.read())
        except Exception as exc:
            QMessageBox.warning(self,"BIOINTELLIGENCE",f"Could not load identifier map:\\n{exc}")
            return
        self.multiomics_mapping=mapping
        self.multiomics_map_label.setText(f"{os.path.basename(path)} · {len(mapping)} mappings")

    def _run_multiomics(self):
        if not self.multiomics_tables:
            QMessageBox.information(self,"BIOINTELLIGENCE","Load at least one layer first.")
            return
        try:
            result=multiomics.integrate_layers(
                self.multiomics_tables,self.multiomics_mapping,self.multiomics_padj.value())
        except Exception as exc:
            QMessageBox.warning(self,"BIOINTELLIGENCE",explain_error(exc)); return
        self.multiomics_result=result
        rows=result["features"]
        self.multiomics_table.setRowCount(len(rows))
        for i,row in enumerate(rows):
            effects=[]
            for layer,summary in row["layer_summaries"].items():
                effects.append(f"{layer}: mean={summary['mean_effect']:.4g}, "
                               f"significant={summary['n_significant']}")
            vals=[row["integration_id"],", ".join(row["layers_present"]),row["n_layers"],
                  row["overall_direction_consensus"],row["n_features"],
                  row["n_significant_features"]," | ".join(effects)]
            for j,value in enumerate(vals):
                self.multiomics_table.setItem(i,j,QTableWidgetItem(str(value)))
        self.multiomics_status.setText(
            f"Integrated {result['n_integrated_ids']} gene/protein identifiers across "
            f"{len(self.multiomics_tables)} layer(s); {result['n_unmapped']} rows require gene-ID mapping."
        )
        if self.shell.project:
            self.shell.project.log_analysis(
                "Pathways","Multi-omics feature integration",
                subject=f"{result['n_integrated_ids']} integration identifiers",
                params={"layers":list(self.multiomics_tables),
                        "adjusted_p_value_threshold":self.multiomics_padj.value(),
                        "identifier_map_entries":len(self.multiomics_mapping)},
                result={"integrated_ids":result["n_integrated_ids"],
                        "unmapped_rows":result["n_unmapped"]},
                provenance="User-supplied pre-analysed feature tables")
            self.shell.refresh_history()
        self.shell.set_status("Multi-omics integration completed")

    def _export_multiomics(self):
        result=getattr(self,"multiomics_result",None)
        if not result:
            QMessageBox.information(self,"BIOINTELLIGENCE","Run multi-omics integration first.")
            return
        path,_=QFileDialog.getSaveFileName(
            self,"Export multi-omics integration","multiomics_integration.csv","CSV (*.csv)")
        if not path: return
        import csv
        rows=multiomics.flatten_integrated(result)
        fields=list(rows[0].keys()) if rows else ["integration_id"]
        try:
            with open(path,"w",newline="",encoding="utf-8") as handle:
                writer=csv.DictWriter(handle,fieldnames=fields)
                writer.writeheader(); writer.writerows(rows)
        except OSError as exc:
            QMessageBox.warning(self,"BIOINTELLIGENCE",f"Export failed:\\n{exc}"); return
        self.shell.set_status(f"Exported multi-omics integration to {path}")

    def _validation_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        intro = QLabel(
            "Generate testable experiment templates from reconstructed paths, and compare "
            "independent qualitative observations against expected directions. This is a "
            "hypothesis-testing aid, not causal proof or a statistical validation."
        )
        intro.setWordWrap(True)
        intro.setObjectName("hint")
        layout.addWidget(intro)
        row = QHBoxLayout()
        self.validation_design_btn = QPushButton("Generate experiment suggestions")
        self.validation_design_btn.setObjectName("primary")
        self.validation_design_btn.clicked.connect(self._generate_experiment_suggestions)
        row.addWidget(self.validation_design_btn)
        self.validation_export_design_btn = QPushButton("Export experiment plan CSV")
        self.validation_export_design_btn.clicked.connect(self._export_experiment_suggestions)
        row.addWidget(self.validation_export_design_btn)
        row.addStretch(1)
        layout.addLayout(row)
        self.validation_design_table = QTableWidget(0, 7)
        self.validation_design_table.setHorizontalHeaderLabels(
            ["Perturbation node", "Candidate edge", "Relation", "If node increases",
             "Readout candidate", "Controls", "PMIDs"])
        self.validation_design_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.validation_design_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.validation_design_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        layout.addWidget(self.validation_design_table, 2)
        layout.addWidget(QLabel("Independent experimental observations (CSV)"))
        obsrow = QHBoxLayout()
        self.validation_load_btn = QPushButton("Load observation table...")
        self.validation_load_btn.clicked.connect(self._load_validation_observations)
        obsrow.addWidget(self.validation_load_btn)
        self.validation_run_btn = QPushButton("Compare observations")
        self.validation_run_btn.clicked.connect(self._run_mechanism_validation)
        obsrow.addWidget(self.validation_run_btn)
        self.validation_export_btn = QPushButton("Export comparison CSV")
        self.validation_export_btn.clicked.connect(self._export_mechanism_validation)
        obsrow.addWidget(self.validation_export_btn)
        obsrow.addStretch(1)
        layout.addLayout(obsrow)
        self.validation_status = QLabel("No independent observations loaded.")
        self.validation_status.setWordWrap(True)
        layout.addWidget(self.validation_status)
        self.validation_table = QTableWidget(0, 7)
        self.validation_table.setHorizontalHeaderLabels(
            ["Mechanism ID", "Expected", "Observed", "Status", "Perturbation",
             "Readout", "Context"])
        self.validation_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.validation_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.validation_table.horizontalHeader().setSectionResizeMode(6, QHeaderView.Stretch)
        layout.addWidget(self.validation_table, 2)
        note = QLabel(
            "For meaningful validation, use data not used to construct or tune the mechanism. "
            "Match species, cell type, stimulus, dose and timepoint. Plan biological replicates, "
            "randomisation, appropriate controls and orthogonal assays."
        )
        note.setWordWrap(True)
        note.setObjectName("hint")
        layout.addWidget(note)
        self.validation_suggestions = []
        self.validation_observations = []
        self.validation_result = None
        return page

    def _generate_experiment_suggestions(self):
        result = getattr(self, "mechanism_result", None)
        if not result:
            QMessageBox.information(self, "BIOINTELLIGENCE",
                                    "Run mechanism reconstruction first.")
            return
        try:
            suggestions = mechanism_validation.propose_validation_experiments(result)
        except Exception as exc:
            QMessageBox.warning(self, "BIOINTELLIGENCE", explain_error(exc))
            return
        self.validation_suggestions = suggestions
        self.validation_design_table.setRowCount(len(suggestions))
        for i, row in enumerate(suggestions):
            values = [row["perturbation_node"], row["candidate_edge"],
                      row["curated_relation"], row["predicted_readout_direction"],
                      row["readout_candidate"], "; ".join(row["controls"]),
                      "; ".join(row["evidence_pmids"])]
            for j,value in enumerate(values):
                item=QTableWidgetItem(str(value))
                item.setToolTip(row["warning"] + "\\n" + row["design_note"])
                self.validation_design_table.setItem(i,j,item)
        self.validation_status.setText(
            f"Generated {len(suggestions)} candidate experiment template(s). Review biological context before use."
        )

    def _export_experiment_suggestions(self):
        if not self.validation_suggestions:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Generate experiment suggestions first.")
            return
        path,_=QFileDialog.getSaveFileName(
            self,"Export experiment plan","candidate_experiment_plan.csv","CSV (*.csv)")
        if not path: return
        import csv
        fields=list(self.validation_suggestions[0].keys())
        try:
            with open(path,"w",newline="",encoding="utf-8") as handle:
                writer=csv.DictWriter(handle,fieldnames=fields)
                writer.writeheader()
                for row in self.validation_suggestions:
                    flat=dict(row)
                    for key,value in flat.items():
                        if isinstance(value,list): flat[key]="; ".join(map(str,value))
                    writer.writerow(flat)
        except OSError as exc:
            QMessageBox.warning(self,"BIOINTELLIGENCE",f"Export failed:\\n{exc}")
            return
        self.shell.set_status(f"Exported candidate experiment plan to {path}")

    def _load_validation_observations(self):
        path,_=QFileDialog.getOpenFileName(
            self,"Load independent observations","","CSV/TSV (*.csv *.tsv *.txt);;All files (*)")
        if not path: return
        try:
            with open(path,encoding="utf-8-sig",errors="replace") as handle:
                parsed=mechanism_validation.parse_observation_table(handle.read())
        except Exception as exc:
            QMessageBox.warning(self,"BIOINTELLIGENCE",f"Could not load observations:\\n{exc}")
            return
        self.validation_observations=parsed["observations"]
        self.validation_status.setText(
            f"Loaded {parsed['n_observations']} observation(s). Run comparison to review concordance."
        )

    def _run_mechanism_validation(self):
        if not self.validation_observations:
            QMessageBox.information(self,"BIOINTELLIGENCE","Load an observation table first.")
            return
        try:
            result=mechanism_validation.validate_mechanism_observations(
                self.validation_observations)
        except Exception as exc:
            QMessageBox.warning(self,"BIOINTELLIGENCE",explain_error(exc))
            return
        self.validation_result=result
        self.validation_table.setRowCount(len(result["observations"]))
        for i,row in enumerate(result["observations"]):
            context=" / ".join(x for x in (row.get("species",""),row.get("cell_type",""),
                                             row.get("timepoint","")) if x)
            vals=[row.get("mechanism_id",""),row["expected_direction"],
                  row["observed_direction"],row["validation_status"],
                  row.get("perturbation",""),row.get("readout",""),context]
            for j,value in enumerate(vals):
                self.validation_table.setItem(i,j,QTableWidgetItem(str(value)))
        frac=result["concordance_fraction"]
        pct=f"{frac:.1%}" if frac is not None else "not estimable"
        self.validation_status.setText(
            f"{result['n_observations']} observations · {result['n_concordant']} concordant · "
            f"{result['n_discordant']} discordant · {result['n_indeterminate']} indeterminate · "
            f"directional concordance: {pct}"
        )
        if self.shell.project:
            self.shell.project.log_analysis(
                "Pathways","Independent mechanism observation comparison",
                subject=f"{result['n_observations']} observations",
                params={"comparison":"qualitative direction"},
                result={"concordant":result["n_concordant"],
                        "discordant":result["n_discordant"],
                        "indeterminate":result["n_indeterminate"]},
                provenance="User-supplied independent observations; qualitative comparison only")
            self.shell.refresh_history()
        self.shell.set_status("Independent mechanism observation comparison completed")

    def _export_mechanism_validation(self):
        result=getattr(self,"validation_result",None)
        if not result:
            QMessageBox.information(self,"BIOINTELLIGENCE","Compare observations first.")
            return
        path,_=QFileDialog.getSaveFileName(
            self,"Export observation comparison","mechanism_validation.csv","CSV (*.csv)")
        if not path: return
        import csv
        rows=mechanism_validation.export_validation_rows(result)
        fields=list(rows[0].keys()) if rows else []
        try:
            with open(path,"w",newline="",encoding="utf-8") as handle:
                writer=csv.DictWriter(handle,fieldnames=fields)
                writer.writeheader()
                writer.writerows(rows)
        except OSError as exc:
            QMessageBox.warning(self,"BIOINTELLIGENCE",f"Export failed:\\n{exc}")
            return
        self.shell.set_status(f"Exported validation comparison to {path}")

    def _reconstruction_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        intro = QLabel(
            "Reconstruct candidate signalling paths using explicitly signed, directed "
            "activation/inhibition evidence. Unsigned interactions remain contextual. "
            "Load evidence and optionally run evidence grading before reconstruction."
        )
        intro.setWordWrap(True)
        intro.setObjectName("hint")
        layout.addWidget(intro)
        controls = QHBoxLayout()
        self.mech_source = QPlainTextEdit()
        self.mech_source.setMaximumHeight(34)
        self.mech_source.setPlaceholderText("Start molecule")
        self.mech_target = QPlainTextEdit()
        self.mech_target.setMaximumHeight(34)
        self.mech_target.setPlaceholderText("End molecule")
        controls.addWidget(self.mech_source)
        controls.addWidget(self.mech_target)
        controls.addWidget(QLabel("Min confidence"))
        self.mech_confidence = QDoubleSpinBox()
        self.mech_confidence.setRange(0.0, 1.0)
        self.mech_confidence.setDecimals(2)
        self.mech_confidence.setSingleStep(0.05)
        self.mech_confidence.setValue(0.0)
        controls.addWidget(self.mech_confidence)
        self.mech_run_btn = QPushButton("Reconstruct mechanism")
        self.mech_run_btn.setObjectName("primary")
        self.mech_run_btn.clicked.connect(self._run_mechanism_reconstruction)
        controls.addWidget(self.mech_run_btn)
        layout.addLayout(controls)
        self.mech_summary = QLabel("Load evidence records to begin.")
        self.mech_summary.setWordWrap(True)
        layout.addWidget(self.mech_summary)
        self.mech_path_table = QTableWidget(0, 6)
        self.mech_path_table.setHorizontalHeaderLabels(
            ["Path", "Edges", "Net sign", "Qualitative effect", "PMIDs", "Databases"])
        self.mech_path_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.mech_path_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.mech_path_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        layout.addWidget(self.mech_path_table, 2)
        layout.addWidget(QLabel("Candidate regulatory network diagram source (Mermaid)"))
        self.mech_diagram = QPlainTextEdit()
        self.mech_diagram.setReadOnly(True)
        self.mech_diagram.setMaximumHeight(180)
        layout.addWidget(self.mech_diagram, 1)
        buttons = QHBoxLayout()
        self.mech_export_btn = QPushButton("Export paths CSV")
        self.mech_export_btn.clicked.connect(self._export_mechanism_paths)
        buttons.addWidget(self.mech_export_btn)
        self.mech_diagram_btn = QPushButton("Save Mermaid diagram...")
        self.mech_diagram_btn.clicked.connect(self._save_mechanism_diagram)
        buttons.addWidget(self.mech_diagram_btn)
        buttons.addStretch(1)
        layout.addLayout(buttons)
        note = QLabel(
            "Interpretation: path signs are qualitative sign multiplication only. "
            "A reconstructed path is a candidate mechanism, not proof of causality or a "
            "calibrated signalling model. Context differences and conflicting evidence must be reviewed."
        )
        note.setWordWrap(True)
        note.setObjectName("hint")
        layout.addWidget(note)
        self.mechanism_result = None
        return page

    def _run_mechanism_reconstruction(self):
        records = getattr(self, "evidence_rows", [])
        assessed = getattr(self, "assessment_result", None)
        if assessed:
            records = assessed.get("records", records)
        if not records:
            QMessageBox.information(self, "BIOINTELLIGENCE",
                                    "Load evidence in the Evidence-based network tab first.")
            return
        source = self.mech_source.toPlainText().strip()
        target = self.mech_target.toPlainText().strip()
        if bool(source) != bool(target):
            QMessageBox.information(self, "BIOINTELLIGENCE",
                                    "Enter both start and end molecules, or leave both empty for network overview.")
            return
        try:
            result = mechanism_reconstruction.reconstruct_mechanism(
                records, source=source, target=target,
                min_confidence=self.mech_confidence.value())
        except Exception as exc:
            QMessageBox.warning(self, "BIOINTELLIGENCE", explain_error(exc))
            return
        self.mechanism_result = result
        paths = mechanism_reconstruction.export_path_rows(result)
        self.mech_path_table.setRowCount(len(paths))
        for i, row in enumerate(paths):
            vals = [row["nodes"], str(row["edge_count"]),
                    "+" if row["net_sign"] == 1 else "−",
                    row["net_effect"], row["pmids"], row["databases"]]
            for j, value in enumerate(vals):
                self.mech_path_table.setItem(i,j,QTableWidgetItem(str(value)))
        self.mech_diagram.setPlainText(mechanism_reconstruction.to_mermaid(result))
        self.mech_summary.setText(
            f"{result['n_nodes']} nodes · {result['n_regulatory_records']} signed directed "
            f"regulatory records · {result['n_contextual_records']} unsigned/context records · "
            f"{result['n_components']} components · {len(result['cycles'])} detected cycles · "
            f"{len(paths)} candidate paths"
        )
        if self.shell.project:
            self.shell.project.log_analysis(
                "Pathways", "Molecular mechanism reconstruction",
                subject=f"{source} → {target}" if source else "Network overview",
                params={"min_confidence": self.mech_confidence.value()},
                result={"nodes": result["n_nodes"],
                        "regulatory_records": result["n_regulatory_records"],
                        "candidate_paths": len(paths), "cycles": len(result["cycles"])},
                provenance="BIOINTELLIGENCE mechanism reconstruction from imported evidence records")
            self.shell.refresh_history()
        self.shell.set_status(
            f"Mechanism reconstruction: {result['n_regulatory_records']} regulatory records")

    def _export_mechanism_paths(self):
        result = getattr(self, "mechanism_result", None)
        if not result:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Run mechanism reconstruction first.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export candidate mechanism paths", "candidate_mechanism_paths.csv", "CSV (*.csv)")
        if not path:
            return
        import csv
        rows = mechanism_reconstruction.export_path_rows(result)
        fields = ["path_id","nodes","edge_count","net_sign","net_effect","pmids","databases"]
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=fields)
                writer.writeheader()
                writer.writerows(rows)
        except OSError as exc:
            QMessageBox.warning(self, "BIOINTELLIGENCE", f"Export failed:\\n{exc}")
            return
        self.shell.set_status(f"Exported candidate mechanism paths to {path}")

    def _save_mechanism_diagram(self):
        text = self.mech_diagram.toPlainText().strip()
        if not text:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Reconstruct a network first.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Save Mermaid diagram", "candidate_mechanism.mmd", "Mermaid (*.mmd *.txt)")
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(text + "\\n")
        except OSError as exc:
            QMessageBox.warning(self, "BIOINTELLIGENCE", f"Could not save diagram:\\n{exc}")
            return
        self.shell.set_status(f"Saved candidate mechanism diagram to {path}")

    def _assessment_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        intro = QLabel(
            "Apply a transparent rule-based review rubric to imported molecular evidence. "
            "It distinguishes assay categories and flags opposing signed claims for the same "
            "directed pair. This is a review aid, not an automated verdict."
        )
        intro.setWordWrap(True)
        intro.setObjectName("hint")
        layout.addWidget(intro)
        row = QHBoxLayout()
        self.assess_btn = QPushButton("Assess currently loaded evidence")
        self.assess_btn.setObjectName("primary")
        self.assess_btn.clicked.connect(self._run_evidence_assessment)
        row.addWidget(self.assess_btn)
        self.assess_export_btn = QPushButton("Export graded evidence CSV")
        self.assess_export_btn.clicked.connect(self._export_assessment)
        row.addWidget(self.assess_export_btn)
        row.addStretch(1)
        layout.addLayout(row)
        self.assess_summary = QLabel("Load records in the Evidence-based network tab first.")
        self.assess_summary.setWordWrap(True)
        layout.addWidget(self.assess_summary)
        self.assess_table = QTableWidget(0, 7)
        self.assess_table.setHorizontalHeaderLabels(
            ["Source", "Target", "Relation", "Evidence type", "Review weight",
             "Support band", "PMID / source ID"])
        self.assess_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.assess_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.assess_table.horizontalHeader().setSectionResizeMode(5, QHeaderView.Stretch)
        layout.addWidget(self.assess_table, 2)
        layout.addWidget(QLabel("Potential contradictory signed claims"))
        self.conflict_table = QTableWidget(0, 5)
        self.conflict_table.setHorizontalHeaderLabels(
            ["Directed pair", "Records", "Positive", "Negative", "Review status"])
        self.conflict_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.conflict_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        layout.addWidget(self.conflict_table, 1)
        note = QLabel(
            "A conflict flag is not proof that a paper is wrong. Opposing effects can be "
            "biologically valid in different cell types, tissues, species, stimuli or time points. "
            "No evidence is automatically added to or removed from the network."
        )
        note.setWordWrap(True)
        note.setObjectName("hint")
        layout.addWidget(note)
        self.assessment_result = None
        return page

    def _run_evidence_assessment(self):
        records = getattr(self, "evidence_rows", [])
        if not records:
            QMessageBox.information(self, "BIOINTELLIGENCE",
                                    "Load an evidence table in the Evidence-based network tab first.")
            return
        try:
            result = evidence_assessment.assess_evidence_records(records)
        except Exception as exc:
            QMessageBox.warning(self, "BIOINTELLIGENCE", explain_error(exc))
            return
        self.assessment_result = result
        self.assess_table.setRowCount(len(result["records"]))
        for i, record in enumerate(result["records"]):
            vals = [record.get("source",""), record.get("target",""),
                    record.get("relation",""), record.get("evidence_type",""),
                    str(record.get("review_weight","")), record.get("support_band",""),
                    " / ".join(x for x in (record.get("pmid"),record.get("source_id")) if x)]
            for j, value in enumerate(vals):
                item = QTableWidgetItem(str(value))
                item.setToolTip(record.get("warning",""))
                self.assess_table.setItem(i,j,item)
        self.conflict_table.setRowCount(len(result["conflicts"]))
        for i, conflict in enumerate(result["conflicts"]):
            pair = " → ".join(conflict["pair_key"][:2])
            vals = [pair, str(conflict["records"]), str(conflict["positive_records"]),
                    str(conflict["negative_records"]), conflict["status"]]
            for j, value in enumerate(vals):
                self.conflict_table.setItem(i,j,QTableWidgetItem(str(value)))
        self.assess_summary.setText(
            f"Assessed {result['record_count']} records. "
            f"{result['conflict_count']} potential contradictory directed pair(s). "
            f"Support bands: {result['support_band_counts']}"
        )
        if self.shell.project:
            self.shell.project.log_analysis(
                "Pathways", "Evidence grading and conflict screening",
                subject=f"{result['record_count']} evidence records",
                params={"rubric":"transparent heuristic v1"},
                result={"support_band_counts":result["support_band_counts"],
                        "conflict_count":result["conflict_count"]},
                provenance="BIOINTELLIGENCE rule-based evidence assessment; not formal evidence grading")
            self.shell.refresh_history()
        self.shell.set_status(
            f"Evidence review complete: {result['record_count']} records, "
            f"{result['conflict_count']} potential conflicts")

    def _export_assessment(self):
        result = getattr(self, "assessment_result", None)
        if not result:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Run evidence assessment first.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export graded evidence", "graded_evidence.csv", "CSV (*.csv)")
        if not path:
            return
        import csv
        rows = result["records"]
        fields = list(dict.fromkeys(k for item in rows for k in item))
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
                writer.writeheader()
                for item in rows:
                    flat = dict(item)
                    flat["pair_key"] = " | ".join(item.get("pair_key") or ())
                    writer.writerow(flat)
        except OSError as exc:
            QMessageBox.warning(self, "BIOINTELLIGENCE", f"Export failed:\\n{exc}")
            return
        self.shell.set_status(f"Exported graded evidence to {path}")

    def _literature_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        intro = QLabel(
            "Search Europe PMC publications and identify abstract passages that mention a "
            "pair of molecules. Extracted passages are candidates for manual review, not "
            "validated interactions."
        )
        intro.setWordWrap(True)
        intro.setObjectName("hint")
        layout.addWidget(intro)
        query_row = QHBoxLayout()
        self.lit_query = QPlainTextEdit("TP53 AND MDM2")
        self.lit_query.setMaximumHeight(58)
        self.lit_query.setPlaceholderText("Europe PMC query, e.g. TP53 AND MDM2")
        query_row.addWidget(self.lit_query, 1)
        self.lit_limit = QSpinBox()
        self.lit_limit.setRange(1, 100)
        self.lit_limit.setValue(25)
        query_row.addWidget(QLabel("Max results"))
        query_row.addWidget(self.lit_limit)
        self.lit_oa = QComboBox()
        self.lit_oa.addItem("All records", False)
        self.lit_oa.addItem("Open access only", True)
        query_row.addWidget(self.lit_oa)
        self.lit_search_btn = QPushButton("Search literature")
        self.lit_search_btn.setObjectName("primary")
        self.lit_search_btn.clicked.connect(self._search_literature)
        query_row.addWidget(self.lit_search_btn)
        layout.addLayout(query_row)
        self.lit_status = QLabel("No literature search performed.")
        self.lit_status.setObjectName("hint")
        layout.addWidget(self.lit_status)
        self.lit_articles = QTableWidget(0, 5)
        self.lit_articles.setHorizontalHeaderLabels(["Year", "Title", "Authors", "PMID / PMCID", "DOI"])
        self.lit_articles.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.lit_articles.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.lit_articles.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.lit_articles.cellClicked.connect(self._show_literature_abstract)
        layout.addWidget(self.lit_articles, 2)
        self.lit_abstract = QTextBrowser()
        self.lit_abstract.setPlaceholderText("Select a publication to inspect its abstract.")
        self.lit_abstract.setMaximumHeight(145)
        layout.addWidget(self.lit_abstract, 1)
        pair_row = QHBoxLayout()
        self.lit_entity_a = QPlainTextEdit("TP53")
        self.lit_entity_a.setMaximumHeight(34)
        self.lit_entity_a.setPlaceholderText("Entity A")
        self.lit_entity_b = QPlainTextEdit("MDM2")
        self.lit_entity_b.setMaximumHeight(34)
        self.lit_entity_b.setPlaceholderText("Entity B")
        pair_row.addWidget(QLabel("Pair:"))
        pair_row.addWidget(self.lit_entity_a)
        pair_row.addWidget(self.lit_entity_b)
        self.lit_extract_btn = QPushButton("Find candidate passages")
        self.lit_extract_btn.clicked.connect(self._extract_literature_candidates)
        pair_row.addWidget(self.lit_extract_btn)
        self.lit_export_btn = QPushButton("Export candidates CSV")
        self.lit_export_btn.clicked.connect(self._export_literature_candidates)
        pair_row.addWidget(self.lit_export_btn)
        layout.addLayout(pair_row)
        self.lit_candidates = QTableWidget(0, 6)
        self.lit_candidates.setHorizontalHeaderLabels(
            ["Candidate terms", "Year", "Title", "PMID", "DOI", "Review status"])
        self.lit_candidates.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.lit_candidates.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.lit_candidates.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.lit_candidates.cellClicked.connect(self._show_literature_candidate)
        layout.addWidget(self.lit_candidates, 2)
        self.lit_passage = QTextBrowser()
        self.lit_passage.setPlaceholderText("Select a candidate to inspect the exact abstract passage.")
        self.lit_passage.setMaximumHeight(125)
        layout.addWidget(self.lit_passage, 1)
        self.lit_results = []
        self.lit_candidate_rows = []
        return page

    @staticmethod
    def _literature_search_worker(query, limit, oa):
        return literature.search_literature(query, page_size=limit, open_access_only=oa)

    def _search_literature(self):
        query = self.lit_query.toPlainText().strip()
        if not query:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Enter a literature search query.")
            return
        self.run_job(self._literature_search_worker,
                     (query, self.lit_limit.value(), self.lit_oa.currentData()),
                     self._literature_search_done,
                     f"Searching Europe PMC for: {query}", (self.lit_search_btn,))

    def _literature_search_done(self, result):
        self.lit_results = result.get("articles", [])
        self.lit_articles.setRowCount(len(self.lit_results))
        for i, article in enumerate(self.lit_results):
            ids = " / ".join(x for x in (article.get("pmid"), article.get("pmcid")) if x)
            values = [article.get("year",""), article.get("title",""),
                      article.get("author_string",""), ids, article.get("doi","")]
            for j, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                item.setToolTip(article.get("article_url",""))
                self.lit_articles.setItem(i,j,item)
        self.lit_status.setText(
            f"Europe PMC: {result.get('hit_count',0)} hits; "
            f"{len(self.lit_results)} records returned. Abstract availability varies."
        )
        self.lit_abstract.clear()
        self.lit_candidate_rows = []
        self.lit_candidates.setRowCount(0)
        self.shell.set_status(f"Retrieved {len(self.lit_results)} Europe PMC records")

    def _show_literature_abstract(self, row, column):
        if 0 <= row < len(self.lit_results):
            article = self.lit_results[row]
            abstract = article.get("abstract") or "No abstract was supplied in this record."
            url = article.get("article_url","")
            self.lit_abstract.setPlainText(
                f"{article.get('title','')}\\n{article.get('author_string','')}\\n"
                f"{url}\\n\\n{abstract}"
            )

    def _extract_literature_candidates(self):
        try:
            rows = literature.extract_pair_candidates(
                self.lit_results, self.lit_entity_a.toPlainText().strip(),
                self.lit_entity_b.toPlainText().strip())
        except Exception as exc:
            QMessageBox.warning(self, "BIOINTELLIGENCE", explain_error(exc))
            return
        self.lit_candidate_rows = rows
        self.lit_candidates.setRowCount(len(rows))
        for i, row in enumerate(rows):
            values = [", ".join(row["candidate_relation_terms"]) or "co-mention only",
                      row.get("year",""), row.get("title",""), row.get("pmid",""),
                      row.get("doi",""), row.get("review_status","")]
            for j, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                item.setToolTip(row.get("article_url",""))
                self.lit_candidates.setItem(i,j,item)
        self.lit_status.setText(
            f"Found {len(rows)} candidate passage(s). These require full-paper and methods review."
        )

    def _show_literature_candidate(self, row, column):
        if 0 <= row < len(self.lit_candidate_rows):
            item = self.lit_candidate_rows[row]
            self.lit_passage.setPlainText(
                f"{item.get('title','')}\\n{item.get('article_url','')}\\n"
                f"Candidate terms: {', '.join(item.get('candidate_relation_terms',[])) or 'none'}\\n\\n"
                f"{item.get('passage','')}\\n\\n{item.get('interpretation','')}"
            )

    def _export_literature_candidates(self):
        if not self.lit_candidate_rows:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Find candidate passages first.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export literature candidates", "literature_candidates.csv", "CSV (*.csv)")
        if not path:
            return
        import csv
        fields = list(self.lit_candidate_rows[0].keys())
        try:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=fields)
                writer.writeheader()
                writer.writerows(self.lit_candidate_rows)
        except OSError as exc:
            QMessageBox.warning(self, "BIOINTELLIGENCE", f"Export failed:\\n{exc}")
            return
        self.shell.set_status(f"Exported literature candidates to {path}")

    def _reactome_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        intro = QLabel(
            "Reactome expert-curated pathway knowledge. Submit the current gene list for "
            "over-representation analysis, inspect disease annotations and open the pathway "
            "record in Reactome. Enrichment is not evidence of pathway activation.")
        intro.setObjectName("hint")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        row = QHBoxLayout()
        row.addWidget(QLabel("Reactome species / taxonomy ID"))
        self.reactome_species = QPlainTextEdit("9606")
        self.reactome_species.setMaximumHeight(32)
        self.reactome_species.setMaximumWidth(100)
        row.addWidget(self.reactome_species)
        self.reactome_disease = QComboBox()
        self.reactome_disease.addItem("Include disease pathways", True)
        self.reactome_disease.addItem("Exclude disease pathways", False)
        row.addWidget(self.reactome_disease)
        self.reactome_run = QPushButton("Analyse gene list with Reactome")
        self.reactome_run.setObjectName("primary")
        self.reactome_run.clicked.connect(self.run_reactome)
        row.addWidget(self.reactome_run)
        row.addStretch(1)
        lay.addLayout(row)
        self.reactome_summary = QLabel("No Reactome analysis run in this session.")
        self.reactome_summary.setWordWrap(True)
        self.reactome_summary.setObjectName("hint")
        lay.addWidget(self.reactome_summary)
        self.reactome_table = QTableWidget(0, 8)
        self.reactome_table.setHorizontalHeaderLabels(
            ["Stable ID", "Pathway", "Species", "Found", "Total", "p value", "FDR", "Disease"])
        self.reactome_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.reactome_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.reactome_table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.reactome_table.verticalHeader().hide()
        self.reactome_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.reactome_table.cellClicked.connect(self._reactome_selected)
        self.reactome_table.cellDoubleClicked.connect(lambda *_: self.fetch_reactome_details())
        lay.addWidget(self.reactome_table, 1)
        self.reactome_details = QTextBrowser()
        self.reactome_details.setMaximumHeight(130)
        self.reactome_details.setHtml("<p class=hint>Select a pathway to retrieve its curated disease annotation.</p>")
        lay.addWidget(self.reactome_details)
        row = QHBoxLayout()
        detail = QPushButton("Fetch selected pathway details")
        detail.clicked.connect(self.fetch_reactome_details)
        row.addWidget(detail)
        open_btn = QPushButton("Open selected pathway in Reactome")
        open_btn.clicked.connect(self.open_reactome_pathway)
        row.addWidget(open_btn)
        export = QPushButton("Export Reactome results CSV")
        export.clicked.connect(self.export_reactome)
        row.addWidget(export)
        row.addStretch(1)
        lay.addLayout(row)
        self.reactome_result = None
        self.reactome_pathway_detail = None
        note = QLabel(
            "Reactome pathway enrichment is a statistical over-representation result. It does not "
            "show whether a pathway is activated or inhibited in your experiment. Disease flags "
            "and names are fetched from the pathway record. This release does not automatically "
            "convert Reactome pathway membership into directional activation/inhibition edges or "
            "calibrated ODE reactions.")
        note.setObjectName("hint")
        note.setWordWrap(True)
        lay.addWidget(note)
        return w

    def run_reactome(self):
        genes = self._gene_list()
        if len(genes) < 2:
            QMessageBox.information(self, "Reactome", "Enter at least two genes in the Gene list panel.")
            return
        tax = self.reactome_species.toPlainText().strip()
        include = bool(self.reactome_disease.currentData())
        self.run_job(reactome.analyse_identifiers, (genes, tax, 100, include),
                     self._reactome_done, "Querying Reactome curated pathway knowledge...",
                     (self.reactome_run,))

    def _reactome_done(self, result):
        self.reactome_result = result
        rows = result["pathways"]
        self.reactome_table.setRowCount(len(rows))
        for i, item in enumerate(rows):
            p = item["p_value"]
            f = item["fdr"]
            vals = [item["stId"], item["name"], item["species"],
                    "—" if item["found_entities"] is None else item["found_entities"],
                    "—" if item["total_entities"] is None else item["total_entities"],
                    "—" if p is None else f"{p:.3g}",
                    "—" if f is None else f"{f:.3g}",
                    "Yes" if item["is_disease"] else "Check record"]
            for j, val in enumerate(vals):
                cell = QTableWidgetItem(str(val))
                cell.setToolTip("Reactome stable ID: " + item["stId"])
                self.reactome_table.setItem(i, j, cell)
        self.reactome_table.resizeColumnsToContents()
        self.reactome_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        token = result.get("token") or "not returned"
        missing = result.get("identifiers_not_found") or []
        self.reactome_summary.setText(
            f"Reactome returned {len(rows)} pathways for {len(result['input_identifiers'])} input "
            f"identifiers. Token: {token}. Not mapped: {', '.join(map(str,missing[:20])) or 'none reported'}.")
        if self.shell.project:
            self.shell.project.log_analysis(
                "Pathways", f"Reactome analysis of {len(result['input_identifiers'])} identifiers",
                params={"species":result["species"],"include_disease":bool(self.reactome_disease.currentData())},
                result={"token":token,"n_pathways":len(rows),
                        "top_pathways":[x["stId"] for x in rows[:10]],
                        "identifiers_not_found":missing[:100]},
                provenance="Reactome Analysis Service; " + (str(result.get("database_version") or "version not returned")))
            self.shell.refresh_history()
        self.shell.set_status(f"Reactome returned {len(rows)} pathway results")

    def _selected_reactome_id(self):
        row = self.reactome_table.currentRow()
        if row < 0 or not self.reactome_result:
            return ""
        item = self.reactome_table.item(row,0)
        return item.text().strip() if item else ""

    def _reactome_selected(self, row, _col):
        if not self.reactome_result or row < 0:
            return
        p = self.reactome_result["pathways"][row]
        self.reactome_details.setHtml(
            _CSS + f"<b>{p['name']}</b> ({p['stId']})<p class=hint>"
            f"Reactome pathway over-representation result. FDR: "
            f"{'not provided' if p['fdr'] is None else f'{p['fdr']:.4g}'}. "
            "Disease annotation is retrieved from the full pathway record.</p>")

    def fetch_reactome_details(self):
        sid = self._selected_reactome_id()
        if not sid:
            QMessageBox.information(self, "Reactome", "Select a pathway row first.")
            return
        self.run_job(reactome.pathway_details, (sid,), self._reactome_details_done,
                     f"Fetching Reactome pathway record {sid}...")

    def _reactome_details_done(self, detail):
        self.reactome_pathway_detail = detail
        diseases = detail["diseases"]
        disease_text = ", ".join(diseases) if diseases else "No disease names listed in this record."
        self.reactome_details.setHtml(
            _CSS + f"<h3>{detail['name']}</h3><p>Stable ID: {detail['stId']} · "
            f"Species: {detail['species'] or 'not specified'} · "
            f"Disease pathway: {'Yes' if detail['is_disease'] else 'No'}</p>"
            f"<p><b>Associated diseases:</b> {disease_text}</p>"
            f"<p><a href='{detail['source_url']}'>Open Reactome record</a></p>")
        if self.shell.project:
            self.shell.project.log_analysis(
                "Pathways", f"Reactome pathway details: {detail['stId']}",
                result={"name":detail["name"],"is_disease":detail["is_disease"],
                        "diseases":diseases},
                provenance="Reactome Content Service pathway record")
            self.shell.refresh_history()

    def open_reactome_pathway(self):
        sid = self._selected_reactome_id()
        if not sid:
            QMessageBox.information(self, "Reactome", "Select a pathway row first.")
            return
        webbrowser.open(f"https://reactome.org/content/detail/{sid}")

    def export_reactome(self):
        if not self.reactome_result:
            QMessageBox.information(self, "Export", "Run a Reactome analysis first.")
            return
        path = self.shell.ask_save("reactome_pathway_results.csv", "CSV (*.csv)")
        if not path: return
        rows = reactome.pathway_analysis_rows(self.reactome_result)
        headers = ["stId","name","species","found_entities","total_entities","p_value",
                   "fdr","found_reactions","is_disease"]
        data = [[r.get(k) for k in headers] for r in rows]
        with open(path,"w",encoding="utf-8",newline="") as fh:
            fh.write(cd.rows_to_csv(headers,data))
        self.shell.saved(path,"Reactome pathway results")

    # ------------------------------------------------------ mechanism topology
    def _mechanism_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        intro = QLabel("Import a curated interaction edge table. Analyse hubs, bottlenecks, "
                       "connected components and shortest candidate paths. These are network "
                       "topology results, not causal pathway predictions.")
        intro.setObjectName("hint")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        row = QHBoxLayout()
        load = QPushButton("Load interaction edges CSV/TSV...")
        load.clicked.connect(self.load_mechanism_edges)
        row.addWidget(load)
        row.addWidget(QLabel("Minimum confidence"))
        self.mech_conf = QDoubleSpinBox()
        self.mech_conf.setRange(0, 1)
        self.mech_conf.setSingleStep(0.05)
        self.mech_conf.setDecimals(2)
        self.mech_conf.setValue(0)
        row.addWidget(self.mech_conf)
        row.addWidget(QLabel("Source"))
        self.mech_source = QPlainTextEdit()
        self.mech_source.setMaximumHeight(34)
        self.mech_source.setPlaceholderText("e.g. EGFR")
        row.addWidget(self.mech_source)
        row.addWidget(QLabel("Target"))
        self.mech_target = QPlainTextEdit()
        self.mech_target.setMaximumHeight(34)
        self.mech_target.setPlaceholderText("e.g. MAPK1")
        row.addWidget(self.mech_target)
        self.mech_run = QPushButton("Analyse network")
        self.mech_run.setObjectName("primary")
        self.mech_run.clicked.connect(self.run_mechanism_analysis)
        row.addWidget(self.mech_run)
        lay.addLayout(row)
        self.mech_file_label = QLabel("No edge table loaded.")
        self.mech_file_label.setObjectName("hint")
        lay.addWidget(self.mech_file_label)
        self.mech_summary = QTextBrowser()
        lay.addWidget(self.mech_summary, 1)
        self.mech_table = QTableWidget(0, 5)
        self.mech_table.setHorizontalHeaderLabels(
            ["Protein", "Degree", "Weighted degree", "Betweenness", "Closeness"])
        self.mech_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.mech_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        lay.addWidget(self.mech_table, 2)
        exp = QPushButton("Export network analysis JSON...")
        exp.clicked.connect(self.export_mechanism_analysis)
        lay.addWidget(exp)
        self.mech_edges = []
        self.mech_result = None
        return w

    def load_mechanism_edges(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Load interaction edge table", "", "Edge tables (*.csv *.tsv *.txt);;All files (*)")
        if not path:
            return
        try:
            with open(path, encoding="utf-8-sig", errors="replace") as fh:
                self.mech_edges = mech.parse_edge_table(fh.read())
            self.mech_file_label.setText(f"{len(self.mech_edges)} interactions loaded from {path}")
            self.mech_summary.setPlainText(
                "Expected columns: source,target. Optional: interaction,confidence,direction,evidence. "
                "direction accepts directed or undirected. Confidence must be between 0 and 1.")
        except Exception as exc:
            QMessageBox.warning(self, "Mechanism network", explain_error(exc))

    def run_mechanism_analysis(self):
        if not self.mech_edges:
            QMessageBox.information(self, "Mechanism network", "Load an interaction edge table first.")
            return
        source = self.mech_source.toPlainText().strip()
        target = self.mech_target.toPlainText().strip()
        self.run_job(mech.analyse_network,
                     (self.mech_edges, source, target, self.mech_conf.value()),
                     self._mechanism_done, "Analysing interaction topology...", (self.mech_run,))

    def _mechanism_done(self, result):
        self.mech_result = result
        html = [f"<h2>{result['n_nodes']} proteins · {result['n_edges']} edges</h2>",
                f"<p>Connected components: {result['n_components']} · "
                f"Network density: {result['density']:.4f}</p>",
                "<h3>Potential bottlenecks</h3>",
                "<p>Bridges: " + (", ".join(f"{a}–{b}" for a,b in result["bridges"][:20]) or "none") + "</p>",
                "<p>Articulation points: " + (", ".join(result["articulation_points"][:30]) or "none") + "</p>"]
        if result["source"]:
            html.append(f"<h3>Shortest candidate paths: {result['source']} → {result['target']}</h3>")
            html.append("<ul>" + "".join("<li>" + " → ".join(path) + "</li>"
                                         for path in result["paths"]) + "</ul>")
            if not result["paths"]:
                html.append("<p>No directed/traversable path found under current edge direction labels.</p>")
        html.append("<h3>Interpretation limits</h3><ul>" +
                    "".join(f"<li>{x}</li>" for x in result["limitations"]) + "</ul>")
        self.mech_summary.setHtml(_CSS + "".join(html))
        rows = result["hubs"]
        self.mech_table.setRowCount(len(rows))
        for i, item in enumerate(rows):
            vals = [item["protein"], item["degree"], f"{item['weighted_degree']:.3f}",
                    "—" if item["betweenness"] is None else f"{item['betweenness']:.4f}",
                    "—" if item["closeness"] is None else f"{item['closeness']:.4f}"]
            for j, val in enumerate(vals):
                self.mech_table.setItem(i, j, QTableWidgetItem(str(val)))
        if self.shell.project:
            self.shell.project.log_analysis(
                "Pathways", "Protein interaction mechanism topology",
                params={"confidence_min": result["confidence_min"],
                        "source": result["source"], "target": result["target"]},
                result={"n_nodes": result["n_nodes"], "n_edges": result["n_edges"],
                        "n_components": result["n_components"],
                        "top_hubs": [x["protein"] for x in result["hubs"][:10]],
                        "candidate_paths": result["paths"]},
                provenance="User-supplied interaction edge table; graph topology analysis")
            self.shell.refresh_history()
        self.shell.set_status(f"Network topology analysed: {result['n_nodes']} proteins")

    def export_mechanism_analysis(self):
        if not self.mech_result:
            QMessageBox.information(self, "Export", "Run mechanism network analysis first.")
            return
        path = self.shell.ask_save("mechanism_network_analysis.json", "JSON (*.json)")
        if not path:
            return
        import json
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(self.mech_result, fh, indent=2, default=str)
        self.shell.saved(path, "mechanism network analysis")

    # --------------------------------------------------------------- export
    def export_enrichment(self):
        if not self.enrich:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Run the analysis first.")
            return
        path = self.shell.ask_save("enrichment.csv", "CSV (*.csv)")
        if not path:
            return
        rows = [[services.STRING_CATEGORY_NAMES.get(e["category"], e["category"]), e["term"],
                 e["description"], e["n_genes"], e["n_background"], f"{e['p']:.6g}",
                 f"{e['fdr']:.6g}", " ".join(e["genes"])] for e in self.enrich]
        text = cd.rows_to_csv(["Category", "Term", "Description", "Genes_in_term",
                               "Background", "p", "FDR", "Genes"], rows)
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        self.shell.saved(path, "enrichment table")

    def export_network(self):
        if not self.edges:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Run the analysis first.")
            return
        path = self.shell.ask_save("network_edges.csv", "CSV (*.csv)")
        if not path:
            return
        rows = [[e["a"], e["b"], f"{e['score']:.4f}", f"{e['experimental']:.4f}",
                 f"{e['database']:.4f}", f"{e['coexpression']:.4f}", f"{e['textmining']:.4f}"]
                for e in self.edges]
        text = cd.rows_to_csv(["Protein_A", "Protein_B", "Combined_score", "Experimental",
                               "Database", "Coexpression", "Textmining"], rows)
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        self.shell.saved(path, "network edges")

    def save_plot(self):
        plot = self.net_plot if self.tabs.currentIndex() == 0 else self.enr_plot
        path = self.shell.ask_save(
            "network.png" if self.tabs.currentIndex() == 0 else "enrichment.png",
            "PNG (*.png);;PDF (*.pdf);;SVG (*.svg)")
        if path:
            plot.save(path)
            self.shell.saved(path, "plot")


_CSS = ("<style>td,th{padding:3px 9px;vertical-align:top;text-align:left} h2{margin:8px 0 4px 0} "
        ".hint{color:#8fa8ba;font-size:11px} p.hint{color:#8fa8ba;font-size:11px} "
        "a{color:#22d3ee}</style>")

_NOTES = _CSS + """
<h1>How to read a STRING analysis</h1>

<h2>The network</h2>
<p>An edge means STRING has evidence that two proteins are functionally associated. The combined
score is a confidence, from 0 to 1 — <b>not</b> a binding strength and not a reaction. The evidence
behind it mixes experiments, curated databases, co-expression, co-occurrence across genomes and
text mining.</p>
<p><b>Text-mining edges are the weakest.</b> Two proteins named in the same abstract get an edge.
If a result rests on one edge, export the table and check the experimental and database sub-scores
for it.</p>
<p>Raising the minimum score to 700 keeps only high-confidence edges and is the honest default for
a figure in a paper.</p>

<h2>Enrichment</h2>
<p>STRING asks: are terms in your gene list more common than you would expect by chance from the
whole genome? Each term gets a p value and a Benjamini-Hochberg FDR. Use the FDR, not the p.</p>
<ul>
<li><b>GO Biological Process</b> — broad processes. Very general terms light up easily.</li>
<li><b>KEGG and Reactome</b> — curated pathways; usually the most interpretable.</li>
<li><b>Local network cluster</b> — STRING's own clusters, often the sharpest signal.</li>
</ul>

<h2>What enrichment does not tell you</h2>
<ul>
<li><b>It is not pathway activation.</b> An enriched "apoptosis" term means apoptosis genes changed,
not that apoptosis happened. Direction is not in the test — up and down genes are pooled unless you
run them separately.</li>
<li><b>The background matters.</b> STRING compares against the whole genome. If you sequenced a
tissue that only expresses a subset of genes, that background is wrong and terms will look more
significant than they are. Running separate lists for up and down genes is usually more
informative.</li>
<li><b>Annotation is biased.</b> Well-studied genes have many more annotations, so famous pathways
come up more often. This is a real and well-documented bias, not a property of your data.</li>
<li><b>Related terms are not independent.</b> Twenty overlapping GO terms describing the same thing
are one finding, not twenty.</li>
</ul>

<h2>Reporting</h2>
<p>State the STRING version and the date you retrieved it, the species, the confidence threshold,
the gene list size, and the FDR cut-off. The app records all of this in the project history
automatically.</p>
"""
