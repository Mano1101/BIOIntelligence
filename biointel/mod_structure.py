"""MODULE 04 — Protein structure prediction, retrieval and confidence analysis.

Carried over from FoldStudio and wired into the BIOINTELLIGENCE shell.
"""
from __future__ import annotations

import base64
import json
import os
import re
import webbrowser

from PySide6.QtCore import QUrl, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication
from PySide6.QtWebEngineCore import QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QSplitter, QTableWidget,
    QTableWidgetItem, QTabWidget, QTextBrowser, QToolBar, QVBoxLayout, QWidget,
)

from matplotlib.colors import LinearSegmentedColormap

from . import core_struct as core
from . import services
from .widgets import JobMixin, Plot, resource_path, safe_name
from .ui_tabs import ScrollTabWidget, ScrollSplitter
from .mod_nim_panel import NimPanel


class PlddtPlot(Plot):
    residueClicked = Signal(str, int)

    def __init__(self):
        super().__init__(height=2.6)
        self.st = None
        self.mpl_connect("button_press_event", self._click)

    def plot_structure(self, st):
        self.st = st
        ax = self.fresh()
        vals = st.plddt_values()
        x = list(range(1, len(vals) + 1))
        if st.is_prediction:
            for _n, lo, hi, col in core.BANDS:
                ax.axhspan(lo, min(hi, 100), color=col, alpha=0.18, lw=0)
            ax.set_ylim(0, 100)
            ax.set_ylabel("pLDDT")
            ax.set_title("Per-residue confidence (click to locate a residue)")
        else:
            ax.set_ylabel("B-factor")
            ax.set_title("Per-residue B-factor (experimental structure)")
        ax.plot(x, vals, color="#22d3ee", lw=1.2)
        prev = None
        for i, r in enumerate(st.residues):
            if prev is not None and r.chain != prev:
                ax.axvline(i + 0.5, color="#8fa8ba", ls="--", lw=0.8)
            prev = r.chain
        ax.set_xlim(1, max(2, len(vals)))
        ax.set_xlabel("Residue (sequence order)")
        ax.grid(alpha=0.25)
        self.draw_idle()

    def _click(self, ev):
        if self.st is None or ev.xdata is None:
            return
        i = int(round(ev.xdata)) - 1
        if 0 <= i < len(self.st.residues):
            r = self.st.residues[i]
            self.residueClicked.emit(r.chain, r.number)


class PaePlot(Plot):
    def __init__(self):
        super().__init__(width=4.4, height=3.6)
        self.placeholder("No PAE data.\nAlphaFold DB entries include it,\nor open a PAE .json file.")

    def plot_pae(self, pae):
        ax = self.fresh()
        cmap = LinearSegmentedColormap.from_list("pae", ["#07351a", "#2f8f4f", "#a9dcb4", "#ffffff"])
        im = ax.imshow(pae, cmap=cmap, vmin=0,
                       vmax=max(30, max(max(r) for r in pae)), origin="upper")
        ax.set_xlabel("Scored residue")
        ax.set_ylabel("Aligned residue")
        ax.set_title("Predicted Aligned Error (Å)")
        cb = self.fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
        cb.set_label("Expected position error (Å)")
        self.draw_idle()


class StructurePanel(QWidget, JobMixin):
    TITLE = "Structure"

    def __init__(self, shell):
        super().__init__()
        self.shell = shell
        self.st = None
        self.viewer_ready = False
        self.pending_js: list[str] = []
        self._build()

    # ------------------------------------------------------------- layout
    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        h = QLabel("Protein Structure")
        h.setObjectName("h1")
        root.addWidget(h)
        sub = QLabel("Predict a structure from sequence (ESMFold), fetch a ready-made AlphaFold "
                     "model, or open a PDB/mmCIF file. Then read its per-residue confidence.")
        sub.setObjectName("hint")
        sub.setWordWrap(True)
        root.addWidget(sub)

        split = ScrollSplitter(Qt.Horizontal)
        split.addWidget(self._input_side())
        split.addWidget(self._viewer_side())
        split.addWidget(self._result_side())
        split.setSizes([330, 620, 430])
        split.setChildrenCollapsible(False)
        root.addWidget(split, 1)

    def _input_side(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 8, 8, 0)
        self.inputs = ScrollTabWidget()

        p = QWidget()
        pl = QVBoxLayout(p)
        pl.addWidget(QLabel("Protein sequence (plain or FASTA):"))
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("Name (optional)")
        pl.addWidget(self.name_edit)
        self.seq_edit = QPlainTextEdit()
        self.seq_edit.setPlaceholderText("MKTAYIAKQRQISFVKSHFSRQ...")
        self.seq_edit.setStyleSheet("font-family: Consolas, 'DejaVu Sans Mono', monospace;")
        self.seq_edit.textChanged.connect(self._seq_changed)
        pl.addWidget(self.seq_edit, 1)
        self.seq_info = QLabel("Length: 0")
        self.seq_info.setWordWrap(True)
        self.seq_info.setObjectName("hint")
        pl.addWidget(self.seq_info)
        self.btn_predict = QPushButton("Predict structure (ESMFold)")
        self.btn_predict.setObjectName("primary")
        self.btn_predict.setMinimumHeight(36)
        self.btn_predict.clicked.connect(self.predict)
        pl.addWidget(self.btn_predict)
        note = QLabel(f"Free, up to {services.ESMFOLD_MAX_LEN} residues. For longer proteins or "
                      "the most accurate model use AlphaFold2 below, then open the result with "
                      "Open file.")
        note.setObjectName("hint")
        note.setWordWrap(True)
        pl.addWidget(note)
        row = QHBoxLayout()
        b1 = QPushButton("AlphaFold2 (ColabFold)")
        b1.clicked.connect(self.open_colabfold)
        b2 = QPushButton("AlphaFold 3 Server")
        b2.clicked.connect(self.open_afserver)
        row.addWidget(b1)
        row.addWidget(b2)
        pl.addLayout(row)
        self.inputs.addTab(p, "Predict")

        d = QWidget()
        dl = QVBoxLayout(d)
        dl.addWidget(QLabel("UniProt accession, or protein / gene name:"))
        self.db_query = QLineEdit()
        self.db_query.setPlaceholderText("P04637   or   TP53")
        self.db_query.returnPressed.connect(self.db_go)
        dl.addWidget(self.db_query)
        self.db_org = QLineEdit()
        self.db_org.setPlaceholderText("Organism (optional): Homo sapiens / Mus musculus")
        self.db_org.returnPressed.connect(self.db_go)
        dl.addWidget(self.db_org)
        rr = QHBoxLayout()
        self.btn_search = QPushButton("Search UniProt")
        self.btn_search.clicked.connect(self.db_search)
        self.btn_fetch = QPushButton("Get AlphaFold model")
        self.btn_fetch.setObjectName("primary")
        self.btn_fetch.clicked.connect(self.db_fetch)
        rr.addWidget(self.btn_search)
        rr.addWidget(self.btn_fetch)
        dl.addLayout(rr)
        self.db_results = QTableWidget(0, 5)
        self.db_results.setHorizontalHeaderLabels(["Accession", "Gene", "Protein", "Organism", "Len"])
        self.db_results.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.db_results.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.db_results.verticalHeader().hide()
        hh = self.db_results.horizontalHeader()
        for c in (0, 1, 3, 4):
            hh.setSectionResizeMode(c, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(2, QHeaderView.Stretch)
        self.db_results.cellClicked.connect(
            lambda r, _c: self.db_query.setText(self.db_results.item(r, 0).text()))
        self.db_results.cellDoubleClicked.connect(
            lambda r, _c: self.db_fetch(self.db_results.item(r, 0).text()))
        dl.addWidget(self.db_results, 1)
        tip = QLabel("Double-click a result to load its model.")
        tip.setObjectName("hint")
        dl.addWidget(tip)
        self.inputs.addTab(d, "AlphaFold DB")
        lay.addWidget(self.inputs, 1)

        br = QHBoxLayout()
        bo = QPushButton("Open file...")
        bo.clicked.connect(self.open_file)
        bp = QPushButton("Open PAE .json")
        bp.clicked.connect(self.open_pae)
        br.addWidget(bo)
        br.addWidget(bp)
        lay.addLayout(br)
        bs = QPushButton("Save structure + table to project")
        bs.clicked.connect(self.save_to_project)
        lay.addWidget(bs)
        return w

    def _viewer_side(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 8, 0, 0)
        tb = QToolBar()
        tb.setMovable(False)
        tb.addWidget(QLabel(" Style "))
        self.style_box = QComboBox()
        for label, key in [("Cartoon", "cartoon"), ("Cartoon + sticks", "cartoon+stick"),
                           ("Backbone trace", "trace"), ("Sticks", "stick"),
                           ("Spheres", "sphere"), ("Lines", "line"), ("Surface", "surface")]:
            self.style_box.addItem(label, key)
        self.style_box.currentIndexChanged.connect(
            lambda: self.js(f"setStyle('{self.style_box.currentData()}')"))
        tb.addWidget(self.style_box)
        tb.addWidget(QLabel("  Colour "))
        self.color_box = QComboBox()
        for label, key in [("Confidence (pLDDT)", "plddt"), ("Rainbow (N→C)", "rainbow"),
                           ("Chain", "chain"), ("Secondary structure", "ss"),
                           ("Residue type", "residue"), ("Hydrophobicity", "hydro")]:
            self.color_box.addItem(label, key)
        self.color_box.currentIndexChanged.connect(
            lambda: self.js(f"setColor('{self.color_box.currentData()}')"))
        tb.addWidget(self.color_box)
        tb.addSeparator()
        self.spin = QCheckBox("Spin")
        self.spin.toggled.connect(lambda on: self.js(f"setSpin({'true' if on else 'false'})"))
        tb.addWidget(self.spin)
        self.light_bg = QCheckBox("Light bg")
        self.light_bg.toggled.connect(
            lambda on: self.js(f"setBackground('{'white' if on else '#0b2033'}')"))
        tb.addWidget(self.light_bg)
        tb.addSeparator()
        tb.addAction("Reset", lambda: self.js("resetView()"))
        tb.addAction("Clear", lambda: self.js("clearHighlight()"))
        tb.addAction("Save image", self.save_snapshot)
        lay.addWidget(tb)

        self.title_label = QLabel("")
        self.title_label.setAlignment(Qt.AlignCenter)
        self.title_label.setObjectName("h2")
        lay.addWidget(self.title_label)

        self.view = QWebEngineView()
        s = self.view.settings()
        s.setAttribute(QWebEngineSettings.LocalContentCanAccessFileUrls, True)
        s.setAttribute(QWebEngineSettings.WebGLEnabled, True)
        self.view.loadFinished.connect(self._viewer_loaded)
        self.view.load(QUrl.fromLocalFile(resource_path("assets", "viewer.html")))
        lay.addWidget(self.view, 1)

        legend = QLabel(
            "<span style='background:#0053D6;color:white'>&nbsp;Very high &gt;90&nbsp;</span> "
            "<span style='background:#65CBF3;color:#111'>&nbsp;Confident 70–90&nbsp;</span> "
            "<span style='background:#FFDB13;color:#111'>&nbsp;Low 50–70&nbsp;</span> "
            "<span style='background:#FF7D45;color:#111'>&nbsp;Very low &lt;50&nbsp;</span>")
        legend.setAlignment(Qt.AlignCenter)
        lay.addWidget(legend)
        return w

    def _result_side(self):
        self.tabs = ScrollTabWidget()
        self.summary = QTextBrowser()
        self.summary.setOpenLinks(False)
        self.summary.anchorClicked.connect(self._summary_link)
        self.summary.setHtml("<p style='color:#8899aa'>Results will appear here.</p>")
        self.tabs.addTab(self.summary, "Summary")
        self.plddt_plot = PlddtPlot()
        self.plddt_plot.residueClicked.connect(lambda ch, n: self.js(f"highlight('{ch}',{n},{n})"))
        self.tabs.addTab(self.plddt_plot, "Confidence")
        self.pae_plot = PaePlot()
        self.tabs.addTab(self.pae_plot, "PAE")
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Chain", "No.", "Residue", "pLDDT", "Class"])
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.cellClicked.connect(self._table_click)
        self.tabs.addTab(self.table, "Residues")
        self.seq_view = QTextBrowser()
        self.seq_view.setStyleSheet("font-family: Consolas, 'DejaVu Sans Mono', monospace;")
        self.tabs.addTab(self.seq_view, "Sequence")
        self.tabs.addTab(NimPanel("openfold3", self.shell), "OpenFold3 (NVIDIA)")
        self.tabs.addTab(NimPanel("boltz2", self.shell), "Boltz-2 (NVIDIA)")
        return self.tabs

    # ------------------------------------------------------------- viewer
    def _viewer_loaded(self, ok):
        self.viewer_ready = bool(ok)
        for code in self.pending_js:
            self.view.page().runJavaScript(code)
        self.pending_js.clear()
        if ok:
            self.js("setBackground('#0b2033')")

    def js(self, code, callback=None):
        if not self.viewer_ready:
            self.pending_js.append(code)
            return
        if callback:
            self.view.page().runJavaScript(code, 0, callback)
        else:
            self.view.page().runJavaScript(code)

    # ------------------------------------------------------------ predict
    def _seq_changed(self):
        recs = core.parse_sequence_input(self.seq_edit.toPlainText())
        if not recs:
            self.seq_info.setText("Length: 0")
            return
        r = recs[0]
        probs = core.validate_protein(r.sequence)
        txt = (f"Length: <b>{len(r.sequence)}</b> aa &nbsp; "
               f"MW ≈ {core.molecular_weight(r.sequence) / 1000:.1f} kDa")
        if probs:
            txt += "<br><span style='color:#fb7185'>" + "<br>".join(probs) + "</span>"
        elif len(r.sequence) > services.ESMFOLD_MAX_LEN:
            txt += (f"<br><span style='color:#fb7185'>Longer than "
                    f"{services.ESMFOLD_MAX_LEN} aa — use ColabFold.</span>")
        self.seq_info.setText(txt)

    def predict(self):
        recs = core.parse_sequence_input(self.seq_edit.toPlainText())
        if not recs:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Paste a protein sequence first.")
            return
        r = recs[0]
        name = self.name_edit.text().strip() or (r.name if r.name != "query" else "my_protein")
        probs = core.validate_protein(r.sequence)
        if probs:
            QMessageBox.warning(self, "BIOINTELLIGENCE", "\n".join(probs))
            return
        self.run_job(services.predict_esmfold, (r.sequence, name), self._loaded,
                     f"Predicting {name} ({len(r.sequence)} aa) — usually under a minute...",
                     (self.btn_predict,))

    def _clip_sequence(self):
        recs = core.parse_sequence_input(self.seq_edit.toPlainText())
        if recs:
            QGuiApplication.clipboard().setText(recs[0].sequence)
            return True
        return False

    def open_colabfold(self):
        copied = self._clip_sequence()
        msg = ("ColabFold runs AlphaFold2 free in Google Colab (Google account needed).\n\n"
               "1. Paste your sequence into 'query_sequence'.\n"
               "2. Runtime ▸ Run all, then wait.\n"
               "3. Download and unzip the result, and open the 'rank_001' .pdb file here with "
               "Open file. Its 'scores_rank_001' .json gives the PAE map.")
        if copied:
            msg = "Your sequence is copied to the clipboard.\n\n" + msg
        QMessageBox.information(self, "AlphaFold2 via ColabFold", msg)
        webbrowser.open(services.COLABFOLD_URL)

    def open_afserver(self):
        copied = self._clip_sequence()
        msg = ("AlphaFold Server runs AlphaFold 3 free for non-commercial research (Google "
               "account, daily job limit). It can model protein + DNA/RNA/ligand complexes.\n\n"
               "Download the result and open the model .cif file here with Open file.")
        if copied:
            msg = "Your sequence is copied to the clipboard.\n\n" + msg
        QMessageBox.information(self, "AlphaFold 3 Server", msg)
        webbrowser.open(services.AF_SERVER_URL)

    # --------------------------------------------------------- AlphaFold DB
    def db_go(self):
        q = self.db_query.text().strip()
        self.db_fetch() if services.ACC_RE.match(q.upper()) else self.db_search()

    def db_search(self):
        q = self.db_query.text().strip()
        if not q:
            return
        self.run_job(services.search_uniprot, (q, self.db_org.text()), self._show_search,
                     f"Searching UniProt for '{q}'...", (self.btn_search,))

    def _show_search(self, rows):
        self.db_results.setRowCount(0)
        for row in rows:
            i = self.db_results.rowCount()
            self.db_results.insertRow(i)
            for c, k in enumerate(["accession", "gene", "protein", "organism", "length"]):
                it = QTableWidgetItem(str(row[k]))
                if row["reviewed"] == "Swiss-Prot" and c == 0:
                    it.setForeground(QColor("#22d3ee"))
                    it.setToolTip("Reviewed (Swiss-Prot)")
                self.db_results.setItem(i, c, it)
        self.shell.set_status(f"{len(rows)} UniProt entries. Cyan = reviewed (Swiss-Prot).")

    def db_fetch(self, acc=None):
        acc = acc if isinstance(acc, str) and acc else self.db_query.text().strip()
        if not acc:
            r = self.db_results.currentRow()
            if r >= 0:
                acc = self.db_results.item(r, 0).text()
        if not services.ACC_RE.match((acc or "").upper()):
            QMessageBox.information(self, "BIOINTELLIGENCE",
                                    "Enter a UniProt accession (e.g. P04637), or search by name "
                                    "and pick a result.")
            return
        self.run_job(services.fetch_afdb, (acc,), self._loaded,
                     f"Downloading AlphaFold model for {acc}...", (self.btn_fetch,))

    # ---------------------------------------------------------------- show
    def _loaded(self, st):
        self.show_structure(st)
        if self.shell.project:
            self.shell.project.log_analysis(
                "Structure", f"{st.source}: {st.title}", subject=st.title,
                result={"mean_plddt": core.confidence_summary(st)["mean_plddt"],
                        "residues": len(st.residues)},
                provenance=f"{st.source}; {st.meta.get('Source', '')}".strip("; "))
            self.shell.refresh_history()
        self.shell.set_status(f"Loaded {st.title} ({st.source})")

    def show_structure(self, st):
        self.st = st
        if not st.is_prediction and self.color_box.currentData() == "plddt":
            self.color_box.blockSignals(True)
            self.color_box.setCurrentIndex(1)
            self.color_box.blockSignals(False)
        self.js(f"state.color='{self.color_box.currentData()}'; "
                f"state.style='{self.style_box.currentData()}';")
        self.js(f"loadPDB({json.dumps(st.pdb_text)}, {'true' if st.is_prediction else 'false'})")
        self.js(f"setBackground('{'white' if self.light_bg.isChecked() else '#0b2033'}')")
        self.title_label.setText(f"{st.title} · {st.source} · {len(st.residues)} residues")
        self.plddt_plot.plot_structure(st)
        self.pae_plot.plot_pae(st.pae) if st.pae else self.pae_plot.placeholder("No PAE for this structure.")
        self._fill_table(st)
        self._fill_summary(st)
        self._fill_sequence(st)

    def _fill_table(self, st):
        self.table.setHorizontalHeaderItem(
            3, QTableWidgetItem("pLDDT" if st.is_prediction else "B-factor"))
        self.table.setRowCount(len(st.residues))
        colors = {n: QColor(c) for n, _, _, c in core.BANDS}
        for i, r in enumerate(st.residues):
            band = core.band_of(r.plddt) if st.is_prediction else ""
            for c, v in enumerate([r.chain, f"{r.number}{r.icode}", r.name,
                                   f"{r.plddt:.1f}", band]):
                it = QTableWidgetItem(v)
                if c == 4 and band:
                    col = QColor(colors[band])
                    col.setAlpha(120)
                    it.setBackground(col)
                    it.setForeground(QColor("#102030"))
                self.table.setItem(i, c, it)

    def _fill_summary(self, st):
        s = core.confidence_summary(st)
        h = ["<style>td{padding:2px 9px} h3{margin:8px 0 3px 0} "
             ".hint{color:#8fa8ba;font-size:11px} a{color:#22d3ee}</style>"]
        h.append(f"<h2>{st.title}</h2><table>")
        h.append(f"<tr><td><b>Source</b></td><td>{st.source}</td></tr>")
        for k, v in st.meta.items():
            if v not in ("", None):
                h.append(f"<tr><td><b>{k}</b></td><td>{v}</td></tr>")
        h.append(f"<tr><td><b>Residues</b></td><td>{s['residues']} "
                 f"(chains: {', '.join(st.chains)})</td></tr>")
        h.append(f"<tr><td><b>Mol. weight</b></td><td>≈ {s['mw_kda']:.1f} kDa</td></tr></table>")
        if st.is_prediction:
            mean = s["mean_plddt"]
            verdict = ("Very reliable overall" if mean >= 90 else
                       "Good — backbone reliable" if mean >= 70 else
                       "Partly reliable — check the low regions" if mean >= 50 else
                       "Low confidence — treat with caution")
            h.append(f"<h3>Confidence</h3><p>Mean pLDDT: "
                     f"<b style='font-size:15px'>{mean:.1f}</b> — {verdict}</p><table>")
            for name, _lo, _hi, col in core.BANDS:
                pct = s["band_percent"][name]
                bar = f"<span style='background:{col}'>{'&nbsp;' * max(1, int(pct / 2.5))}</span>"
                h.append(f"<tr><td>{name}</td><td>{bar} {pct:.1f}% "
                         f"({s['band_counts'][name]})</td></tr>")
            h.append("</table>")
            if s["low_regions"]:
                h.append("<h3>Very-low-confidence stretches (&lt;50)</h3>"
                         "<p class=hint>Often flexible or disordered. Click to show in 3D:</p><ul>")
                for ch, a, b in s["low_regions"]:
                    h.append(f"<li><a href='hl:{ch}:{a}:{b}'>Chain {ch}: {a}–{b}</a> "
                             f"({b - a + 1} residues)</li>")
                h.append("</ul>")
            else:
                h.append("<p class=hint>No long very-low-confidence stretches.</p>")
            if st.source == "ESMFold":
                h.append("<p class=hint>ESMFold predicts from a single sequence (no MSA). It is "
                         "fast but usually a little less accurate than AlphaFold2 — confirm "
                         "important results with ColabFold or the AlphaFold DB model.</p>")
            h.append("<p class=hint><b>pLDDT</b> = confidence in each residue's local position "
                     "(0–100). <b>PAE</b> = confidence in the relative position of two parts; "
                     "low PAE (dark green) means reliable relative placement. A predicted "
                     "structure is a hypothesis, not an experimental structure.</p>")
        else:
            h.append(f"<p>This looks like an experimental structure, so the colours and plot show "
                     f"<b>B-factors</b> (mean {s['mean_plddt']:.1f}), not pLDDT.</p>")
        self.summary.setHtml("".join(h))

    def _fill_sequence(self, st):
        parts = []
        band_col = {n: c for n, _, _, c in core.BANDS}
        for ch in st.chains:
            res = [r for r in st.residues if r.chain == ch]
            html = []
            for i, r in enumerate(res):
                col = band_col[core.band_of(r.plddt)] if st.is_prediction else "transparent"
                if i % 60 == 0:
                    num = f"{r.number:>5} ".replace(" ", "&nbsp;")
                    html.append(f"<br><span style='color:#8fa8ba'>{num}</span>")
                elif i % 10 == 0:
                    html.append("&nbsp;")
                fg = "#102030" if st.is_prediction else "inherit"
                html.append(f"<span style='background:{col};color:{fg}'>{r.one}</span>")
            parts.append(f"<b>Chain {ch}</b> ({len(res)} aa)" + "".join(html))
        txt = "<br><br>".join(parts)
        if st.is_prediction:
            txt += "<br><br><span style='color:#8fa8ba'>Background = confidence colour.</span>"
        self.seq_view.setHtml(f"<div style='font-family:Consolas,monospace'>{txt}</div>")

    def _summary_link(self, url: QUrl):
        s = url.toString()
        if s.startswith("hl:"):
            _, ch, a, b = s.split(":")
            self.js(f"highlight('{ch}',{int(a)},{int(b)})")

    def _table_click(self, row, _col):
        if self.st and 0 <= row < len(self.st.residues):
            r = self.st.residues[row]
            self.js(f"highlight('{r.chain}',{r.number},{r.number})")

    # --------------------------------------------------------------- files
    def open_file(self, path=None):
        if not isinstance(path, (str, list, tuple)):
            path, _ = QFileDialog.getOpenFileName(
                self, "Open structure", "",
                "Structures (*.pdb *.ent *.cif *.mmcif);;All files (*)")
        else:
            path = path
        if not path:
            return
        try:
            st = core.load_structure_file(path)
        except Exception as e:
            QMessageBox.warning(self, "BIOINTELLIGENCE", f"Could not read this file:\n{e}")
            return
        st.meta = {"File": path}
        m = re.search(r"(rank_\d+)", os.path.basename(path))
        if m:
            folder = os.path.dirname(path)
            for f in os.listdir(folder):
                if f.endswith(".json") and m.group(1) in f and "scores" in f:
                    try:
                        with open(os.path.join(folder, f), encoding="utf-8") as fh:
                            st.pae = core.parse_pae(json.load(fh))
                    except Exception:
                        pass
                    break
        self.show_structure(st)
        self.shell.set_status(f"Opened {path}")

    def open_pae(self):
        if not self._need():
            return
        path, _ = QFileDialog.getOpenFileName(self, "Open PAE json", "", "JSON (*.json)")
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as fh:
                pae = core.parse_pae(json.load(fh))
        except Exception as e:
            QMessageBox.warning(self, "BIOINTELLIGENCE", f"Could not read PAE:\n{e}")
            return
        if len(pae) != len(self.st.residues):
            QMessageBox.warning(self, "BIOINTELLIGENCE",
                                f"PAE size ({len(pae)}) does not match the structure "
                                f"({len(self.st.residues)} residues). Is it the right file?")
        self.st.pae = pae
        self.pae_plot.plot_pae(pae)
        self.tabs.setCurrentWidget(self.pae_plot)

    def _need(self):
        if not self.st:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Load a structure first.")
            return False
        return True

    def save_snapshot(self):
        if not self._need():
            return
        path = self.shell.ask_save(safe_name(self.st.title) + "_3D.png", "PNG (*.png)")
        if not path:
            return

        def got(uri):
            if not uri or "," not in uri:
                QMessageBox.warning(self, "BIOINTELLIGENCE", "Could not capture the 3D image. "
                                                             "Is the 3D view showing?")
                return
            with open(path, "wb") as fh:
                fh.write(base64.b64decode(uri.split(",", 1)[1]))
            self.shell.saved(path, "3D image")
        self.js("snapshot()", got)

    def save_to_project(self):
        if not self._need():
            return
        if not self.shell.project:
            QMessageBox.information(self, "BIOINTELLIGENCE",
                                    "Create or open a project first (Project tab).")
            return
        pr = self.shell.project
        base = os.path.join(pr.results_dir, safe_name(self.st.title))
        with open(base + ".pdb", "w", encoding="utf-8") as fh:
            fh.write(self.st.pdb_text)
        with open(base + "_plddt.csv", "w", encoding="utf-8", newline="") as fh:
            fh.write(core.residues_csv(self.st))
        pr.add_file(base + ".pdb", "structure")
        pr.add_file(base + "_plddt.csv", "table")
        pr.add_sequence(self.st.title, "protein", self.st.sequence, "", self.st.source)
        self.shell.refresh_history()
        self.shell.saved(base + ".pdb", "structure and pLDDT table")

    def load_sequence(self, name: str, seq: str):
        self.inputs.setCurrentIndex(0)
        self.name_edit.setText(name)
        self.seq_edit.setPlainText(seq)
        self._seq_changed()
