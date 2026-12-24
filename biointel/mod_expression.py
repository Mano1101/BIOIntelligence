"""MODULE 02 — Gene expression lookup across public databases.

Two complementary sources:
  GTEx v8  — median expression across ~54 human tissues (full profile)
  HPA      — tissue specificity class, enriched tissues, cell lines, blood cells

This module REPORTS measured values from public databases. It does not predict
expression for a new condition, and it never invents a number: if a database has
no value for a gene, the module says so.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QMessageBox, QPushButton, QSpinBox, QSplitter, QTableWidget, QTableWidgetItem, QTabWidget,
    QTextBrowser, QVBoxLayout, QWidget,
)

from . import core_seq as cs
from . import services
from .widgets import JobMixin, Plot, safe_name
from .ui_tabs import ScrollTabWidget, ScrollSplitter


class ExpressionPanel(QWidget, JobMixin):
    TITLE = "Expression"

    def __init__(self, shell):
        super().__init__()
        self.shell = shell
        self.gtex = None          # last GTEx result dict
        self.hpa = None           # last HPA record
        self.gene_choices = []
        self._build()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        h = QLabel("Gene Expression")
        h.setObjectName("h1")
        root.addWidget(h)
        sub = QLabel("Where is a gene expressed? Median tissue expression from GTEx, plus tissue "
                     "specificity, cell lines and blood cells from the Human Protein Atlas. "
                     "Needs an internet connection.")
        sub.setObjectName("hint")
        sub.setWordWrap(True)
        root.addWidget(sub)

        bar = QHBoxLayout()
        bar.addWidget(QLabel("Gene"))
        self.gene_edit = QLineEdit()
        self.gene_edit.setPlaceholderText("TP53   ·   MBP   ·   ENSG00000141510")
        self.gene_edit.setMaximumWidth(260)
        self.gene_edit.returnPressed.connect(self.lookup)
        bar.addWidget(self.gene_edit)
        self.btn_go = QPushButton("Look up expression")
        self.btn_go.setObjectName("primary")
        self.btn_go.clicked.connect(self.lookup)
        bar.addWidget(self.btn_go)
        bar.addWidget(QLabel("  GTEx gene"))
        self.gene_box = QComboBox()
        self.gene_box.setMinimumWidth(240)
        self.gene_box.currentIndexChanged.connect(self._pick_gene)
        bar.addWidget(self.gene_box)
        bar.addWidget(QLabel("Show top"))
        self.top_spin = QSpinBox()
        self.top_spin.setRange(5, 60)
        self.top_spin.setValue(20)
        self.top_spin.valueChanged.connect(self._draw_gtex)
        bar.addWidget(self.top_spin)
        bar.addStretch(1)
        self.btn_csv = QPushButton("Export CSV")
        self.btn_csv.clicked.connect(self.export_csv)
        bar.addWidget(self.btn_csv)
        self.btn_png = QPushButton("Save plot")
        self.btn_png.clicked.connect(self.save_plot)
        bar.addWidget(self.btn_png)
        root.addWidget(_wrap(bar))

        split = ScrollSplitter(Qt.Vertical)
        self.tabs = ScrollTabWidget()

        tw = QWidget()
        tl = QVBoxLayout(tw)
        self.gtex_plot = Plot(height=3.4)
        tl.addWidget(self.gtex_plot, 2)
        self.gtex_table = QTableWidget(0, 3)
        self.gtex_table.setHorizontalHeaderLabels(["Tissue", "Median expression", "Unit"])
        self.gtex_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.gtex_table.verticalHeader().hide()
        gh = self.gtex_table.horizontalHeader()
        gh.setSectionResizeMode(0, QHeaderView.Stretch)
        gh.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        gh.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        tl.addWidget(self.gtex_table, 1)
        self.tabs.addTab(tw, "Tissues (GTEx)")

        hw = QWidget()
        hl = QVBoxLayout(hw)
        self.hpa_plot = Plot(height=3.0)
        hl.addWidget(self.hpa_plot, 1)
        self.hpa_view = QTextBrowser()
        hl.addWidget(self.hpa_view, 1)
        self.tabs.addTab(hw, "Specificity (HPA)")

        cw = QWidget()
        cl = QVBoxLayout(cw)
        self.cell_plot = Plot(height=3.0)
        cl.addWidget(self.cell_plot, 1)
        self.cell_table = QTableWidget(0, 3)
        self.cell_table.setHorizontalHeaderLabels(["Cell line / cell type", "nTPM", "Group"])
        self.cell_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.cell_table.verticalHeader().hide()
        self.cell_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        cl.addWidget(self.cell_table, 1)
        self.tabs.addTab(cw, "Cell lines && blood")

        self.about = QTextBrowser()
        self.about.setHtml(ABOUT_HTML)
        self.tabs.addTab(self.about, "What these numbers mean")

        split.addWidget(self.tabs)
        self.summary = QTextBrowser()
        self.summary.setMaximumHeight(170)
        self.summary.setHtml("<p style='color:#8899aa'>Enter a gene symbol and press "
                             "<b>Look up expression</b>.</p>")
        split.addWidget(self.summary)
        split.setSizes([620, 160])
        root.addWidget(split, 1)

    # --------------------------------------------------------------- flow
    def lookup(self):
        gene = self.gene_edit.text().strip()
        if not gene:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Please type a gene symbol, "
                                                             "for example TP53.")
            return
        self.run_job(self._fetch_all, (gene,), self._got_all,
                     f"Querying GTEx and Human Protein Atlas for {gene}...",
                     (self.btn_go,))

    @staticmethod
    def _fetch_all(gene: str) -> dict:
        """Query both databases. One failing must not lose the other's result."""
        out = {"gene": gene, "gtex": None, "gtex_error": "", "gtex_genes": [],
               "hpa": None, "hpa_error": ""}
        try:
            genes = services.gtex_resolve_gene(gene)
            out["gtex_genes"] = genes
            exact = [g for g in genes if g["geneSymbol"].upper() == gene.upper()] or genes
            if exact:
                out["gtex"] = services.gtex_median_expression(exact[0]["gencodeId"])
        except services.ServiceError as e:
            out["gtex_error"] = str(e)
        except Exception as e:
            out["gtex_error"] = f"{e.__class__.__name__}: {e}"
        try:
            recs = services.hpa_lookup(gene)
            exact = [r for r in recs if r["gene"].upper() == gene.upper()
                     or r["ensembl"].upper() == gene.upper()]
            out["hpa"] = (exact or recs or [None])[0]
        except services.ServiceError as e:
            out["hpa_error"] = str(e)
        except Exception as e:
            out["hpa_error"] = f"{e.__class__.__name__}: {e}"
        return out

    def _got_all(self, res: dict):
        self.gtex = res["gtex"]
        self.hpa = res["hpa"]
        self.gene_choices = res["gtex_genes"]
        self.gene_box.blockSignals(True)
        self.gene_box.clear()
        for g in self.gene_choices:
            self.gene_box.addItem(f"{g['geneSymbol']} — {g['gencodeId']}", g["gencodeId"])
        self.gene_box.blockSignals(False)
        self._draw_gtex()
        self._draw_hpa()
        self._draw_cells()
        self._write_summary(res)
        if res["gtex_error"] and res["hpa_error"]:
            QMessageBox.warning(self, "BIOINTELLIGENCE",
                                "Neither database returned data:\n\n"
                                f"GTEx: {res['gtex_error']}\n\nHPA: {res['hpa_error']}")
            return
        if self.shell.project:
            prov = []
            if self.gtex:
                prov.append(f"{self.gtex['_source']} retrieved {self.gtex['_retrieved']}")
            if self.hpa:
                prov.append(f"{self.hpa['_source']} retrieved {self.hpa['_retrieved']}")
            self.shell.project.log_analysis(
                "Expression", f"Expression lookup: {res['gene']}", subject=res["gene"],
                result={"gtex_top": (self.gtex or {}).get("rows", [])[:5],
                        "tissue_specificity": (self.hpa or {}).get("tissue_specificity", "")},
                provenance=" | ".join(prov))
            self.shell.refresh_history()
        self.shell.set_status(f"Expression loaded for {res['gene']}")

    def _pick_gene(self):
        gid = self.gene_box.currentData()
        if not gid or (self.gtex and self.gtex.get("gencodeId") == gid):
            return
        self.run_job(services.gtex_median_expression, (gid,),
                     lambda r: (setattr(self, "gtex", r), self._draw_gtex()),
                     f"Loading GTEx expression for {gid}...", (self.btn_go,))

    # --------------------------------------------------------------- draw
    def _draw_gtex(self):
        if not self.gtex:
            self.gtex_plot.placeholder("No GTEx data loaded")
            self.gtex_table.setRowCount(0)
            return
        rows = self.gtex["rows"]
        top = rows[:self.top_spin.value()]
        ax = self.gtex_plot.fresh()
        names = [r["tissue"] for r in top][::-1]
        vals = [r["value"] for r in top][::-1]
        ax.barh(names, vals, color="#38bdf8")
        ax.set_xlabel(f"Median expression ({self.gtex['unit']})")
        ax.set_title(f"{self.gtex['symbol']} — top {len(top)} of {len(rows)} GTEx tissues")
        ax.grid(axis="x", alpha=0.3)
        ax.tick_params(axis="y", labelsize=7)
        self.gtex_plot.draw_idle()

        self.gtex_table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            self.gtex_table.setItem(i, 0, QTableWidgetItem(r["tissue"]))
            self.gtex_table.setItem(i, 1, QTableWidgetItem(f"{r['value']:,.3f}"))
            self.gtex_table.setItem(i, 2, QTableWidgetItem(r["unit"]))

    def _draw_hpa(self):
        if not self.hpa:
            self.hpa_plot.placeholder("No Human Protein Atlas record")
            self.hpa_view.setHtml("<p style='color:#8899aa'>No HPA record loaded.</p>")
            return
        d = self.hpa
        tis = d["tissue_ntpm"]
        ax = self.hpa_plot.fresh()
        if tis:
            items = sorted(tis.items(), key=lambda kv: kv[1], reverse=True)[:20][::-1]
            ax.barh([k for k, _ in items], [v for _, v in items], color="#22d3ee")
            ax.set_xlabel("nTPM")
            ax.set_title(f"{d['gene']} — tissues where HPA calls it enriched")
            ax.grid(axis="x", alpha=0.3)
            ax.tick_params(axis="y", labelsize=7)
            self.hpa_plot.draw_idle()
        else:
            self.hpa_plot.placeholder(
                f"HPA class: {d['tissue_specificity'] or 'unknown'}\n"
                "No single enriched tissue listed — see the GTEx tab for the full profile")

        h = [f"<h2>{d['gene']}</h2>"]
        if d["description"]:
            h.append(f"<p>{d['description']}</p>")
        h.append("<table>")
        rows = [("Ensembl", d["ensembl"]),
                ("UniProt", ", ".join(d["uniprot"])),
                ("Synonyms", ", ".join(d["synonyms"])),
                ("RNA tissue specificity", f"<b>{d['tissue_specificity'] or 'not stated'}</b>"),
                ("Subcellular location", ", ".join(d["subcellular"])),
                ("Protein class", ", ".join(d["protein_class"][:6])),
                ("Biological process", ", ".join(d["biological_process"][:6])),
                ("Disease involvement", ", ".join(d["disease"][:6]))]
        for k, v in rows:
            if v:
                h.append(f"<tr><td><b>{k}</b></td><td>{v}</td></tr>")
        h.append("</table>")
        if tis:
            h.append("<h3>Tissue-enriched nTPM</h3><table>")
            for k, v in sorted(tis.items(), key=lambda kv: kv[1], reverse=True):
                h.append(f"<tr><td>{k}</td><td>{v:,.1f}</td></tr>")
            h.append("</table>")
        else:
            h.append("<p class=hint>HPA lists enriched tissues only. An empty list with "
                     "'Low tissue specificity' means the gene is expressed broadly — "
                     "<b>not</b> that it is absent. The GTEx tab shows every tissue.</p>")
        h.append(f"<p class=hint>Source: {d['_source']} · retrieved {d['_retrieved']}</p>")
        self.hpa_view.setHtml(_style(h))

    def _draw_cells(self):
        d = self.hpa
        if not d:
            self.cell_plot.placeholder("No Human Protein Atlas record")
            self.cell_table.setRowCount(0)
            return
        groups = [("Cell line", d["cellline_ntpm"]), ("Blood cell", d["blood_ntpm"]),
                  ("Single cell type", d["singlecell_ntpm"])]
        rows = [(k, v, g) for g, dd in groups for k, v in dd.items()]
        rows.sort(key=lambda r: r[1], reverse=True)
        ax = self.cell_plot.fresh()
        if rows:
            top = rows[:20][::-1]
            colors = {"Cell line": "#818cf8", "Blood cell": "#fb7185",
                      "Single cell type": "#34d399"}
            ax.barh([r[0] for r in top], [r[1] for r in top],
                    color=[colors[r[2]] for r in top])
            ax.set_xlabel("nTPM")
            ax.set_title(f"{d['gene']} — enriched cell lines, blood and single-cell types")
            ax.grid(axis="x", alpha=0.3)
            ax.tick_params(axis="y", labelsize=7)
            from matplotlib.patches import Patch
            seen = {r[2] for r in top}
            ax.legend(handles=[Patch(color=colors[g], label=g) for g in colors if g in seen],
                      fontsize=7, loc="lower right")
            self.cell_plot.draw_idle()
        else:
            self.cell_plot.placeholder("HPA lists no enriched cell line or blood cell "
                                       "for this gene")
        self.cell_table.setRowCount(len(rows))
        for i, (name, val, grp) in enumerate(rows):
            self.cell_table.setItem(i, 0, QTableWidgetItem(name))
            self.cell_table.setItem(i, 1, QTableWidgetItem(f"{val:,.1f}"))
            self.cell_table.setItem(i, 2, QTableWidgetItem(grp))

    def _write_summary(self, res):
        g, d = self.gtex, self.hpa
        h = ["<table>"]
        if g and g["rows"]:
            top = g["rows"][:3]
            best = ", ".join(f"{r['tissue']} ({r['value']:,.1f})" for r in top)
            allv = [r["value"] for r in g["rows"]]
            med = sorted(allv)[len(allv) // 2]
            h.append(f"<tr><td><b>Highest GTEx tissues</b></td><td>{best} {g['unit']}</td></tr>")
            h.append(f"<tr><td><b>Across {len(allv)} tissues</b></td>"
                     f"<td>median {med:,.1f}, max {max(allv):,.1f}, min {min(allv):,.1f} "
                     f"{g['unit']}</td></tr>")
            h.append(f"<tr><td><b>GTEx source</b></td>"
                     f"<td>{g['_source']} · retrieved {g['_retrieved']}</td></tr>")
        elif res["gtex_error"]:
            h.append(f"<tr><td><b>GTEx</b></td><td style='color:#fbbf24'>"
                     f"{res['gtex_error'].splitlines()[0]}</td></tr>")
        if d:
            h.append(f"<tr><td><b>HPA specificity</b></td>"
                     f"<td>{d['tissue_specificity'] or 'not stated'}</td></tr>")
            h.append(f"<tr><td><b>HPA source</b></td>"
                     f"<td>{d['_source']} · retrieved {d['_retrieved']}</td></tr>")
        elif res["hpa_error"]:
            h.append(f"<tr><td><b>HPA</b></td><td style='color:#fbbf24'>"
                     f"{res['hpa_error'].splitlines()[0]}</td></tr>")
        h.append("</table><p class=hint>These are measured values from public databases, "
                 "for normal (untreated) samples. They do not tell you what the gene will do "
                 "in your own experiment or after a treatment.</p>")
        self.summary.setHtml(_style(h))

    # ------------------------------------------------------------- export
    def export_csv(self):
        if not self.gtex and not self.hpa:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Look up a gene first.")
            return
        gene = safe_name(self.gene_edit.text() or "gene")
        path = self.shell.ask_save(f"{gene}_expression.csv", "CSV (*.csv)")
        if not path:
            return
        rows = []
        if self.gtex:
            for r in self.gtex["rows"]:
                rows.append(["GTEx", self.gtex["_source"], r["tissue"], r["value"], r["unit"],
                             self.gtex["_retrieved"]])
        if self.hpa:
            for grp, dd in (("HPA tissue-enriched", self.hpa["tissue_ntpm"]),
                            ("HPA cell line", self.hpa["cellline_ntpm"]),
                            ("HPA blood cell", self.hpa["blood_ntpm"]),
                            ("HPA single cell", self.hpa["singlecell_ntpm"])):
                for k, v in dd.items():
                    rows.append([grp, self.hpa["_source"], k, v, "nTPM", self.hpa["_retrieved"]])
        text = cs.table_to_csv(["Dataset", "Source", "Sample", "Value", "Unit", "Retrieved"], rows)
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        self.shell.saved(path, "expression table")

    def save_plot(self):
        plot = {0: self.gtex_plot, 1: self.hpa_plot, 2: self.cell_plot}.get(
            self.tabs.currentIndex())
        if plot is None:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Open a plot tab first.")
            return
        gene = safe_name(self.gene_edit.text() or "gene")
        path = self.shell.ask_save(f"{gene}_expression.png",
                                   "PNG (*.png);;PDF (*.pdf);;SVG (*.svg)")
        if path:
            plot.save(path)
            self.shell.saved(path, "plot")

    def set_gene(self, gene: str):
        self.gene_edit.setText(gene)
        self.lookup()


def _wrap(layout):
    w = QWidget()
    w.setLayout(layout)
    return w


def _style(parts):
    return ("<style>td{padding:3px 10px;vertical-align:top} h2{margin:4px 0} "
            "h3{margin:10px 0 4px 0;font-size:14px} .hint{color:#8fa8ba;font-size:11px} "
            "p.hint{color:#8fa8ba;font-size:11px} a{color:#22d3ee}</style>" + "".join(parts))


ABOUT_HTML = """
<style>td{padding:3px 10px;vertical-align:top} h3{margin:12px 0 4px 0}</style>
<h2>Reading these numbers</h2>

<h3>TPM and nTPM</h3>
<p><b>TPM</b> (transcripts per million) is how many of every million transcripts in a sample come
from this gene, after correcting for gene length. <b>nTPM</b> is HPA's normalised version, so values
can be compared between their datasets. Both are relative: a TPM of 50 in liver and 50 in brain
means the same share of the transcript pool, not the same number of molecules per cell.</p>

<h3>What counts as "expressed"</h3>
<p>As a rough guide: below ~1 TPM is usually treated as not meaningfully expressed, 1–10 is low,
10–100 is moderate, and above 100 is high. These are conventions, not thresholds with a biological
definition, and they vary between tissues and protocols.</p>

<h3>GTEx</h3>
<p>Median expression across post-mortem samples from hundreds of donors, covering around 54 tissue
sites. It is the best source for "where in the body is this gene on?" This app queries the
<b>v8</b> release because the newer release currently returns empty results from the median
expression endpoint.</p>

<h3>Human Protein Atlas</h3>
<p>HPA classifies each gene (tissue-enriched, group-enriched, tissue-enhanced, low tissue
specificity) and lists only the samples where the gene is <i>enriched</i>. If a gene shows
"Low tissue specificity" with no tissues listed, it is expressed broadly — that is not the same as
not expressed. Check the GTEx tab for the full profile.</p>

<h3>What this module does not do</h3>
<ul>
<li>It does not predict expression after a treatment, knockout or any other perturbation.</li>
<li>It does not analyse your own RNA-seq or qPCR data.</li>
<li>mRNA level does not equal protein level, and neither proves pathway activation.</li>
<li>Values come from normal, untreated samples, mostly bulk tissue — a tissue average hides which
cell type inside it carries the signal.</li>
</ul>
<p>Always record the database and retrieval date when you publish these numbers. The app stores
both with every lookup in the project history.</p>
"""
