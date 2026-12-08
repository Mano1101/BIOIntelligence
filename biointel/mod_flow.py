"""MODULE 16 — Flow cytometry: FCS loading, transforms, gating and statistics."""
from __future__ import annotations

import os

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QDoubleSpinBox, QFileDialog, QGroupBox, QHBoxLayout,
    QHeaderView, QLabel, QLineEdit, QListWidget, QMessageBox, QPlainTextEdit, QPushButton,
    QSplitter, QTableWidget, QTableWidgetItem, QTabWidget, QTextBrowser,
    QVBoxLayout, QWidget,
)

from . import core_data as cd
from . import core_flow as cf
from .widgets import JobMixin, Plot, SERIES, explain_error, safe_name
from .ui_tabs import ScrollTabWidget, ScrollSplitter


class FlowPanel(QWidget, JobMixin):
    TITLE = "Flow Cytometry"

    def __init__(self, shell):
        super().__init__()
        self.shell = shell
        self.samples: list[cf.FlowSample] = []
        self.sample = None
        self.gates: list[cf.Gate] = []
        self.pops = {}
        self.comp = None
        self._build()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        h = QLabel("Flow Cytometry")
        h.setObjectName("h1")
        root.addWidget(h)
        sub = QLabel("Load FCS files, transform the fluorescence scale, draw gates and get "
                     "population statistics. Runs offline.")
        sub.setObjectName("hint")
        sub.setWordWrap(True)
        root.addWidget(sub)

        split = ScrollSplitter(Qt.Horizontal)
        split.addWidget(self._left())
        self.tabs = ScrollTabWidget()
        self.tabs.addTab(self._plot_tab(), "Plot && gate")
        self.tabs.addTab(self._stats_tab(), "Population statistics")
        self.tabs.addTab(self._comp_tab(), "Compensation")
        self.tabs.addTab(self._notes_tab(), "How to read this")
        split.addWidget(self.tabs)
        split.setSizes([320, 980])
        split.setChildrenCollapsible(False)
        root.addWidget(split, 1)

    # ------------------------------------------------------------- left bar
    def _left(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 8, 8, 0)
        r = QHBoxLayout()
        b = QPushButton("Open FCS...")
        b.clicked.connect(self.load_files)
        r.addWidget(b)
        b = QPushButton("Demo sample")
        b.clicked.connect(self.load_demo)
        r.addWidget(b)
        lay.addLayout(r)
        lay.addWidget(QLabel("<b>Samples</b>"))
        self.sample_list = QListWidget()
        self.sample_list.currentRowChanged.connect(self._pick_sample)
        self.sample_list.setMaximumHeight(130)
        lay.addWidget(self.sample_list)

        box = QGroupBox("Display scale")
        bl = QVBoxLayout(box)
        r = QHBoxLayout()
        r.addWidget(QLabel("Transform"))
        self.xform = QComboBox()
        self.xform.addItems(cf.TRANSFORMS)
        self.xform.setCurrentText("asinh")
        self.xform.currentIndexChanged.connect(self.replot)
        r.addWidget(self.xform, 1)
        bl.addLayout(r)
        r = QHBoxLayout()
        r.addWidget(QLabel("asinh cofactor"))
        self.cofactor = QDoubleSpinBox()
        self.cofactor.setRange(1, 100000)
        self.cofactor.setValue(150)
        self.cofactor.setToolTip("Smaller values spread the low end out more. "
                                 "150 is typical for flow, 5 for CyTOF.")
        self.cofactor.valueChanged.connect(self.replot)
        r.addWidget(self.cofactor, 1)
        bl.addLayout(r)
        lay.addWidget(box)

        box = QGroupBox("Axes")
        bl = QVBoxLayout(box)
        for label, attr in (("X channel", "x_ch"), ("Y channel", "y_ch")):
            r = QHBoxLayout()
            r.addWidget(QLabel(label))
            combo = QComboBox()
            combo.setMinimumWidth(130)
            combo.currentIndexChanged.connect(self.replot)
            setattr(self, attr, combo)
            r.addWidget(combo, 1)
            bl.addLayout(r)
        r = QHBoxLayout()
        r.addWidget(QLabel("Show"))
        self.plot_kind = QComboBox()
        self.plot_kind.addItems(["Density", "Dots", "Contour", "Histogram (X only)"])
        self.plot_kind.currentIndexChanged.connect(self.replot)
        r.addWidget(self.plot_kind, 1)
        bl.addLayout(r)
        r = QHBoxLayout()
        r.addWidget(QLabel("Gate to draw in"))
        self.parent_pop = QComboBox()
        self.parent_pop.setMinimumWidth(130)
        self.parent_pop.currentIndexChanged.connect(self.replot)
        bl.addLayout(r)
        r.addWidget(self.parent_pop, 1)
        lay.addWidget(box)

        box = QGroupBox("Add a gate")
        bl = QVBoxLayout(box)
        r = QHBoxLayout()
        r.addWidget(QLabel("Type"))
        self.gate_kind = QComboBox()
        self.gate_kind.addItems(["rectangle", "threshold"])
        r.addWidget(self.gate_kind, 1)
        bl.addLayout(r)
        self.gate_name = QLineEdit()
        self.gate_name.setPlaceholderText("Gate name, e.g. Lymphocytes")
        bl.addWidget(self.gate_name)
        self.gate_scale = QComboBox()
        self.gate_scale.addItems(["use the display transform", "raw linear values"])
        self.gate_scale.setToolTip("Scatter gates are normally drawn on raw linear axes; "
                                   "fluorescence gates on the transformed axes.")
        bl.addWidget(self.gate_scale)
        grid = QHBoxLayout()
        for lab, attr in (("x min", "gx0"), ("x max", "gx1")):
            grid.addWidget(QLabel(lab))
            sp = QDoubleSpinBox()
            sp.setRange(-1e9, 1e9)
            sp.setDecimals(3)
            setattr(self, attr, sp)
            grid.addWidget(sp)
        bl.addLayout(grid)
        grid = QHBoxLayout()
        for lab, attr in (("y min", "gy0"), ("y max", "gy1")):
            grid.addWidget(QLabel(lab))
            sp = QDoubleSpinBox()
            sp.setRange(-1e9, 1e9)
            sp.setDecimals(3)
            setattr(self, attr, sp)
            grid.addWidget(sp)
        bl.addLayout(grid)
        r = QHBoxLayout()
        b = QPushButton("Fill from view")
        b.setToolTip("Set the box to the visible plot range, then trim it.")
        b.clicked.connect(self._fill_from_view)
        r.addWidget(b)
        b = QPushButton("Auto threshold")
        b.clicked.connect(self._auto_threshold)
        r.addWidget(b)
        bl.addLayout(r)
        b = QPushButton("Add gate")
        b.setObjectName("primary")
        b.clicked.connect(self.add_gate)
        bl.addWidget(b)
        lay.addWidget(box)

        lay.addWidget(QLabel("<b>Gates</b>"))
        self.gate_list = QListWidget()
        lay.addWidget(self.gate_list, 1)
        r = QHBoxLayout()
        b = QPushButton("Remove")
        b.clicked.connect(self.remove_gate)
        r.addWidget(b)
        b = QPushButton("Clear all")
        b.clicked.connect(self.clear_gates)
        r.addWidget(b)
        lay.addLayout(r)
        return w

    # ---------------------------------------------------------------- tabs
    def _plot_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        self.plot = Plot(height=4.4)
        lay.addWidget(self.plot, 1)
        self.plot_info = QLabel("")
        self.plot_info.setObjectName("hint")
        self.plot_info.setWordWrap(True)
        lay.addWidget(self.plot_info)
        r = QHBoxLayout()
        b = QPushButton("Save plot")
        b.clicked.connect(lambda: self._save_plot(self.plot, "flow"))
        r.addWidget(b)
        r.addStretch(1)
        lay.addLayout(r)
        return w

    def _stats_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        r = QHBoxLayout()
        b = QPushButton("Compute statistics")
        b.setObjectName("primary")
        b.clicked.connect(self.compute_stats)
        r.addWidget(b)
        b = QPushButton("Apply gates to every sample")
        b.clicked.connect(self.batch_stats)
        r.addWidget(b)
        b = QPushButton("Export CSV")
        b.clicked.connect(self.export_stats)
        r.addWidget(b)
        r.addStretch(1)
        lay.addLayout(r)
        self.stats_table = QTableWidget(0, 0)
        self.stats_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.stats_table.verticalHeader().hide()
        lay.addWidget(self.stats_table, 2)
        self.stats_plot = Plot(height=2.6)
        lay.addWidget(self.stats_plot, 1)
        return w

    def _comp_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(QLabel("<b>Spillover matrix</b>"))
        hint = QLabel("One row per source channel, values separated by spaces or commas, "
                      "1.0 on the diagonal. The matrix must cover every channel in the sample, "
                      "in the same order. Compensation applies raw × inverse(spillover).")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        self.comp_text = QPlainTextEdit()
        self.comp_text.setStyleSheet("font-family: Consolas, 'DejaVu Sans Mono', monospace;")
        lay.addWidget(self.comp_text, 1)
        r = QHBoxLayout()
        b = QPushButton("Identity (no compensation)")
        b.clicked.connect(self._identity_matrix)
        r.addWidget(b)
        b = QPushButton("Load matrix...")
        b.clicked.connect(self._load_matrix)
        r.addWidget(b)
        b = QPushButton("Apply compensation")
        b.setObjectName("primary")
        b.clicked.connect(self.apply_comp)
        r.addWidget(b)
        b = QPushButton("Remove compensation")
        b.clicked.connect(self.clear_comp)
        r.addWidget(b)
        r.addStretch(1)
        lay.addLayout(r)
        self.comp_out = QTextBrowser()
        self.comp_out.setMaximumHeight(170)
        lay.addWidget(self.comp_out)
        return w

    def _notes_tab(self):
        t = QTextBrowser()
        t.setHtml(_NOTES)
        return t

    # ------------------------------------------------------------- loading
    def load_files(self, path=None):
        if not isinstance(path, (str, list, tuple)):
            paths, _ = QFileDialog.getOpenFileNames(self, "Open FCS files", "",
                                                    "FCS files (*.fcs);;All files (*)")
        else:
            paths = [path] if isinstance(path, str) else list(path)
        if not paths:
            return
        ok = 0
        for p in paths:
            try:
                self.samples.append(cf.load_fcs(p))
                ok += 1
            except Exception as e:
                QMessageBox.warning(self, "BIOINTELLIGENCE",
                                    f"Could not read {os.path.basename(p)}:\n{e}")
        self._refresh_samples()
        self.shell.set_status(f"Loaded {ok} FCS file(s)")

    def load_demo(self):
        self.samples.append(cf.demo_sample(seed=len(self.samples)))
        self._refresh_samples()
        self.shell.set_status("Synthetic demo sample added — 4 channels, a debris cluster "
                              "and a CD4-positive subset")

    def _refresh_samples(self):
        self.sample_list.clear()
        for s in self.samples:
            self.sample_list.addItem(f"{s.name}  ({s.n_events:,} events)")
        if self.samples and self.sample_list.currentRow() < 0:
            self.sample_list.setCurrentRow(len(self.samples) - 1)

    def _pick_sample(self, row):
        if not (0 <= row < len(self.samples)):
            return
        self.sample = self.samples[row]
        self.comp = None
        labels = self.sample.labels()
        for combo, default in ((self.x_ch, 0), (self.y_ch, 1)):
            combo.blockSignals(True)
            combo.clear()
            combo.addItems(labels)
            if len(labels) > default:
                combo.setCurrentIndex(default)
            combo.blockSignals(False)
        self._identity_matrix()
        self.replot()

    def _data(self):
        return self.comp if self.comp is not None else self.sample.data

    # --------------------------------------------------------------- plot
    def _axis_values(self, combo):
        idx = combo.currentIndex()
        if idx < 0:
            return None, ""
        v = cf.transform(self._data()[:, idx], self.xform.currentText(), self.cofactor.value())
        return v, self.sample.label(idx)

    def replot(self):
        if not self.sample:
            return
        self._recompute_pops()
        xs, xl = self._axis_values(self.x_ch)
        if xs is None:
            return
        parent = self.parent_pop.currentText() or "All events"
        mask = self.pops[parent].mask if parent in self.pops else np.ones(len(xs), bool)
        ax = self.plot.fresh()
        kind = self.plot_kind.currentText()
        if kind == "Histogram (X only)":
            v = xs[mask & np.isfinite(xs)]
            if v.size:
                ax.hist(v, bins=220, color="#22d3ee", alpha=0.85)
            ax.set_xlabel(xl)
            ax.set_ylabel("Events")
        else:
            ys, yl = self._axis_values(self.y_ch)
            m = mask & np.isfinite(xs) & np.isfinite(ys)
            if kind == "Dots":
                ax.scatter(xs[m], ys[m], s=1.2, alpha=0.3, color="#22d3ee", linewidths=0)
            elif kind == "Contour":
                h, xe, ye = cf.density_2d(xs[m], ys[m], 90)
                ax.contourf(0.5 * (xe[:-1] + xe[1:]), 0.5 * (ye[:-1] + ye[1:]),
                            np.ma.filled(h, 0), levels=12, cmap="viridis")
            else:
                h, xe, ye = cf.density_2d(xs[m], ys[m], 240)
                ax.pcolormesh(xe, ye, h, cmap="viridis", shading="auto")
            ax.set_xlabel(xl)
            ax.set_ylabel(yl)
        self._draw_gate_overlays(ax)
        n = int(mask.sum())
        ax.set_title(f"{self.sample.name} — {parent}: {n:,} events "
                     f"({100 * n / max(1, self.sample.n_events):.1f}% of total)")
        ax.grid(alpha=0.2)
        self.plot.draw_idle()
        self._update_pop_lists()
        self.plot_info.setText(
            f"Transform: {self.xform.currentText()}"
            + (f" (cofactor {self.cofactor.value():g})" if self.xform.currentText() == "asinh" else "")
            + ("  ·  compensation applied" if self.comp is not None else "")
            + "  ·  axis numbers are on the transformed scale unless the transform is linear.")

    def _draw_gate_overlays(self, ax):
        xi, yi = self.x_ch.currentIndex(), self.y_ch.currentIndex()
        if xi < 0:
            return
        xch = self.sample.channels[xi]
        ych = self.sample.channels[yi] if yi >= 0 else ""
        for i, g in enumerate(self.gates):
            if g.x_channel != xch:
                continue
            col = SERIES[i % len(SERIES)]
            if g.kind == "rectangle" and g.y_channel == ych:
                x0, x1, y0, y1 = self._gate_in_view(g)
                ax.plot([x0, x1, x1, x0, x0], [y0, y0, y1, y1, y0], color=col, lw=1.4)
                ax.text(x0, y1, f" {g.name}", color=col, fontsize=7, va="bottom")
            elif g.kind == "threshold":
                t = g.threshold
                if g.scale == "linear" and self.xform.currentText() != "linear":
                    t = cf.transform(np.array([t]), self.xform.currentText(),
                                     self.cofactor.value())[0]
                ax.axvline(t, color=col, lw=1.3, ls="--")
                ax.text(t, ax.get_ylim()[1], f" {g.name}", color=col, fontsize=7, va="top")

    def _gate_in_view(self, g):
        x0, x1, y0, y1 = g.bounds
        if g.scale == "linear" and self.xform.currentText() != "linear":
            k, c = self.xform.currentText(), self.cofactor.value()
            x0, x1 = cf.transform(np.array([x0, x1]), k, c)
            y0, y1 = cf.transform(np.array([y0, y1]), k, c)
        return x0, x1, y0, y1

    # --------------------------------------------------------------- gates
    def _fill_from_view(self):
        ax = self.plot.ax
        (x0, x1), (y0, y1) = ax.get_xlim(), ax.get_ylim()
        if self.gate_scale.currentIndex() == 1 and self.xform.currentText() != "linear":
            QMessageBox.information(self, "BIOINTELLIGENCE",
                                    "The view is on the transformed scale. Switch the gate to "
                                    "'use the display transform', or set the display transform "
                                    "to linear first.")
            return
        for sp, v in ((self.gx0, x0), (self.gx1, x1), (self.gy0, y0), (self.gy1, y1)):
            sp.setValue(float(v))

    def _auto_threshold(self):
        if not self.sample:
            return
        xs, _ = self._axis_values(self.x_ch)
        try:
            t = cf.auto_threshold(xs[np.isfinite(xs)], "otsu")
        except Exception as e:
            QMessageBox.warning(self, "BIOINTELLIGENCE", explain_error(e))
            return
        self.gate_kind.setCurrentText("threshold")
        self.gate_scale.setCurrentIndex(0)
        self.gx0.setValue(float(t))
        self.shell.set_status(f"Otsu threshold on the transformed scale: {t:.4g} "
                              "— set as 'x min'; press Add gate")

    def add_gate(self):
        if not self.sample:
            return
        name = self.gate_name.text().strip() or f"Gate {len(self.gates) + 1}"
        if name in [g.name for g in self.gates]:
            QMessageBox.information(self, "BIOINTELLIGENCE", "That gate name is already used.")
            return
        scale = "transformed" if self.gate_scale.currentIndex() == 0 else "linear"
        xch = self.sample.channels[self.x_ch.currentIndex()]
        parent = self.parent_pop.currentText()
        parent = "" if parent in ("", "All events") else parent
        if self.gate_kind.currentText() == "threshold":
            g = cf.Gate(name, "threshold", xch, threshold=self.gx0.value(),
                        above=True, parent=parent, scale=scale)
        else:
            ych = self.sample.channels[self.y_ch.currentIndex()]
            g = cf.Gate(name, "rectangle", xch, ych,
                        bounds=(self.gx0.value(), self.gx1.value(),
                                self.gy0.value(), self.gy1.value()),
                        parent=parent, scale=scale)
        self.gates.append(g)
        self._refresh_gate_list()
        self.gate_name.clear()
        self.replot()

    def _refresh_gate_list(self):
        self.gate_list.clear()
        for g in self.gates:
            desc = (f"{g.name} — {g.kind} on {g.x_channel}"
                    + (f" / {g.y_channel}" if g.y_channel else "")
                    + (f"  (in {g.parent})" if g.parent else "")
                    + (f"  [{g.scale}]"))
            self.gate_list.addItem(desc)

    def remove_gate(self):
        i = self.gate_list.currentRow()
        if 0 <= i < len(self.gates):
            name = self.gates[i].name
            self.gates = [g for g in self.gates if g.name != name and g.parent != name]
            self._refresh_gate_list()
            self.replot()

    def clear_gates(self):
        self.gates = []
        self._refresh_gate_list()
        self.replot()

    def _recompute_pops(self):
        try:
            self.pops = cf.apply_gates(self.sample, self.gates, self.xform.currentText(),
                                       self.cofactor.value(), self._data())
        except Exception as e:
            self.pops = {"All events": cf.Population("All events",
                                                     np.ones(self.sample.n_events, bool))}
            self.shell.set_status(f"Gate problem: {e}")

    def _update_pop_lists(self):
        names = list(self.pops)
        cur = self.parent_pop.currentText()
        self.parent_pop.blockSignals(True)
        self.parent_pop.clear()
        self.parent_pop.addItems(names)
        self.parent_pop.setCurrentText(cur if cur in names else "All events")
        self.parent_pop.blockSignals(False)

    # --------------------------------------------------------------- stats
    def compute_stats(self):
        if not self.sample:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Load a sample first.")
            return
        self._recompute_pops()
        rows = cf.population_stats(self.sample, self.pops, self.sample.channels,
                                   self.xform.currentText(), self.cofactor.value(), self._data())
        for r in rows:
            r["sample"] = self.sample.name
        self._show_stats(rows)
        if self.shell.project:
            self.shell.project.log_analysis(
                "Flow Cytometry", f"Gating: {self.sample.name}", subject=self.sample.name,
                params={"transform": self.xform.currentText(),
                        "cofactor": self.cofactor.value(),
                        "gates": [g.name for g in self.gates]},
                result={r["population"]: {"count": r["count"],
                                          "percent_of_parent": r["percent_of_parent"]}
                        for r in rows},
                provenance="FlowKit FCS reader; gating and statistics computed locally")
            self.shell.refresh_history()
        self.shell.set_status(f"{len(rows)} populations")

    def batch_stats(self):
        if not self.samples or not self.gates:
            QMessageBox.information(self, "BIOINTELLIGENCE",
                                    "Load samples and define at least one gate first.")
            return
        rows = []
        for s in self.samples:
            try:
                pops = cf.apply_gates(s, self.gates, self.xform.currentText(),
                                      self.cofactor.value())
                rr = cf.population_stats(s, pops, s.channels, self.xform.currentText(),
                                         self.cofactor.value())
                for r in rr:
                    r["sample"] = s.name
                rows += rr
            except Exception as e:
                self.shell.set_status(f"{s.name}: {e}")
        self._show_stats(rows)
        self.shell.set_status(f"Gates applied to {len(self.samples)} samples")

    def _show_stats(self, rows):
        self.stats_rows = rows
        if not rows:
            return
        cols = ["sample", "population", "parent", "count", "percent_of_parent",
                "percent_of_total"] + [k for k in rows[0] if k.startswith("median_")]
        self.stats_table.setColumnCount(len(cols))
        self.stats_table.setHorizontalHeaderLabels([c.replace("_", " ") for c in cols])
        self.stats_table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            for j, c in enumerate(cols):
                v = r.get(c, "")
                if isinstance(v, float):
                    v = f"{v:,.2f}" if abs(v) < 1e6 else f"{v:,.4g}"
                self.stats_table.setItem(i, j, QTableWidgetItem(str(v)))
        self.stats_table.resizeColumnsToContents()
        self.stats_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        sub = [r for r in rows if r["parent"] != "—"]
        ax = self.stats_plot.fresh()
        if sub:
            labels = [f"{r['sample'][:14]}\n{r['population']}" for r in sub]
            ax.bar(range(len(sub)), [r["percent_of_parent"] for r in sub],
                   color=[SERIES[i % len(SERIES)] for i in range(len(sub))])
            ax.set_xticks(range(len(sub)))
            ax.set_xticklabels(labels, fontsize=6, rotation=45, ha="right")
            ax.set_ylabel("% of parent")
            ax.set_title("Gated populations")
            ax.grid(axis="y", alpha=0.3)
        self.stats_plot.draw_idle()

    def export_stats(self):
        rows = getattr(self, "stats_rows", None)
        if not rows:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Compute statistics first.")
            return
        path = self.shell.ask_save("flow_populations.csv", "CSV (*.csv)")
        if not path:
            return
        cols = list(rows[0])
        text = cd.rows_to_csv(cols, [[r.get(c, "") for c in cols] for r in rows])
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        self.shell.saved(path, "population statistics")

    # -------------------------------------------------------- compensation
    def _identity_matrix(self):
        if not self.sample:
            return
        n = len(self.sample.channels)
        self.comp_text.setPlainText("\n".join(
            " ".join("1.0" if i == j else "0.0" for j in range(n)) for i in range(n)))

    def _load_matrix(self, path=None):
        if not isinstance(path, (str, list, tuple)):
            path, _ = QFileDialog.getOpenFileName(self, "Load spillover matrix", "",
                                                  "Text or CSV (*.txt *.csv);;All files (*)")
        else:
            path = path
        if path:
            with open(path, encoding="utf-8", errors="replace") as fh:
                self.comp_text.setPlainText(fh.read())

    def apply_comp(self):
        if not self.sample:
            return
        try:
            m = cf.parse_spillover(self.comp_text.toPlainText(), len(self.sample.channels))
            self.comp = cf.apply_compensation(self.sample.data, m)
        except Exception as e:
            QMessageBox.warning(self, "BIOINTELLIGENCE", f"Compensation failed:\n{e}")
            return
        self.comp_out.setHtml(
            _CSS + "<p style='color:#34d399'>Compensation applied to the loaded sample.</p>"
            "<p class=hint>All plots and statistics now use the compensated values. "
            "Press 'Remove compensation' to go back to raw.</p>")
        self.replot()
        self.shell.set_status("Compensation applied")

    def clear_comp(self):
        self.comp = None
        self.comp_out.setHtml(_CSS + "<p>Using raw, uncompensated values.</p>")
        self.replot()

    def _save_plot(self, plot, tag):
        name = safe_name(self.sample.name if self.sample else tag)
        path = self.shell.ask_save(f"{name}_{tag}.png",
                                   "PNG (*.png);;PDF (*.pdf);;SVG (*.svg)")
        if path:
            plot.save(path)
            self.shell.saved(path, "plot")


_CSS = ("<style>td,th{padding:3px 9px;vertical-align:top;text-align:left} h2{margin:6px 0 4px 0} "
        "h3{margin:10px 0 4px 0;font-size:14px} .hint{color:#8fa8ba;font-size:11px} "
        "p.hint{color:#8fa8ba;font-size:11px} a{color:#22d3ee}</style>")

_NOTES = _CSS + """
<h1>Reading a flow experiment</h1>

<h2>Why the scale matters</h2>
<p>Fluorescence spans several orders of magnitude and, after compensation, can be negative.
A plain log axis throws negative events away and piles everything near zero against the wall.</p>
<ul>
<li><b>asinh</b> — arcsinh(x / cofactor). Behaves like a log at high values and like a linear
scale near zero, so negatives survive. The cofactor sets where it switches: 150 is a common
starting point for flow, around 5 for mass cytometry.</li>
<li><b>logicle</b> and <b>hyperlog</b> — the standard biexponential display scales used by
FlowJo and FACSDiva. Use these when you want your plots to look like the instrument's.</li>
<li><b>linear</b> — correct for FSC and SSC, which are not log-distributed.</li>
</ul>
<p>Changing the display scale changes nothing about the data: the same events are there, drawn
differently. But a gate drawn on one scale means different numbers on another, which is why each
gate here records whether it was drawn on raw linear values or on the transformed axis.</p>

<h2>Gating</h2>
<p>Gates apply in the order you add them, and a gate with a parent is evaluated only inside that
parent. The usual sequence is: scatter gate for intact cells (linear axes) → singlets →
live cells → marker-positive populations (transformed axes).</p>
<p><b>% of parent</b> is almost always the number you want to report. % of total depends on how
much debris was in the tube that day.</p>

<h2>Compensation</h2>
<p>Spillover is real signal from one fluorophore landing in another detector. Compensation
inverts the spillover matrix to undo it. It does not add information and it does not reduce the
spread that spillover caused — a heavily compensated channel has a wider distribution, which is
why spreading error matters and why single-stain controls are essential.</p>
<p>This module applies a matrix you supply. It does not calculate one from single-stain controls;
take that matrix from your acquisition software.</p>

<h2>What this module does not do</h2>
<ul>
<li>No automated clustering (FlowSOM, t-SNE, UMAP) — gating only.</li>
<li>No doublet discrimination beyond gates you draw yourself on height versus area.</li>
<li>No spillover matrix calculation from single-stain controls.</li>
<li>Polygon gates can be built in code but cannot yet be drawn by dragging on the plot.</li>
<li>No quadrant statistics as a single object — make four gates instead.</li>
</ul>

<h2>Reporting</h2>
<p>State the gating strategy in order, the number of events collected, which controls set each
gate (unstained, FMO, isotype), and whether percentages are of parent or of total. An FMO
control, not an unstained tube, is what properly sets a positive gate on a crowded panel.</p>
"""
