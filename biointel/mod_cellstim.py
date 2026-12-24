"""MODULE 07 — Cell stimulation designer: plan a treatment experiment."""
from __future__ import annotations

import math

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDoubleSpinBox, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QListWidget, QMessageBox, QPushButton, QSpinBox, QSplitter,
    QTableWidget, QTableWidgetItem, QTabWidget, QTextBrowser, QVBoxLayout, QWidget,
)

from . import core_cells as cc
from . import core_data as cd
from . import core_stats as cs
from .widgets import JobMixin, safe_name
from .ui_tabs import ScrollTabWidget, ScrollSplitter


class CellStimPanel(QWidget, JobMixin):
    TITLE = "Cell Stimulation"

    def __init__(self, shell):
        super().__init__()
        self.shell = shell
        self.plan = None
        self._build()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        h = QLabel("Cell Stimulation Designer")
        h.setObjectName("h1")
        root.addWidget(h)
        sub = QLabel("Pick a cell model and a stimulus, and build a treatment plan: doses, "
                     "time points, controls, readouts and plate layout. A reference and "
                     "planning tool — it does not predict how your cells will respond.")
        sub.setObjectName("hint")
        sub.setWordWrap(True)
        root.addWidget(sub)
        self.tabs = ScrollTabWidget()
        self.tabs.addTab(self._reference_tab(), "Cell models && stimuli")
        self.tabs.addTab(self._design_tab(), "Build a treatment plan")
        self.tabs.addTab(self._notes_tab(), "What this is not")
        root.addWidget(self.tabs, 1)

    # ------------------------------------------------------------ reference
    def _reference_tab(self):
        w = QWidget()
        split = ScrollSplitter(Qt.Horizontal)
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 8, 0, 0)

        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 8, 0)
        ll.addWidget(QLabel("<b>Cell models</b>"))
        self.cell_list = QListWidget()
        for c in cc.CELL_MODELS:
            self.cell_list.addItem(f"{c.name}  —  {c.species}, {c.tissue}")
        self.cell_list.currentRowChanged.connect(self._show_cell)
        ll.addWidget(self.cell_list, 1)
        ll.addWidget(QLabel("<b>Stimuli</b>"))
        r = QHBoxLayout()
        r.addWidget(QLabel("Category"))
        self.cat_filter = QComboBox()
        self.cat_filter.addItem("All", None)
        for c in cc.STIMULUS_CATEGORIES:
            self.cat_filter.addItem(c, c)
        self.cat_filter.currentIndexChanged.connect(self._fill_stimuli)
        r.addWidget(self.cat_filter, 1)
        ll.addLayout(r)
        self.stim_list = QListWidget()
        self.stim_list.currentRowChanged.connect(self._show_stim)
        ll.addWidget(self.stim_list, 1)
        split.addWidget(left)

        self.ref_out = QTextBrowser()
        self.ref_out.setHtml("<p style='color:#8899aa'>Pick a cell model or a stimulus.</p>")
        split.addWidget(self.ref_out)
        split.setSizes([400, 900])
        split.setChildrenCollapsible(False)
        lay.addWidget(split, 1)
        self._fill_stimuli()
        return w

    def _fill_stimuli(self):
        cat = self.cat_filter.currentData()
        self._stim_shown = [s for s in cc.STIMULI if cat is None or s.category == cat]
        self.stim_list.clear()
        for s in self._stim_shown:
            self.stim_list.addItem(f"{s.name}  —  {s.target}")

    def _show_cell(self, row):
        if not (0 <= row < len(cc.CELL_MODELS)):
            return
        c = cc.CELL_MODELS[row]
        h = [_CSS, f"<h2>{c.name}</h2><table>",
             f"<tr><td><b>Species</b></td><td>{c.species}</td></tr>",
             f"<tr><td><b>Tissue of origin</b></td><td>{c.tissue}</td></tr></table>",
             f"<p>{c.description}</p>"]
        if c.notes:
            h.append(f"<p><b>Genotype and handling:</b> {c.notes}</p>")
        if c.receptors:
            h.append("<h3>Notable receptors</h3><p>" + ", ".join(c.receptors) + "</p>")
        if c.common_uses:
            h.append("<h3>Commonly used for</h3><ul>"
                     + "".join(f"<li>{u}</li>" for u in c.common_uses) + "</ul>")
        if c.cautions:
            h.append(f"<h3 style='color:#fbbf24'>Watch out for</h3><p>{c.cautions}</p>")
        h.append("<p class=hint>Authenticate your line by STR profiling and test for "
                 "mycoplasma. Misidentified and contaminated lines are behind a large share "
                 "of irreproducible cell biology, and neither problem is visible down the "
                 "microscope.</p>")
        self.ref_out.setHtml("".join(h))

    def _show_stim(self, row):
        if not (0 <= row < len(getattr(self, "_stim_shown", []))):
            return
        s = self._stim_shown[row]
        h = [_CSS, f"<h2>{s.name}</h2><table>",
             f"<tr><td><b>Category</b></td><td>{s.category}</td></tr>",
             f"<tr><td><b>Acts on</b></td><td>{s.target}</td></tr>",
             f"<tr><td><b>Pathway</b></td><td>{s.pathway}</td></tr>",
             f"<tr><td><b>Usual concentration</b></td><td>{s.typical_conc}</td></tr>",
             f"<tr><td><b>Usual timing</b></td><td>{s.typical_time}</td></tr></table>",
             "<h3>What to measure</h3><ul>"
             + "".join(f"<li>{r}</li>" for r in s.readouts) + "</ul>",
             f"<h3>Controls</h3><p>{s.controls}</p>"]
        if s.notes:
            h.append(f"<h3 style='color:#fbbf24'>Practical notes</h3><p>{s.notes}</p>")
        h.append("<p class=hint>These concentrations and times are common starting points "
                 "from the literature, not optima for your cells. Titrate in your own system "
                 "and run a time course before fixing on one condition.</p>")
        self.ref_out.setHtml("".join(h))

    # --------------------------------------------------------------- design
    def _design_tab(self):
        w = QWidget()
        split = ScrollSplitter(Qt.Horizontal)
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 8, 0, 0)

        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 8, 0)
        for label, attr, items in (("Cell model", "d_cell", [c.name for c in cc.CELL_MODELS]),
                                   ("Stimulus", "d_stim", [s.name for s in cc.STIMULI])):
            r = QHBoxLayout()
            r.addWidget(QLabel(label))
            combo = QComboBox()
            combo.addItems(items)
            combo.setMinimumWidth(200)
            setattr(self, attr, combo)
            r.addWidget(combo, 1)
            ll.addLayout(r)
        self.d_stim.currentIndexChanged.connect(self._prefill)

        r = QHBoxLayout()
        r.addWidget(QLabel("Doses: from"))
        self.dose_lo = QDoubleSpinBox()
        self.dose_lo.setRange(0.0001, 1e7)
        self.dose_lo.setDecimals(4)
        self.dose_lo.setValue(1.0)
        r.addWidget(self.dose_lo)
        r.addWidget(QLabel("to"))
        self.dose_hi = QDoubleSpinBox()
        self.dose_hi.setRange(0.0001, 1e7)
        self.dose_hi.setDecimals(4)
        self.dose_hi.setValue(1000.0)
        r.addWidget(self.dose_hi)
        self.dose_unit = QLineEdit("ng/mL")
        self.dose_unit.setMaximumWidth(70)
        r.addWidget(self.dose_unit)
        ll.addLayout(r)
        r = QHBoxLayout()
        r.addWidget(QLabel("Number of doses"))
        self.n_doses = QSpinBox()
        self.n_doses.setRange(1, 12)
        self.n_doses.setValue(5)
        r.addWidget(self.n_doses)
        self.log_doses = QCheckBox("log spacing")
        self.log_doses.setChecked(True)
        r.addWidget(self.log_doses)
        ll.addLayout(r)
        r = QHBoxLayout()
        r.addWidget(QLabel("Time points (comma separated)"))
        self.times = QLineEdit("0, 15 min, 1 h, 6 h, 24 h")
        r.addWidget(self.times, 1)
        ll.addLayout(r)
        r = QHBoxLayout()
        r.addWidget(QLabel("Biological replicates"))
        self.n_reps = QSpinBox()
        self.n_reps.setRange(1, 20)
        self.n_reps.setValue(3)
        r.addWidget(self.n_reps)
        r.addWidget(QLabel("Technical"))
        self.n_tech = QSpinBox()
        self.n_tech.setRange(1, 12)
        self.n_tech.setValue(3)
        r.addWidget(self.n_tech)
        ll.addLayout(r)
        r = QHBoxLayout()
        r.addWidget(QLabel("Plate format"))
        self.plate = QComboBox()
        self.plate.addItems(["96-well (96)", "48-well (48)", "24-well (24)",
                             "12-well (12)", "6-well (6)"])
        r.addWidget(self.plate, 1)
        ll.addLayout(r)
        r = QHBoxLayout()
        r.addWidget(QLabel("Primary readout pathway"))
        self.pathway = QComboBox()
        self.pathway.addItems(list(cc.PATHWAY_READOUTS))
        r.addWidget(self.pathway, 1)
        ll.addLayout(r)
        self.incl_vehicle = QCheckBox("Include vehicle control")
        self.incl_vehicle.setChecked(True)
        ll.addWidget(self.incl_vehicle)
        self.incl_positive = QCheckBox("Include a positive control")
        self.incl_positive.setChecked(True)
        ll.addWidget(self.incl_positive)
        self.incl_inhibitor = QCheckBox("Include a pathway inhibitor arm")
        ll.addWidget(self.incl_inhibitor)

        b = QPushButton("Build the plan")
        b.setObjectName("primary")
        b.setMinimumHeight(36)
        b.clicked.connect(self.build_plan)
        ll.addWidget(b)
        r = QHBoxLayout()
        b = QPushButton("Export plan (CSV)")
        b.clicked.connect(self.export_plan)
        r.addWidget(b)
        b = QPushButton("Sample size →")
        b.setToolTip("Open the Experimental Design module to justify the replicate number")
        b.clicked.connect(self.to_design)
        r.addWidget(b)
        b = QPushButton("Watch a generic time course →")
        b.setToolTip(
            "Open the Simulation page with a generic stimulus-to-mRNA model "
            "over your time points, and watch it integrate.\n"
            "The model is NOT specific to this cell or this stimulus: there "
            "are no fitted parameters here for either.")
        b.clicked.connect(self.to_simulation)
        r.addWidget(b)
        ll.addLayout(r)
        ll.addStretch(1)
        split.addWidget(left)

        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(8, 0, 0, 0)
        self.plan_out = QTextBrowser()
        rl.addWidget(self.plan_out, 2)
        self.plan_table = QTableWidget(0, 6)
        self.plan_table.setHorizontalHeaderLabels(
            ["Condition", "Dose", "Time", "Bio reps", "Tech reps", "Wells"])
        self.plan_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.plan_table.verticalHeader().hide()
        self.plan_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        rl.addWidget(self.plan_table, 2)
        split.addWidget(right)
        split.setSizes([440, 860])
        split.setChildrenCollapsible(False)
        lay.addWidget(split, 1)
        self._prefill()
        return w

    def _prefill(self):
        s = cc.find_stimulus(self.d_stim.currentText())
        if not s:
            return
        import re
        nums = re.findall(r"[\d.]+", s.typical_conc)
        if len(nums) >= 2:
            try:
                self.dose_lo.setValue(float(nums[0]))
                self.dose_hi.setValue(float(nums[1]))
            except ValueError:
                pass
        unit = re.search(r"(ng/mL|µg/mL|ug/mL|nM|µM|uM|mM|%)", s.typical_conc)
        if unit:
            self.dose_unit.setText(unit.group(1))
        for name in cc.PATHWAY_READOUTS:
            if name.split("/")[0].strip().lower() in s.pathway.lower():
                self.pathway.setCurrentText(name)
                break

    def build_plan(self):
        cell = cc.find_cell(self.d_cell.currentText())
        stim = cc.find_stimulus(self.d_stim.currentText())
        if not cell or not stim:
            return
        doses = cc.dose_series(self.dose_lo.value(), self.dose_hi.value(),
                               self.n_doses.value(), self.log_doses.isChecked())
        times = [t.strip() for t in self.times.text().split(",") if t.strip()] or ["endpoint"]
        unit = self.dose_unit.text() or "units"
        reps, tech = self.n_reps.value(), self.n_tech.value()
        plate_n = int(self.plate.currentText().split("(")[1].rstrip(")"))

        rows = []
        if self.incl_vehicle.isChecked():
            rows.append({"condition": "Vehicle control", "dose": "0", "time": "all"})
        for d in doses:
            for t in times:
                if t in ("0", "0 h", "0h"):
                    continue
                rows.append({"condition": f"{stim.name}", "dose": f"{d:,.4g} {unit}",
                             "time": t})
        if self.incl_positive.isChecked():
            pos = ("PMA (phorbol ester)" if "NF-κB" in self.pathway.currentText()
                   or "MAPK" in self.pathway.currentText()
                   else "Forskolin" if "cAMP" in self.pathway.currentText()
                   else "a known pathway activator")
            rows.append({"condition": f"Positive control ({pos})", "dose": "see reference",
                         "time": "matched"})
        if self.incl_inhibitor.isChecked():
            rows.append({"condition": f"{stim.name} + pathway inhibitor",
                         "dose": f"{doses[-1]:,.4g} {unit}", "time": "peak time point"})
            rows.append({"condition": "Inhibitor alone", "dose": "—", "time": "matched"})

        for r in rows:
            r["bio"] = reps
            r["tech"] = tech
            r["wells"] = reps * tech
        total_wells = sum(r["wells"] for r in rows)
        plates = math.ceil(total_wells / plate_n)
        self.plan = {"cell": cell, "stimulus": stim, "rows": rows, "doses": doses,
                     "times": times, "unit": unit, "total_wells": total_wells,
                     "plates": plates, "plate_n": plate_n,
                     "pathway": self.pathway.currentText()}

        self.plan_table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            for c, v in enumerate([r["condition"], r["dose"], r["time"], str(r["bio"]),
                                   str(r["tech"]), str(r["wells"])]):
                self.plan_table.setItem(i, c, QTableWidgetItem(v))
        self.plan_table.resizeColumnsToContents()
        self.plan_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)

        readouts = cc.suggest_readouts(self.pathway.currentText())
        n_for_d1 = math.ceil(cs.sample_size_ttest(1.0, 0.8, 0.05))
        h = [_CSS, f"<h2>{stim.name} on {cell.name}</h2><table>",
             f"<tr><td><b>Target</b></td><td>{stim.target}</td></tr>",
             f"<tr><td><b>Pathway</b></td><td>{stim.pathway}</td></tr>",
             f"<tr><td><b>Conditions</b></td><td>{len(rows)}</td></tr>",
             f"<tr><td><b>Total wells</b></td><td>{total_wells} "
             f"({plates} × {self.plate.currentText()})</td></tr>",
             "<tr><td><b>Doses</b></td><td>"
             + ", ".join(f"{d:,.4g}" for d in doses) + f" {unit}</td></tr>",
             f"<tr><td><b>Time points</b></td><td>{', '.join(times)}</td></tr></table>"]
        h.append(f"<h3>Suggested readouts for {self.pathway.currentText()}</h3><ul>"
                 + "".join(f"<li>{r}</li>" for r in readouts) + "</ul>")
        h.append(f"<h3>Controls</h3><p>{stim.controls}</p>")
        h.append("<h3>Before you start</h3><ul>"
                 f"<li><b>Replicates:</b> {reps} biological, {tech} technical. Your n is the "
                 f"number of <i>biological</i> replicates ({reps}), not wells. Three wells "
                 "from one flask on one day is n = 1.</li>"
                 f"<li><b>Power:</b> to detect a large effect (Cohen's d = 1.0) at 80% power "
                 f"you need about {n_for_d1} per group. With n = {reps} you can only detect "
                 "very large effects — which is normal for a pilot, but say so.</li>"
                 "<li><b>Randomise</b> the position of conditions on the plate, and avoid the "
                 "outer wells for anything quantitative — they evaporate faster.</li>"
                 "<li><b>Blind</b> the analysis where the readout involves judgement.</li>"
                 f"<li><b>Vehicle:</b> keep the final solvent concentration identical in every "
                 "well, including controls. Above 0.1% DMSO many cells respond to the solvent "
                 "alone.</li>"
                 "<li><b>Seeding density</b> changes almost every signalling response. Fix it "
                 "and record it.</li>"
                 "<li><b>Serum:</b> for growth-factor and insulin work, serum-starve first or "
                 "the pathway is already on.</li></ul>")
        if cell.cautions:
            h.append(f"<h3 style='color:#fbbf24'>Specific to {cell.name}</h3>"
                     f"<p>{cell.cautions}</p>")
        if stim.notes:
            h.append(f"<h3 style='color:#fbbf24'>Specific to {stim.name}</h3>"
                     f"<p>{stim.notes}</p>")
        # The metadata and analysis lists came from the Research Hub's own
        # "Experiment design" tab, which planned the same experiment from the
        # same inputs. They are folded in here, from the same function, so
        # there is one plan rather than two.
        try:
            from .core_advanced_suite import build_experiment_blueprint
            blueprint = build_experiment_blueprint(
                cell.name, stim.name,
                ", ".join(f"{d:,.4g} {unit}" for d in doses),
                times[-1] if times else "",
                readouts, [c.strip() for c in str(stim.controls).split(",")
                           if c.strip()],
                reps, times)
        except Exception:
            blueprint = {}
        if blueprint.get("recommended_metadata"):
            h.append("<h3>Record for every well</h3><ul>"
                     + "".join(f"<li>{m}</li>"
                               for m in blueprint["recommended_metadata"])
                     + "</ul>")
        if blueprint.get("analysis_plan"):
            h.append("<h3>Decide the analysis now, not after</h3><ul>"
                     + "".join(f"<li>{m}</li>"
                               for m in blueprint["analysis_plan"])
                     + "</ul>")
        h.append("<p class=hint>This is a plan, not a prediction. Nothing here tells you what "
                 "your cells will do — that is what the experiment is for.</p>")
        self.plan_out.setHtml("".join(h))

        if self.shell.project:
            self.shell.project.log_analysis(
                "Cell Stimulation", f"Plan: {stim.name} on {cell.name}",
                subject=f"{cell.name} + {stim.name}",
                params={"doses": [f"{d:.4g} {unit}" for d in doses], "times": times,
                        "bio_replicates": reps, "technical_replicates": tech,
                        "pathway": self.pathway.currentText()},
                result={"n_conditions": len(rows), "total_wells": total_wells,
                        "plates": plates},
                provenance="curated reference values; plan generated locally")
            self.shell.refresh_history()
        self.shell.set_status(f"{len(rows)} conditions, {total_wells} wells, {plates} plate(s)")

    def export_plan(self):
        if not self.plan:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Build a plan first.")
            return
        p = self.plan
        path = self.shell.ask_save(
            f"{safe_name(p['cell'].name)}_{safe_name(p['stimulus'].name)}_plan.csv",
            "CSV (*.csv)")
        if not path:
            return
        rows = [[r["condition"], r["dose"], r["time"], r["bio"], r["tech"], r["wells"]]
                for r in p["rows"]]
        rows.append([])
        rows.append(["Cell model", p["cell"].name, p["cell"].species, p["cell"].tissue, "", ""])
        rows.append(["Stimulus", p["stimulus"].name, p["stimulus"].target,
                     p["stimulus"].pathway, "", ""])
        rows.append(["Readout pathway", p["pathway"], "", "", "", ""])
        rows.append(["Suggested readouts", "; ".join(cc.suggest_readouts(p["pathway"])),
                     "", "", "", ""])
        rows.append(["Controls", p["stimulus"].controls, "", "", "", ""])
        rows.append(["Total wells", p["total_wells"],
                     f"{p['plates']} plates of {p['plate_n']}", "", "", ""])
        text = cd.rows_to_csv(["Condition", "Dose", "Time", "Biological_reps",
                               "Technical_reps", "Wells"], rows)
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        self.shell.saved(path, "treatment plan")



    def _chosen_cell_name(self) -> str:
        item = self.cell_list.currentItem() if hasattr(self, "cell_list") else None
        return item.text() if item is not None else "this cell"

    def to_simulation(self):
        """Hand the time points to the Simulation page and run them live.

        What this does not do is build a model of the chosen cell and
        stimulus. No fitted parameters for either exist in this application,
        and inventing some would make a plausible curve that means nothing.
        What goes across is a generic model, labelled as such, over the time
        points that were planned.
        """
        panel = getattr(self.shell, "sim_panel", None)
        if panel is None:
            return
        from . import core_sim
        name = "Illustrative stimulus to cytokine mRNA (uncalibrated)"
        preset = core_sim.PRESETS.get(name)
        if preset is not None and hasattr(panel, "model_text"):
            panel.model_text.setPlainText(preset["text"])
        times = [t.strip() for t in self.times.text().split(",") if t.strip()]
        longest = 0.0
        for item in times:
            digits = "".join(c for c in item if c.isdigit() or c == ".")
            try:
                longest = max(longest, float(digits))
            except ValueError:
                continue
        if longest > 0 and hasattr(panel, "t_end"):
            panel.t_end.setValue(longest)
        if hasattr(panel, "tabs"):
            panel.tabs.setCurrentIndex(0)
        if hasattr(panel, "live_note"):
            panel.live_note.setText(
                "Generic model, not fitted to "
                f"{self._chosen_cell_name()} or to the chosen stimulus. "
                "Press Run to watch it integrate.")
        from .shell import PAGE_INDEX
        index = PAGE_INDEX.get("Simulation")
        if index is not None:
            self.shell.go(index)

    def to_design(self):
        from .shell import PAGE_DESIGN
        self.shell.go(PAGE_DESIGN)
        self.shell.set_status("Use the Sample size tab to justify your replicate number")

    def _notes_tab(self):
        t = QTextBrowser()
        t.setHtml(_NOTES)
        return t


_CSS = ("<style>td,th{padding:3px 9px;vertical-align:top;text-align:left} h2{margin:6px 0 4px 0} "
        "h3{margin:11px 0 4px 0;font-size:14px} .hint{color:#8fa8ba;font-size:11px} "
        "p.hint{color:#8fa8ba;font-size:11px} li{margin:3px 0} a{color:#22d3ee}</style>")

_NOTES = _CSS + """
<h1>What this module is, and what it is not</h1>

<h2>What it is</h2>
<p>A reference table and a planning aid. It holds curated information about 15 commonly used
cell models and 18 common stimuli: what each one acts on, which pathway it engages, the
concentration and timing ranges people normally start from, what to measure, which controls are
needed, and the practical traps specific to each. From that it builds a condition list, counts
your wells and plates, and writes out the design considerations you should have thought about.</p>

<h2>What it is not</h2>
<p><b>It does not predict the response.</b> Section 7 of the specification asks for a system
that investigates receptor activation, gene expression, phosphorylation, cytokine secretion,
apoptosis and proliferation after a stimulus. Predicting those outcomes for an arbitrary
cell-and-stimulus pair is the same open problem as the virtual cell in section 8, and it is not
solved. A tool that produced numbers for "IL-6 secretion after 6 h of LPS in your cells" would
be making them up.</p>
<p>So this module stops at the design stage, which is the part that can be done honestly and is
genuinely useful. The experiment produces the data; the Transcriptomics, Lab Assays, Imaging and
Flow Cytometry modules then analyse it.</p>

<h2>About the numbers in the reference</h2>
<p>Concentrations and times are typical starting points drawn from common laboratory practice.
They are not optima and they are not a substitute for a titration in your own system. Effective
dose depends on cell line, passage, density, serum batch, medium and the supplier's lot. Treat
every value here as "try around this", and always run a dose-response and a time course before
settling on one condition.</p>

<h2>The things that actually ruin stimulation experiments</h2>
<ol>
<li><b>Confusing technical and biological replicates.</b> Three wells from one flask is n = 1.
Three independent passages on three days is n = 3. This single error invalidates more
cell-signalling statistics than anything else.</li>
<li><b>Missing the time window.</b> Phospho-signals peak in minutes and are gone. IκBα is
degraded by 10 minutes and back by 60. Sampling at one late time point and seeing nothing is not
evidence of no response.</li>
<li><b>No vehicle control, or mismatched solvent.</b> DMSO above about 0.1% has effects of its
own. Every well must see the same final solvent concentration.</li>
<li><b>Serum.</b> It contains growth factors, TGF-β and steroids. Growth-factor and hormone
experiments need serum starvation or charcoal-stripped serum, or the pathway is already on
before you add anything.</li>
<li><b>Density.</b> Confluence changes signalling, and a plate seeded unevenly produces a dose
response that is really a density response.</li>
<li><b>Edge wells.</b> They evaporate faster. Fill them with PBS and do not use them for data.</li>
<li><b>Unauthenticated or mycoplasma-positive cells.</b> Neither is visible down the microscope,
and both change responses completely.</li>
<li><b>One stimulus, one concentration, one time, one experiment.</b> Nothing from that is
interpretable.</li>
</ol>

<h2>Where the plan goes next</h2>
<p>Use the <b>Experimental Design</b> module to justify your replicate number with a power
calculation before you start. After the experiment, bring the data back into
<b>Transcriptomics</b> (qPCR ΔΔCt or RNA-seq), <b>Lab Assays</b> (ELISA, Western), <b>Flow
Cytometry</b> or <b>Imaging</b>, and then <b>Pathways</b> to see what the changed genes have in
common. Everything is recorded in the project history with its parameters.</p>
"""
