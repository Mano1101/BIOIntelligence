"""MODULE 10 — Multi-omics integration: joining layers on shared samples."""
from __future__ import annotations

import os

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QFileDialog, QHBoxLayout, QHeaderView, QLabel,
    QListWidget, QMessageBox, QPushButton, QSpinBox, QSplitter, QTableWidget,
    QTableWidgetItem, QTabWidget, QTextBrowser, QVBoxLayout, QWidget,
)

from . import core_data as cd
from . import core_omics as co
from .widgets import JobMixin, Plot, SERIES, explain_error, safe_name
from .ui_tabs import ScrollTabWidget, ScrollSplitter


class OmicsPanel(QWidget, JobMixin):
    TITLE = "Multi-omics"

    def __init__(self, shell):
        super().__init__()
        self.shell = shell
        self.layers: list[co.OmicsLayer] = []
        self.groups: list[str] = []
        self._build()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        h = QLabel("Multi-omics Integration")
        h.setObjectName("h1")
        root.addWidget(h)
        sub = QLabel("Join two or more measurement tables on shared sample names, then look for "
                     "structure across them. Runs offline.")
        sub.setObjectName("hint")
        sub.setWordWrap(True)
        root.addWidget(sub)
        split = ScrollSplitter(Qt.Horizontal)
        split.addWidget(self._left())
        self.tabs = ScrollTabWidget()
        self.tabs.addTab(self._pca_tab(), "Joint PCA")
        self.tabs.addTab(self._corr_tab(), "Cross-omics correlation")
        self.tabs.addTab(self._cluster_tab(), "Sample clustering")
        self.tabs.addTab(self._marker_tab(), "Group differences")
        self.tabs.addTab(self._notes_tab(), "What this can and cannot show")
        split.addWidget(self.tabs)
        split.setSizes([330, 980])
        split.setChildrenCollapsible(False)
        root.addWidget(split, 1)

    def _left(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 8, 8, 0)
        r = QHBoxLayout()
        b = QPushButton("Add layer...")
        b.clicked.connect(self.add_layer)
        r.addWidget(b)
        b = QPushButton("Demo data")
        b.clicked.connect(self.load_demo)
        r.addWidget(b)
        lay.addLayout(r)
        lay.addWidget(QLabel("<b>Layers</b>"))
        self.layer_list = QListWidget()
        self.layer_list.setMaximumHeight(130)
        lay.addWidget(self.layer_list)
        r = QHBoxLayout()
        b = QPushButton("Remove")
        b.clicked.connect(self.remove_layer)
        r.addWidget(b)
        b = QPushButton("Clear")
        b.clicked.connect(self.clear_layers)
        r.addWidget(b)
        lay.addLayout(r)

        self.shared = QTextBrowser()
        self.shared.setMaximumHeight(130)
        self.shared.setHtml("<p style='color:#8899aa'>Add at least two layers.</p>")
        lay.addWidget(self.shared)

        lay.addWidget(QLabel("<b>Sample groups</b> — one label per shared sample"))
        self.group_table = QTableWidget(0, 2)
        self.group_table.setHorizontalHeaderLabels(["Sample", "Group"])
        self.group_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.group_table.verticalHeader().hide()
        self.group_table.itemChanged.connect(self._groups_edited)
        lay.addWidget(self.group_table, 1)

        r = QHBoxLayout()
        r.addWidget(QLabel("Top variable features per layer"))
        self.max_feat = QSpinBox()
        self.max_feat.setRange(20, 20000)
        self.max_feat.setValue(500)
        self.max_feat.setToolTip("Integration uses the most variable features from each layer, "
                                 "so one huge layer does not dominate.")
        r.addWidget(self.max_feat, 1)
        lay.addLayout(r)
        return w

    # ---------------------------------------------------------------- tabs
    def _pca_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        r = QHBoxLayout()
        b = QPushButton("Run joint PCA")
        b.setObjectName("primary")
        b.clicked.connect(self.run_pca)
        r.addWidget(b)
        r.addWidget(QLabel("Loadings for"))
        self.pc_pick = QComboBox()
        self.pc_pick.addItems(["PC1", "PC2", "PC3"])
        self.pc_pick.currentIndexChanged.connect(self._draw_loadings)
        r.addWidget(self.pc_pick)
        b = QPushButton("Save plot")
        b.clicked.connect(lambda: self._save(self.pca_plot, "joint_pca"))
        r.addWidget(b)
        r.addStretch(1)
        lay.addLayout(r)
        split = ScrollSplitter(Qt.Horizontal)
        self.pca_plot = Plot(height=3.6)
        split.addWidget(self.pca_plot)
        rw = QWidget()
        rv = QVBoxLayout(rw)
        self.load_plot = Plot(height=3.6)
        rv.addWidget(self.load_plot)
        split.addWidget(rw)
        split.setSizes([620, 520])
        lay.addWidget(split, 1)
        self.pca_out = QTextBrowser()
        self.pca_out.setMaximumHeight(140)
        lay.addWidget(self.pca_out)
        return w

    def _corr_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        r = QHBoxLayout()
        r.addWidget(QLabel("Layer A"))
        self.corr_a = QComboBox()
        self.corr_a.setMinimumWidth(140)
        r.addWidget(self.corr_a)
        r.addWidget(QLabel("Layer B"))
        self.corr_b = QComboBox()
        self.corr_b.setMinimumWidth(140)
        r.addWidget(self.corr_b)
        r.addWidget(QLabel("Method"))
        self.corr_method = QComboBox()
        self.corr_method.addItems(["pearson", "spearman"])
        r.addWidget(self.corr_method)
        self.btn_corr = QPushButton("Correlate all pairs")
        self.btn_corr.setObjectName("primary")
        self.btn_corr.clicked.connect(self.run_corr)
        r.addWidget(self.btn_corr)
        b = QPushButton("Same-name features only")
        b.setToolTip("Correlate features that share a name between layers — "
                     "the usual gene-versus-protein comparison.")
        b.clicked.connect(self.run_matched)
        r.addWidget(b)
        b = QPushButton("Export CSV")
        b.clicked.connect(self.export_corr)
        r.addWidget(b)
        r.addStretch(1)
        lay.addLayout(r)
        split = ScrollSplitter(Qt.Horizontal)
        self.corr_plot = Plot(height=3.6)
        split.addWidget(self.corr_plot)
        self.corr_table = QTableWidget(0, 5)
        self.corr_table.setHorizontalHeaderLabels(["Feature A", "Feature B", "r", "p", "q (FDR)"])
        self.corr_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.corr_table.verticalHeader().hide()
        self.corr_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        split.addWidget(self.corr_table)
        split.setSizes([620, 560])
        lay.addWidget(split, 1)
        self.corr_out = QTextBrowser()
        self.corr_out.setMaximumHeight(120)
        lay.addWidget(self.corr_out)
        return w

    def _cluster_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        r = QHBoxLayout()
        r.addWidget(QLabel("Clusters"))
        self.n_clusters = QSpinBox()
        self.n_clusters.setRange(2, 20)
        self.n_clusters.setValue(2)
        r.addWidget(self.n_clusters)
        r.addWidget(QLabel("Distance"))
        self.dist_metric = QComboBox()
        self.dist_metric.addItems(["correlation", "euclidean", "cosine", "cityblock"])
        r.addWidget(self.dist_metric)
        r.addWidget(QLabel("Linkage"))
        self.linkage = QComboBox()
        self.linkage.addItems(["average", "complete", "ward", "single"])
        r.addWidget(self.linkage)
        b = QPushButton("Cluster samples")
        b.setObjectName("primary")
        b.clicked.connect(self.run_cluster)
        r.addWidget(b)
        b = QPushButton("Save plot")
        b.clicked.connect(lambda: self._save(self.clust_plot, "clustering"))
        r.addWidget(b)
        r.addStretch(1)
        lay.addLayout(r)
        self.clust_plot = Plot(height=4.2)
        lay.addWidget(self.clust_plot, 2)
        self.clust_out = QTextBrowser()
        self.clust_out.setMaximumHeight(160)
        lay.addWidget(self.clust_out)
        return w

    def _marker_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        r = QHBoxLayout()
        r.addWidget(QLabel("Compare"))
        self.grp_a = QComboBox()
        self.grp_a.setMinimumWidth(110)
        r.addWidget(self.grp_a)
        r.addWidget(QLabel("vs"))
        self.grp_b = QComboBox()
        self.grp_b.setMinimumWidth(110)
        r.addWidget(self.grp_b)
        self.btn_marker = QPushButton("Find features that differ")
        self.btn_marker.setObjectName("primary")
        self.btn_marker.clicked.connect(self.run_markers)
        r.addWidget(self.btn_marker)
        b = QPushButton("Export CSV")
        b.clicked.connect(self.export_markers)
        r.addWidget(b)
        r.addStretch(1)
        lay.addLayout(r)
        self.marker_table = QTableWidget(0, 7)
        self.marker_table.setHorizontalHeaderLabels(
            ["Layer", "Feature", "Mean A", "Mean B", "Difference", "Cohen's d", "q (FDR)"])
        self.marker_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.marker_table.verticalHeader().hide()
        self.marker_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        lay.addWidget(self.marker_table, 2)
        self.marker_plot = Plot(height=2.8)
        lay.addWidget(self.marker_plot, 1)
        warn = QLabel("A feature that separates your groups here is a candidate, not a "
                      "biomarker. With thousands of features and a handful of samples, "
                      "something will always separate them. It means nothing until it holds "
                      "up in an independent cohort.")
        warn.setObjectName("hint")
        warn.setWordWrap(True)
        lay.addWidget(warn)
        return w

    def _notes_tab(self):
        t = QTextBrowser()
        t.setHtml(_NOTES)
        return t

    # ------------------------------------------------------------- layers
    def add_layer(self, path=None):
        if not isinstance(path, (str, list, tuple)):
            path, _ = QFileDialog.getOpenFileName(
                self, "Add an omics layer", "",
                "Tables (*.csv *.tsv *.txt *.xlsx *.xls);;All files (*)")
        else:
            path = path
        if not path:
            return
        try:
            df = cd.load_table(path)
        except Exception as e:
            QMessageBox.warning(self, "BIOINTELLIGENCE", f"Could not read the file:\n{e}")
            return
        num = cd.numeric_columns(df)
        txt = cd.text_columns(df)
        if not num or not txt:
            QMessageBox.warning(self, "BIOINTELLIGENCE",
                                "The table needs one text column with feature names and "
                                "numeric columns for samples.")
            return
        name = os.path.splitext(os.path.basename(path))[0]
        self.layers.append(co.layer_from_frame(name, df, txt[0], num))
        self._refresh()
        self.shell.set_status(f"Added {name}: {len(df)} features × {len(num)} samples")

    def load_demo(self):
        layers, groups = co.demo_layers()
        self.layers = layers
        self._refresh()
        for i, g in enumerate(groups):
            if i < self.group_table.rowCount():
                self.group_table.item(i, 1).setText("Control" if g == "0" else "Treated")
        self.shell.set_status("Demo: 120 genes and 60 proteins over 12 samples, "
                              "10 genes responding to the group")

    def remove_layer(self):
        i = self.layer_list.currentRow()
        if 0 <= i < len(self.layers):
            self.layers.pop(i)
            self._refresh()

    def clear_layers(self):
        self.layers = []
        self._refresh()

    def _refresh(self):
        self.layer_list.clear()
        for l in self.layers:
            self.layer_list.addItem(f"{l.name}  ({l.shape[0]} features × {l.shape[1]} samples)")
        for combo in (self.corr_a, self.corr_b):
            cur = combo.currentText()
            combo.clear()
            combo.addItems([l.name for l in self.layers])
            if cur in [l.name for l in self.layers]:
                combo.setCurrentText(cur)
        if len(self.layers) > 1 and self.corr_b.count() > 1:
            self.corr_b.setCurrentIndex(1)
        if len(self.layers) < 2:
            self.shared.setHtml("<p style='color:#8899aa'>Add at least two layers.</p>")
            self.group_table.setRowCount(0)
            return
        common = co.common_samples(self.layers)
        h = [_CSS, f"<b>{len(common)}</b> samples shared by all {len(self.layers)} layers."]
        if len(common) < 3:
            missing = [l.name for l in self.layers]
            h.append("<br><span style='color:#fb7185'>Too few shared samples. The sample names "
                     "(column headers) must match exactly across layers.</span>"
                     "<br><span class=hint>Layer columns: "
                     + " | ".join(f"{n}: {', '.join(l.samples[:3])}…"
                                  for n, l in zip(missing, self.layers)) + "</span>")
        else:
            h.append(f"<br><span class=hint>{', '.join(common[:10])}"
                     + (f" (+{len(common) - 10} more)" if len(common) > 10 else "") + "</span>")
        self.shared.setHtml("".join(h))
        self.group_table.blockSignals(True)
        self.group_table.setRowCount(len(common))
        for i, s in enumerate(common):
            it = QTableWidgetItem(s)
            it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            self.group_table.setItem(i, 0, it)
            if not self.group_table.item(i, 1):
                self.group_table.setItem(i, 1, QTableWidgetItem(cd.guess_groups([s])[0]))
        self.group_table.blockSignals(False)
        self._groups_edited()

    def _groups_edited(self, *_):
        self.groups = [self.group_table.item(i, 1).text() if self.group_table.item(i, 1) else ""
                       for i in range(self.group_table.rowCount())]
        uniq = list(dict.fromkeys(self.groups))
        for combo, idx in ((self.grp_a, 0), (self.grp_b, 1)):
            cur = combo.currentText()
            combo.blockSignals(True)
            combo.clear()
            combo.addItems(uniq)
            combo.setCurrentText(cur if cur in uniq else (uniq[idx] if len(uniq) > idx else ""))
            combo.blockSignals(False)

    def _need(self, n=2):
        if len(self.layers) < n:
            QMessageBox.information(self, "BIOINTELLIGENCE",
                                    f"Add at least {n} layers first.")
            return False
        return True

    # ----------------------------------------------------------- joint PCA
    def run_pca(self):
        if not self._need():
            return
        try:
            self.pca = co.joint_pca(self.layers, 3, self.max_feat.value())
        except Exception as e:
            QMessageBox.warning(self, "BIOINTELLIGENCE", explain_error(e))
            return
        p = self.pca
        ax = self.pca_plot.fresh()
        uniq = list(dict.fromkeys(self.groups)) or ["all"]
        for i, g in enumerate(uniq):
            sel = [k for k, lab in enumerate(self.groups) if lab == g] or list(range(len(p["samples"])))
            ax.scatter(p["scores"][sel, 0], p["scores"][sel, 1], s=80,
                       color=SERIES[i % len(SERIES)], label=g, edgecolors="white", linewidths=0.7)
        for k, s in enumerate(p["samples"]):
            ax.annotate(s, (p["scores"][k, 0], p["scores"][k, 1]), fontsize=6,
                        xytext=(5, 4), textcoords="offset points")
        ax.set_xlabel(f"PC1 ({p['explained'][0]:.1f}%)")
        ax.set_ylabel(f"PC2 ({p['explained'][1]:.1f}%)" if len(p["explained"]) > 1 else "PC2")
        ax.set_title(f"Joint PCA — {p['n_features']} features from "
                     f"{len(p['layers'])} layers")
        ax.legend(fontsize=7)
        ax.grid(alpha=0.3)
        self.pca_plot.draw_idle()
        self._draw_loadings()
        h = [_CSS, "<table><tr><th>Component</th><th>Variance explained</th></tr>"]
        for i, v in enumerate(p["explained"]):
            h.append(f"<tr><td>PC{i + 1}</td><td>{v:.2f}%</td></tr>")
        h.append("</table><p class=hint>Each layer is z-scored per feature and then scaled by "
                 "the square root of its feature count, so a large layer cannot drown a small "
                 "one. Samples that sit together have similar profiles across all layers at "
                 "once.</p>")
        self.pca_out.setHtml("".join(h))
        if self.shell.project:
            self.shell.project.log_analysis(
                "Multi-omics", f"Joint PCA of {len(self.layers)} layers",
                params={"layers": [l.name for l in self.layers],
                        "max_features": self.max_feat.value()},
                result={"explained": [float(v) for v in p["explained"]],
                        "n_features": p["n_features"]},
                provenance="per-feature z-score, per-layer scaling, SVD")
            self.shell.refresh_history()
        self.shell.set_status(f"Joint PCA: PC1 {p['explained'][0]:.1f}%, "
                              f"PC2 {p['explained'][1]:.1f}%")

    def _draw_loadings(self):
        if not hasattr(self, "pca"):
            return
        pc = self.pc_pick.currentIndex()
        try:
            tl = co.top_loadings(self.pca, self.layers, pc, 15, self.max_feat.value())
        except Exception:
            return
        ax = self.load_plot.fresh()
        tl = tl[::-1]
        names = [f"{d['feature']}  ({d['layer'][:12]})" for d in tl]
        vals = [d["loading"] for d in tl]
        layer_names = list(dict.fromkeys(d["layer"] for d in tl))
        cols = [SERIES[layer_names.index(d["layer"]) % len(SERIES)] for d in tl]
        ax.barh(names, vals, color=cols)
        ax.axvline(0, color="#8fa8ba", lw=0.8)
        ax.set_xlabel("Loading")
        ax.set_title(f"Features driving PC{pc + 1}")
        ax.tick_params(axis="y", labelsize=6)
        ax.grid(axis="x", alpha=0.3)
        self.load_plot.draw_idle()

    # ---------------------------------------------------------- correlation
    def run_corr(self):
        if not self._need():
            return
        a = next((l for l in self.layers if l.name == self.corr_a.currentText()), None)
        b = next((l for l in self.layers if l.name == self.corr_b.currentText()), None)
        if a is None or b is None or a.name == b.name:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Pick two different layers.")
            return
        try:
            al = co.align([a, b])
        except Exception as e:
            QMessageBox.warning(self, "BIOINTELLIGENCE", explain_error(e))
            return
        self.run_job(co.cross_correlation,
                     (al[0], al[1], self.corr_method.currentText(),
                      min(self.max_feat.value(), 300)),
                     self._show_corr, "Correlating every feature pair...", (self.btn_corr,))

    def _show_corr(self, res):
        self.corr_res = res
        ax = self.corr_plot.fresh()
        m = res["matrix"]
        im = ax.imshow(m, cmap="RdBu_r", vmin=-1, vmax=1, aspect="auto")
        ax.set_xlabel(f"{res['layer_b']} features")
        ax.set_ylabel(f"{res['layer_a']} features")
        ax.set_title(f"{res['method'].capitalize()} correlation, "
                     f"{m.shape[0]} × {m.shape[1]} pairs, n = {res['n_samples']} samples")
        cb = self.corr_plot.fig.colorbar(im, ax=ax, fraction=0.04, pad=0.02)
        cb.set_label("r")
        self.corr_plot.draw_idle()
        rows = res["pairs"][:400]
        self.corr_table.setColumnCount(5)
        self.corr_table.setHorizontalHeaderLabels(["Feature A", "Feature B", "r", "p", "q (FDR)"])
        self.corr_table.setRowCount(len(rows))
        for i, d in enumerate(rows):
            for j, v in enumerate([d["feature_a"], d["feature_b"], f"{d['r']:+.4f}",
                                   f"{d['p']:.3g}", f"{d['q']:.3g}"]):
                self.corr_table.setItem(i, j, QTableWidgetItem(v))
        sig = sum(1 for d in res["pairs"] if np.isfinite(d["q"]) and d["q"] < 0.05)
        self.corr_out.setHtml(
            _CSS + f"<p>{len(res['pairs']):,} pairs tested, <b>{sig:,}</b> with FDR q &lt; 0.05. "
            f"Showing the 400 strongest by |r|.</p>"
            "<p class=hint>With this many pairs some will correlate by chance even after FDR "
            "correction, and with few samples r is unstable. Treat a pair as a lead to check, "
            "not a finding.</p>")
        if self.shell.project:
            self.shell.project.log_analysis(
                "Multi-omics", f"Cross-correlation: {res['layer_a']} vs {res['layer_b']}",
                params={"method": res["method"], "n_samples": res["n_samples"]},
                result={"n_pairs": len(res["pairs"]), "n_significant": sig,
                        "top_pairs": [(d["feature_a"], d["feature_b"], round(d["r"], 3))
                                      for d in res["pairs"][:5]]},
                provenance="per-feature z-score, correlation, Benjamini-Hochberg FDR")
            self.shell.refresh_history()
        self.shell.set_status(f"{sig} correlated pairs at q < 0.05")

    def run_matched(self):
        if not self._need():
            return
        a = next((l for l in self.layers if l.name == self.corr_a.currentText()), None)
        b = next((l for l in self.layers if l.name == self.corr_b.currentText()), None)
        try:
            al = co.align([a, b])
            rows = co.matched_feature_correlation(al[0], al[1], self.corr_method.currentText())
        except Exception as e:
            QMessageBox.warning(self, "BIOINTELLIGENCE", explain_error(e))
            return
        if not rows:
            QMessageBox.information(self, "BIOINTELLIGENCE",
                                    "No feature names are shared between these two layers.")
            return
        self.matched_rows = rows
        self.corr_table.setColumnCount(4)
        self.corr_table.setHorizontalHeaderLabels(["Feature", "r", "p", "q (FDR)"])
        self.corr_table.setRowCount(len(rows))
        for i, d in enumerate(rows):
            for j, v in enumerate([d["feature"], f"{d['r']:+.4f}", f"{d['p']:.3g}",
                                   f"{d.get('q', float('nan')):.3g}"]):
                self.corr_table.setItem(i, j, QTableWidgetItem(v))
        vals = np.array([d["r"] for d in rows])
        ax = self.corr_plot.fresh()
        ax.hist(vals, bins=min(40, max(8, len(vals) // 2)), color="#22d3ee",
                edgecolor="#0b2033", linewidth=0.5)
        ax.axvline(float(np.median(vals)), color="#fbbf24", ls="--",
                   label=f"median r = {np.median(vals):.3f}")
        ax.axvline(0, color="#8fa8ba", lw=0.8)
        ax.set_xlabel("Correlation between the same feature in the two layers")
        ax.set_ylabel("Features")
        ax.set_title(f"Same-name features: {a.name} vs {b.name} ({len(rows)} matched)")
        ax.legend(fontsize=7)
        ax.grid(alpha=0.3)
        self.corr_plot.draw_idle()
        sig = sum(1 for d in rows if d.get("q", 1) < 0.05)
        self.corr_out.setHtml(
            _CSS + f"<p>{len(rows)} features share a name. Median r = "
            f"<b>{np.median(vals):.3f}</b>; {sig} significant at q &lt; 0.05.</p>"
            "<p class=hint>mRNA and protein for the same gene typically correlate only "
            "moderately — translation rate, protein half-life and post-translational control "
            "all intervene. A low correlation is a real biological result, not necessarily a "
            "failed experiment.</p>")
        self.shell.set_status(f"{len(rows)} matched features, median r = {np.median(vals):.3f}")

    def export_corr(self):
        res = getattr(self, "corr_res", None)
        matched = getattr(self, "matched_rows", None)
        if not res and not matched:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Run a correlation first.")
            return
        path = self.shell.ask_save("correlation.csv", "CSV (*.csv)")
        if not path:
            return
        if res:
            rows = [[d["feature_a"], d["feature_b"], f"{d['r']:.6f}", f"{d['p']:.6g}",
                     f"{d['q']:.6g}"] for d in res["pairs"]]
            text = cd.rows_to_csv(["Feature_A", "Feature_B", "r", "p", "q_FDR"], rows)
        else:
            rows = [[d["feature"], f"{d['r']:.6f}", f"{d['p']:.6g}",
                     f"{d.get('q', float('nan')):.6g}", d["n"]] for d in matched]
            text = cd.rows_to_csv(["Feature", "r", "p", "q_FDR", "n"], rows)
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        self.shell.saved(path, "correlation table")

    # ----------------------------------------------------------- clustering
    def run_cluster(self):
        if not self._need():
            return
        try:
            res = co.cluster_samples(self.layers, self.n_clusters.value(),
                                     self.dist_metric.currentText(), self.linkage.currentText(),
                                     self.max_feat.value())
        except Exception as e:
            QMessageBox.warning(self, "BIOINTELLIGENCE", explain_error(e))
            return
        from scipy.cluster.hierarchy import dendrogram
        self.cluster_res = res
        self.clust_plot.fig.clear()
        gs = self.clust_plot.fig.add_gridspec(1, 2, width_ratios=[1, 1.25], wspace=0.35)
        ax1 = self.clust_plot.fig.add_subplot(gs[0])
        dendrogram(res["linkage"], labels=res["samples"], ax=ax1,
                   color_threshold=None, above_threshold_color="#5b7487")
        ax1.set_title("Sample dendrogram")
        ax1.tick_params(axis="x", labelsize=6, rotation=90)
        ax1.tick_params(axis="y", labelsize=6)
        ax2 = self.clust_plot.fig.add_subplot(gs[1])
        order = [res["samples"].index(s) for s in res["order"]]
        d = res["distance"][np.ix_(order, order)]
        im = ax2.imshow(d, cmap="viridis_r")
        ax2.set_xticks(range(len(order)))
        ax2.set_xticklabels([res["samples"][i] for i in order], rotation=90, fontsize=6)
        ax2.set_yticks(range(len(order)))
        ax2.set_yticklabels([res["samples"][i] for i in order], fontsize=6)
        ax2.set_title(f"{self.dist_metric.currentText()} distance")
        self.clust_plot.fig.colorbar(im, ax=ax2, fraction=0.045, pad=0.02)
        self.clust_plot.draw_idle()

        h = [_CSS, "<table><tr><th>Sample</th><th>Cluster</th><th>Your group</th></tr>"]
        for s, c in zip(res["samples"], res["labels"]):
            i = res["samples"].index(s)
            g = self.groups[i] if i < len(self.groups) else ""
            h.append(f"<tr><td>{s}</td><td>{c}</td><td>{g}</td></tr>")
        h.append("</table>")
        if self.groups and len(set(self.groups)) > 1:
            from collections import Counter
            agree = Counter()
            for c, g in zip(res["labels"], self.groups):
                agree[(c, g)] += 1
            best = {}
            for (c, g), n in agree.items():
                if n > best.get(c, (None, 0))[1]:
                    best[c] = (g, n)
            matched = sum(n for _, n in best.values())
            h.append(f"<p>Clusters match your group labels for <b>{matched} of "
                     f"{len(res['samples'])}</b> samples.</p>")
            if matched < len(res["samples"]):
                h.append("<p class=hint>Samples that cluster against their label are worth "
                         "checking: a swapped sample, a batch effect, or genuine biological "
                         "heterogeneity all look like this.</p>")
        self.clust_out.setHtml("".join(h))
        if self.shell.project:
            self.shell.project.log_analysis(
                "Multi-omics", f"Sample clustering ({self.dist_metric.currentText()})",
                params={"n_clusters": self.n_clusters.value(),
                        "metric": self.dist_metric.currentText(),
                        "linkage": self.linkage.currentText()},
                result={"labels": dict(zip(res["samples"], res["labels"]))},
                provenance="scipy hierarchical clustering on layer-scaled z-scores")
            self.shell.refresh_history()
        self.shell.set_status(f"{len(set(res['labels']))} clusters")

    # -------------------------------------------------------------- markers
    def run_markers(self):
        if not self._need():
            return
        a, b = self.grp_a.currentText(), self.grp_b.currentText()
        if not a or not b or a == b:
            QMessageBox.information(self, "BIOINTELLIGENCE",
                                    "Set two different group labels in the table on the left.")
            return
        self.run_job(co.biomarker_candidates, (self.layers, self.groups, a, b),
                     lambda rows: self._show_markers(rows, a, b),
                     f"Comparing {a} with {b}...", (self.btn_marker,))

    def _show_markers(self, rows, a, b):
        self.marker_rows = rows
        self.marker_table.setRowCount(min(len(rows), 500))
        for i, r in enumerate(rows[:500]):
            vals = [r["layer"], r["feature"], f"{r['mean_a']:.4g}", f"{r['mean_b']:.4g}",
                    f"{r['difference']:+.4g}", f"{r['cohens_d']:+.3f}",
                    f"{r.get('q', float('nan')):.3g}"]
            from PySide6.QtGui import QColor
            for j, v in enumerate(vals):
                it = QTableWidgetItem(v)
                if r.get("q", 1) < 0.05:
                    it.setForeground(QColor("#34d399"))
                self.marker_table.setItem(i, j, QTableWidgetItem(v) if False else it)
        self.marker_table.resizeColumnsToContents()
        self.marker_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        ax = self.marker_plot.fresh()
        sig = [r for r in rows if r.get("q", 1) < 0.05]
        top = (sig or rows)[:15][::-1]
        if top:
            layers = list(dict.fromkeys(r["layer"] for r in top))
            ax.barh([f"{r['feature']} ({r['layer'][:10]})" for r in top],
                    [r["cohens_d"] for r in top],
                    color=[SERIES[layers.index(r["layer"]) % len(SERIES)] for r in top])
            ax.axvline(0, color="#8fa8ba", lw=0.8)
        ax.set_xlabel(f"Cohen's d  ({b} relative to {a})")
        ax.set_title(f"Strongest differences — {len(sig)} significant at q < 0.05")
        ax.tick_params(axis="y", labelsize=6)
        ax.grid(axis="x", alpha=0.3)
        self.marker_plot.draw_idle()
        if self.shell.project:
            self.shell.project.log_analysis(
                "Multi-omics", f"Group differences: {b} vs {a}",
                params={"group_a": a, "group_b": b},
                result={"n_tested": len(rows), "n_significant": len(sig),
                        "top": [(r["layer"], r["feature"]) for r in (sig or rows)[:5]]},
                provenance="Welch t-test per feature across all layers, "
                           "Benjamini-Hochberg FDR")
            self.shell.refresh_history()
        self.shell.set_status(f"{len(sig)} features differ at q < 0.05 "
                              f"({len(rows)} tested)")

    def export_markers(self):
        rows = getattr(self, "marker_rows", None)
        if not rows:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Run the comparison first.")
            return
        path = self.shell.ask_save("group_differences.csv", "CSV (*.csv)")
        if not path:
            return
        cols = ["layer", "feature", "mean_a", "mean_b", "difference", "cohens_d", "p", "q"]
        text = cd.rows_to_csv(cols, [[r.get(c, "") for c in cols] for r in rows])
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        self.shell.saved(path, "group differences")

    def _save(self, plot, tag):
        path = self.shell.ask_save(f"{safe_name(tag)}.png",
                                   "PNG (*.png);;PDF (*.pdf);;SVG (*.svg)")
        if path:
            plot.save(path)
            self.shell.saved(path, "plot")


_CSS = ("<style>td,th{padding:3px 9px;vertical-align:top;text-align:left} h2{margin:6px 0 4px 0} "
        "h3{margin:10px 0 4px 0;font-size:14px} .hint{color:#8fa8ba;font-size:11px} "
        "p.hint{color:#8fa8ba;font-size:11px} a{color:#22d3ee}</style>")

_NOTES = _CSS + """
<h1>What integration can and cannot show</h1>

<h2>Preparing your tables</h2>
<p>Each layer is one table: a text column of feature names (genes, proteins, metabolites) and one
numeric column per sample. <b>The sample column headers must match exactly across layers</b> —
that is how the layers are joined. "Ctrl_1" and "ctrl-1" are different names.</p>
<p>Give values that are already on a sensible scale for their assay: log-transformed counts for
RNA-seq, normalised intensities for proteomics. Each feature is z-scored before integration, so
absolute units do not matter, but a layer that is wildly skewed will behave badly.</p>

<h2>Joint PCA</h2>
<p>Every feature is z-scored, then each layer is divided by the square root of its feature count
so a 20,000-gene layer cannot drown a 50-metabolite one. The result is an ordination of samples
using all layers at once. The loadings tell you which features, from which layer, drive each
component.</p>
<p>If PC1 separates your batches rather than your conditions, you have a batch effect, and
nothing downstream will fix it.</p>

<h2>Cross-omics correlation</h2>
<p><b>Every pair</b> correlates all features of one layer against all of the other. With 300 × 300
features that is 90,000 tests, so FDR correction is essential and is applied. Even then, with 10
samples, a correlation of 0.8 happens by chance often enough to be unremarkable.</p>
<p><b>Same-name features</b> correlates each feature against its namesake in the other layer —
the gene-versus-protein comparison. Expect moderate values. Measured mRNA-protein correlations
in mammalian cells typically sit around 0.4 to 0.6, because translation rate and protein
half-life vary enormously between genes. A low value is a result, not a failure.</p>

<h2>The honest limits</h2>
<ul>
<li><b>Correlation is not causation, and here it is not even mechanism.</b> Two layers moving
together can both be downstream of something you did not measure.</li>
<li><b>p × n is brutal.</b> Thousands of features and ten samples means something will always
separate your groups. Everything from this module is a candidate list.</li>
<li><b>Batch effects look exactly like biology.</b> If samples were processed in groups, check
clustering against the processing order before interpreting anything.</li>
<li><b>This is not MOFA, DIABLO or SNF.</b> Those are proper multi-omics factor models that
separate shared from layer-specific variation. This module does z-scored PCA, correlation and
hierarchical clustering — simpler, transparent, and enough to see the main structure and catch
problems. For a published integration analysis use MOFA+ or mixOmics.</li>
<li><b>Missing values</b> are treated as zero after z-scoring, which biases towards the mean.
Impute properly beforehand if your tables have many gaps.</li>
</ul>
"""
