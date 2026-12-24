"""MODULE 05 — Molecular dynamics: structure preparation, minimisation, short MD."""
from __future__ import annotations

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QGroupBox, QHBoxLayout, QLabel,
    QMessageBox, QPushButton, QSpinBox, QSplitter, QTabWidget, QTextBrowser,
    QVBoxLayout, QWidget,
)

from . import core_data as cd
from . import core_md as md
from . import core_struct as cs
from .widgets import JobMixin, Plot, ProgressRelay, safe_name
from .ui_tabs import ScrollTabWidget, ScrollSplitter


class MdPanel(QWidget, JobMixin):
    TITLE = "Dynamics"

    def __init__(self, shell):
        super().__init__()
        self.shell = shell
        self.pdb_text = ""
        self.name = ""
        self.prep = None
        self.result = None
        self._build()

    def _build(self):
        self._progress = ProgressRelay(self)
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        h = QLabel("Molecular Dynamics")
        h.setObjectName("h1")
        root.addWidget(h)
        sub = QLabel("Clean a structure, minimise its energy, and run short dynamics with "
                     "OpenMM. Minimisation takes a minute and is genuinely useful; dynamics on "
                     "a CPU runs at about 1 picosecond per minute, so read the limits tab "
                     "before drawing conclusions.")
        sub.setObjectName("hint")
        sub.setWordWrap(True)
        root.addWidget(sub)
        if not md.have_openmm():
            warn = QLabel("OpenMM and PDBFixer are not installed, so this module cannot run. "
                          "Install them with:  conda install -c conda-forge openmm pdbfixer")
            warn.setWordWrap(True)
            warn.setStyleSheet("background:#4a2d10; color:#ffcf8a; border:1px solid #7a4a16;"
                               "border-radius:6px; padding:8px;")
            root.addWidget(warn)
        split = ScrollSplitter(Qt.Horizontal)
        split.addWidget(self._controls())
        self.tabs = ScrollTabWidget()
        self.tabs.addTab(self._prep_tab(), "Preparation")
        self.tabs.addTab(self._energy_tab(), "Energy && temperature")
        self.tabs.addTab(self._traj_tab(), "RMSD, RMSF && Rg")
        self.tabs.addTab(self._limits_tab(), "What this can tell you")
        split.addWidget(self.tabs)
        split.setSizes([340, 960])
        split.setChildrenCollapsible(False)
        root.addWidget(split, 1)

    def _controls(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 8, 8, 0)
        r = QHBoxLayout()
        b = QPushButton("Open PDB...")
        b.clicked.connect(self.open_pdb)
        r.addWidget(b)
        b = QPushButton("From Structure module")
        b.clicked.connect(self.from_structure)
        r.addWidget(b)
        lay.addLayout(r)
        self.info = QLabel("No structure loaded.")
        self.info.setObjectName("hint")
        self.info.setWordWrap(True)
        lay.addWidget(self.info)

        box = QGroupBox("1. Prepare")
        bl = QVBoxLayout(box)
        r = QHBoxLayout()
        r.addWidget(QLabel("pH"))
        self.ph = QDoubleSpinBox()
        self.ph.setRange(0, 14)
        self.ph.setValue(7.0)
        self.ph.setSingleStep(0.5)
        r.addWidget(self.ph, 1)
        bl.addLayout(r)
        self.keep_water = QCheckBox("Keep crystallographic water")
        bl.addWidget(self.keep_water)
        self.build_missing = QCheckBox("Build missing residues (invents coordinates)")
        bl.addWidget(self.build_missing)
        self.btn_prep = QPushButton("Prepare structure")
        self.btn_prep.clicked.connect(self.prepare)
        bl.addWidget(self.btn_prep)
        lay.addWidget(box)

        box = QGroupBox("2. Minimise and simulate")
        bl = QVBoxLayout(box)
        r = QHBoxLayout()
        r.addWidget(QLabel("Force field"))
        self.ff = QComboBox()
        self.ff.addItems(list(md.FORCE_FIELDS))
        self.ff.setCurrentText("AMBER14 + implicit solvent (OBC2)")
        r.addWidget(self.ff, 1)
        bl.addLayout(r)
        r = QHBoxLayout()
        r.addWidget(QLabel("Minimisation steps"))
        self.min_steps = QSpinBox()
        self.min_steps.setRange(10, 100000)
        self.min_steps.setValue(1000)
        r.addWidget(self.min_steps, 1)
        bl.addLayout(r)
        r = QHBoxLayout()
        r.addWidget(QLabel("MD steps (0 = minimise only)"))
        self.md_steps = QSpinBox()
        self.md_steps.setRange(0, 5000000)
        self.md_steps.setSingleStep(500)
        self.md_steps.setValue(0)
        self.md_steps.valueChanged.connect(self._update_estimate)
        r.addWidget(self.md_steps, 1)
        bl.addLayout(r)
        r = QHBoxLayout()
        r.addWidget(QLabel("Timestep (fs)"))
        self.timestep = QDoubleSpinBox()
        self.timestep.setRange(0.5, 4.0)
        self.timestep.setValue(2.0)
        self.timestep.setSingleStep(0.5)
        self.timestep.valueChanged.connect(self._update_estimate)
        r.addWidget(self.timestep)
        r.addWidget(QLabel("K"))
        self.temperature = QDoubleSpinBox()
        self.temperature.setRange(1, 1000)
        self.temperature.setValue(300)
        r.addWidget(self.temperature)
        bl.addLayout(r)
        r = QHBoxLayout()
        r.addWidget(QLabel("Record every"))
        self.report_every = QSpinBox()
        self.report_every.setRange(10, 100000)
        self.report_every.setValue(250)
        r.addWidget(self.report_every, 1)
        bl.addLayout(r)
        self.constrain_h = QCheckBox("Constrain bonds to hydrogen (allows a 2 fs step)")
        self.constrain_h.setChecked(True)
        bl.addWidget(self.constrain_h)
        self.estimate = QLabel("")
        self.estimate.setObjectName("hint")
        self.estimate.setWordWrap(True)
        bl.addWidget(self.estimate)
        self.btn_run = QPushButton("Run")
        self.btn_run.setObjectName("primary")
        self.btn_run.setMinimumHeight(36)
        self.btn_run.clicked.connect(self.run)
        bl.addWidget(self.btn_run)
        lay.addWidget(box)

        r = QHBoxLayout()
        b = QPushButton("Save minimised PDB")
        b.clicked.connect(lambda: self.save_pdb("minimised"))
        r.addWidget(b)
        b = QPushButton("Save final PDB")
        b.clicked.connect(lambda: self.save_pdb("final"))
        r.addWidget(b)
        lay.addLayout(r)
        b = QPushButton("Send minimised structure to Structure module")
        b.clicked.connect(self.to_structure)
        lay.addWidget(b)
        lay.addStretch(1)
        return w

    def _prep_tab(self):
        self.prep_out = QTextBrowser()
        self.prep_out.setHtml("<p style='color:#8899aa'>Load a PDB and press "
                              "<b>Prepare structure</b>.</p>")
        return self.prep_out

    def _energy_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        self.energy_plot = Plot(height=3.0)
        lay.addWidget(self.energy_plot, 1)
        self.temp_plot = Plot(height=2.4)
        lay.addWidget(self.temp_plot, 1)
        self.energy_out = QTextBrowser()
        self.energy_out.setMaximumHeight(170)
        lay.addWidget(self.energy_out)
        r = QHBoxLayout()
        b = QPushButton("Save energy plot")
        b.clicked.connect(lambda: self._save(self.energy_plot, "energy"))
        r.addWidget(b)
        b = QPushButton("Export trajectory data (CSV)")
        b.clicked.connect(self.export_csv)
        r.addWidget(b)
        r.addStretch(1)
        lay.addLayout(r)
        return w

    def _traj_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        self.rmsd_plot = Plot(height=2.6)
        lay.addWidget(self.rmsd_plot, 1)
        self.rmsf_plot = Plot(height=2.6)
        lay.addWidget(self.rmsf_plot, 1)
        r = QHBoxLayout()
        b = QPushButton("Save RMSD plot")
        b.clicked.connect(lambda: self._save(self.rmsd_plot, "rmsd"))
        r.addWidget(b)
        b = QPushButton("Save RMSF plot")
        b.clicked.connect(lambda: self._save(self.rmsf_plot, "rmsf"))
        r.addWidget(b)
        r.addStretch(1)
        lay.addLayout(r)
        return w

    def _limits_tab(self):
        t = QTextBrowser()
        t.setHtml(_LIMITS)
        return t

    # ------------------------------------------------------------- loading
    def open_pdb(self, path=None):
        if not isinstance(path, (str, list, tuple)):
            path, _ = QFileDialog.getOpenFileName(self, "Open structure", "",
                                                  "PDB (*.pdb *.ent);;All files (*)")
        else:
            path = path
        if not path:
            return
        with open(path, encoding="utf-8", errors="replace") as fh:
            self.pdb_text = fh.read()
        import os
        self.name = os.path.basename(path)
        self._loaded()

    def from_structure(self):
        st = getattr(self.shell.struct_panel, "st", None)
        if st is None:
            QMessageBox.information(self, "BIOINTELLIGENCE",
                                    "Load or predict a structure in the Structure module first.")
            return
        self.pdb_text, self.name = st.pdb_text, st.title
        self._loaded()

    def load_pdb(self, pdb_text: str, name: str):
        self.pdb_text, self.name = pdb_text, name
        self._loaded()

    def _loaded(self):
        self.prep = self.result = None
        try:
            n_res = len(cs.parse_pdb(self.pdb_text).residues)
        except Exception:
            n_res = 0
        n_atoms = sum(1 for l in self.pdb_text.splitlines()
                      if l.startswith(("ATOM", "HETATM")))
        self.info.setText(f"<b>{self.name}</b><br>{n_res} residues, {n_atoms} atoms "
                          "(before hydrogens are added)")
        self._update_estimate()
        self.shell.set_status(f"Loaded {self.name} — press 'Prepare structure'")

    def _update_estimate(self):
        n = self.prep.n_atoms if self.prep else max(200, sum(
            1 for l in self.pdb_text.splitlines() if l.startswith("ATOM")) * 2)
        steps = self.md_steps.value()
        if steps == 0:
            self.estimate.setText("Minimisation only — roughly 1 to 3 minutes for a small "
                                  "protein.")
            return
        ps = steps * self.timestep.value() * 0.001
        mins = md.estimate_minutes(n, steps, self.timestep.value())
        self.estimate.setText(
            f"<b>{ps:.1f} ps</b> of dynamics ≈ <b>{mins:.0f} minutes</b> on this CPU "
            f"(~{md.estimate_speed(n):.1f} ps/min at {n:,} atoms). "
            + ("That is long enough to relax the structure, not to see a conformational "
               "change." if ps < 500 else
               "This will take hours. Consider a GPU machine or a shorter run."))

    # ------------------------------------------------------------ prepare
    def prepare(self):
        if not self.pdb_text:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Load a PDB first.")
            return
        self.run_job(md.prepare_structure,
                     (self.pdb_text, self.ph.value(), self.keep_water.isChecked(),
                      self.build_missing.isChecked()),
                     self._prepared, "Preparing structure...", (self.btn_prep, self.btn_run))

    def _prepared(self, prep):
        self.prep = prep
        h = [_CSS, f"<h2>{self.name} — prepared</h2><table>",
             f"<tr><td><b>Atoms</b></td><td>{prep.n_atoms:,}</td></tr>",
             f"<tr><td><b>Residues</b></td><td>{prep.n_residues}</td></tr>",
             f"<tr><td><b>Chains</b></td><td>{prep.n_chains}</td></tr>",
             f"<tr><td><b>Hydrogens added</b></td><td>{prep.added_hydrogens:,}</td></tr>",
             "</table><h3>What was changed</h3><ul>"]
        h += [f"<li>{n}</li>" for n in prep.notes]
        h.append("</ul>")
        if prep.replaced_residues:
            h.append("<p class=hint>Non-standard residues were replaced because force fields "
                     "have no parameters for them. Selenomethionine from a MAD-phased "
                     "structure is the usual case and replacing it with methionine is "
                     "standard practice.</p>")
        h.append("<p class=hint>Ligands, metals and cofactors were removed. They need their own "
                 "parameters, which this module does not generate — if your question depends "
                 "on a bound ligand, this is the wrong tool for it.</p>")
        self.prep_out.setHtml("".join(h))
        self._update_estimate()
        self.tabs.setCurrentIndex(0)
        self.shell.set_status(f"Prepared: {prep.n_atoms:,} atoms, {prep.n_residues} residues")

    # ---------------------------------------------------------------- run
    def run(self):
        if not self.prep:
            QMessageBox.information(self, "BIOINTELLIGENCE",
                                    "Press 'Prepare structure' first — force fields reject "
                                    "raw PDB files.")
            return
        steps = self.md_steps.value()
        if steps > 0:
            mins = md.estimate_minutes(self.prep.n_atoms, steps, self.timestep.value())
            if mins > 10:
                ok = QMessageBox.question(
                    self, "This will take a while",
                    f"Estimated run time: about {mins:.0f} minutes on this CPU.\n\n"
                    "The window stays usable while it runs. Continue?")
                if ok != QMessageBox.Yes:
                    return
        self.run_job(md.run_md,
                     (self.prep.pdb_text, self.ff.currentText(), self.min_steps.value(),
                      steps, self.timestep.value(), self.temperature.value(), 1.0,
                      self.report_every.value(), self.constrain_h.isChecked(),
                      self._progress.callback),
                     self._ran, "Running...", (self.btn_run, self.btn_prep))

    def _ran(self, res):
        self.result = res
        self._draw(res)
        if self.shell.project:
            self.shell.project.log_analysis(
                "Dynamics", f"{'MD' if res.steps_run else 'Minimisation'}: {self.name}",
                subject=self.name,
                params={"force_field": res.force_field, "steps": res.steps_run,
                        "timestep_fs": self.timestep.value(),
                        "temperature_K": self.temperature.value()},
                result={"initial_energy": res.initial_energy,
                        "minimised_energy": res.minimised_energy,
                        "final_rmsd_nm": res.rmsd[-1] if res.rmsd else None},
                provenance=f"OpenMM {res.force_field} on the {res.platform} platform")
            self.shell.refresh_history()
        self.shell.set_status(
            f"Energy {res.initial_energy:,.0f} → {res.minimised_energy:,.0f} kJ/mol"
            + (f", {res.times[-1]:.1f} ps of dynamics" if res.times else ""))

    def _draw(self, res):
        ax = self.energy_plot.fresh()
        if res.times:
            ax.plot(res.times, res.potential, color="#22d3ee", lw=1.3, label="potential")
            ax.plot(res.times, [p + k for p, k in zip(res.potential, res.kinetic)],
                    color="#818cf8", lw=1.0, label="total")
            ax.set_xlabel("Time (ps)")
            ax.legend(fontsize=7)
        else:
            vals = [res.initial_energy, res.minimised_energy]
            bars = ax.bar(["before", "after"], vals, width=0.4,
                          color=["#fb7185", "#34d399"])
            ax.set_xlim(-0.6, 1.6)
            for b, v in zip(bars, vals):
                ax.annotate(f"{v:,.0f}", (b.get_x() + b.get_width() / 2, v),
                            textcoords="offset points", xytext=(0, -12 if v < 0 else 4),
                            ha="center", fontsize=8, color="#cbd5e1")
            ax.margins(y=0.12)
            ax.axhline(0, color="#8fa8ba", lw=0.8)
        ax.set_ylabel("Energy (kJ/mol)")
        ax.set_title("Potential energy")
        ax.grid(alpha=0.3)
        self.energy_plot.draw_idle()

        ax = self.temp_plot.fresh()
        if res.temperature:
            ax.plot(res.times, res.temperature, color="#fbbf24", lw=1.2)
            ax.axhline(self.temperature.value(), color="#8fa8ba", ls="--", lw=0.9,
                       label=f"target {self.temperature.value():g} K")
            ax.legend(fontsize=7)
            ax.set_xlabel("Time (ps)")
            ax.set_ylabel("Temperature (K)")
            ax.set_title("Temperature")
            ax.grid(alpha=0.3)
        else:
            self.temp_plot.placeholder("Temperature applies to a dynamics run")
        self.temp_plot.draw_idle()

        ax = self.rmsd_plot.fresh()
        if res.rmsd:
            ax.plot(res.times, [r * 10 for r in res.rmsd], color="#22d3ee", lw=1.4)
            ax.set_xlabel("Time (ps)")
            ax.set_ylabel("RMSD (Å)")
            ax.set_title("Backbone RMSD from the minimised structure")
            ax.grid(alpha=0.3)
            ax2 = ax.twinx()
            ax2.plot(res.times, [r * 10 for r in res.radius_gyration], color="#fbbf24",
                     lw=1.0, ls="--")
            ax2.set_ylabel("Radius of gyration (Å)", color="#fbbf24")
            ax2.tick_params(axis="y", colors="#fbbf24")
        else:
            self.rmsd_plot.placeholder("RMSD needs a dynamics run (set MD steps above 0)")
        self.rmsd_plot.draw_idle()

        ax = self.rmsf_plot.fresh()
        if res.rmsf:
            ax.plot(res.residue_ids, [r * 10 for r in res.rmsf], color="#818cf8", lw=1.2)
            ax.fill_between(res.residue_ids, [r * 10 for r in res.rmsf], color="#818cf8",
                            alpha=0.2)
            top = sorted(zip(res.rmsf, res.residue_ids), reverse=True)[:5]
            for v, rid in top:
                ax.annotate(str(rid), (rid, v * 10), fontsize=6,
                            xytext=(0, 4), textcoords="offset points", ha="center")
            ax.set_xlabel("Residue")
            ax.set_ylabel("RMSF (Å)")
            ax.set_title("Per-residue fluctuation — the most mobile residues are labelled")
            ax.grid(alpha=0.3)
        else:
            self.rmsf_plot.placeholder("RMSF needs a dynamics run")
        self.rmsf_plot.draw_idle()

        drop = res.initial_energy - res.minimised_energy
        h = [_CSS, "<h2>Result</h2><table>",
             f"<tr><td><b>Force field</b></td><td>{res.force_field}</td></tr>",
             f"<tr><td><b>Platform</b></td><td>{res.platform}</td></tr>",
             f"<tr><td><b>Atoms</b></td><td>{res.n_atoms:,}</td></tr>",
             f"<tr><td><b>Energy before minimisation</b></td>"
             f"<td>{res.initial_energy:,.1f} kJ/mol</td></tr>",
             f"<tr><td><b>Energy after minimisation</b></td>"
             f"<td>{res.minimised_energy:,.1f} kJ/mol "
             f"(down {drop:,.1f})</td></tr>"]
        if res.times:
            h.append(f"<tr><td><b>Simulated</b></td><td>{res.times[-1]:.2f} ps "
                     f"({res.steps_run:,} steps)</td></tr>")
            h.append(f"<tr><td><b>Final RMSD</b></td>"
                     f"<td>{res.rmsd[-1] * 10:.2f} Å from the minimised structure</td></tr>")
            h.append(f"<tr><td><b>Mean temperature</b></td>"
                     f"<td>{np.mean(res.temperature):.1f} K</td></tr>")
        h.append(f"<tr><td><b>Wall time</b></td>"
                 f"<td>{res.wall_seconds / 60:.1f} minutes</td></tr></table>")
        h.append("<h3>Read this before interpreting the run</h3><ul>")
        h += [f"<li>{n}</li>" for n in res.notes]
        h.append("</ul>")
        self.energy_out.setHtml("".join(h))

    # ------------------------------------------------------------- export
    def save_pdb(self, which):
        if not self.result:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Run a minimisation first.")
            return
        text = self.result.minimised_pdb if which == "minimised" else self.result.final_pdb
        path = self.shell.ask_save(f"{safe_name(self.name)}_{which}.pdb", "PDB (*.pdb)")
        if path:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)
            self.shell.saved(path, f"{which} structure")

    def to_structure(self):
        if not self.result:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Run a minimisation first.")
            return
        st = cs.parse_pdb(self.result.minimised_pdb, title=f"{self.name} (minimised)")
        st.source = "OpenMM minimisation"
        st.is_prediction = False
        st.meta = {"Force field": self.result.force_field,
                   "Energy": f"{self.result.minimised_energy:,.1f} kJ/mol"}
        from .shell import PAGE_STRUCTURE
        self.shell.struct_panel.show_structure(st)
        self.shell.go(PAGE_STRUCTURE)
        self.shell.set_status("Minimised structure sent to the Structure module")

    def export_csv(self):
        if not self.result or not self.result.times:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Run some dynamics first.")
            return
        r = self.result
        path = self.shell.ask_save(f"{safe_name(self.name)}_trajectory.csv", "CSV (*.csv)")
        if not path:
            return
        rows = [[f"{t:.4f}", f"{p:.3f}", f"{k:.3f}", f"{T:.2f}", f"{rm * 10:.4f}",
                 f"{rg * 10:.4f}"]
                for t, p, k, T, rm, rg in zip(r.times, r.potential, r.kinetic,
                                              r.temperature, r.rmsd, r.radius_gyration)]
        text = cd.rows_to_csv(["time_ps", "potential_kJ_mol", "kinetic_kJ_mol",
                               "temperature_K", "rmsd_A", "radius_of_gyration_A"], rows)
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        self.shell.saved(path, "trajectory data")

    def _save(self, plot, tag):
        path = self.shell.ask_save(f"{safe_name(self.name or 'md')}_{tag}.png",
                                   "PNG (*.png);;PDF (*.pdf);;SVG (*.svg)")
        if path:
            plot.save(path)
            self.shell.saved(path, "plot")


_CSS = ("<style>td,th{padding:3px 9px;vertical-align:top;text-align:left} h2{margin:6px 0 4px 0} "
        "h3{margin:10px 0 4px 0;font-size:14px} .hint{color:#8fa8ba;font-size:11px} "
        "p.hint{color:#8fa8ba;font-size:11px} li{margin:3px 0} a{color:#22d3ee}</style>")

_LIMITS = _CSS + """
<h1>What this module can and cannot tell you</h1>

<h2>Energy minimisation — reliable and fast</h2>
<p>Minimisation slides the structure downhill to the nearest local energy minimum. It fixes
steric clashes, bad bond geometry and the awkward hydrogen placement you get straight out of a
structure prediction. This is the right thing to do to an ESMFold or AlphaFold model before
measuring distances, finding pockets or using it for anything quantitative.</p>
<p>It takes one to three minutes for a small protein. It does <b>not</b> explore alternative
conformations — it finds the bottom of the valley you are already in.</p>

<h2>Dynamics — real, but very short</h2>
<p>On a CPU this runs at roughly 1 picosecond per minute for a small protein. That means:</p>
<table>
<tr><th>What you want to see</th><th>Timescale needed</th><th>Realistic here?</th></tr>
<tr><td>Relaxation, thermal jiggling</td><td>1–100 ps</td>
    <td style='color:#34d399'>yes</td></tr>
<tr><td>Side-chain rotation</td><td>100 ps – 10 ns</td>
    <td style='color:#fbbf24'>the fast end only</td></tr>
<tr><td>Loop motion</td><td>1–100 ns</td><td style='color:#fb7185'>no</td></tr>
<tr><td>Domain motion, folding, binding</td><td>µs – ms</td>
    <td style='color:#fb7185'>no</td></tr>
</table>
<p>A 10 ps run that shows RMSD rising to 1 Å and levelling off tells you the structure is stable
under the force field. It tells you nothing about whether a loop opens, whether a mutation
destabilises the protein, or how a ligand binds. Claiming otherwise from a run this short is the
most common way MD is misused.</p>

<h2>Implicit solvent</h2>
<p>The default uses an implicit (continuum) solvent model, which is far faster than filling a box
with water. The cost: no explicit hydrogen bonds to water, no water-mediated contacts, no real
diffusion, and salt bridges are generally too strong. For a quick relaxation this is a sensible
trade. For anything where water structure matters, it is not.</p>

<h2>Reading the plots</h2>
<ul>
<li><b>Potential energy</b> should drop sharply during minimisation, then fluctuate around a
stable value once dynamics starts. A steady rise means something is wrong.</li>
<li><b>Temperature</b> climbs from zero towards the target as the thermostat works. In a very
short run it may not reach it — that is equilibration, not an error.</li>
<li><b>RMSD</b> rises quickly then flattens if the structure is stable. Still climbing at the end
means it has not settled, so the run was too short to conclude anything.</li>
<li><b>RMSF</b> shows which residues move most. Termini and long loops are always the highest;
that is expected, not a finding.</li>
<li><b>Radius of gyration</b> staying flat means the protein is not unfolding or collapsing.</li>
</ul>

<h2>Not included</h2>
<ul>
<li>No explicit water box or periodic boundaries.</li>
<li>No ligand, metal or cofactor parameters — they are stripped during preparation.</li>
<li>No free energy, binding energy or MM-GBSA calculation.</li>
<li>No enhanced sampling (replica exchange, metadynamics, steered MD).</li>
<li>No membrane systems.</li>
</ul>
<p>For real production MD use GROMACS, AMBER or OpenMM on a GPU cluster. This module is for
cleaning up a structure and for seeing what a trajectory looks like.</p>
"""
