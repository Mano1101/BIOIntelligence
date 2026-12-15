"""MODULE 12 — Dynamic biological simulation: ODE, Boolean networks and SBML."""
from __future__ import annotations

import numpy as np
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QDoubleSpinBox, QFileDialog, QHBoxLayout, QHeaderView, QLabel,
    QMessageBox, QPlainTextEdit, QPushButton, QSpinBox, QSplitter, QTableWidget,
    QTableWidgetItem, QTabWidget, QTextBrowser, QVBoxLayout, QWidget, QLineEdit, QCheckBox,
)

from . import core_data as cd
from . import core_sim as sim
from . import core_molecular_perturbation as molpert
from . import core_perturbation_validation as pertval
from . import core_replicate_statistics as repstats
from .widgets import JobMixin, Plot, SERIES, code_block_style, explain_error, safe_name
from .ui_tabs import ScrollTabWidget, ScrollSplitter


class SimulationPanel(QWidget, JobMixin):
    TITLE = "Simulation"

    def __init__(self, shell):
        super().__init__()
        self.shell = shell
        self.model = None
        self.result = None
        self.bool_model = None
        self.bool_result = None
        self._build()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        h = QLabel("Dynamic Simulation")
        h.setObjectName("h1")
        root.addWidget(h)
        sub = QLabel("Build a kinetic model and watch it run: ODE systems solved with LSODA, "
                     "Boolean logical networks, and SBML import. Runs offline.")
        sub.setObjectName("hint")
        sub.setWordWrap(True)
        root.addWidget(sub)
        self.tabs = ScrollTabWidget()
        self.tabs.addTab(self._ode_tab(), "ODE model")
        self.tabs.addTab(self._scan_tab(), "Dose-response && sensitivity")
        self.tabs.addTab(self._boolean_tab(), "Boolean network")
        self.tabs.addTab(self._perturbation_tab(), "Perturbation")
        self.tabs.addTab(self._perturbation_validation_tab(), "Experimental validation")
        self.tabs.addTab(self._replicate_statistics_tab(), "Replicate statistics")
        self.tabs.addTab(self._calibration_tab(), "Experimental data && calibration")
        self.tabs.addTab(self._help_tab(), "How to write a model")
        root.addWidget(self.tabs, 1)

    # ==================================================================== ODE
    def _ode_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 8, 0, 0)
        split = ScrollSplitter(Qt.Horizontal)

        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 8, 0)
        r = QHBoxLayout()
        r.addWidget(QLabel("Preset"))
        self.preset = QComboBox()
        self.preset.addItem("—", None)
        for name, d in sim.PRESETS.items():
            if d["kind"] == "ode":
                self.preset.addItem(name, name)
        self.preset.currentIndexChanged.connect(self._load_preset)
        r.addWidget(self.preset, 1)
        ll.addLayout(r)
        self.model_text = QPlainTextEdit()
        self.model_text.setStyleSheet("font-family: Consolas, 'DejaVu Sans Mono', monospace;")
        self.model_text.setPlainText(sim.PRESETS["Gene expression with degradation"]["text"])
        ll.addWidget(self.model_text, 1)

        r = QHBoxLayout()
        r.addWidget(QLabel("Run to t ="))
        self.t_end = QDoubleSpinBox()
        self.t_end.setRange(0.001, 1e7)
        self.t_end.setDecimals(3)
        self.t_end.setValue(400.0)
        r.addWidget(self.t_end)
        r.addWidget(QLabel("points"))
        self.n_points = QSpinBox()
        self.n_points.setRange(20, 20000)
        self.n_points.setValue(600)
        r.addWidget(self.n_points)
        r.addWidget(QLabel("solver"))
        self.solver = QComboBox()
        self.solver.addItems(["LSODA", "BDF", "Radau", "RK45"])
        self.solver.setToolTip("LSODA switches between stiff and non-stiff automatically. "
                               "Use BDF or Radau if a stiff model fails.")
        r.addWidget(self.solver, 1)
        ll.addLayout(r)
        r = QHBoxLayout()
        self.logy = QComboBox()
        self.logy.addItems(["linear y-axis", "log y-axis"])
        self.logy.currentIndexChanged.connect(lambda: self._draw_ode() if self.result else None)
        r.addWidget(self.logy, 1)
        b = QPushButton("Open SBML...")
        b.clicked.connect(self.load_sbml)
        r.addWidget(b)
        b = QPushButton("Open model...")
        b.clicked.connect(self.load_model)
        r.addWidget(b)
        ll.addLayout(r)
        self.btn_run = QPushButton("Run simulation")
        self.btn_run.setObjectName("primary")
        self.btn_run.setMinimumHeight(36)
        self.btn_run.clicked.connect(self.run_ode)
        ll.addWidget(self.btn_run)
        self.btn_run_stop = QPushButton("Stop")
        self.btn_run_stop.setEnabled(False)
        self.btn_run_stop.clicked.connect(self.stop_ode)
        ll.addWidget(self.btn_run_stop)
        self.exact_after_live = QCheckBox(
            "Recompute once in a single pass when it finishes")
        self.exact_after_live.setChecked(True)
        self.exact_after_live.setToolTip(
            "On: the curve is drawn as it is computed, then integrated again "
            "in one unbroken pass, and that is what is kept. Exact, but it "
            "doubles the time.\n"
            "Off: what was drawn is what is kept. Faster, but restarting the "
            "solver at each segment drifts the phase of an oscillating "
            "model by a fraction of a percent.")
        ll.addWidget(self.exact_after_live)
        self.live_note = QLabel("")
        self.live_note.setObjectName("hint")
        self.live_note.setWordWrap(True)
        ll.addWidget(self.live_note)
        split.addWidget(left)

        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(8, 0, 0, 0)
        self.ode_plot = Plot(height=3.6)
        rl.addWidget(self.ode_plot, 3)
        self.ode_out = QTextBrowser()
        rl.addWidget(self.ode_out, 2)
        rr = QHBoxLayout()
        b = QPushButton("Save plot")
        b.clicked.connect(lambda: self._save_plot(self.ode_plot, "simulation"))
        rr.addWidget(b)
        b = QPushButton("Export time course (CSV)")
        b.clicked.connect(self.export_timecourse)
        rr.addWidget(b)
        b = QPushButton("Save model")
        b.clicked.connect(self.save_model)
        rr.addWidget(b)
        rr.addStretch(1)
        rl.addLayout(rr)
        split.addWidget(right)
        split.setSizes([480, 820])
        split.setChildrenCollapsible(False)
        lay.addWidget(split, 1)
        return w

    def _load_preset(self):
        name = self.preset.currentData()
        if name:
            self.model_text.setPlainText(sim.PRESETS[name]["text"])
            if "oscillat" in name.lower():
                self.t_end.setValue(300.0)
                self.n_points.setValue(3000)

    def load_model(self, path=None):
        if not isinstance(path, (str, list, tuple)):
            path, _ = QFileDialog.getOpenFileName(self, "Open model", "",
                                                  "Model text (*.txt *.model);;All files (*)")
        else:
            path = path
        if path:
            with open(path, encoding="utf-8", errors="replace") as fh:
                self.model_text.setPlainText(fh.read())

    def save_model(self):
        path = self.shell.ask_save("model.txt", "Model text (*.txt)")
        if path:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(self.model_text.toPlainText())
            self.shell.saved(path, "model")

    def load_sbml(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open SBML", "",
                                              "SBML (*.xml *.sbml);;All files (*)")
        if not path:
            return
        try:
            m = sim.load_sbml(path)
        except Exception as e:
            QMessageBox.warning(self, "BIOINTELLIGENCE", f"Could not import that SBML file:\n{e}")
            return
        self.model_text.setPlainText(sim.model_to_text(m) + "\n# notes\n" + (m.notes or ""))
        msg = f"Imported {len(m.species)} species and {len(m.reactions)} reactions."
        if "Skipped" in (m.notes or ""):
            msg += "\n\n" + m.notes
        QMessageBox.information(self, "SBML imported", msg)
        self.shell.set_status(f"SBML imported from {path}")

    def _parse(self):
        return sim.parse_model_text(self.model_text.toPlainText(), "model")

    def run_ode(self):
        """Integrate the model, drawing the curve as it is computed.

        The run happens on a worker thread and hands back pieces as it goes,
        so a long integration shows its shape straight away and can be
        stopped. What is kept at the end is one unbroken solve, not the pieces
        that were drawn — see core_sim.simulate_ode_live.
        """
        try:
            m = self._parse()
            m.compile()
        except Exception as e:
            QMessageBox.warning(self, "BIOINTELLIGENCE", f"Model problem:\n\n{e}")
            return
        self._stop_ode = False
        self._live_chunks = []
        self.btn_run_stop.setEnabled(True)
        self.live_note.setText("Running...")
        self._live_timer = QTimer(self)
        self._live_timer.setInterval(200)
        self._live_timer.timeout.connect(self._live_tick)
        self._live_timer.start()

        def work():
            return sim.simulate_ode_live(
                m, self.t_end.value(), self.n_points.value(),
                self.solver.currentText(),
                chunks=24,
                on_chunk=lambda info: self._live_chunks.append(info),
                should_stop=lambda: self._stop_ode,
                exact_final=self.exact_after_live.isChecked())

        self.run_job(work, (), lambda res: self._ode_finished(m, res),
                     busy="Simulating...", buttons=(self.btn_run,))

    def stop_ode(self):
        self._stop_ode = True
        self.live_note.setText("Stopping...")

    def _live_tick(self):
        """Draw the most recent piece. Cheap: one redraw, not one per chunk."""
        if not self._live_chunks:
            return
        info = self._live_chunks[-1]
        axis = self.ode_plot.fresh()
        for index, name in enumerate(info["species"]):
            axis.plot(info["t"], info["y"][index], lw=1.2,
                      color=SERIES[index % len(SERIES)], label=name)
        if self.logy.currentIndex() == 1:
            axis.set_yscale("log")
        axis.set_xlabel("Time")
        axis.set_ylabel("Concentration / amount")
        axis.set_title(f"Running — {info['fraction'] * 100:.0f}% of the interval")
        axis.legend(fontsize=7, ncol=max(1, len(info["species"]) // 6))
        axis.grid(alpha=0.3)
        self.ode_plot.draw_idle()
        if info["fraction"] >= 1.0 and self.exact_after_live.isChecked():
            self.live_note.setText(
                "Integrating once more in a single unbroken pass — that is "
                "the curve that will be kept.")
        else:
            self.live_note.setText(
                f"{info['fraction'] * 100:.0f}% integrated — shown as it goes."
                + (" One unbroken pass follows."
                   if self.exact_after_live.isChecked() else ""))

    def _ode_finished(self, m, res):
        timer = getattr(self, "_live_timer", None)
        if timer is not None:
            timer.stop()
            self._live_timer = None
        self.btn_run_stop.setEnabled(False)
        if getattr(res, "stopped", False):
            self.live_note.setText(
                "Stopped part way. What is drawn is the part that was "
                "computed, and it has not been replaced by an exact solve.")
            self.model, self.result = m, res
            self._draw_ode()
            return
        self.live_note.setText(
            "" if self.exact_after_live.isChecked() else
            "This curve is the streamed integration, restarted at 24 "
            "segment boundaries. Tick the box above to have it recomputed "
            "in one pass.")
        if not res.success:
            QMessageBox.warning(self, "BIOINTELLIGENCE",
                                f"The solver failed:\n\n{res.message}\n\n"
                                "For a stiff model try the BDF or Radau solver, or check for "
                                "a rate law that can divide by zero.")
            return
        self.model, self.result = m, res
        self._draw_ode()
        self._refresh_scan_lists()
        if self.shell.project:
            self.shell.project.log_analysis(
                "Simulation", f"ODE run: {len(m.species)} species, {len(m.reactions)} reactions",
                params={"t_end": self.t_end.value(), "solver": self.solver.currentText()},
                result={"steady_state": res.steady_state,
                        "reached_steady_state": res.reached_steady_state},
                provenance="scipy.integrate.solve_ivp on a user-written model")
            self.shell.refresh_history()
        self.shell.set_status(f"Simulated to t = {self.t_end.value():g} "
                              f"({'steady state reached' if res.reached_steady_state else 'still changing'})")

    def _draw_ode(self):
        res, m = self.result, self.model
        ax = self.ode_plot.fresh()
        for i, name in enumerate(res.species):
            ax.plot(res.t, res.y[i], lw=1.5, color=SERIES[i % len(SERIES)], label=name)
        if self.logy.currentIndex() == 1:
            ax.set_yscale("log")
        ax.set_xlabel("Time")
        ax.set_ylabel("Concentration / amount")
        ax.set_title(f"{m.name} — {len(res.species)} species")
        ax.legend(fontsize=7, ncol=max(1, len(res.species) // 6))
        ax.grid(alpha=0.3)
        self.ode_plot.draw_idle()

        h = [_CSS, "<h2>Result</h2><table><tr><th>Species</th><th>Initial</th>"
             "<th>Final</th><th>Min</th><th>Max</th></tr>"]
        for i, n in enumerate(res.species):
            y = res.y[i]
            h.append(f"<tr><td><b>{n}</b></td><td>{y[0]:.5g}</td><td>{y[-1]:.5g}</td>"
                     f"<td>{y.min():.5g}</td><td>{y.max():.5g}</td></tr>")
        h.append("</table>")
        if res.reached_steady_state:
            h.append("<p style='color:#34d399'>A steady state was reached before the end of "
                     "the run.</p>")
        else:
            h.append("<p style='color:#fbbf24'>Still changing at the end of the run — either "
                     "extend the time, or the system is oscillating.</p>")
        h.append("<h3>Reactions</h3><table>")
        for r in m.reactions:
            h.append(f"<tr><td><b>{r.name}</b></td><td>{r.describe()}</td>"
                     f"<td><code>{r.rate_law}</code></td></tr>")
        h.append("</table>")
        if m.notes:
            h.append(f"<h3>Notes</h3><p class=hint>{m.notes.replace(chr(10), '<br>')}</p>")
        h.append("<p class=hint>A model is a hypothesis written in equations. It shows what "
                 "follows from the assumptions you typed in — it is not evidence about the "
                 "real system until the parameters come from measurements and the output is "
                 "checked against data you did not use to fit it.</p>")
        self.ode_out.setHtml("".join(h))

    def export_timecourse(self):
        if not self.result:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Run a simulation first.")
            return
        path = self.shell.ask_save("time_course.csv", "CSV (*.csv)")
        if not path:
            return
        text = cd.rows_to_csv(["time"] + self.result.species, self.result.as_rows())
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        self.shell.saved(path, "time course")

    # ================================================================== scans
    def _scan_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 8, 0, 0)
        info = QLabel("Run the ODE tab once first — these scans use the model loaded there.")
        info.setObjectName("hint")
        lay.addWidget(info)

        bar = QHBoxLayout()
        bar.addWidget(QLabel("Vary parameter"))
        self.scan_param = QComboBox()
        self.scan_param.setMinimumWidth(150)
        bar.addWidget(self.scan_param)
        bar.addWidget(QLabel("from"))
        self.scan_lo = QDoubleSpinBox()
        self.scan_lo.setRange(0, 1e9)
        self.scan_lo.setDecimals(5)
        self.scan_lo.setValue(0.0)
        bar.addWidget(self.scan_lo)
        bar.addWidget(QLabel("to"))
        self.scan_hi = QDoubleSpinBox()
        self.scan_hi.setRange(1e-9, 1e9)
        self.scan_hi.setDecimals(5)
        self.scan_hi.setValue(10.0)
        bar.addWidget(self.scan_hi)
        bar.addWidget(QLabel("steps"))
        self.scan_n = QSpinBox()
        self.scan_n.setRange(3, 200)
        self.scan_n.setValue(21)
        bar.addWidget(self.scan_n)
        self.scan_log = QComboBox()
        self.scan_log.addItems(["linear spacing", "log spacing"])
        bar.addWidget(self.scan_log)
        bar.addWidget(QLabel("read out"))
        self.scan_readout = QComboBox()
        self.scan_readout.setMinimumWidth(130)
        bar.addWidget(self.scan_readout)
        self.btn_scan = QPushButton("Run dose-response")
        self.btn_scan.setObjectName("primary")
        self.btn_scan.clicked.connect(self.run_scan)
        bar.addWidget(self.btn_scan)
        bar.addStretch(1)
        lay.addWidget(_row(bar))

        split = ScrollSplitter(Qt.Horizontal)
        lw = QWidget()
        lv = QVBoxLayout(lw)
        self.scan_plot = Plot(height=3.4)
        lv.addWidget(self.scan_plot, 1)
        b = QPushButton("Save dose-response plot")
        b.clicked.connect(lambda: self._save_plot(self.scan_plot, "dose_response"))
        lv.addWidget(b)
        split.addWidget(lw)

        rw = QWidget()
        rv = QVBoxLayout(rw)
        r = QHBoxLayout()
        r.addWidget(QLabel("Sensitivity of"))
        self.sens_readout = QComboBox()
        self.sens_readout.setMinimumWidth(130)
        r.addWidget(self.sens_readout)
        self.btn_sens = QPushButton("Run sensitivity analysis")
        self.btn_sens.clicked.connect(self.run_sensitivity)
        r.addWidget(self.btn_sens)
        r.addStretch(1)
        rv.addLayout(r)
        self.sens_plot = Plot(height=3.0)
        rv.addWidget(self.sens_plot, 1)
        self.sens_table = QTableWidget(0, 3)
        self.sens_table.setHorizontalHeaderLabels(["Parameter", "Value", "Sensitivity"])
        self.sens_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.sens_table.verticalHeader().hide()
        self.sens_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        rv.addWidget(self.sens_table, 1)
        split.addWidget(rw)
        split.setSizes([640, 640])
        split.setChildrenCollapsible(False)
        lay.addWidget(split, 1)
        note = QLabel("Sensitivity is local: the fractional change in the readout for a 10% "
                      "increase in each parameter, one at a time, measured at the end of the "
                      "run. It does not capture interactions between parameters.")
        note.setObjectName("hint")
        note.setWordWrap(True)
        lay.addWidget(note)
        return w

    def _refresh_scan_lists(self):
        if not self.model:
            return
        for combo, items in ((self.scan_param, list(self.model.parameters)),
                             (self.scan_readout, list(self.model.species)),
                             (self.sens_readout, list(self.model.species))):
            cur = combo.currentText()
            combo.clear()
            combo.addItems(items)
            if cur in items:
                combo.setCurrentText(cur)

    def run_scan(self):
        if not self.model:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Run the ODE tab first.")
            return
        lo, hi, n = self.scan_lo.value(), self.scan_hi.value(), self.scan_n.value()
        if hi <= lo:
            QMessageBox.information(self, "BIOINTELLIGENCE", "'to' must be larger than 'from'.")
            return
        if self.scan_log.currentIndex() == 1:
            lo = max(lo, 1e-9)
            vals = list(np.logspace(np.log10(lo), np.log10(hi), n))
        else:
            vals = list(np.linspace(lo, hi, n))
        param, readout = self.scan_param.currentText(), self.scan_readout.currentText()
        self.run_job(sim.dose_response, (self.model, param, vals, readout, self.t_end.value()),
                     lambda res: self._draw_scan(res, param, readout),
                     f"Scanning {param} over {n} values...", (self.btn_scan,))

    def _draw_scan(self, res, param, readout):
        xs, ys = res
        self.scan_xs, self.scan_ys = xs, ys
        ax = self.scan_plot.fresh()
        ax.plot(xs, ys, "o-", color="#22d3ee", lw=1.5, ms=4)
        if self.scan_log.currentIndex() == 1 and all(x > 0 for x in xs):
            ax.set_xscale("log")
        ax.set_xlabel(param)
        ax.set_ylabel(f"{readout} at t = {self.t_end.value():g}")
        ax.set_title(f"Dose-response: {readout} vs {param}")
        ax.grid(alpha=0.3)
        self.scan_plot.draw_idle()
        if self.shell.project:
            self.shell.project.log_analysis(
                "Simulation", f"Dose-response: {readout} vs {param}",
                params={"parameter": param, "readout": readout, "n_points": len(xs)},
                provenance="repeated ODE integration with one parameter varied")
            self.shell.refresh_history()
        self.shell.set_status(f"Dose-response complete: {len(xs)} points")

    def run_sensitivity(self):
        if not self.model:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Run the ODE tab first.")
            return
        self.run_job(sim.parameter_sensitivity,
                     (self.model, self.sens_readout.currentText(), self.t_end.value()),
                     self._draw_sens, "Running sensitivity analysis...", (self.btn_sens,))

    def _draw_sens(self, rows):
        self.sens_rows = rows
        ax = self.sens_plot.fresh()
        if rows:
            top = rows[:14][::-1]
            vals = [r["sensitivity"] for r in top]
            ax.barh([r["parameter"] for r in top], vals,
                    color=["#fb7185" if v < 0 else "#22d3ee" for v in vals])
            ax.axvline(0, color="#8fa8ba", lw=0.8)
        ax.set_xlabel("Fractional change in readout per fractional change in parameter")
        ax.set_title(f"Local sensitivity of {self.sens_readout.currentText()}")
        ax.grid(axis="x", alpha=0.3)
        self.sens_plot.draw_idle()
        self.sens_table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            for c, v in enumerate([r["parameter"], f"{r['value']:.5g}",
                                   f"{r['sensitivity']:+.4f}"]):
                self.sens_table.setItem(i, c, QTableWidgetItem(v))
        self.shell.set_status(f"Sensitivity computed for {len(rows)} parameters")

    # ================================================================ Boolean
    def _boolean_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 8, 0, 0)
        split = ScrollSplitter(Qt.Horizontal)
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 8, 0)
        r = QHBoxLayout()
        r.addWidget(QLabel("Preset"))
        self.bpreset = QComboBox()
        self.bpreset.addItem("—", None)
        for name, d in sim.PRESETS.items():
            if d["kind"] == "boolean":
                self.bpreset.addItem(name, name)
        self.bpreset.currentIndexChanged.connect(
            lambda: self.bool_text.setPlainText(sim.PRESETS[self.bpreset.currentData()]["text"])
            if self.bpreset.currentData() else None)
        r.addWidget(self.bpreset, 1)
        ll.addLayout(r)
        self.bool_text = QPlainTextEdit()
        self.bool_text.setStyleSheet("font-family: Consolas, 'DejaVu Sans Mono', monospace;")
        self.bool_text.setPlainText(sim.PRESETS["Boolean: apoptosis decision"]["text"])
        ll.addWidget(self.bool_text, 1)
        r = QHBoxLayout()
        r.addWidget(QLabel("Steps"))
        self.bool_steps = QSpinBox()
        self.bool_steps.setRange(2, 500)
        self.bool_steps.setValue(25)
        r.addWidget(self.bool_steps)
        r.addWidget(QLabel("Update"))
        self.bool_mode = QComboBox()
        self.bool_mode.addItems(["synchronous", "asynchronous"])
        self.bool_mode.setToolTip("Synchronous updates every node at once and can find cycles. "
                                  "Asynchronous updates one random node at a time.")
        r.addWidget(self.bool_mode, 1)
        ll.addLayout(r)
        self.btn_bool = QPushButton("Run Boolean network")
        self.btn_bool.setObjectName("primary")
        self.btn_bool.setMinimumHeight(34)
        self.btn_bool.clicked.connect(self.run_boolean)
        ll.addWidget(self.btn_bool)
        split.addWidget(left)

        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(8, 0, 0, 0)
        self.bool_plot = Plot(height=3.4)
        rl.addWidget(self.bool_plot, 2)
        self.bool_out = QTextBrowser()
        rl.addWidget(self.bool_out, 1)
        rr = QHBoxLayout()
        b = QPushButton("Save plot")
        b.clicked.connect(lambda: self._save_plot(self.bool_plot, "boolean"))
        rr.addWidget(b)
        b = QPushButton("Export states (CSV)")
        b.clicked.connect(self.export_boolean)
        rr.addWidget(b)
        rr.addStretch(1)
        rl.addLayout(rr)
        split.addWidget(right)
        split.setSizes([480, 820])
        split.setChildrenCollapsible(False)
        lay.addWidget(split, 1)
        return w

    def run_boolean(self):
        try:
            m = sim.parse_boolean_text(self.bool_text.toPlainText())
            res = sim.simulate_boolean(m, self.bool_steps.value(),
                                       self.bool_mode.currentText())
        except Exception as e:
            QMessageBox.warning(self, "BIOINTELLIGENCE", f"Model problem:\n\n{e}")
            return
        self.bool_model, self.bool_result = m, res
        mat = sim.boolean_matrix(res)
        ax = self.bool_plot.fresh()
        ax.imshow(mat, aspect="auto", cmap="cividis", interpolation="nearest", vmin=0, vmax=1)
        ax.set_yticks(range(len(res["nodes"])))
        ax.set_yticklabels(res["nodes"], fontsize=7)
        ax.set_xlabel("Step")
        ax.set_title(f"Boolean trajectory ({res['mode']}) — dark = OFF, bright = ON")
        ax.set_xticks(range(0, mat.shape[1], max(1, mat.shape[1] // 15)))
        self.bool_plot.draw_idle()

        final = res["trajectory"][-1]
        h = [_CSS, f"<h2>Attractor: {res['attractor_type']}</h2>",
             f"<p>{res['steps_run']} steps run, {res['mode']} updating.</p>",
             "<h3>Final state</h3><table>"]
        for n in res["nodes"]:
            on = final[n]
            h.append(f"<tr><td><b>{n}</b></td>"
                     f"<td style='color:{'#34d399' if on else '#8fa8ba'}'>"
                     f"{'ON' if on else 'off'}</td></tr>")
        h.append("</table>")
        if res["attractor"] and len(res["attractor"]) > 1:
            h.append(f"<p>The network settles into a cycle of {len(res['attractor'])} states "
                     "rather than a single steady state.</p>")
        h.append("<p class=hint>A Boolean model keeps only the logic: each node is on or off, "
                 "with no concentrations and no rates. That makes it useful for asking which "
                 "stable states a wiring diagram allows, and useless for asking how fast or "
                 "how much.</p>")
        self.bool_out.setHtml("".join(h))
        if self.shell.project:
            self.shell.project.log_analysis(
                "Simulation", f"Boolean network: {res['attractor_type']}",
                params={"mode": res["mode"], "steps": res["steps_run"]},
                result={"final_state": {k: bool(v) for k, v in final.items()}},
                provenance="synchronous/asynchronous Boolean update of a user-written network")
            self.shell.refresh_history()
        self.shell.set_status(f"Boolean run complete — {res['attractor_type']}")

    def export_boolean(self):
        if not self.bool_result:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Run the network first.")
            return
        path = self.shell.ask_save("boolean_states.csv", "CSV (*.csv)")
        if not path:
            return
        res = self.bool_result
        rows = [[i] + [1 if s[n] else 0 for n in res["nodes"]]
                for i, s in enumerate(res["trajectory"])]
        text = cd.rows_to_csv(["step"] + res["nodes"], rows)
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        self.shell.saved(path, "Boolean states")

    # ============================================ perturbation & signalling

    def _perturbation_tab(self):
        """One perturbation tab with two ways to say what the intervention is.

        These were two tabs, "Perturbation & signalling" and "Molecular
        perturbation", which ran the same comparison and differed only in how
        the intervention was entered: directly as model elements, or as a
        named biological target mapped onto one. Two tabs meant two places to
        look for the same job, so they are one tab with a switch.
        """
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 8, 0, 0)

        row = QHBoxLayout()
        row.addWidget(QLabel("Describe the intervention"))
        self.pert_mode = QComboBox()
        self.pert_mode.addItem("By model element — parameters, starting "
                               "values, blocked reactions", "element")
        self.pert_mode.addItem("By biological target — mapped onto a model "
                               "element", "target")
        self.pert_mode.setMinimumWidth(420)
        row.addWidget(self.pert_mode)
        row.addStretch(1)
        lay.addLayout(row)

        self._pert_element = self._perturbation_by_element()
        self._pert_target = self._perturbation_by_target()
        lay.addWidget(self._pert_element, 1)
        lay.addWidget(self._pert_target, 1)

        def switch():
            wanted = self.pert_mode.currentData()
            self._pert_element.setVisible(wanted == "element")
            self._pert_target.setVisible(wanted == "target")

        self.pert_mode.currentIndexChanged.connect(lambda _: switch())
        switch()
        return page

    def _perturbation_by_element(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 8, 0, 0)
        info = QLabel(
            "Run a baseline model against a user-defined intervention. Parameter overrides "
            "can represent ligand/stimulus or inhibitor inputs; blocked reactions set a model "
            "reaction flux to zero; initial overrides change starting species levels.")
        info.setObjectName("hint")
        info.setWordWrap(True)
        lay.addWidget(info)
        row = QHBoxLayout()
        row.addWidget(QLabel("Readout"))
        self.pert_readout = QComboBox()
        self.pert_readout.setMinimumWidth(150)
        row.addWidget(self.pert_readout)
        row.addWidget(QLabel("End time"))
        self.pert_tend = QDoubleSpinBox()
        self.pert_tend.setRange(0.001, 1e7)
        self.pert_tend.setDecimals(3)
        self.pert_tend.setValue(200)
        row.addWidget(self.pert_tend)
        row.addWidget(QLabel("Points"))
        self.pert_points = QSpinBox()
        self.pert_points.setRange(20, 20000)
        self.pert_points.setValue(500)
        row.addWidget(self.pert_points)
        row.addWidget(QLabel("Solver"))
        self.pert_solver = QComboBox()
        self.pert_solver.addItems(["LSODA", "BDF", "Radau", "RK45"])
        row.addWidget(self.pert_solver)
        self.btn_pert_run = QPushButton("Compare baseline vs perturbation")
        self.btn_pert_run.setObjectName("primary")
        self.btn_pert_run.clicked.connect(self.run_perturbation)
        row.addWidget(self.btn_pert_run)
        row.addStretch(1)
        lay.addLayout(row)

        inputs = QHBoxLayout()
        col1 = QVBoxLayout()
        col1.addWidget(QLabel("Parameter overrides: one per line, parameter = value"))
        self.pert_parameters = QPlainTextEdit()
        self.pert_parameters.setPlaceholderText("ligand = 0\nk_inhibitor = 2.0")
        col1.addWidget(self.pert_parameters)
        inputs.addLayout(col1, 1)
        col2 = QVBoxLayout()
        col2.addWidget(QLabel("Initial species overrides: species = value"))
        self.pert_initial = QPlainTextEdit()
        self.pert_initial.setPlaceholderText("R_active = 0\np53 = 2")
        col2.addWidget(self.pert_initial)
        inputs.addLayout(col2, 1)
        col3 = QVBoxLayout()
        col3.addWidget(QLabel("Block reaction(s): comma-separated exact reaction names"))
        self.pert_blocked = QPlainTextEdit()
        self.pert_blocked.setPlaceholderText("receptor_on, kinase_on")
        col3.addWidget(self.pert_blocked)
        inputs.addLayout(col3, 1)
        lay.addLayout(inputs, 1)

        self.pert_plot = Plot(height=4.0)
        lay.addWidget(self.pert_plot, 3)
        self.pert_summary = QTextBrowser()
        self.pert_summary.setMaximumHeight(150)
        lay.addWidget(self.pert_summary)
        export = QPushButton("Export perturbation time course (CSV)")
        export.clicked.connect(self.export_perturbation)
        lay.addWidget(export)
        note = QLabel(
            "Interpretation: these are simulations of the equations and parameters in your "
            "model. Setting a species to zero is not equivalent to a gene knockout if the "
            "model still produces it. Blocking a reaction is a simplified reaction-level "
            "intervention, not a molecularly validated knockout. Validate parameters against "
            "experimental time-course data.")
        note.setObjectName("hint")
        note.setWordWrap(True)
        lay.addWidget(note)
        return w

    @staticmethod
    def _parse_overrides(text, label):
        out = {}
        for line_no, line in enumerate((text or "").splitlines(), 1):
            line = line.split("#", 1)[0].strip()
            if not line:
                continue
            if "=" not in line:
                raise ValueError(f"{label}, line {line_no}: expected name = value.")
            key, value = line.split("=", 1)
            key = key.strip()
            try:
                number = float(value.strip())
            except ValueError as exc:
                raise ValueError(f"{label}, line {line_no}: value must be numeric.") from exc
            if not key or key in out:
                raise ValueError(f"{label}, line {line_no}: blank or duplicate name.")
            out[key] = number
        return out

    def run_perturbation(self):
        try:
            model = self._parse()
            model.compile()
            if self.model is None or sim.model_to_text(self.model) != sim.model_to_text(model):
                self.model = model
            self.pert_readout.clear()
            self.pert_readout.addItems(list(model.species))
            params = self._parse_overrides(self.pert_parameters.toPlainText(), "Parameter overrides")
            initial = self._parse_overrides(self.pert_initial.toPlainText(), "Initial overrides")
            blocked = [x.strip() for x in self.pert_blocked.toPlainText().replace("\n", ",").split(",")
                       if x.strip()]
            readout = self.pert_readout.currentText()
            if not readout:
                raise ValueError("Choose a readout species.")
        except Exception as exc:
            QMessageBox.warning(self, "Perturbation simulation", explain_error(exc))
            return
        args = (model, readout, params, initial, blocked,
                self.pert_tend.value(), self.pert_points.value(), self.pert_solver.currentText())
        self.run_job(sim.compare_perturbation, args, self._perturbation_done,
                     "Comparing baseline and perturbed signalling...", (self.btn_pert_run,))

    def _perturbation_done(self, result):
        self.pert_result = result
        base, pert = result["baseline"], result["perturbed"]
        ax = self.pert_plot.fresh()
        ax.plot(base.t, base.series(result["readout"]), label="Baseline", lw=1.8)
        ax.plot(pert.t, pert.series(result["readout"]), label="Perturbed", lw=1.8)
        ax.set_xlabel("Time")
        ax.set_ylabel(result["readout"])
        ax.set_title(f"Baseline vs perturbation: {result['readout']}")
        ax.legend()
        ax.grid(alpha=0.25)
        self.pert_plot.draw_idle()
        fold = result["fold_change"]
        fold_text = f"{fold:.4g}×" if np.isfinite(fold) else "undefined (baseline final value is zero)"
        self.pert_summary.setHtml(
            f"<h3>{result['readout']} final value</h3>"
            f"<p>Baseline: {result['baseline_final']:.6g} · "
            f"Perturbed: {result['perturbed_final']:.6g} · Fold change: {fold_text}</p>"
            f"<p class=hint>Parameter overrides: {result['parameter_overrides'] or 'none'}<br>"
            f"Initial overrides: {result['initial_overrides'] or 'none'}<br>"
            f"Blocked reactions: {result['blocked_reactions'] or 'none'}<br>"
            f"{result['interpretation']}</p>")
        if self.shell.project:
            self.shell.project.log_analysis(
                "Simulation", f"Perturbation comparison: {result['readout']}",
                params={"parameter_overrides": result["parameter_overrides"],
                        "initial_overrides": result["initial_overrides"],
                        "blocked_reactions": result["blocked_reactions"],
                        "molecular_scenario": result.get("molecular_scenario"),
                        "t_end": self.pert_tend.value(), "solver": self.pert_solver.currentText()},
                result={"baseline_final": result["baseline_final"],
                        "perturbed_final": result["perturbed_final"],
                        "fold_change": fold_text},
                provenance="User-defined intervention in ODE model; simulated with scipy.solve_ivp")
            self.shell.refresh_history()
        self.shell.set_status("Perturbation comparison completed")

    def export_perturbation(self):
        result = getattr(self, "pert_result", None)
        if not result:
            QMessageBox.information(self, "Export", "Run a perturbation comparison first.")
            return
        path = self.shell.ask_save("perturbation_timecourse.csv", "CSV (*.csv)")
        if not path:
            return
        rows = [["time", "baseline", "perturbed"]]
        b, p = result["baseline"], result["perturbed"]
        for i in range(min(len(b.t), len(p.t))):
            rows.append([f"{b.t[i]:.8g}", f"{b.series(result['readout'])[i]:.8g}",
                         f"{p.series(result['readout'])[i]:.8g}"])
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(cd.rows_to_csv(rows[0], rows[1:]))
        self.shell.saved(path, "perturbation time course")


    # ======================================= biological replicate statistics
    def _replicate_statistics_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        hint = QLabel(
            "Analyse long-format experimental data. Technical repeats are averaged within "
            "each biological replicate before inferential tests, so technical wells do not "
            "inflate the biological sample size.")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        row = QHBoxLayout()
        self.repstats_path = QLineEdit()
        self.repstats_path.setPlaceholderText(
            "CSV: group,biological_replicate,time,species,value[,technical_replicate]")
        row.addWidget(self.repstats_path, 1)
        browse = QPushButton("Browse CSV")
        browse.clicked.connect(self._browse_replicate_stats)
        row.addWidget(browse)
        load = QPushButton("Load data")
        load.clicked.connect(self._load_replicate_stats)
        row.addWidget(load)
        lay.addLayout(row)

        row = QHBoxLayout()
        row.addWidget(QLabel("Species"))
        self.repstats_species = QComboBox()
        row.addWidget(self.repstats_species, 2)
        row.addWidget(QLabel("Time"))
        self.repstats_time = QComboBox()
        row.addWidget(self.repstats_time, 1)
        row.addWidget(QLabel("Test"))
        self.repstats_method = QComboBox()
        self.repstats_method.addItem("Welch one-way ANOVA", "welch_anova")
        self.repstats_method.addItem("Ordinary one-way ANOVA", "one_way_anova")
        self.repstats_method.addItem("Paired t-test", "paired_t")
        self.repstats_method.addItem("Friedman repeated measures", "friedman")
        self.repstats_method.addItem("Two-way ANOVA (group × time)", "two_way")
        self.repstats_method.addItem("Mixed-effects (repeated time)", "mixed")
        row.addWidget(self.repstats_method, 2)
        lay.addLayout(row)

        row = QHBoxLayout()
        row.addWidget(QLabel("Group A / repeated group"))
        self.repstats_group_a = QComboBox()
        row.addWidget(self.repstats_group_a, 1)
        row.addWidget(QLabel("Group B (paired test)"))
        self.repstats_group_b = QComboBox()
        row.addWidget(self.repstats_group_b, 1)
        self.btn_repstats_run = QPushButton("Run statistical analysis")
        self.btn_repstats_run.setObjectName("primary")
        self.btn_repstats_run.clicked.connect(self._run_replicate_stats)
        row.addWidget(self.btn_repstats_run)
        lay.addLayout(row)

        self.repstats_output = QTextBrowser()
        lay.addWidget(self.repstats_output, 1)
        note = QLabel(
            "Welch/ordinary one-way ANOVA compares independent groups at one time point. "
            "Paired t-test requires genuinely matched biological replicate IDs. Friedman "
            "requires at least three repeated time points and complete trajectories. "
            "No automatic normality decision or causal interpretation is made.")
        note.setObjectName("hint")
        note.setWordWrap(True)
        lay.addWidget(note)
        self.repstats_dataset = None
        self.repstats_result = None
        return w

    def _browse_replicate_stats(self):
        path, _ = QFileDialog.getOpenFileName(self, "Select replicate-level CSV", "",
                                               "CSV files (*.csv);;All files (*)")
        if path:
            self.repstats_path.setText(path)

    def _load_replicate_stats(self):
        try:
            path = self.repstats_path.text().strip()
            if not path:
                raise ValueError("Select a CSV file first.")
            ds = repstats.load_replicate_dataset(path)
            self.repstats_dataset = ds
            self.repstats_species.clear()
            self.repstats_species.addItems(ds["species"])
            self.repstats_time.clear()
            for t in ds["times"]:
                self.repstats_time.addItem(str(t), t)
            self.repstats_group_a.clear()
            self.repstats_group_b.clear()
            self.repstats_group_a.addItems(ds["groups"])
            self.repstats_group_b.addItems(ds["groups"])
            self.repstats_output.setHtml(
                f"<h3>Dataset loaded</h3><p>{ds['n_rows']} raw rows · "
                f"{len(ds['groups'])} groups · {len(ds['species'])} species · "
                f"{len(ds['times'])} time points</p><p>Groups: {', '.join(ds['groups'])}</p>"
                f"<p>Species: {', '.join(ds['species'])}</p>")
        except Exception as exc:
            QMessageBox.warning(self, "Replicate statistics", explain_error(exc))

    def _run_replicate_stats(self):
        try:
            ds = self.repstats_dataset
            if ds is None:
                self._load_replicate_stats()
                ds = self.repstats_dataset
            if ds is None:
                return
            species = self.repstats_species.currentText()
            time = float(self.repstats_time.currentData())
            method = self.repstats_method.currentData()
            if method in {"welch_anova", "one_way_anova"}:
                result = repstats.between_group_analysis(ds, species, time, method)
            elif method == "paired_t":
                result = repstats.paired_group_analysis(
                    ds, species, time, self.repstats_group_a.currentText(),
                    self.repstats_group_b.currentText())
            elif method == "friedman":
                result = repstats.repeated_measures_friedman(
                    ds, species, self.repstats_group_a.currentText())
            elif method == "two_way":
                result = repstats.two_way_anova(ds, species)
            else:
                result = repstats.mixed_effects_group_time(ds, species)
            self.repstats_result = result
            self._render_replicate_stats(result)
            self.shell.project.log_analysis(
                "Simulation", "Biological replicate statistical analysis",
                subject=species,
                params={"source": ds["source"], "method": result["method"],
                        "species": species, "time": time,
                        "group_a": self.repstats_group_a.currentText(),
                        "group_b": self.repstats_group_b.currentText()},
                result=result,
                provenance="Technical repeats aggregated within biological replicate before statistical testing.")
            self.shell.refresh_history()
        except Exception as exc:
            QMessageBox.warning(self, "Replicate statistics", explain_error(exc))

    def _render_replicate_stats(self, result):
        html = [f"<h3>{result['method']}</h3>",
                f"<p>Species: <b>{result['species']}</b> · Unit of analysis: "
                f"{result['unit_of_analysis']}</p>"]
        if "groups" in result:
            html.append(f"<p>F = {result['statistic']:.5g} · p = {result['p_value']:.5g} · "
                        f"biological n = {result['n_biological']} · technical rows = "
                        f"{result['n_technical_rows']}</p><h4>Group summaries</h4>"
                        "<table border='1' cellpadding='4'><tr><th>Group</th><th>n biological</th>"
                        "<th>Mean</th><th>SD</th><th>SEM</th></tr>")
            for x in result["groups"]:
                html.append(f"<tr><td>{x['group']}</td><td>{x['n_biological']}</td>"
                            f"<td>{x['mean']:.5g}</td><td>{x['sd']:.5g}</td>"
                            f"<td>{x['sem']:.5g}</td></tr>")
            html.append("</table><h4>Pairwise Welch tests with Holm correction</h4>"
                        "<table border='1' cellpadding='4'><tr><th>Group A</th><th>Group B</th>"
                        "<th>Difference</th><th>Raw p</th><th>Holm p</th></tr>")
            for x in result["pairwise_welch_holm"]:
                html.append(f"<tr><td>{x['group_a']}</td><td>{x['group_b']}</td>"
                            f"<td>{x['mean_difference_a_minus_b']:.5g}</td>"
                            f"<td>{x['p_raw']:.5g}</td><td>{x['p_holm']:.5g}</td></tr>")
            html.append("</table>")
        elif "terms" in result:
            html.append("<h4>ANOVA terms</h4><table border='1' cellpadding='4'>"
                        "<tr><th>Term</th><th>F</th><th>p-value</th></tr>")
            for x in result["terms"]:
                html.append(f"<tr><td>{x['term']}</td><td>{x['F']:.5g}</td>"
                            f"<td>{x['p_value']:.5g}</td></tr>")
            html.append("</table>")
        elif "fixed_effects" in result:
            html.append(f"<p>Biological replicates: {result['n_biological_replicates']} · "
                        f"Converged: {result['converged']} · AIC: {result['aic']:.5g}</p>"
                        "<h4>Fixed effects</h4><table border='1' cellpadding='4'>"
                        "<tr><th>Term</th><th>Estimate</th><th>SE</th><th>z</th><th>p-value</th></tr>")
            for x in result["fixed_effects"]:
                html.append(f"<tr><td>{x['term']}</td><td>{x['estimate']:.5g}</td>"
                            f"<td>{x['se']:.5g}</td><td>{x['z']:.5g}</td>"
                            f"<td>{x['p_value']:.5g}</td></tr>")
            html.append("</table>")
        else:
            stat = result.get("t", result.get("chi_square"))
            html.append(f"<p>Statistic = {stat:.5g} · p = {result['p_value']:.5g} · "
                        f"biological n = {result.get('n_matched_biological', result.get('n_biological'))}</p>")
            if "time_means" in result:
                html.append("<h4>Repeated-measure summaries</h4><ul>")
                for x in result["time_means"]:
                    html.append(f"<li>Time {x['time']}: mean {x['mean']:.5g}, SD {x['sd']:.5g}</li>")
                html.append("</ul>")
        html.append(f"<p>{result['interpretation']}</p>")
        self.repstats_output.setHtml("".join(html))

    # ===================================== experimental perturbation validation
    def _perturbation_validation_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        hint = QLabel(
            "Import measured control and perturbation time-course observations, then compare "
            "them with the baseline and explicitly mapped perturbation simulations. Keep measured "
            "values separate from model predictions.")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        lay.addWidget(hint)

        row = QHBoxLayout()
        self.val_path = QLineEdit()
        self.val_path.setPlaceholderText("CSV: time,species,condition,value[,replicate]")
        row.addWidget(self.val_path, 1)
        browse = QPushButton("Browse CSV")
        browse.clicked.connect(self._browse_perturbation_validation)
        row.addWidget(browse)
        load = QPushButton("Load observations")
        load.clicked.connect(self._load_perturbation_validation)
        row.addWidget(load)
        lay.addLayout(row)

        row = QHBoxLayout()
        row.addWidget(QLabel("Control condition"))
        self.val_control = QLineEdit("control")
        row.addWidget(self.val_control)
        row.addWidget(QLabel("Perturbation condition"))
        self.val_perturbed = QLineEdit("perturbed")
        row.addWidget(self.val_perturbed)
        row.addWidget(QLabel("Target"))
        self.val_target = QLineEdit()
        self.val_target.setPlaceholderText("e.g. EGFR")
        row.addWidget(self.val_target)
        lay.addLayout(row)

        row = QHBoxLayout()
        row.addWidget(QLabel("Perturbation"))
        self.val_type = QComboBox()
        self.val_type.addItems(molpert.PERTURBATION_TYPES)
        row.addWidget(self.val_type)
        row.addWidget(QLabel("Mapping"))
        self.val_mapping = QComboBox()
        self.val_mapping.addItems(["reaction_block", "parameter_scale",
                                   "species_initial_scale", "parameter_set",
                                   "species_initial_set"])
        row.addWidget(self.val_mapping)
        row.addWidget(QLabel("Magnitude"))
        self.val_magnitude = QDoubleSpinBox()
        self.val_magnitude.setRange(0, 1e9)
        self.val_magnitude.setDecimals(6)
        self.val_magnitude.setValue(0.5)
        row.addWidget(self.val_magnitude)
        row.addStretch(1)
        lay.addLayout(row)

        # The model element and its loader get their own row: on one row with
        # the perturbation settings it was wider than the window on Windows.
        row = QHBoxLayout()
        row.addWidget(QLabel("Model element"))
        self.val_element = QComboBox()
        self.val_element.setEditable(True)
        row.addWidget(self.val_element, 1)
        refresh = QPushButton("Load model elements")
        refresh.clicked.connect(self._refresh_validation_model_elements)
        row.addWidget(refresh)
        lay.addLayout(row)

        row = QHBoxLayout()
        row.addWidget(QLabel("Solver"))
        self.val_solver = QComboBox()
        self.val_solver.addItems(["LSODA", "BDF", "Radau", "RK45"])
        row.addWidget(self.val_solver)
        self.btn_val_run = QPushButton("Validate against experiment")
        self.btn_val_run.setObjectName("primary")
        self.btn_val_run.clicked.connect(self.run_perturbation_validation)
        row.addWidget(self.btn_val_run)
        self.btn_val_export = QPushButton("Export comparison CSV")
        self.btn_val_export.clicked.connect(self._export_perturbation_validation)
        self.btn_val_export.setEnabled(False)
        row.addWidget(self.btn_val_export)
        lay.addLayout(row)

        # What the file needs is shown in the results box until there are
        # results. As a wrapped label beside a stretching box it was given too
        # little height on Windows and the rows above were drawn over it.
        self.val_status = QTextBrowser()
        self.val_status.setMinimumHeight(140)
        self.val_status.setHtml(
            "<p><b>Required CSV columns:</b> time, species, condition, value. "
            "Optional: replicate.</p><p>Use two condition labels consistently. All "
            "observations are retained. This is not a substitute for biological "
            "replicate-aware statistical analysis or an independent validation "
            "cohort.</p>")
        lay.addWidget(self.val_status, 1)
        self.val_dataset = None
        self.val_result = None
        return w

    def _browse_perturbation_validation(self):
        path, _ = QFileDialog.getOpenFileName(self, "Select measured perturbation CSV", "",
                                               "CSV files (*.csv);;All files (*)")
        if path:
            self.val_path.setText(path)

    def _load_perturbation_validation(self):
        try:
            path = self.val_path.text().strip()
            if not path:
                raise ValueError("Choose a CSV file first.")
            self.val_dataset = pertval.load_perturbation_observations(path)
            self.val_result = None
            self.btn_val_export.setEnabled(False)
            self.val_status.setHtml(
                f"<h3>Measured observations loaded</h3><p>{self.val_dataset['n_observations']} "
                f"rows · conditions: {', '.join(self.val_dataset['conditions'])} · species: "
                f"{', '.join(self.val_dataset['species'])}</p><p>Source: {self.val_dataset['source']}</p>")
            self.shell.set_status("Experimental perturbation observations loaded")
        except Exception as exc:
            QMessageBox.warning(self, "Experimental validation", explain_error(exc))

    def _refresh_validation_model_elements(self):
        try:
            model = self._parse()
            model.compile()
            kind = self.val_mapping.currentText()
            if kind.startswith("parameter_"):
                values = list(model.parameters)
            elif kind.startswith("species_"):
                values = list(model.species)
            else:
                values = [r.name for r in model.reactions]
            self.val_element.clear()
            self.val_element.addItems(values)
        except Exception as exc:
            QMessageBox.warning(self, "Experimental validation", explain_error(exc))

    def run_perturbation_validation(self):
        try:
            if self.val_dataset is None:
                self._load_perturbation_validation()
            if self.val_dataset is None:
                return
            model = self._parse()
            model.compile()
            scenario = molpert.build_molecular_perturbation(
                model, self.val_target.text(), self.val_type.currentText(),
                self.val_mapping.currentText(), self.val_element.currentText(),
                self.val_magnitude.value())
            result = pertval.validate_perturbation_experiment(
                model, self.val_dataset, scenario, self.val_control.text(),
                self.val_perturbed.text(), self.val_solver.currentText())
            self.val_result = result
            self._render_perturbation_validation(result)
            self.btn_val_export.setEnabled(True)
            self.shell.set_status("Experimental perturbation comparison completed")
            self.shell.project.log_analysis(
                "Simulation", "Experimental perturbation validation",
                subject=scenario["biological_target"],
                params={"source": self.val_dataset["source"],
                        "mapping_kind": scenario["mapping_kind"],
                        "mapped_element": scenario["mapped_element"],
                        "control": result["control_condition"],
                        "perturbed": result["perturbed_condition"],
                        "n_observations": result["n_compared_observations"]},
                result={"condition_metrics": result["condition_metrics"],
                        "effects": result["effects"]},
                provenance="Measured CSV observations compared with baseline and perturbed ODE simulations.")
            self.shell.refresh_history()
        except Exception as exc:
            QMessageBox.warning(self, "Experimental validation", explain_error(exc))

    def _render_perturbation_validation(self, result):
        rows = []
        for x in result["condition_metrics"]:
            r2 = "NA" if not np.isfinite(x["r_squared"]) else f"{x['r_squared']:.4g}"
            rows.append(f"<tr><td>{x['condition']}</td><td>{x['species']}</td>"
                        f"<td>{x['n']}</td><td>{x['rmse']:.5g}</td>"
                        f"<td>{x['mae']:.5g}</td><td>{r2}</td><td>{x['bias']:.5g}</td></tr>")
        effects = []
        for x in result["effects"]:
            effects.append(f"<tr><td>{x['species']}</td><td>{x['observed_effect']:.5g}</td>"
                           f"<td>{x['predicted_effect']:.5g}</td>"
                           f"<td>{x['observed_direction']}</td><td>{x['predicted_direction']}</td>"
                           f"<td>{'Match' if x['direction_match'] else 'Mismatch'}</td></tr>")
        scenario = result["scenario"]
        html = (f"<h3>Comparison completed</h3><p>{result['n_compared_observations']} measured "
                f"rows compared. Target: <b>{scenario['biological_target']}</b>; mapping: "
                f"<b>{scenario['mapping_kind']} → {scenario['mapped_element']}</b>.</p>"
                "<h4>Measured observations vs model predictions</h4>"
                "<table border='1' cellspacing='0' cellpadding='4'><tr><th>Condition</th>"
                "<th>Species</th><th>n</th><th>RMSE</th><th>MAE</th><th>R²</th><th>Bias</th></tr>"
                + "".join(rows) + "</table><h4>Perturbation effect comparison</h4>"
                "<table border='1' cellspacing='0' cellpadding='4'><tr><th>Species</th>"
                "<th>Observed Δ</th><th>Predicted Δ</th><th>Observed direction</th>"
                "<th>Predicted direction</th><th>Direction</th></tr>" + "".join(effects) +
                "</table><p>" + result["interpretation"] + "</p>")
        self.val_status.setHtml(html)

    def _export_perturbation_validation(self):
        if not self.val_result:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export measured vs predicted rows", "",
                                               "CSV files (*.csv)")
        if path:
            try:
                pertval.export_validation_csv(self.val_result, path)
                self.shell.set_status("Experimental comparison CSV exported")
            except Exception as exc:
                QMessageBox.warning(self, "Export comparison", explain_error(exc))

    # =========================================== molecular perturbation engine
    def _perturbation_by_target(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 8, 0, 0)
        info = QLabel(
            "Translate a biological perturbation into an ODE intervention only after you "
            "explicitly map the target to a model parameter, species or reaction. This is a "
            "model scenario, not an automatically inferred biological effect.")
        info.setObjectName("hint")
        info.setWordWrap(True)
        lay.addWidget(info)

        row = QHBoxLayout()
        row.addWidget(QLabel("Biological target"))
        self.mol_target = QLineEdit()
        self.mol_target.setPlaceholderText("e.g. EGFR, TP53, MAPK1")
        row.addWidget(self.mol_target, 2)
        row.addWidget(QLabel("Perturbation"))
        self.mol_type = QComboBox()
        self.mol_type.addItems(molpert.PERTURBATION_TYPES)
        row.addWidget(self.mol_type, 2)
        lay.addLayout(row)

        row = QHBoxLayout()
        row.addWidget(QLabel("Model mapping"))
        self.mol_mapping = QComboBox()
        self.mol_mapping.addItems(["reaction_block", "parameter_scale",
                                   "species_initial_scale", "parameter_set",
                                   "species_initial_set"])
        row.addWidget(self.mol_mapping, 2)
        row.addWidget(QLabel("Mapped model element"))
        self.mol_element = QComboBox()
        self.mol_element.setEditable(True)
        self.mol_element.setMinimumWidth(180)
        row.addWidget(self.mol_element, 2)
        row.addWidget(QLabel("Magnitude"))
        self.mol_magnitude = QDoubleSpinBox()
        self.mol_magnitude.setRange(0, 1e9)
        self.mol_magnitude.setDecimals(6)
        self.mol_magnitude.setValue(0.5)
        self.mol_magnitude.setToolTip(
            "Scale mappings: multiplier (0.5 = 50% of baseline). Set mappings: absolute value.")
        row.addWidget(self.mol_magnitude)
        refresh = QPushButton("Reload from model")
        refresh.setToolTip(
            "The list fills itself from the model above. Press this after "
            "editing the model if the names have changed.")
        refresh.clicked.connect(lambda: self._refresh_molecular_elements())
        row.addWidget(refresh)
        # Changing what is being mapped changes which names are valid, so
        # the list follows it without being asked.
        self.mol_mapping.currentTextChanged.connect(
            lambda _: self._refresh_molecular_elements(quiet=True))
        lay.addLayout(row)

        row = QHBoxLayout()
        row.addWidget(QLabel("Readout"))
        self.mol_readout = QComboBox()
        row.addWidget(self.mol_readout, 1)
        row.addWidget(QLabel("End time"))
        self.mol_tend = QDoubleSpinBox()
        self.mol_tend.setRange(0.001, 1e7)
        self.mol_tend.setDecimals(3)
        self.mol_tend.setValue(200)
        row.addWidget(self.mol_tend)
        row.addWidget(QLabel("Points"))
        self.mol_points = QSpinBox()
        self.mol_points.setRange(20, 20000)
        self.mol_points.setValue(500)
        row.addWidget(self.mol_points)
        row.addWidget(QLabel("Solver"))
        self.mol_solver = QComboBox()
        self.mol_solver.addItems(["LSODA", "BDF", "Radau", "RK45"])
        row.addWidget(self.mol_solver)
        self.btn_mol_run = QPushButton("Run molecular scenario")
        self.btn_mol_run.setObjectName("primary")
        self.btn_mol_run.clicked.connect(self.run_molecular_perturbation)
        row.addWidget(self.btn_mol_run)
        lay.addLayout(row)

        self.mol_summary = QTextBrowser()
        self.mol_summary.setMaximumHeight(120)
        lay.addWidget(self.mol_summary)
        note = QLabel(
            "Mapping guidance: knockout uses an explicitly selected reaction block. Knockdown "
                       "and overexpression use a user-selected parameter/species scaling. Receptor "
            "and phosphorylation scenarios use a user-selected set/scale or reaction block. "
            "These are mathematical abstractions; gene regulation, feedback, compensatory "
            "pathways and molecular stoichiometry are only represented if present in your model.")
        note.setObjectName("hint")
        note.setWordWrap(True)
        lay.addWidget(note)
        return w

    def _refresh_molecular_elements(self, quiet: bool = False) -> list[str]:
        """Fill the element list from the model that is currently written.

        Called whenever the mapping kind changes and again before a run, so
        the list is simply there. It used to be filled only by a button,
        which meant the first thing anyone saw on this tab was a dialog
        telling them to press it.

        `quiet` suppresses the dialog for the automatic calls: a model that
        does not parse yet is the normal state while someone is still typing
        it, and is not worth interrupting them for.
        """
        try:
            model = self._parse()
            model.compile()
        except Exception as exc:
            if not quiet:
                QMessageBox.warning(self, "Molecular perturbation",
                                    explain_error(exc))
            return []
        kind = self.mol_mapping.currentText()
        if kind.startswith("parameter_"):
            values = list(model.parameters)
        elif kind.startswith("species_"):
            values = list(model.species)
        elif kind == "reaction_block":
            values = [r.name for r in model.reactions]
        else:
            values = []
        current = self.mol_element.currentText().strip()
        self.mol_element.clear()
        self.mol_element.addItems(values)
        if current in values:
            self.mol_element.setCurrentText(current)
        readout = self.mol_readout.currentText().strip()
        self.mol_readout.clear()
        self.mol_readout.addItems(list(model.species))
        if readout in model.species:
            self.mol_readout.setCurrentText(readout)
        if not quiet and self.shell:
            self.shell.set_status(
                f"Loaded {len(values)} compatible model elements")
        return values

    def run_molecular_perturbation(self):
        try:
            model = self._parse()
            model.compile()
            if self.mol_readout.count() == 0:
                self.mol_readout.addItems(list(model.species))
            kind = self.mol_mapping.currentText()
            element = self.mol_element.currentText().strip()
            if not element:
                # Fill it now rather than sending the user back to a button.
                available = self._refresh_molecular_elements(quiet=True)
                if available:
                    self.mol_element.setCurrentText(available[0])
                    element = available[0]
            if not element:
                raise ValueError(
                    f"This model has nothing that can be mapped as "
                    f"'{kind}'. A reaction_block mapping needs at least one "
                    f"named reaction, a parameter mapping needs a "
                    f"parameter, and a species mapping needs a species. "
                    f"Check the model on the ODE model tab.")
            if kind.startswith("parameter_") and element not in model.parameters:
                raise ValueError("The mapped parameter is not present in the current ODE model.")
            if kind.startswith("species_") and element not in model.species:
                raise ValueError("The mapped species is not present in the current ODE model.")
            if kind == "reaction_block" and element not in {r.name for r in model.reactions}:
                raise ValueError("The mapped reaction is not present in the current ODE model.")
            args = (model, self.mol_readout.currentText(), self.mol_target.text(),
                    self.mol_type.currentText(), kind, element, self.mol_magnitude.value(),
                    self.mol_tend.value(), self.mol_points.value(), self.mol_solver.currentText())
        except Exception as exc:
            QMessageBox.warning(self, "Molecular perturbation", explain_error(exc))
            return
        self.run_job(molpert.compare_molecular_perturbation, args,
                     self._molecular_perturbation_done,
                     "Simulating explicitly mapped molecular perturbation...",
                     (self.btn_mol_run,))

    def _molecular_perturbation_done(self, result):
        self.pert_result = result
        self._perturbation_done(result)
        sc = result["molecular_scenario"]
        self.mol_summary.setHtml(
            f"<h3>{sc['biological_target']} · {sc['perturbation_type']}</h3>"
            f"<p>Mapped to <b>{sc['mapping_kind']}</b>: {sc['mapped_element']} · "
            f"model value {sc['baseline_model_value']} → {sc['perturbed_model_value']}</p>"
            f"<p>{sc['interpretation']}</p>")

    # ============================================== experimental calibration
    def _calibration_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        intro = QLabel("Load measured time-course data, select kinetic parameters, "
                       "and fit the current ODE model to the observations.")
        intro.setWordWrap(True)
        intro.setObjectName("hint")
        lay.addWidget(intro)
        row = QHBoxLayout()
        self.cal_file_label = QLabel("No experimental CSV loaded")
        self.cal_file_label.setWordWrap(True)
        row.addWidget(self.cal_file_label, 1)
        b = QPushButton("Load experimental CSV...")
        b.clicked.connect(self.load_calibration_data)
        row.addWidget(b)
        self.cal_validation_label = QLabel("No independent validation CSV")
        self.cal_validation_label.setWordWrap(True)
        row.addWidget(self.cal_validation_label, 1)
        vb = QPushButton("Load validation CSV...")
        vb.clicked.connect(self.load_validation_data)
        row.addWidget(vb)
        lay.addLayout(row)
        self.cal_data_summary = QLabel("Accepted formats: wide (time, ERK_P, MEK_P) or "
                                        "long (time, species, value, optional replicate).")
        self.cal_data_summary.setObjectName("hint")
        self.cal_data_summary.setWordWrap(True)
        lay.addWidget(self.cal_data_summary)
        controls = QHBoxLayout()
        left = QVBoxLayout()
        left.addWidget(QLabel("Parameters to fit (one exact parameter name per line)"))
        self.cal_parameters = QPlainTextEdit()
        self.cal_parameters.setPlaceholderText("k_activation\nk_deactivation")
        self.cal_parameters.setMaximumHeight(95)
        left.addWidget(self.cal_parameters)
        controls.addLayout(left, 1)
        right = QVBoxLayout()
        right.addWidget(QLabel("Optional bounds: parameter = lower, upper"))
        self.cal_bounds = QPlainTextEdit()
        self.cal_bounds.setPlaceholderText("k_activation = 0, 5")
        self.cal_bounds.setMaximumHeight(95)
        right.addWidget(self.cal_bounds)
        controls.addLayout(right, 1)
        lay.addLayout(controls)
        row = QHBoxLayout()
        row.addWidget(QLabel("Solver"))
        self.cal_solver = QComboBox()
        self.cal_solver.addItems(["LSODA", "BDF", "Radau", "RK45"])
        row.addWidget(self.cal_solver)
        row.addWidget(QLabel("Bootstrap replicates"))
        self.cal_bootstrap = QSpinBox()
        self.cal_bootstrap.setRange(0, 500)
        self.cal_bootstrap.setValue(50)
        self.cal_bootstrap.setToolTip("0 disables bootstrap. Use 20 or more for approximate 95% intervals.")
        row.addWidget(self.cal_bootstrap)
        row.addWidget(QLabel("Max evaluations"))
        self.cal_max_eval = QSpinBox()
        self.cal_max_eval.setRange(20, 10000)
        self.cal_max_eval.setValue(300)
        row.addWidget(self.cal_max_eval)
        self.btn_cal_fit = QPushButton("Fit model to experimental data")
        self.btn_cal_fit.setObjectName("primary")
        self.btn_cal_fit.clicked.connect(self.run_calibration)
        row.addWidget(self.btn_cal_fit, 1)
        lay.addLayout(row)
        self.cal_plot = Plot(height=3.0)
        lay.addWidget(self.cal_plot, 2)
        self.cal_resid_plot = Plot(height=2.0)
        lay.addWidget(self.cal_resid_plot, 1)
        self.cal_summary = QTextBrowser()
        self.cal_summary.setMaximumHeight(190)
        lay.addWidget(self.cal_summary, 2)
        row = QHBoxLayout()
        export = QPushButton("Export fitted observations (CSV)")
        export.clicked.connect(self.export_calibration)
        row.addWidget(export)
        save = QPushButton("Save fitted model...")
        save.clicked.connect(self.save_calibrated_model)
        row.addWidget(save)
        row.addStretch(1)
        lay.addLayout(row)
        note = QLabel("Fit quality is descriptive, not proof that the model is biologically correct. "
                       "Parameter estimates depend on model structure, units, starting values and "
                       "bounds. Bootstrap intervals are approximate residual-bootstrap intervals, "
                       "not formal guarantees. Temporal correlation, replicate hierarchy and full "
                       "parameter identifiability are not modelled.")
        note.setObjectName("hint")
        note.setWordWrap(True)
        lay.addWidget(note)
        self.cal_dataset = None
        self.cal_validation_dataset = None
        self.cal_result = None
        self.cal_diagnostics = None
        return w

    def load_validation_data(self):
        path, _ = QFileDialog.getOpenFileName(self, "Load independent validation CSV", "",
                                              "CSV files (*.csv);;All files (*)")
        if not path:
            return
        try:
            data = sim.load_timecourse_csv(path)
        except Exception as exc:
            QMessageBox.warning(self, "Validation data", explain_error(exc))
            return
        self.cal_validation_dataset = data
        self.cal_validation_label.setText(path)
        self.shell.set_status("Independent validation data loaded")

    def load_calibration_data(self):
        path, _ = QFileDialog.getOpenFileName(self, "Load experimental time-course CSV", "",
                                              "CSV files (*.csv);;All files (*)")
        if not path:
            return
        try:
            data = sim.load_timecourse_csv(path)
        except Exception as exc:
            QMessageBox.warning(self, "Experimental data", explain_error(exc))
            return
        self.cal_dataset = data
        self.cal_file_label.setText(path)
        self.cal_data_summary.setText(
            f"Loaded {data['n_observations']} observations across "
            f"{len(data['species'])} measured species: {', '.join(data['species'])}. "
            f"Format: {data['format']}.")
        self.shell.set_status("Experimental time-course data loaded")

    def run_calibration(self):
        try:
            if not self.cal_dataset:
                raise ValueError("Load an experimental time-course CSV first.")
            model = self._parse()
            names = [x.strip() for x in self.cal_parameters.toPlainText().splitlines()
                     if x.strip() and not x.strip().startswith("#")]
            bounds = {}
            for n, line in enumerate(self.cal_bounds.toPlainText().splitlines(), 1):
                line = line.split("#",1)[0].strip()
                if not line: continue
                if "=" not in line:
                    raise ValueError(f"Bounds line {n}: expected parameter = lower, upper.")
                key, raw = line.split("=",1)
                parts = raw.split(",")
                if len(parts) != 2:
                    raise ValueError(f"Bounds line {n}: enter lower, upper.")
                bounds[key.strip()] = (float(parts[0]), float(parts[1]))
            result = sim.fit_ode_to_timecourse(
                model, self.cal_dataset, names, bounds=bounds,
                method=self.cal_solver.currentText(), max_nfev=self.cal_max_eval.value())
        except Exception as exc:
            QMessageBox.warning(self, "Model calibration", explain_error(exc))
            return
        try:
            diagnostics = sim.calibration_diagnostics(
                result["model"], self.cal_dataset, result, names,
                method=self.cal_solver.currentText(),
                bootstrap_reps=self.cal_bootstrap.value())
            validation = (sim.validate_ode_timecourse(
                result["model"], self.cal_validation_dataset,
                method=self.cal_solver.currentText())
                if self.cal_validation_dataset else None)
        except Exception as exc:
            QMessageBox.warning(self, "Calibration diagnostics", explain_error(exc))
            return
        self.cal_result = result
        self.cal_diagnostics = diagnostics
        self.cal_validation_result = validation
        self._draw_calibration()
        params_html = "".join(
            f"<li><b>{k}</b>: {result['initial_parameters'][k]:.6g} → "
            f"{v:.6g}</li>" for k,v in result["parameters"].items())
        r2 = f"{result['r_squared']:.5g}" if np.isfinite(result["r_squared"]) else "undefined"
        ci_html = "".join(
            f"<li>{k}: approximate 95% residual-bootstrap interval "
            f"[{v[0]:.6g}, {v[1]:.6g}]</li>"
            for k,v in diagnostics["confidence_intervals"].items())
        sens_html = "".join(
            f"<li>{x['parameter']}: {x['normalized_prediction_sensitivity']:.5g}</li>"
            for x in diagnostics["parameter_sensitivity"])
        validation_html = ""
        if validation:
            vr2 = f"{validation['r_squared']:.5g}" if np.isfinite(validation['r_squared']) else "undefined"
            validation_html = (f"<h3>Independent validation (no refitting)</h3><p>n={validation['n_observations']} · "
                               f"RMSE={validation['rmse']:.6g} · MAE={validation['mae']:.6g} · R²={vr2}</p>")
        self.cal_summary.setHtml(
            f"<h3>{'Fit converged' if result['success'] else 'Fit stopped'}</h3>"
            f"<p>RMSE: {result['rmse']:.6g} · MAE: {result['mae']:.6g} · "
            f"R²: {r2}<br>Observations: {result['n_observations']} · "
            f"Time points: {result['n_timepoints']} · Evaluations: {result['nfev']}</p>"
            f"<ul>{params_html}</ul><p>{result['message']}</p>"
            f"<h3>Residual diagnostics</h3><p>Residual mean: {diagnostics['residual_mean']:.5g} · "
            f"Residual SD: {diagnostics['residual_sd']:.5g} · "
            f"Range: {diagnostics['residual_min']:.5g} to {diagnostics['residual_max']:.5g}</p>"
            f"<h3>Local normalized parameter sensitivity</h3><ul>{sens_html}</ul>"
            f"<h3>Bootstrap intervals</h3><p>Successful: {diagnostics['bootstrap_replicates_successful']} / "
            f"{diagnostics['bootstrap_replicates_requested']}</p><ul>{ci_html}</ul>"
            f"<p class=hint>{diagnostics['bootstrap_warning']}</p>"
            f"{validation_html}<p class=hint>{result['interpretation']}</p>")
        self.model = result["model"]
        if self.shell.project:
            self.shell.project.log_analysis(
                "Simulation", "ODE parameter calibration",
                params={"parameters": result["initial_parameters"],
                        "bounds": bounds, "solver": self.cal_solver.currentText(),
                        "dataset_observations": result["n_observations"]},
                result={"fitted_parameters": result["parameters"], "rmse": result["rmse"],
                        "mae": result["mae"], "r_squared": r2,
                        "success": result["success"],
                        "bootstrap_successful": diagnostics["bootstrap_replicates_successful"],
                        "validation_rmse": validation["rmse"] if validation else None},
                provenance="User-provided time-course CSV; scipy.optimize.least_squares, residual bootstrap and solve_ivp")
            self.shell.refresh_history()
        self.shell.set_status("Model calibration completed")

    def _draw_calibration(self):
        result = self.cal_result
        if not result: return
        ax = self.cal_plot.fresh()
        species = sorted({x["species"] for x in result["predictions"]})
        for i, sp in enumerate(species):
            rows = [x for x in result["predictions"] if x["species"] == sp]
            times = np.array([x["time"] for x in rows], float)
            observed = np.array([x["value"] for x in rows], float)
            predicted = np.array([x["predicted"] for x in rows], float)
            order = np.argsort(times)
            ax.scatter(times, observed, s=24, alpha=.75,
                       label=f"{sp} measured")
            ax.plot(times[order], predicted[order], lw=1.7,
                    label=f"{sp} fitted")
        ax.set_xlabel("Time")
        ax.set_ylabel("Measured value / model state")
        ax.set_title("Experimental observations vs fitted model")
        ax.legend(fontsize=7)
        ax.grid(alpha=.25)
        self.cal_plot.draw_idle()
        rx = self.cal_resid_plot.fresh()
        for sp in species:
            rows = [x for x in result["predictions"] if x["species"] == sp]
            rx.scatter([x["time"] for x in rows], [x["residual"] for x in rows],
                       s=22, alpha=.75, label=sp)
        rx.axhline(0, lw=1, linestyle="--")
        rx.set_xlabel("Time")
        rx.set_ylabel("Model − measured")
        rx.set_title("Calibration residuals")
        rx.legend(fontsize=7)
        rx.grid(alpha=.25)
        self.cal_resid_plot.draw_idle()

    def export_calibration(self):
        result = self.cal_result
        if not result:
            QMessageBox.information(self, "Export", "Fit the model first.")
            return
        path = self.shell.ask_save("calibration_fit.csv", "CSV (*.csv)")
        if not path: return
        import csv
        with open(path, "w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=["time","species","value","predicted",
                                                    "residual","replicate"])
            writer.writeheader()
            writer.writerows(result["predictions"])
        self.shell.saved(path, "calibration fit observations")

    def save_calibrated_model(self):
        result = self.cal_result
        if not result:
            QMessageBox.information(self, "Save model", "Fit the model first.")
            return
        path, _ = QFileDialog.getSaveFileName(self, "Save fitted ODE model", "fitted_model.txt",
                                              "BIOINTELLIGENCE model (*.txt)")
        if not path: return
        try:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(sim.model_to_text(result["model"]))
        except Exception as exc:
            QMessageBox.warning(self, "Save model", explain_error(exc))
            return
        self.shell.saved(path, "fitted ODE model")

    def _help_tab(self):
        t = QTextBrowser()
        t.setHtml(_HELP.replace("__CODE_STYLE__", code_block_style()))
        return t

    def _save_plot(self, plot, tag):
        path = self.shell.ask_save(f"{safe_name(tag)}.png",
                                   "PNG (*.png);;PDF (*.pdf);;SVG (*.svg)")
        if path:
            plot.save(path)
            self.shell.saved(path, "plot")


def _row(layout):
    w = QWidget()
    w.setLayout(layout)
    return w


_CSS = ("<style>td,th{padding:3px 9px;vertical-align:top;text-align:left} h2{margin:4px 0} "
        "h3{margin:10px 0 4px 0;font-size:14px} .hint{color:#8fa8ba;font-size:11px} "
        "p.hint{color:#8fa8ba;font-size:11px} code{color:#22d3ee;font-size:11px} "
        "a{color:#22d3ee}</style>")

_HELP = _CSS + """
<h1>Writing a model</h1>

<h2>ODE models</h2>
<p>Three sections, each introduced by a <code>#</code> heading:</p>
<pre style='__CODE_STYLE__padding:10px;border-radius:6px'># species
S = 10
P = 0

# parameters
Vmax = 1.0
Km = 2.0

# reactions
v1: S -> P ; Vmax * S / (Km + S)</pre>
<ul>
<li><b>species</b> — things that change over time, with their starting value.</li>
<li><b>parameters</b> — fixed numbers: rate constants, affinities, inputs you want to scan.</li>
<li><b>reactions</b> — <code>label: left -> right ; rate law</code>. Use <code>0</code> on
either side for creation from nothing or removal. Stoichiometry goes in front:
<code>2 A -> B</code>. Reversible reactions are written as two lines.</li>
</ul>
<p>Rate laws are ordinary arithmetic over your species and parameters. Available functions:
exp, log, log10, log2, sqrt, abs, min, max, sin, cos, tan, tanh, floor, ceil, and the constants
pi and e. Both <code>^</code> and <code>**</code> work for powers. Anything else is rejected —
rate laws are evaluated in a namespace holding only your model's symbols and those functions,
with no builtins and no attribute access.</p>

<h3>Common rate laws</h3>
<table>
<tr><td>Mass action</td><td><code>k * A</code> &nbsp; or &nbsp; <code>k * A * B</code></td></tr>
<tr><td>Michaelis-Menten</td><td><code>Vmax * S / (Km + S)</code></td></tr>
<tr><td>Competitive inhibition</td><td><code>Vmax * S / (Km * (1 + I/Ki) + S)</code></td></tr>
<tr><td>Hill activation</td><td><code>Vmax * X^n / (K^n + X^n)</code></td></tr>
<tr><td>Hill repression</td><td><code>Vmax * K^n / (K^n + X^n)</code></td></tr>
<tr><td>Constant input</td><td><code>k</code></td></tr>
</table>

<h2>Boolean networks</h2>
<pre style='__CODE_STYLE__padding:10px;border-radius:6px'># rules
p53 = DNA_damage and not MDM2
MDM2 = p53

# initial
DNA_damage = 1
p53 = 0</pre>
<p>Use <code>and or not</code>, or <code>&amp;&amp; || !</code>, or <code>AND OR NOT</code>.
A node that only ever appears on the right-hand side is treated as a fixed input.
Synchronous updating moves every node at once and can detect cycles; asynchronous updating moves
one random node per step, which is closer to biology but will not find cycles the same way.</p>

<h2>SBML import</h2>
<p><b>Open SBML...</b> reads levels 2 and 3 and converts species, parameters, compartments,
reactions and kinetic laws into the text form above, so you can read and edit the model.
Local parameters are renamed <code>reaction_parameter</code> to keep them unique.</p>
<p><b>Not supported:</b> assignment, rate and algebraic rules; events; function definitions.
If a file uses these, the importer says what it skipped — the resulting model will be
incomplete, so check it before trusting the output. Models from the BioModels database often
use rules and will need editing.</p>

<h2>Dose-response and sensitivity</h2>
<p><b>Dose-response</b> re-runs the whole simulation at each value of one parameter and records
where a chosen species ends up. This is how you scan a ligand concentration, an inhibitor dose,
or a knock-down.</p>
<p><b>Sensitivity</b> raises each parameter by 10% in turn and reports the fractional change in
the readout. A value of +1 means the readout scales directly with that parameter; near 0 means
the model barely cares about it. It is a <i>local</i> measure around the current parameter set,
and it misses interactions between parameters.</p>

<h2>Honest limits</h2>
<ul>
<li>A model shows what follows from the numbers you typed. It is not evidence about the real
system until its parameters come from measurements and its predictions are tested against data
that was not used to build it.</li>
<li>These are deterministic ODEs: they assume many molecules and well-mixed compartments. For
small numbers of molecules (a few transcription factors in a nucleus) stochastic effects matter
and this solver will not show them.</li>
<li>No spatial dimension — everything is one well-stirred compartment.</li>
<li>Steady-state detection here just checks whether the last 5% of the run stopped changing.
A slow drift or a long-period oscillation can fool it.</li>
<li>If a stiff model fails with LSODA, try BDF or Radau before assuming the model is wrong.</li>
</ul>
"""
