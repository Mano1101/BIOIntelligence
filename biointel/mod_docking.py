"""Molecular Docking: find where a ligand sits, then watch the pose behave.

A page of its own, because docking was previously one form inside the
Discovery Lab that did nothing at all unless AutoDock Vina happened to be
installed. The search here runs on this computer with no external program.
Vina is still offered, for anyone who has it and wants to compare.
"""
from __future__ import annotations

import html
import json
import os
import shutil
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                               QPlainTextEdit,
                               QLineEdit, QPushButton, QTextBrowser, QGroupBox,
                               QFormLayout, QGridLayout, QComboBox, QDoubleSpinBox, QSpinBox,
                               QFileDialog, QMessageBox, QTableWidget,
                               QTableWidgetItem, QHeaderView, QCheckBox,
                               QProgressBar)

from .ui_tabs import ScrollTabWidget
from .widgets import JobMixin, Plot, explain_error
from . import core_dock_engine as engine
from . import core_docking as vina
from . import core_ensemble_docking as ensemble
from . import core_nim as nim
from . import core_ensemble_intelligence as intelligence
from . import core_interaction_chemistry as chemistry
from . import core_dock_staged as staged


def _pretty(payload) -> str:
    """Render a result dict, with the method and the limits last."""
    if isinstance(payload, str):
        return f"<pre>{html.escape(payload)}</pre>"
    if not isinstance(payload, dict):
        return f"<pre>{html.escape(json.dumps(payload, indent=2, default=str))}</pre>"
    skip = ("coords", "frames", "atoms", "grids", "trace",
            "atom_fluctuation_angstrom", "reference")
    tail = ("verdict", "interpretation", "note", "method", "limitations")
    head = {k: v for k, v in payload.items() if k not in tail and k not in skip}
    parts = [f"<pre>{html.escape(json.dumps(head, indent=2, default=str))}</pre>"]
    for key in ("verdict", "interpretation", "note", "method"):
        value = payload.get(key)
        if value:
            parts.append(f"<p><b>{key.replace('_', ' ').capitalize()}:</b> "
                         f"{html.escape(str(value))}</p>")
    citation = payload.get("reference") or {}
    if isinstance(citation, dict) and citation:
        parts.append(
            "<p style='color:#667'><b>Scoring function:</b> "
            + html.escape(f"{citation.get('authors', '')}. "
                          f"{citation.get('title', '')}. "
                          f"{citation.get('journal', '')} "
                          f"{citation.get('year', '')};"
                          f"{citation.get('volume', '')}:"
                          f"{citation.get('pages', '')}. "
                          f"doi:{citation.get('doi', '')}")
            + "</p>")
    elif isinstance(citation, (list, tuple)) and citation:
        # Modules that rest on several published criteria return one entry per
        # source, each saying which number it covers.
        items = []
        for entry in citation:
            if not isinstance(entry, dict):
                items.append(f"<li>{html.escape(str(entry))}</li>")
                continue
            text = entry.get("citation") or entry.get("title", "")
            what = entry.get("what", "")
            doi = entry.get("doi", "")
            items.append("<li>"
                         + (f"<i>{html.escape(what)}</i>: " if what else "")
                         + html.escape(str(text))
                         + (f" doi:{html.escape(str(doi))}" if doi else "")
                         + "</li>")
        parts.append("<p style='color:#667'><b>Sources</b></p>"
                     "<ul style='color:#667'>" + "".join(items) + "</ul>")
    limits = payload.get("limitations") or []
    if isinstance(limits, str):
        limits = [limits]
    if limits:
        parts.append("<p style='color:#667'><b>What this does not tell you</b>"
                     "</p><ul style='color:#667'>"
                     + "".join(f"<li>{html.escape(str(i))}</li>" for i in limits)
                     + "</ul>")
    return "".join(parts)


class DockingPanel(QWidget, JobMixin):
    TITLE = "Molecular Docking"

    def __init__(self, shell=None):
        super().__init__()
        self.shell = shell
        self.result = None            # the last dock() outcome
        self.receptor = None
        self._mc_timer = None
        self._mc_frames = []
        self._build()

    # ------------------------------------------------------------------ UI
    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        head = QLabel("Molecular Docking")
        head.setObjectName("h1")
        root.addWidget(head)
        sub = QLabel(
            "Dock a ligand into a pocket, then put the pose under pressure: "
            "push it to see whether it comes back, and sample it at a "
            "temperature to see how much it moves. The search runs here, with "
            "no external program; AutoDock Vina is offered separately for "
            "anyone who has it.")
        sub.setObjectName("hint")
        sub.setWordWrap(True)
        root.addWidget(sub)

        self.tabs = ScrollTabWidget()
        self.tabs.addTab(self._tab_dock(), "Dock")
        self.tabs.addTab(self._tab_staged(), "Staged precision")
        self.tabs.addTab(self._tab_interaction_chemistry(), "Interaction chemistry")
        self.tabs.addTab(self._tab_stability(), "Pose stability")
        self.tabs.addTab(self._tab_simulate(), "Live simulation")
        self.tabs.addTab(self._tab_vina(), "AutoDock Vina")
        self.tabs.addTab(self._tab_nim(), "DiffDock (NVIDIA)")
        self.tabs.addTab(self._tab_ensemble(), "Conformation ensemble")
        self.tabs.addTab(self._tab_ensemble_analysis(), "Ensemble analysis")
        self.tabs.addTab(self._tab_limits(), "What this cannot do")
        root.addWidget(self.tabs, 1)


    # ------------------------------------------------------ DiffDock (NIM)
    def _tab_nim(self):
        """DiffDock, run on NVIDIA's machines.

        The Vina tab beside this one needs Vina installed and PDBQT input.
        This needs neither, and no GPU: the receptor and the ligand are sent
        to NVIDIA's hosted endpoint. That is also the reason it is opt-in and
        says so plainly -- the user's own structure leaves the computer.
        """
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.addWidget(QLabel(
            "Dock without a local engine. DiffDock runs on NVIDIA's machines, "
            "so the receptor and the ligand are sent there over the network "
            "and nothing is computed here. It needs your own key from "
            "build.nvidia.com; the key is kept for this session only and is "
            "never written to disk."))

        box = QGroupBox("NVIDIA NIM")
        # A two-column grid, not a QFormLayout. A form draws its label over
        # its field when the panel is narrower than the longest label plus
        # the field's minimum width -- which never happened on Linux and did
        # on Windows, where the default font is wider. The same fault, caught
        # the same way, as the qPCR pickers on Transcriptomics.
        form = QGridLayout(box)
        form.setColumnStretch(1, 1)
        _row = [0]

        def _add(text, field):
            label = QLabel(text)
            label.setWordWrap(True)
            form.addWidget(label, _row[0], 0, Qt.AlignRight | Qt.AlignVCenter)
            if isinstance(field, QWidget):
                form.addWidget(field, _row[0], 1)
            else:
                form.addLayout(field, _row[0], 1)
            _row[0] += 1

        self.nim_key = QLineEdit()
        self.nim_key.setEchoMode(QLineEdit.Password)
        self.nim_key.setPlaceholderText(
            "Paste your key, or set NGC_API_KEY before starting")
        _add("API key", self.nim_key)

        rec_row = QHBoxLayout()
        self.nim_rec = QLineEdit()
        self.nim_rec.setPlaceholderText("A PDB file of the protein")
        rec_pick = QPushButton("Browse")
        rec_pick.clicked.connect(
            lambda: self._pick_into(self.nim_rec, "Protein (*.pdb)"))
        rec_row.addWidget(self.nim_rec, 1)
        rec_row.addWidget(rec_pick)
        _add("Receptor", rec_row)

        self.nim_lig = QLineEdit()
        self.nim_lig.setPlaceholderText("SMILES, e.g. CC(=O)OC1=CC=CC=C1C(=O)O")
        _add("Ligand (SMILES)", self.nim_lig)

        self.nim_poses = QSpinBox()
        self.nim_poses.setRange(1, nim.MAX_POSES)
        self.nim_poses.setValue(10)
        _add("Poses", self.nim_poses)

        lay.addWidget(box)

        self.btn_nim = QPushButton("Dock on NVIDIA")
        self.btn_nim.clicked.connect(self.run_nim)
        lay.addWidget(self.btn_nim)

        self.nim_out = QTextBrowser()
        self.nim_out.setHtml(
            "<p style='color:#8899aa'>Nothing sent yet.</p>")
        lay.addWidget(self.nim_out, 1)
        return page

    def run_nim(self):
        receptor = self.nim_rec.text().strip()
        ligand = self.nim_lig.text().strip()
        if not receptor or not Path(receptor).is_file():
            self.nim_out.setHtml("<p>Choose a PDB file for the receptor.</p>")
            return
        if not ligand:
            self.nim_out.setHtml("<p>Enter a ligand as SMILES.</p>")
            return
        pdb_text = Path(receptor).read_text(errors="replace")
        key = self.nim_key.text().strip()
        poses = self.nim_poses.value()

        def work():
            return nim.dock(pdb_text, ligand, key=key, num_poses=poses)

        self.run_job(work, (), self._nim_done,
                     busy="Docking on NVIDIA's servers...",
                     buttons=(self.btn_nim,))

    def _nim_done(self, result, error):
        if error:
            self.nim_out.setHtml(
                "<p><b>Not docked.</b></p><p>" + html.escape(str(error))
                + "</p>")
            return
        rows = "".join(
            f"<tr><td>{p['rank']}</td><td>{p['confidence']:.4f}</td></tr>"
            for p in result["poses"])
        if not rows:
            rows = ("<tr><td colspan='2'>No poses were returned. That is an "
                    "answer, not a failure.</td></tr>")
        self.nim_out.setHtml(
            f"<p><b>{result['count']} pose(s)</b> from {html.escape(result['source'])}.</p>"
            "<table border='1' cellpadding='4' cellspacing='0'>"
            "<tr><th>Rank</th><th>Confidence</th></tr>" + rows + "</table>"
            f"<p><b>Method.</b> {html.escape(result['method'])}</p>"
            f"<p><b>What this cannot tell you.</b> "
            f"{html.escape(result['limitations'])}</p>"
            f"<p><b>Reference.</b> {html.escape(result['reference'])}</p>")
        self._nim_result = result

    # ----------------------------------------------------------- dock tab
    def _tab_dock(self):
        page = QWidget()
        lay = QVBoxLayout(page)

        box = QGroupBox("Receptor and ligand")
        form = QFormLayout(box)
        form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        row = QHBoxLayout()
        self.rec_path = QLineEdit()
        self.rec_path.setPlaceholderText("A PDB file of the protein")
        pick = QPushButton("Browse")
        pick.clicked.connect(self.pick_receptor)
        from_structure = QPushButton("From the Structure page")
        from_structure.clicked.connect(self.receptor_from_structure)
        row.addWidget(self.rec_path, 1)
        row.addWidget(pick)
        row.addWidget(from_structure)
        form.addRow("Receptor", row)

        self.keep_water = QCheckBox("Keep waters")
        self.keep_het = QCheckBox("Keep cofactors and other HETATM records")
        keeps = QHBoxLayout()
        keeps.addWidget(self.keep_water)
        keeps.addWidget(self.keep_het)
        keeps.addStretch(1)
        form.addRow("Receptor atoms", keeps)

        ligand_row = QHBoxLayout()
        self.lig_smiles = QLineEdit()
        self.lig_smiles.setPlaceholderText(
            "A SMILES string, or the path to an .sdf / .mol / .pdb file")
        lig_pick = QPushButton("Browse")
        lig_pick.clicked.connect(self.pick_ligand)
        ligand_row.addWidget(self.lig_smiles, 1)
        ligand_row.addWidget(lig_pick)
        form.addRow("Ligand", ligand_row)
        lay.addWidget(box)

        site = QGroupBox("Where to search")
        site_form = QFormLayout(site)
        site_form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        self.box_cx = QDoubleSpinBox(); self.box_cy = QDoubleSpinBox()
        self.box_cz = QDoubleSpinBox()
        for spin in (self.box_cx, self.box_cy, self.box_cz):
            spin.setRange(-999.0, 999.0)
            spin.setDecimals(2)
        centre = QHBoxLayout()
        for label, spin in (("x", self.box_cx), ("y", self.box_cy),
                            ("z", self.box_cz)):
            centre.addWidget(QLabel(label))
            centre.addWidget(spin)
        centre.addStretch(1)
        site_form.addRow("Box centre (A)", centre)

        self.box_sx = QDoubleSpinBox(); self.box_sy = QDoubleSpinBox()
        self.box_sz = QDoubleSpinBox()
        for spin, value in ((self.box_sx, 22.0), (self.box_sy, 22.0),
                            (self.box_sz, 22.0)):
            spin.setRange(6.0, 60.0)
            spin.setDecimals(1)
            spin.setValue(value)
        size = QHBoxLayout()
        for label, spin in (("x", self.box_sx), ("y", self.box_sy),
                            ("z", self.box_sz)):
            size.addWidget(QLabel(label))
            size.addWidget(spin)
        size.addStretch(1)
        site_form.addRow("Box size (A)", size)

        helpers = QHBoxLayout()
        whole = QPushButton("Cover the whole protein")
        whole.clicked.connect(self.box_whole)
        self.site_box = QComboBox()
        self.site_box.setMinimumWidth(220)
        find_sites = QPushButton("Find bound ligands")
        find_sites.clicked.connect(self.find_sites)
        use_site = QPushButton("Centre on the chosen one")
        use_site.clicked.connect(self.box_from_site)
        helpers.addWidget(whole)
        helpers.addWidget(find_sites)
        helpers.addWidget(self.site_box, 1)
        helpers.addWidget(use_site)
        site_form.addRow("Shortcuts", helpers)
        lay.addWidget(site)

        effort = QGroupBox("How hard to look")
        effort_form = QFormLayout(effort)
        effort_form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        self.n_conformers = QSpinBox()
        self.n_conformers.setRange(1, 200)
        self.n_conformers.setValue(20)
        self.n_restarts = QSpinBox()
        self.n_restarts.setRange(1, 100)
        self.n_restarts.setValue(8)
        self.keep_n = QSpinBox()
        self.keep_n.setRange(1, 30)
        self.keep_n.setValue(9)
        self.spacing = QDoubleSpinBox()
        self.spacing.setRange(0.1, 1.0)
        self.spacing.setSingleStep(0.05)
        self.spacing.setDecimals(3)
        self.spacing.setValue(0.375)
        effort_form.addRow("Ligand conformers", self.n_conformers)
        effort_form.addRow("Random starts per conformer", self.n_restarts)
        effort_form.addRow("Poses to keep", self.keep_n)
        effort_form.addRow("Grid spacing (A)", self.spacing)
        lay.addWidget(effort)

        buttons = QHBoxLayout()
        self.btn_dock = QPushButton("Dock")
        self.btn_dock.clicked.connect(self.run_dock)
        self.btn_dock_stop = QPushButton("Stop")
        self.btn_dock_stop.clicked.connect(self.stop_dock)
        self.btn_dock_stop.setEnabled(False)
        save_pose = QPushButton("Save the chosen pose")
        save_pose.clicked.connect(self.save_pose)
        to_structure = QPushButton("Send the complex to Structure")
        to_structure.clicked.connect(self.pose_to_structure)
        buttons.addWidget(self.btn_dock)
        buttons.addWidget(self.btn_dock_stop)
        buttons.addStretch(1)
        buttons.addWidget(save_pose)
        buttons.addWidget(to_structure)
        lay.addLayout(buttons)

        self.dock_progress = QLabel("")
        self.dock_progress.setObjectName("hint")
        lay.addWidget(self.dock_progress)

        self.pose_table = QTableWidget(0, 5)
        self.pose_table.setHorizontalHeaderLabels(
            ["Rank", "Score (kcal/mol)", "Worse than best", "Conformer",
             "Centre of mass"])
        self.pose_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.Stretch)
        self.pose_table.setMinimumHeight(190)
        self.pose_table.itemSelectionChanged.connect(self._pose_chosen)
        lay.addWidget(self.pose_table)

        self.dock_out = QTextBrowser()
        self.dock_out.setMinimumHeight(220)
        lay.addWidget(self.dock_out, 1)
        return page

    # ------------------------------------------------ ensemble docking tab
    def _tab_ensemble(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        intro = QLabel(
            "Dock the same ligand independently against multiple protein conformations "
            "(for example, alternative predicted models, experimental structures, or "
            "snapshots extracted from molecular dynamics). Each receptor gets its own "
            "Vina run with a shared search box. This is comparative docking, not a "
            "direct measurement of binding or biological activity.")
        intro.setWordWrap(True); intro.setObjectName("hint")
        lay.addWidget(intro)

        source = QGroupBox("1 · Protein conformation ensemble")
        sf = QFormLayout(source)
        sf.setRowWrapPolicy(QFormLayout.WrapLongRows)
        folderrow = QHBoxLayout()
        self.ensemble_folder = QLineEdit()
        self.ensemble_folder.setPlaceholderText("Folder containing multiple PDB / PDBQT models")
        browse_folder = QPushButton("Choose folder")
        browse_folder.clicked.connect(self._ensemble_pick_folder)
        folderrow.addWidget(self.ensemble_folder, 1); folderrow.addWidget(browse_folder)
        sf.addRow("Model folder", folderrow)
        self.ensemble_models = QLabel("No models scanned")
        self.ensemble_models.setWordWrap(True); self.ensemble_models.setObjectName("hint")
        scan = QPushButton("Scan structures")
        scan.clicked.connect(self._ensemble_scan)
        scanrow = QHBoxLayout(); scanrow.addWidget(scan); scanrow.addWidget(self.ensemble_models, 1)
        sf.addRow("Detected models", scanrow)
        lay.addWidget(source)

        ligand = QGroupBox("2 · Shared ligand and docking settings")
        lf = QFormLayout(ligand)
        lf.setRowWrapPolicy(QFormLayout.WrapLongRows)
        ligrow = QHBoxLayout(); self.ensemble_ligand = QLineEdit()
        self.ensemble_ligand.setPlaceholderText("Prepared ligand .pdbqt")
        ligbrowse = QPushButton("Browse")
        ligbrowse.clicked.connect(lambda: self._ensemble_pick_file(self.ensemble_ligand, "Ligand PDBQT (*.pdbqt)"))
        ligrow.addWidget(self.ensemble_ligand, 1); ligrow.addWidget(ligbrowse)
        lf.addRow("Ligand PDBQT", ligrow)
        self.ensemble_smiles = QLineEdit()
        self.ensemble_smiles.setPlaceholderText(
            "Optional but recommended, e.g. NC(=N)c1ccccc1")
        self.ensemble_smiles.setToolTip(
            "A PDBQT does not carry bond orders. Without them, aromatic rings "
            "and ionisable groups are inferred from atom distances and can be "
            "wrong, which changes the interaction labels. Giving the SMILES "
            "removes that uncertainty.")
        lf.addRow("Ligand SMILES", self.ensemble_smiles)
        self.ensemble_ph = QDoubleSpinBox()
        self.ensemble_ph.setRange(0.0, 14.0)
        self.ensemble_ph.setSingleStep(0.1)
        self.ensemble_ph.setDecimals(1)
        self.ensemble_ph.setValue(7.4)
        self.ensemble_ph.setToolTip(
            "Side-chain and ligand charges are set at this pH from "
            "model-compound pKa values. It decides which groups can form salt "
            "bridges and which nitrogens donate rather than accept.")
        lf.addRow("pH for protonation", self.ensemble_ph)
        self.ensemble_exe = QLineEdit(self.vina_exe.text().strip() if hasattr(self, 'vina_exe') else "vina")
        lf.addRow("AutoDock Vina", self.ensemble_exe)
        self.ensemble_site = QComboBox()
        self.ensemble_site.addItems(["Unspecified", "Known catalytic / active site", "Known allosteric site", "Protein-protein interface", "User-defined binding pocket"])
        lf.addRow("Site context (user supplied)", self.ensemble_site)
        self.ensemble_centre = []
        self.ensemble_size = []
        for axis, default in zip("xyz", (0.0, 0.0, 0.0)):
            sp = QDoubleSpinBox(); sp.setRange(-999, 999); sp.setDecimals(2); sp.setValue(default)
            self.ensemble_centre.append(sp)
        for axis, default in zip("xyz", (22.0, 22.0, 22.0)):
            sp = QDoubleSpinBox(); sp.setRange(1, 126); sp.setDecimals(1); sp.setValue(default)
            self.ensemble_size.append(sp)
        centre_row = QHBoxLayout()
        for axis, sp in zip("xyz", self.ensemble_centre): centre_row.addWidget(QLabel(axis)); centre_row.addWidget(sp)
        lf.addRow("Box centre (Å)", centre_row)
        size_row = QHBoxLayout()
        for axis, sp in zip("xyz", self.ensemble_size): size_row.addWidget(QLabel(axis)); size_row.addWidget(sp)
        lf.addRow("Box size (Å)", size_row)
        self.ensemble_exhaust = QSpinBox(); self.ensemble_exhaust.setRange(1, 1024); self.ensemble_exhaust.setValue(8)
        self.ensemble_modes = QSpinBox(); self.ensemble_modes.setRange(1, 50); self.ensemble_modes.setValue(9)
        lf.addRow("Exhaustiveness", self.ensemble_exhaust); lf.addRow("Poses per model", self.ensemble_modes)
        lay.addWidget(ligand)

        actions = QHBoxLayout()
        self.btn_ensemble_run = QPushButton("Run ensemble docking")
        self.btn_ensemble_run.setObjectName("primary")
        self.btn_ensemble_run.clicked.connect(self._ensemble_run)
        actions.addWidget(self.btn_ensemble_run); actions.addStretch(1)
        lay.addLayout(actions)
        self.ensemble_status = QLabel("Ready. Prepare one ligand PDBQT and place your receptor conformations in a folder.")
        self.ensemble_status.setWordWrap(True); self.ensemble_status.setObjectName("hint")
        lay.addWidget(self.ensemble_status)
        self.ensemble_table = QTableWidget(0, 5)
        self.ensemble_table.setHorizontalHeaderLabels(["Protein model", "Pose", "Vina score (kcal/mol)", "RMSD lower (Å)", "Site context"])
        self.ensemble_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.ensemble_table.setMinimumHeight(190)
        lay.addWidget(self.ensemble_table, 1)
        self.ensemble_out = QTextBrowser(); self.ensemble_out.setMinimumHeight(150)
        lay.addWidget(self.ensemble_out)
        return page

    def _ensemble_pick_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Choose protein conformation folder")
        if folder:
            self.ensemble_folder.setText(folder); self._ensemble_scan()

    def _ensemble_pick_file(self, edit, filt):
        path, _ = QFileDialog.getOpenFileName(self, "Choose file", "", filt)
        if path: edit.setText(path)

    def _ensemble_scan(self):
        try:
            files = ensemble.discover_receptors(self.ensemble_folder.text().strip())
            self._ensemble_receptors = files
            self.ensemble_models.setText(f"{len(files)} models: " + ", ".join(os.path.basename(x) for x in files[:5]) + (" …" if len(files) > 5 else ""))
        except Exception as exc:
            self._ensemble_receptors = []
            self.ensemble_models.setText(str(exc))

    def _ensemble_run(self):
        receptors = getattr(self, "_ensemble_receptors", None) or []
        ligand = self.ensemble_ligand.text().strip()
        if not receptors: self._ensemble_scan(); receptors = getattr(self, "_ensemble_receptors", [])
        if not receptors or not os.path.isfile(ligand):
            QMessageBox.information(self, "BIOINTELLIGENCE", "Choose a folder containing PDB/PDBQT conformations and a prepared ligand PDBQT.")
            return
        outdir = os.path.join(os.path.expanduser("~"), "BIOINTELLIGENCE Data", "ensemble_docking")
        centre = tuple(x.value() for x in self.ensemble_centre)
        size = tuple(x.value() for x in self.ensemble_size)
        site = self.ensemble_site.currentText()
        def work():
            return ensemble.run_ensemble(receptors, ligand, outdir, self.ensemble_exe.text().strip() or "vina",
                centre, size, self.ensemble_exhaust.value(), self.ensemble_modes.value(),
                site_annotation=site)
        def done(result):
            self._ensemble_result = result
            rows = result.get("all_scores", [])
            self.ensemble_table.setRowCount(len(rows))
            for r, item in enumerate(rows):
                vals = [item["conformation"], str(item["pose_rank"]), f'{item["vina_score_kcal_mol"]:.3f}',
                        str(item.get("rmsd_lower_A", "")), item["site_annotation"]]
                for c, value in enumerate(vals): self.ensemble_table.setItem(r, c, QTableWidgetItem(value))
            self.ensemble_status.setText(f"Scored {result['models_scored']} / {result['models_requested']} models; {result['poses_scored']} poses. Summary: {result['summary_csv']}")
            self.ensemble_out.setHtml(_pretty(result))
            if self.shell: self.shell.set_status(f"Ensemble docking complete: {result['models_scored']} conformations")
        self.run_job(work, (), done, busy="Docking across protein conformations…", buttons=(self.btn_ensemble_run,))


    # -------------------------------------------------- ensemble analysis
    def _tab_ensemble_analysis(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        intro = QLabel("Compare aligned conformations, ligand poses and residue-level interaction fingerprints. "
                       "Functional conclusions remain hypotheses until supported by experimental evidence.")
        intro.setWordWrap(True); intro.setObjectName("hint"); lay.addWidget(intro)
        box = QGroupBox("Functional residue annotations")
        form = QFormLayout(box)
        form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        self.analysis_active = QLineEdit()
        self.analysis_active.setPlaceholderText("e.g. A:45, A:78, 102")
        self.analysis_allosteric = QLineEdit()
        self.analysis_allosteric.setPlaceholderText("e.g. A:150, A:154")
        self.analysis_evidence = QLineEdit()
        self.analysis_evidence.setPlaceholderText("Optional literature / experimental evidence notes")
        form.addRow("Active-site residues", self.analysis_active)
        form.addRow("Allosteric-site residues", self.analysis_allosteric)
        form.addRow("Evidence notes", self.analysis_evidence)
        lay.addWidget(box)
        actions = QHBoxLayout()
        self.btn_ensemble_analysis = QPushButton("Run full ensemble analysis")
        self.btn_ensemble_analysis.setObjectName("primary")
        self.btn_ensemble_analysis.clicked.connect(self._run_ensemble_analysis)
        self.btn_open_ensemble_view = QPushButton("Open 3D overlay viewer")
        self.btn_open_ensemble_view.clicked.connect(self._open_ensemble_viewer)
        self.btn_open_heatmap = QPushButton("Open interaction heatmap")
        self.btn_open_heatmap.clicked.connect(self._open_interaction_heatmap)
        self.btn_send_md = QPushButton("Send protein to Dynamics")
        self.btn_send_md.clicked.connect(self._send_conformation_to_dynamics)
        actions.addWidget(self.btn_ensemble_analysis)
        actions.addWidget(self.btn_open_ensemble_view)
        actions.addWidget(self.btn_open_heatmap)
        actions.addWidget(self.btn_send_md)
        actions.addStretch(1); lay.addLayout(actions)
        self.analysis_status = QLabel("Run conformation ensemble docking first.")
        self.analysis_status.setWordWrap(True); self.analysis_status.setObjectName("hint")
        lay.addWidget(self.analysis_status)
        self.analysis_table = QTableWidget(0, 9)
        self.analysis_table.setHorizontalHeaderLabels(["Model", "Residue", "Min distance Å", "Contact",
            "H-bond", "Salt bridge", "π interaction", "Hydrophobic", "Site context"])
        self.analysis_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.analysis_table.setMinimumHeight(220); lay.addWidget(self.analysis_table, 2)
        md_box = QGroupBox("Molecular dynamics trajectory analysis (optional MDTraj)")
        md_form = QFormLayout(md_box)
        md_form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        self.md_topology_path = QLineEdit(); self.md_topology_path.setPlaceholderText("Topology: PDB / PSF / GRO")
        top_row = QHBoxLayout(); top_row.addWidget(self.md_topology_path, 1)
        top_pick = QPushButton("Browse"); top_pick.clicked.connect(lambda: self._pick_md_file(self.md_topology_path, "Topology files (*.pdb *.psf *.gro *.prmtop)"))
        top_row.addWidget(top_pick); md_form.addRow("Topology", top_row)
        self.md_trajectory_path = QLineEdit(); self.md_trajectory_path.setPlaceholderText("Trajectory: DCD / XTC / TRR / NetCDF")
        traj_row = QHBoxLayout(); traj_row.addWidget(self.md_trajectory_path, 1)
        traj_pick = QPushButton("Browse"); traj_pick.clicked.connect(lambda: self._pick_md_file(self.md_trajectory_path, "Trajectory files (*.dcd *.xtc *.trr *.nc *.netcdf)"))
        traj_row.addWidget(traj_pick); md_form.addRow("Trajectory", traj_row)
        self.md_selection = QLineEdit("protein")
        md_form.addRow("Atom selection", self.md_selection)
        md_run = QPushButton("Analyse imported MD trajectory")
        md_run.clicked.connect(self._run_md_trajectory)
        md_form.addRow(md_run)
        lay.addWidget(md_box)
        self.analysis_report = QTextBrowser(); self.analysis_report.setMinimumHeight(180)
        lay.addWidget(self.analysis_report, 1)
        return page

    @staticmethod
    def _parse_residue_entries(text):
        values = []
        for token in str(text or "").replace(";", ",").split(","):
            token = token.strip()
            if token:
                values.append(token)
        return values

    def _run_ensemble_analysis(self):
        result = getattr(self, "_ensemble_result", None)
        receptors = getattr(self, "_ensemble_receptors", []) or []
        if not result or not receptors:
            QMessageBox.information(self, "BIOINTELLIGENCE",
                "Run ensemble docking and scan the receptor folder first.")
            return
        outdir = os.path.dirname(result.get("summary_csv", ""))
        active = self._parse_residue_entries(self.analysis_active.text())
        allosteric = self._parse_residue_entries(self.analysis_allosteric.text())
        evidence = self.analysis_evidence.text()

        smiles = self.ensemble_smiles.text().strip()
        ph = float(self.ensemble_ph.value())

        def work():
            pose_by_model, interaction_by_model = {}, {}
            chemistry_reports, chemistry_failures = [], []
            receptor_by_name = {os.path.basename(x): x for x in receptors}
            split_dir = os.path.join(outdir, "split_poses")
            all_poses_by_model = {}
            for row in result.get("best_by_conformation", []):
                posefile = row.get("pose_file")
                if not posefile or not os.path.isfile(posefile):
                    continue
                split = ensemble.split_vina_pose_models(posefile, split_dir)
                if split:
                    pose_by_model[row["conformation"]] = split[0]
                    all_poses_by_model[row["conformation"]] = split
            classified = []
            for model_name, pose in pose_by_model.items():
                receptor = receptor_by_name.get(model_name)
                if not receptor:
                    continue
                fp = ensemble.interaction_fingerprint(
                    receptor, pose, os.path.join(outdir, "interactions"),
                    ligand_smiles=smiles or None, ph=ph)
                interaction_by_model[model_name] = fp["interactions"]
                if fp.get("chemistry"):
                    chemistry_reports.append({"model": model_name,
                                              "pose": pose,
                                              "report": fp["chemistry"]})
                elif fp.get("chemistry_error"):
                    chemistry_failures.append({"model": model_name,
                                               "reason": fp["chemistry_error"]})
                ctx = ensemble.compare_site_context(fp["interactions"], active, allosteric)
                classified.extend({"model": model_name, **item} for item in ctx["rows"])

            pdb_receptors = [x for x in receptors if Path(x).suffix.lower() in {".pdb", ".ent"}]
            alignment = None
            if len(pdb_receptors) > 1:
                alignment = ensemble.align_ensemble(pdb_receptors, outdir)
            transformed = []
            if len(pdb_receptors) > 1:
                ref = pdb_receptors[0]
                ref_pose = pose_by_model.get(os.path.basename(ref))
                for model_name, pose in pose_by_model.items():
                    rec = receptor_by_name.get(model_name)
                    if rec and Path(rec).suffix.lower() in {".pdb", ".ent"} and ref_pose:
                        target = os.path.join(outdir, "aligned_poses", Path(pose).stem + "_ref.pdbqt")
                        os.makedirs(os.path.dirname(target), exist_ok=True)
                        if rec == ref:
                            shutil.copy2(pose, target)
                        else:
                            ensemble.transform_pose_to_reference_frame(pose, rec, ref, target)
                        transformed.append(target)
            compare_paths = transformed or list(pose_by_model.values())
            pose_comp = ensemble.compare_ligand_poses(compare_paths, outdir) if len(compare_paths) > 1 else {"rows": []}

            # Ensemble intelligence over every pose, not only the best one per
            # conformation. Poses are first put in one coordinate frame: the
            # same ligand position in two receptor files that were never
            # superposed is two different places, and clustering them would
            # report binding modes that are an artefact of the file frames.
            reference_model = (os.path.basename(pdb_receptors[0])
                               if pdb_receptors else None)
            frame_dir = os.path.join(outdir, "ensemble_frame_poses")
            score_by = {}
            for row in result.get("all_scores", []):
                score_by[(row["conformation"], row["pose_rank"])] = \
                    row.get("vina_score_kcal_mol")
            ensemble_poses, frame_notes = [], []
            for model_name, pose_paths in all_poses_by_model.items():
                receptor = receptor_by_name.get(model_name)
                for rank, pose_path in enumerate(pose_paths, 1):
                    use = pose_path
                    if (reference_model and receptor and model_name != reference_model
                            and Path(receptor).suffix.lower() in {".pdb", ".ent"}):
                        os.makedirs(frame_dir, exist_ok=True)
                        target = os.path.join(
                            frame_dir, f"{Path(pose_path).stem}_ref.pdbqt")
                        try:
                            ensemble.transform_pose_to_reference_frame(
                                pose_path, receptor,
                                receptor_by_name[reference_model], target)
                            use = target
                        except Exception as problem:
                            frame_notes.append(
                                f"{model_name} pose {rank} was left in its own "
                                f"frame: {problem}")
                    try:
                        read = intelligence.read_pose_models(use, model=model_name)
                    except Exception as problem:
                        frame_notes.append(f"{model_name} pose {rank}: {problem}")
                        continue
                    pose = read[0]
                    pose.name = f"{model_name}:pose{rank}"
                    pose.score = score_by.get((model_name, rank))
                    ensemble_poses.append(pose)
            intelligence_report = None
            if ensemble_poses:
                try:
                    intelligence_report = intelligence.analyse(
                        ensemble_poses,
                        receptors={name: receptor_by_name[name]
                                   for name in all_poses_by_model
                                   if name in receptor_by_name},
                        ligand_smiles=smiles or None, ph=ph)
                    if frame_notes:
                        intelligence_report["frame_notes"] = frame_notes
                    if reference_model:
                        intelligence_report["reference_frame"] = reference_model
                except Exception as problem:
                    intelligence_report = {
                        "available": False,
                        "reason": f"{type(problem).__name__}: {problem}"}

            counts = {
                "contacts": sum(len(v) for v in interaction_by_model.values()),
                "hbond_geometry_candidates": sum(r["hbond_geometry_candidate"] for v in interaction_by_model.values() for r in v),
                "salt_bridge_geometry_candidates": sum(r["salt_bridge_geometry_candidate"] for v in interaction_by_model.values() for r in v),
                "aromatic_pi_geometry_candidates": sum(r["aromatic_pi_geometry_candidate"] for v in interaction_by_model.values() for r in v),
                "hydrophobic_contact_candidates": sum(r["hydrophobic_contact_candidate"] for v in interaction_by_model.values() for r in v)}
            site = {"active_site_contacts": sum(r["site_context"].startswith("Active") for r in classified),
                    "allosteric_site_contacts": sum(r["site_context"].startswith("Allosteric") for r in classified),
                    "unannotated_contacts": sum(r["site_context"].startswith("Unannotated") for r in classified)}
            report = ensemble.build_functional_impact_report(result.get("all_scores", []),
                {"counts": counts}, site, evidence)
            report["alignment"] = alignment
            report["pose_comparison"] = pose_comp
            report["ensemble_intelligence"] = intelligence_report
            if chemistry_failures:
                report["interaction_chemistry_failures"] = chemistry_failures
            report["molecular_dynamics_readiness"] = ensemble.molecular_dynamics_readiness()
            heat_csv = os.path.join(outdir, "residue_interaction_heatmap.csv")
            ensemble.write_interaction_heatmap(interaction_by_model, heat_csv)
            heat_html = ensemble.write_interaction_heatmap_html(interaction_by_model,
                os.path.join(outdir, "residue_interaction_heatmap.html"))
            viewer_models = alignment.get("aligned_model_paths", pdb_receptors) if alignment else pdb_receptors
            viewer_pose = transformed[0] if transformed else next(iter(pose_by_model.values()), None)
            viewer = ensemble.write_ensemble_viewer_html(viewer_models,
                os.path.join(outdir, "ensemble_3d_viewer.html"),
                viewer_pose) if viewer_models else ""
            report_path = os.path.join(outdir, "binding_to_function_report.json")
            with open(report_path, "w", encoding="utf8") as fh:
                json.dump(report, fh, indent=2, default=str)
            return {"classified": classified, "report": report, "report_path": report_path,
                    "heat_csv": heat_csv, "heat_html": heat_html, "viewer": viewer,
                    "intelligence": intelligence_report,
                    "chemistry_reports": chemistry_reports}

        def done(payload):
            rows = payload["classified"]
            self.analysis_table.setRowCount(len(rows))
            for r, item in enumerate(rows):
                def label(kind, candidate_key):
                    """Confirmed when the chemistry passed, candidate when only
                    the distance did, blank when neither."""
                    if item.get(f"{kind}_confirmed"):
                        return "Confirmed"
                    return "Candidate" if item.get(candidate_key) else ""

                vals = [item["model"], f'{item["chain"]}:{item["residue"]} {item["resname"]}',
                    item["min_distance_A"], "Yes",
                    label("hbond", "hbond_geometry_candidate"),
                    label("salt_bridge", "salt_bridge_geometry_candidate"),
                    label("aromatic_pi", "aromatic_pi_geometry_candidate"),
                    label("hydrophobic_contact", "hydrophobic_contact_candidate"),
                    item["site_context"]]
                for c, value in enumerate(vals):
                    self.analysis_table.setItem(r, c, QTableWidgetItem(str(value)))
            self._ensemble_analysis_payload = payload
            self.analysis_report.setHtml(_pretty(payload["report"]) +
                "<p><b>Heatmap file:</b> " + html.escape(payload["heat_html"]) + "</p>")
            intel = payload.get("intelligence") or {}
            extra = ""
            if intel.get("summary"):
                extra = "  " + "  ".join(intel["summary"][:3])
            elif intel.get("reason"):
                extra = f"  Ensemble intelligence did not run: {intel['reason']}"
            self.analysis_status.setText(
                f'Analysis complete. {len(rows)} residue contacts. '
                f'Report: {payload["report_path"]}{extra}')
            if self.shell:
                self.shell.set_status("Conformation ensemble analysis complete")

        self.run_job(work, (), done, busy="Aligning structures and analysing interactions…",
                     buttons=(self.btn_ensemble_analysis,))


    def _pick_md_file(self, edit, filt):
        path, _ = QFileDialog.getOpenFileName(self, "Choose MD file", "", filt)
        if path:
            edit.setText(path)

    def _run_md_trajectory(self):
        topology = self.md_topology_path.text().strip()
        trajectory = self.md_trajectory_path.text().strip()
        if not topology or not trajectory:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Select both an MD topology and trajectory file.")
            return
        outdir = os.path.join(os.path.expanduser("~"), "BIOINTELLIGENCE Data", "ensemble_docking", "md_analysis")
        selection = self.md_selection.text().strip() or "protein"
        def work():
            return ensemble.analyze_md_trajectory(topology, trajectory, outdir, selection)
        def done(result):
            self.analysis_report.setHtml(_pretty(result))
            self.analysis_status.setText(
                f'MD trajectory analysis complete: {result["frames"]} frames; {result["per_frame_csv"]}')
        self.run_job(work, (), done, busy="Analysing MD trajectory with MDTraj…")

    def _send_conformation_to_dynamics(self):
        receptors = getattr(self, "_ensemble_receptors", []) or []
        pdbs = [p for p in receptors if Path(p).suffix.lower() in {".pdb", ".ent"}]
        if not pdbs:
            QMessageBox.information(self, "BIOINTELLIGENCE",
                "The existing Dynamics module requires a PDB protein structure. PDBQT-only models cannot be sent.")
            return
        try:
            self.shell.md_panel.open_pdb(pdbs[0])
            from .shell import NAV_ITEMS
            self.shell.go(NAV_ITEMS.index("Dynamics"))
            QMessageBox.information(self, "BIOINTELLIGENCE",
                "The selected protein conformation was loaded into Dynamics. The current OpenMM workflow simulates the protein structure; ligand parameters are not included automatically.")
        except Exception as exc:
            QMessageBox.warning(self, "BIOINTELLIGENCE", explain_error(exc))

    def _open_interaction_heatmap(self):
        payload = getattr(self, "_ensemble_analysis_payload", None)
        path = payload.get("heat_html") if payload else None
        if not path or not os.path.isfile(path):
            QMessageBox.information(self, "BIOINTELLIGENCE",
                "Run full ensemble analysis first to generate the residue interaction heatmap.")
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    def _open_ensemble_viewer(self):
        payload = getattr(self, "_ensemble_analysis_payload", None)
        path = payload.get("viewer") if payload else None
        if not path or not os.path.isfile(path):
            QMessageBox.information(self, "BIOINTELLIGENCE",
                "Run full ensemble analysis first. A PDB-based 3D overlay viewer is generated by that analysis.")
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    # ------------------------------------------------------ stability tab
    # ------------------------------------------------------ staged precision
    def _tab_staged(self):
        """Screen many ligands cheaply, then refine the best of them."""
        page = QWidget()
        lay = QVBoxLayout(page)
        intro = QLabel(
            "Docks every ligand with fast settings, keeps the best fraction, "
            "and docks those again with settings tuned for accuracy — the "
            "funnel that Glide's SP and XP modes exist to support. Glide is "
            "commercial software and is not included here; this runs the same "
            "practice on this application's own engine, and reports what the "
            "funnel cost as well as what it found.")
        intro.setWordWrap(True)
        intro.setObjectName("hint")
        lay.addWidget(intro)

        box = QGroupBox("Ligands")
        form = QFormLayout(box)
        form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        self.staged_ligands = QPlainTextEdit()
        self.staged_ligands.setPlaceholderText(
            "One ligand per line, as  name = SMILES\n"
            "benzamidine = NC(=N)c1ccccc1\n"
            "aspirin = CC(=O)Oc1ccccc1C(=O)O\n"
            "\nA line with no name is numbered.")
        self.staged_ligands.setMinimumHeight(120)
        form.addRow("Ligand set", self.staged_ligands)
        lay.addWidget(box)

        settings = QGroupBox("The funnel")
        grid = QFormLayout(settings)
        grid.setRowWrapPolicy(QFormLayout.WrapLongRows)
        self.staged_fraction = QDoubleSpinBox()
        self.staged_fraction.setRange(0.01, 1.0)
        self.staged_fraction.setSingleStep(0.05)
        self.staged_fraction.setDecimals(2)
        self.staged_fraction.setValue(0.25)
        self.staged_fraction.setToolTip(
            "The share of ligands carried from the screen into the "
            "refinement. Never fewer than three, so a small set is not cut to "
            "nothing.")
        grid.addRow("Fraction refined", self.staged_fraction)

        self.staged_screen_conformers = QSpinBox()
        self.staged_screen_conformers.setRange(1, 64)
        self.staged_screen_conformers.setValue(3)
        self.staged_screen_restarts = QSpinBox()
        self.staged_screen_restarts.setRange(1, 200)
        self.staged_screen_restarts.setValue(4)
        screen_row = QHBoxLayout()
        screen_row.addWidget(QLabel("conformers"))
        screen_row.addWidget(self.staged_screen_conformers)
        screen_row.addWidget(QLabel("restarts"))
        screen_row.addWidget(self.staged_screen_restarts)
        screen_row.addStretch(1)
        grid.addRow("Screen effort", screen_row)

        self.staged_refine_conformers = QSpinBox()
        self.staged_refine_conformers.setRange(1, 256)
        self.staged_refine_conformers.setValue(12)
        self.staged_refine_restarts = QSpinBox()
        self.staged_refine_restarts.setRange(1, 500)
        self.staged_refine_restarts.setValue(20)
        refine_row = QHBoxLayout()
        refine_row.addWidget(QLabel("conformers"))
        refine_row.addWidget(self.staged_refine_conformers)
        refine_row.addWidget(QLabel("restarts"))
        refine_row.addWidget(self.staged_refine_restarts)
        refine_row.addStretch(1)
        grid.addRow("Refinement effort", refine_row)

        self.staged_check = QCheckBox(
            "Also dock every ligand at the refinement settings, to measure "
            "what the screen discarded")
        self.staged_check.setToolTip(
            "This undoes the saving the funnel exists to make, and it is the "
            "only way to find out how many good ligands the cheap stage threw "
            "away on this target. Worth doing once when setting up a screen.")
        grid.addRow("", self.staged_check)
        lay.addWidget(settings)

        actions = QHBoxLayout()
        self.btn_staged_run = QPushButton("Run the staged docking")
        self.btn_staged_run.setObjectName("primary")
        self.btn_staged_run.clicked.connect(self.run_staged)
        self.btn_staged_stop = QPushButton("Stop")
        self.btn_staged_stop.setEnabled(False)
        self.btn_staged_stop.clicked.connect(self.stop_staged)
        self.btn_staged_export = QPushButton("Export the table (CSV)")
        self.btn_staged_export.clicked.connect(self.export_staged)
        actions.addWidget(self.btn_staged_run)
        actions.addWidget(self.btn_staged_stop)
        actions.addWidget(self.btn_staged_export)
        actions.addStretch(1)
        lay.addLayout(actions)

        self.staged_status = QLabel(
            "Choose a receptor and a box on the Dock tab, then list the "
            "ligands above.")
        self.staged_status.setWordWrap(True)
        self.staged_status.setObjectName("hint")
        lay.addWidget(self.staged_status)

        self.staged_table = QTableWidget(0, 7)
        self.staged_table.setHorizontalHeaderLabels(
            ["Ligand", "Screen", "Screen rank", "Refined", "Refined rank",
             "Change", "Note"])
        self.staged_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeToContents)
        self.staged_table.horizontalHeader().setSectionResizeMode(
            6, QHeaderView.Stretch)
        self.staged_table.setMinimumHeight(200)
        lay.addWidget(self.staged_table, 2)

        self.staged_out = QTextBrowser()
        self.staged_out.setMinimumHeight(150)
        self.staged_out.setHtml(
            "<p style='color:#8899aa'>What the funnel cost, and what it "
            "cannot tell you, appear here.</p>")
        lay.addWidget(self.staged_out, 1)
        return page

    @staticmethod
    def parse_ligand_lines(text):
        """Read `name = SMILES` lines, numbering any line that has no name."""
        ligands = {}
        for number, raw in enumerate(str(text).splitlines(), start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if "=" in line:
                name, _, smiles = line.partition("=")
                name, smiles = name.strip(), smiles.strip()
            else:
                name, smiles = f"ligand {number}", line
            if not smiles:
                continue
            if name in ligands:
                name = f"{name} ({number})"
            ligands[name] = smiles
        return ligands

    def run_staged(self):
        try:
            receptor = self._receptor_atoms()
        except ValueError as problem:
            QMessageBox.information(self, "BIOINTELLIGENCE", str(problem))
            return
        ligands = self.parse_ligand_lines(self.staged_ligands.toPlainText())
        if len(ligands) < 2:
            QMessageBox.information(
                self, "BIOINTELLIGENCE",
                "List at least two ligands. With one there is nothing for a "
                "screen to rank, and the Dock tab is the better place for it.")
            return
        centre = (self.box_cx.value(), self.box_cy.value(), self.box_cz.value())
        size = (self.box_sx.value(), self.box_sy.value(), self.box_sz.value())
        stages = {
            "screen": {"conformers": self.staged_screen_conformers.value(),
                       "restarts": self.staged_screen_restarts.value()},
            "refine": {"conformers": self.staged_refine_conformers.value(),
                       "restarts": self.staged_refine_restarts.value()},
        }
        fraction = float(self.staged_fraction.value())
        check = self.staged_check.isChecked()
        self._stop_staged = False
        self.btn_staged_stop.setEnabled(True)
        self._staged_messages = []

        def note(message):
            self._staged_messages.append(message)

        def work():
            return staged.staged_dock(
                receptor, ligands, centre, size, keep_fraction=fraction,
                stages=stages, check_against_full=check, progress=note,
                should_stop=lambda: self._stop_staged)

        self.staged_status.setText(
            f"Screening {len(ligands)} ligand(s)...")
        self.run_job(work, (), self._staged_done,
                     busy="Screening, then refining the best...",
                     buttons=(self.btn_staged_run,))

    def stop_staged(self):
        self._stop_staged = True
        self.staged_status.setText("Stopping after the current ligand...")

    def _staged_done(self, report):
        self.btn_staged_stop.setEnabled(False)
        self._staged_report = report
        rows = report["ligands"]
        self.staged_table.setRowCount(len(rows))
        for index, row in enumerate(rows):
            note = row["error"] or ("refined" if row["carried_forward"]
                                    else "screened only")
            values = [row["ligand"],
                      "" if row["screen_score"] is None else f"{row['screen_score']:.3f}",
                      "" if row["screen_rank"] is None else str(row["screen_rank"]),
                      "" if row["refined_score"] is None else f"{row['refined_score']:.3f}",
                      "" if row["refined_rank"] is None else str(row["refined_rank"]),
                      "" if row["score_change"] is None else f"{row['score_change']:+.3f}",
                      note]
            for column, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                self.staged_table.setItem(index, column, item)
        self.staged_status.setText(" ".join(report["summary"][:3]))
        self.staged_out.setHtml(_pretty({
            "funnel": report["funnel"],
            "cost": report["cost"],
            "stages": report["stages"],
            "errors": report["errors"],
            "method": report["method"],
            "limitations": report["limitations"],
            "reference": report["reference"],
        }))
        if self.shell and getattr(self.shell, "project", None):
            self.shell.project.log_analysis(
                "Molecular Docking",
                f"Staged-precision docking: {report['ligand_count']} ligand(s)",
                params={"stages": report["stages"],
                        "keep_fraction": report["funnel"]["keep_fraction"],
                        "checked_against_refining_everything":
                            report["funnel"]["checked_against_refining_everything"]},
                result={"best_ligand": report["best_ligand"],
                        "best_score": report["best_score"],
                        "ligands_refined": report["cost"]["ligands_refined"],
                        "rank_agreement":
                            report["funnel"]["rank_agreement_on_the_refined_set"]},
                provenance=("AutoDock Vina scoring function as implemented in "
                            "core_dock_engine; see the report's sources."))
            self.shell.refresh_history()
        if self.shell:
            self.shell.set_status(
                f"Staged docking: {report['cost']['ligands_refined']} refined "
                f"of {report['cost']['ligands_screened']}")

    def export_staged(self):
        report = getattr(self, "_staged_report", None)
        if not report:
            QMessageBox.information(self, "BIOINTELLIGENCE",
                                    "Run a staged docking first.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Save the staged docking table", "staged_docking.csv",
            "CSV (*.csv)")
        if not isinstance(path, str) or not path:
            return
        import csv
        fields = ["ligand", "screen_score", "screen_rank", "carried_forward",
                  "refined_score", "refined_rank", "score_change",
                  "pose_count", "error"]
        with open(path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields,
                                    extrasaction="ignore", restval="")
            writer.writeheader()
            writer.writerows(report["ligands"])
        if self.shell:
            self.shell.set_status(f"Staged docking table written to {path}")

    # ---------------------------------------------------- interaction chemistry
    def _tab_interaction_chemistry(self):
        """Typed interactions for one pose, with the geometry that earned each label."""
        page = QWidget()
        lay = QVBoxLayout(page)
        intro = QLabel(
            "Profiles one pose with chemistry rather than distance: donors and "
            "acceptors are perceived, charges are set at a stated pH, polar "
            "hydrogens are placed, and every candidate is tested against "
            "published angle and offset criteria. Each row carries the geometry "
            "that passed, so a hydrogen bond can be checked rather than taken "
            "on trust.")
        intro.setWordWrap(True)
        intro.setObjectName("hint")
        lay.addWidget(intro)

        box = QGroupBox("What to profile")
        form = QFormLayout(box)
        form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        self.chem_source = QComboBox()
        self.chem_source.addItems([
            "The pose selected on the Dock tab",
            "A pose file on disk",
        ])
        self.chem_source.currentIndexChanged.connect(self._chem_source_changed)
        form.addRow("Pose", self.chem_source)

        pose_row = QHBoxLayout()
        self.chem_pose_path = QLineEdit()
        self.chem_pose_path.setPlaceholderText(
            "Pose file (.pdb, .sdf, .mol2 or .pdbqt)")
        self.chem_pose_path.setEnabled(False)
        chem_browse = QPushButton("Browse")
        chem_browse.clicked.connect(lambda: self._chem_pick_pose())
        self.chem_pose_browse = chem_browse
        chem_browse.setEnabled(False)
        pose_row.addWidget(self.chem_pose_path, 1)
        pose_row.addWidget(chem_browse)
        form.addRow("Pose file", pose_row)

        receptor_row = QHBoxLayout()
        self.chem_receptor = QLineEdit()
        self.chem_receptor.setPlaceholderText(
            "Leave empty to use the receptor from the Dock tab")
        receptor_browse = QPushButton("Browse")
        receptor_browse.clicked.connect(
            lambda: self._chem_pick(self.chem_receptor,
                                    "Structures (*.pdb *.ent);;All files (*)"))
        receptor_row.addWidget(self.chem_receptor, 1)
        receptor_row.addWidget(receptor_browse)
        form.addRow("Receptor", receptor_row)

        self.chem_smiles = QLineEdit()
        self.chem_smiles.setPlaceholderText(
            "Leave empty to use the ligand from the Dock tab")
        self.chem_smiles.setToolTip(
            "Bond orders cannot be recovered from coordinates alone. With the "
            "SMILES, aromatic rings and ionisable groups are known rather than "
            "inferred.")
        form.addRow("Ligand SMILES", self.chem_smiles)

        self.chem_ph = QDoubleSpinBox()
        self.chem_ph.setRange(0.0, 14.0)
        self.chem_ph.setSingleStep(0.1)
        self.chem_ph.setDecimals(1)
        self.chem_ph.setValue(7.4)
        form.addRow("pH for protonation", self.chem_ph)

        self.chem_waters = QCheckBox(
            "Include crystallographic waters as possible bridges")
        form.addRow("", self.chem_waters)
        lay.addWidget(box)

        actions = QHBoxLayout()
        self.btn_chem_run = QPushButton("Profile interactions")
        self.btn_chem_run.setObjectName("primary")
        self.btn_chem_run.clicked.connect(self.run_interaction_chemistry)
        self.btn_chem_check = QPushButton("Cross-check with PLIP and ProLIF")
        self.btn_chem_check.clicked.connect(self.cross_check_interactions)
        self.btn_chem_check.setEnabled(False)
        self.btn_chem_save = QPushButton("Save the complex")
        self.btn_chem_save.clicked.connect(self.save_interaction_complex)
        self.btn_chem_save.setEnabled(False)
        actions.addWidget(self.btn_chem_run)
        actions.addWidget(self.btn_chem_check)
        actions.addWidget(self.btn_chem_save)
        actions.addStretch(1)
        lay.addLayout(actions)

        self.chem_status = QLabel(
            "Dock something on the Dock tab, or choose a pose file, then "
            "profile it.")
        self.chem_status.setWordWrap(True)
        self.chem_status.setObjectName("hint")
        lay.addWidget(self.chem_status)

        self.chem_table = QTableWidget(0, 7)
        self.chem_table.setHorizontalHeaderLabels(
            ["Interaction", "Residue", "Protein atoms", "Ligand atoms",
             "Distance Å", "Angle °", "Geometry"])
        self.chem_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeToContents)
        self.chem_table.setMinimumHeight(220)
        lay.addWidget(self.chem_table, 2)

        self.chem_out = QTextBrowser()
        self.chem_out.setMinimumHeight(170)
        self.chem_out.setHtml(
            "<p style='color:#8899aa'>The criteria, their sources and what the "
            "result cannot tell you appear here.</p>")
        lay.addWidget(self.chem_out, 1)
        return page

    def _chem_source_changed(self, index):
        on_disk = index == 1
        self.chem_pose_path.setEnabled(on_disk)
        self.chem_pose_browse.setEnabled(on_disk)

    def _chem_pick(self, edit, filt):
        path, _ = QFileDialog.getOpenFileName(self, "Choose a file", "", filt)
        if isinstance(path, str) and path:
            edit.setText(path)

    def _chem_pick_pose(self):
        self._chem_pick(self.chem_pose_path,
                        "Poses (*.pdb *.sdf *.mol *.mol2 *.pdbqt);;All files (*)")

    def _chem_inputs(self):
        """Work out the receptor, the pose text and the SMILES, or explain why not."""
        receptor = self.chem_receptor.text().strip() or self.rec_path.text().strip()
        if not receptor:
            raise ValueError(
                "Choose a receptor: either on the Dock tab or in the Receptor "
                "box here.")
        if not os.path.exists(receptor):
            raise ValueError(f"There is no file at {receptor}.")
        smiles = self.chem_smiles.text().strip()
        if self.chem_source.currentIndex() == 1:
            path = self.chem_pose_path.text().strip()
            if not path:
                raise ValueError("Choose a pose file, or profile the pose "
                                 "selected on the Dock tab instead.")
            if not os.path.exists(path):
                raise ValueError(f"There is no file at {path}.")
            if path.lower().endswith(".pdbqt"):
                pose = ensemble.pdbqt_to_pdb_block(path)
            else:
                pose = path
            return receptor, pose, smiles, f"pose file {os.path.basename(path)}"
        pose = self.chosen_pose()
        if pose is None or not self.result:
            raise ValueError(
                "No docked pose to profile yet. Run a docking on the Dock tab "
                "first, or choose a pose file here.")
        text = engine.pose_pdb(pose, self.result["atoms"]["ligand"])
        ligand_text = self.lig_smiles.text().strip()
        if not smiles and ligand_text and not os.path.exists(ligand_text):
            smiles = ligand_text
        return receptor, text, smiles, f"docked pose {pose['rank']}"

    @staticmethod
    def _chem_atom_columns(record):
        """Split a record's atoms into the protein side and the ligand side.

        Which key holds which side depends on the interaction: a hydrogen bond
        names a donor and an acceptor and says which side donated, a salt
        bridge names a positive and a negative group, a stacking names two
        rings. Reading the keys without reading `*_side` would put the ligand's
        atoms in the residue column half the time.
        """
        kind = record["type"]
        side = record.get("donor_side") or record.get("cation_side")
        if kind == "hydrogen_bond":
            protein_key, ligand_key = (("acceptor_atoms", "donor_atoms")
                                       if side == "ligand" else
                                       ("donor_atoms", "acceptor_atoms"))
        elif kind == "salt_bridge":
            protein_key, ligand_key = (("negative_atoms", "positive_atoms")
                                       if side == "ligand" else
                                       ("positive_atoms", "negative_atoms"))
        elif kind == "pi_stacking":
            protein_key, ligand_key = "ring_a_atoms", "ring_b_atoms"
        elif kind == "cation_pi":
            protein_key, ligand_key = (("ring_atoms", "cation_atoms")
                                       if side == "ligand" else
                                       ("cation_atoms", "ring_atoms"))
        elif kind == "halogen_bond":
            protein_key, ligand_key = "acceptor_atoms", "halogen_atoms"
        elif kind == "metal_coordination":
            protein_key, ligand_key = "metal_atoms", "partner_atoms"
        else:
            protein_key, ligand_key = "residue_atoms", "ligand_atoms"
        return (", ".join(str(a) for a in record.get(protein_key, []) or []),
                ", ".join(str(a) for a in record.get(ligand_key, []) or []))

    def run_interaction_chemistry(self):
        try:
            receptor, pose, smiles, what = self._chem_inputs()
        except ValueError as problem:
            QMessageBox.information(self, "BIOINTELLIGENCE", str(problem))
            return
        ph = float(self.chem_ph.value())
        waters = self.chem_waters.isChecked()

        def work():
            report = chemistry.interactions(
                receptor, pose, ligand_smiles=smiles or None, ph=ph,
                include_waters=waters)
            complex_text = chemistry.complex_pdb(receptor, pose)
            return {"report": report, "what": what, "receptor": receptor,
                    "pose": pose, "smiles": smiles, "complex": complex_text}

        self.chem_status.setText(f"Profiling {what}...")
        self.run_job(work, (), self._interaction_chemistry_done,
                     busy="Perceiving chemistry and testing geometry...",
                     buttons=(self.btn_chem_run,))

    def _interaction_chemistry_done(self, payload):
        self._chem_payload = payload
        report = payload["report"]
        records = report["interactions"]
        self.chem_table.setRowCount(len(records))
        for row, record in enumerate(records):
            distance = next((record[key] for key in (
                "donor_acceptor_distance_A", "centroid_distance_A",
                "distance_A", "residue_water_distance_A") if key in record), "")
            angle = next((record[key] for key in (
                "donor_hydrogen_acceptor_angle_deg",
                "antecedent_donor_acceptor_angle_deg",
                "interplanar_angle_deg", "carbon_halogen_acceptor_angle_deg",
                "angle_at_water_deg") if key in record), "")
            protein_atoms, ligand_atoms = self._chem_atom_columns(record)
            values = [record["type"].replace("_", " "),
                      chemistry._residue_of(record),
                      protein_atoms, ligand_atoms,
                      str(distance), str(angle), record.get("geometry", "")]
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                self.chem_table.setItem(row, column, item)
        counts = ", ".join(f"{count} {name.replace('_', ' ')}"
                           for name, count in sorted(report["counts"].items()))
        self.chem_status.setText(
            f"{payload['what']}: {report['interaction_count']} interactions "
            f"across {report['residue_count']} residues"
            + (f" ({counts})." if counts else ".")
            + f" Hydrogens: {report['hydrogens']['protein']}.")
        self.chem_out.setHtml(_pretty({
            "method": report["method"],
            "limitations": report["limitations"],
            "pH": report["ph"],
            "hydrogens": report["hydrogens"],
            "notes": report["notes"],
            "criteria": report["criteria"],
            "reference": report["reference"],
        }))
        self.btn_chem_check.setEnabled(True)
        self.btn_chem_save.setEnabled(True)
        if self.shell:
            self.shell.set_status(
                f"Interaction chemistry: {report['interaction_count']} typed "
                "interactions")

    def cross_check_interactions(self):
        """Run PLIP and ProLIF over the same coordinates, if they are installed."""
        payload = getattr(self, "_chem_payload", None)
        if not payload:
            QMessageBox.information(self, "BIOINTELLIGENCE",
                                    "Profile a pose first.")
            return
        folder = os.path.join(os.path.expanduser("~"), "BIOINTELLIGENCE Data",
                              "docking", "cross_check")
        os.makedirs(folder, exist_ok=True)
        complex_path = os.path.join(folder, "complex.pdb")
        pose_path = os.path.join(folder, "pose.pdb")
        with open(complex_path, "w", encoding="utf-8") as handle:
            handle.write(payload["complex"])
        pose = payload["pose"]
        with open(pose_path, "w", encoding="utf-8") as handle:
            handle.write(pose if not os.path.exists(str(pose))
                         else open(str(pose), encoding="utf-8").read())
        report = payload["report"]
        smiles = payload["smiles"]
        receptor = payload["receptor"]

        def work():
            plip = chemistry.cross_check_with_plip(complex_path)
            prolif = chemistry.cross_check_with_prolif(
                receptor, pose_path, smiles or None)
            return {"plip": plip, "prolif": prolif,
                    "agreement_with_plip": chemistry.agreement(report, plip),
                    "agreement_with_prolif": chemistry.agreement(report, prolif),
                    "complex": complex_path}

        def done(outcome):
            self._chem_cross_check = outcome
            lines = []
            for name, key in (("PLIP", "plip"), ("ProLIF", "prolif")):
                result = outcome[key]
                if not result.get("available"):
                    lines.append(f"{name}: not installed. {result.get('reason', '')}")
                elif not result.get("ran"):
                    lines.append(f"{name}: installed but did not run. "
                                 f"{result.get('reason', '')}")
                else:
                    lines.append(f"{name} {result.get('version', '')}: "
                                 f"{sum(result['counts'].values())} interactions "
                                 f"across {len(result['residues'])} residues.")
            self.chem_status.setText("  ".join(lines))
            self.chem_out.setHtml(_pretty(outcome))
            if self.shell:
                self.shell.set_status("Cross-check finished")

        self.run_job(work, (), done,
                     busy="Running the independent profilers...",
                     buttons=(self.btn_chem_check,))

    def save_interaction_complex(self):
        payload = getattr(self, "_chem_payload", None)
        if not payload:
            QMessageBox.information(self, "BIOINTELLIGENCE",
                                    "Profile a pose first.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Save the receptor and pose together", "complex.pdb",
            "PDB (*.pdb)")
        if not isinstance(path, str) or not path:
            return
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(payload["complex"])
        if self.shell:
            self.shell.set_status(f"Complex written to {path}")

    def _tab_stability(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.addWidget(QLabel(
            "Push the chosen pose and re-optimise it. A pose that returns "
            "from most pushes sits in a sharp minimum; one that wanders, or "
            "that finds a better score, was not at the bottom."))
        box = QGroupBox("Pushes")
        form = QFormLayout(box)
        form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        self.st_trials = QSpinBox()
        self.st_trials.setRange(5, 500)
        self.st_trials.setValue(60)
        self.st_shift = QDoubleSpinBox()
        self.st_shift.setRange(0.1, 6.0)
        self.st_shift.setSingleStep(0.1)
        self.st_shift.setValue(1.0)
        self.st_turn = QDoubleSpinBox()
        self.st_turn.setRange(0.01, 1.5)
        self.st_turn.setSingleStep(0.05)
        self.st_turn.setDecimals(2)
        self.st_turn.setValue(0.25)
        form.addRow("Trials", self.st_trials)
        form.addRow("Displacement, standard deviation (A)", self.st_shift)
        form.addRow("Rotation, standard deviation (rad)", self.st_turn)
        lay.addWidget(box)
        run = QPushButton("Test the chosen pose")
        run.clicked.connect(self.run_stability)
        lay.addWidget(run)
        self.st_out = QTextBrowser()
        lay.addWidget(self.st_out, 1)
        return page

    # ------------------------------------------------------ live sim tab
    def _tab_simulate(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.addWidget(QLabel(
            "Sample the chosen pose at a temperature and watch it move. "
            "Steps are steps, not time: this is Monte Carlo on the docking "
            "score, not molecular dynamics."))
        box = QGroupBox("Run")
        form = QFormLayout(box)
        form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        self.mc_steps = QSpinBox()
        self.mc_steps.setRange(100, 2000000)
        self.mc_steps.setSingleStep(1000)
        self.mc_steps.setValue(40000)
        self.mc_temp = QDoubleSpinBox()
        self.mc_temp.setRange(1.0, 1000.0)
        self.mc_temp.setValue(300.0)
        self.mc_shift = QDoubleSpinBox()
        self.mc_shift.setRange(0.01, 2.0)
        self.mc_shift.setSingleStep(0.05)
        self.mc_shift.setValue(0.25)
        self.mc_turn = QDoubleSpinBox()
        self.mc_turn.setRange(0.005, 0.5)
        self.mc_turn.setSingleStep(0.01)
        self.mc_turn.setDecimals(3)
        self.mc_turn.setValue(0.06)
        self.mc_every = QSpinBox()
        self.mc_every.setRange(1, 5000)
        self.mc_every.setValue(50)
        form.addRow("Steps", self.mc_steps)
        form.addRow("Temperature (K)", self.mc_temp)
        form.addRow("Move size (A)", self.mc_shift)
        form.addRow("Turn size (rad)", self.mc_turn)
        form.addRow("Record every", self.mc_every)
        lay.addWidget(box)

        buttons = QHBoxLayout()
        self.btn_mc = QPushButton("Start")
        self.btn_mc.clicked.connect(self.run_mc)
        self.btn_mc_stop = QPushButton("Stop")
        self.btn_mc_stop.clicked.connect(self.stop_mc)
        self.btn_mc_stop.setEnabled(False)
        save_frames = QPushButton("Save the frames as PDB")
        save_frames.clicked.connect(self.save_frames)
        buttons.addWidget(self.btn_mc)
        buttons.addWidget(self.btn_mc_stop)
        buttons.addStretch(1)
        buttons.addWidget(save_frames)
        lay.addLayout(buttons)

        self.mc_bar = QProgressBar()
        self.mc_bar.setRange(0, 100)
        self.mc_bar.setValue(0)
        lay.addWidget(self.mc_bar)
        self.mc_live = QLabel("Not running.")
        self.mc_live.setObjectName("hint")
        lay.addWidget(self.mc_live)

        self.mc_plot = Plot(width=6.4, height=2.8)
        lay.addWidget(self.mc_plot)
        self.mc_out = QTextBrowser()
        lay.addWidget(self.mc_out, 1)
        return page

    # ---------------------------------------------------------- vina tab
    def _tab_vina(self):
        """The AutoDock Vina runner, which used to sit on the Discovery Lab
        page. One docking page, so it lives here."""
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.addWidget(QLabel(
            "Run AutoDock Vina on the same box as the Dock tab. Vina is a "
            "separate program with its own licence; nothing here installs it. "
            "It needs PDBQT input, which the button below prepares with Open "
            "Babel if that is installed."))

        box = QGroupBox("Vina")
        form = QFormLayout(box)
        form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        import shutil
        row = QHBoxLayout()
        self.vina_exe = QLineEdit(shutil.which("vina")
                                  or shutil.which("vina.exe") or "vina")
        browse = QPushButton("Browse")
        browse.clicked.connect(self.pick_vina)
        row.addWidget(self.vina_exe, 1)
        row.addWidget(browse)
        form.addRow("Executable", row)

        rec_row = QHBoxLayout()
        self.vina_rec = QLineEdit()
        self.vina_rec.setPlaceholderText("Receptor PDBQT")
        rec_pick = QPushButton("Browse")
        rec_pick.clicked.connect(
            lambda: self._pick_into(self.vina_rec, "Receptor PDBQT (*.pdbqt)"))
        rec_row.addWidget(self.vina_rec, 1)
        rec_row.addWidget(rec_pick)
        form.addRow("Receptor PDBQT", rec_row)

        lig_row = QHBoxLayout()
        self.vina_lig = QLineEdit()
        self.vina_lig.setPlaceholderText("Ligand PDBQT")
        lig_pick = QPushButton("Browse")
        lig_pick.clicked.connect(
            lambda: self._pick_into(self.vina_lig, "Ligand PDBQT (*.pdbqt)"))
        lig_row.addWidget(self.vina_lig, 1)
        lig_row.addWidget(lig_pick)
        form.addRow("Ligand PDBQT", lig_row)

        self.vina_exhaust = QSpinBox()
        self.vina_exhaust.setRange(1, 1024)
        self.vina_exhaust.setValue(8)
        self.vina_modes = QSpinBox()
        self.vina_modes.setRange(1, 50)
        self.vina_modes.setValue(9)
        self.vina_range = QDoubleSpinBox()
        self.vina_range.setRange(0.0, 100.0)
        self.vina_range.setDecimals(1)
        self.vina_range.setValue(3.0)
        self.vina_seed = QSpinBox()
        self.vina_seed.setRange(0, 2147483647)
        self.vina_seed.setSpecialValueText("Vina default")
        self.vina_ph = QDoubleSpinBox()
        self.vina_ph.setRange(0.0, 14.0)
        self.vina_ph.setDecimals(1)
        self.vina_ph.setValue(7.4)
        form.addRow("Exhaustiveness", self.vina_exhaust)
        form.addRow("Poses to return", self.vina_modes)
        form.addRow("Energy range (kcal/mol)", self.vina_range)
        form.addRow("Random seed", self.vina_seed)
        form.addRow("pH for preparation", self.vina_ph)
        lay.addWidget(box)

        lay.addWidget(QLabel(
            "The box comes from the Dock tab, so set it there."))

        buttons = QHBoxLayout()
        check = QPushButton("Check the installation")
        check.clicked.connect(self.check_vina)
        prepare = QPushButton("Prepare PDBQT from the Dock tab files")
        prepare.clicked.connect(self.prepare_pdbqt)
        self.btn_vina_run = QPushButton("Run Vina")
        self.btn_vina_run.clicked.connect(self.run_vina)
        buttons.addWidget(check)
        buttons.addWidget(prepare)
        buttons.addWidget(self.btn_vina_run)
        buttons.addStretch(1)
        lay.addLayout(buttons)

        self.vina_out = QTextBrowser()
        lay.addWidget(self.vina_out, 1)
        return page

    # -------------------------------------------------------- limits tab
    def _tab_limits(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        text = QTextBrowser()
        text.setHtml("""
<h3>What this page can and cannot tell you</h3>
<p>The search is a real one and it finds poses. What it does not do is
predict how tightly anything binds.</p>
<h4>The score</h4>
<ul>
<li>It is the published AutoDock Vina scoring function, implemented here
independently. It has <b>not</b> been benchmarked against Vina's own output
or against measured affinities, so a number from here and a number from Vina
are not interchangeable.</li>
<li>It is useful for ranking poses of one ligand in one pocket. Comparing
scores <i>between</i> different ligands is on much weaker ground, and
comparing them between different proteins is weaker still.</li>
<li>It is not a binding free energy, a K<sub>d</sub>, an IC<sub>50</sub> or a
&Delta;G of binding, whatever its units look like. Do not quote it as one.</li>
</ul>
<h4>The search</h4>
<ul>
<li>The receptor does not move. No side-chain rotation, no backbone shift, no
induced fit, no pocket that opens on binding.</li>
<li>Each ligand conformer is rigid while it is placed. If the shape the
ligand actually adopts when bound is not among the conformers generated, the
search cannot find it.</li>
<li>Water, ions and cofactors are left out unless you keep them, and a pose
that depends on a bridging water will be wrong without it.</li>
<li>Protonation is taken as given. Nothing here decides the charge state of
a histidine, an acid or an amine at your pH.</li>
<li>Entropy, desolvation and polarisation are only in the score as whatever
those five fitted terms happen to absorb.</li>
</ul>
<h4>The simulations</h4>
<ul>
<li><b>Pose stability</b> measures the shape of the scoring surface around a
pose. A sharp minimum of an approximate score is still only that.</li>
<li><b>Live simulation</b> is Metropolis Monte Carlo on the same score with
the ligand rigid. There is no solvent, no flexibility and no equation of
motion, so steps are not time, and nothing it reports is a rate, a residence
time or any other kinetic quantity.</li>
<li>Neither is molecular dynamics. An all-atom dynamics run on a complex
needs ligand force-field parameters, which this copy does not carry.</li>
</ul>
<h4>What to do with a result</h4>
<p>Treat a pose as a hypothesis about geometry that tells you which residues
to mutate, which contacts to test, and which analogue to try next. It is a
starting point for an experiment, not a substitute for one.</p>
""")
        lay.addWidget(text, 1)
        return page

    # ------------------------------------------------------------ actions
    def pick_receptor(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Receptor", "", "Structures (*.pdb *.ent);;All files (*)")
        if path:
            self.rec_path.setText(path)
            self.box_whole()

    def pick_ligand(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Ligand", "",
            "Ligands (*.sdf *.mol *.mol2 *.pdb *.smi);;All files (*)")
        if path:
            self.lig_smiles.setText(path)

    def pick_vina(self):
        path, _ = QFileDialog.getOpenFileName(self, "Vina executable")
        if path:
            self.vina_exe.setText(path)

    def receptor_from_structure(self):
        structure = getattr(getattr(self.shell, "struct_panel", None), "st", None)
        if structure is None:
            QMessageBox.information(
                self, "BIOINTELLIGENCE",
                "Load or predict a structure on the Structure page first, "
                "then come back.")
            return
        folder = os.path.join(os.path.expanduser("~"), "BIOINTELLIGENCE Data",
                              "docking")
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, f"{structure.title or 'receptor'}.pdb")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(structure.pdb_text)
        self.rec_path.setText(path)
        self.box_whole()

    def _receptor_atoms(self):
        path = self.rec_path.text().strip()
        if not path:
            raise ValueError("Choose a receptor PDB file first.")
        if not os.path.exists(path):
            raise ValueError(f"There is no file at {path}.")
        return engine.read_receptor(path,
                                    keep_waters=self.keep_water.isChecked(),
                                    keep_hetatm=self.keep_het.isChecked())

    def box_whole(self):
        try:
            atoms = self._receptor_atoms()
        except ValueError as problem:
            QMessageBox.information(self, "BIOINTELLIGENCE", str(problem))
            return
        low = atoms.coords.min(axis=0)
        high = atoms.coords.max(axis=0)
        centre = (low + high) / 2.0
        size = (high - low) + 6.0
        for spin, value in zip((self.box_cx, self.box_cy, self.box_cz), centre):
            spin.setValue(float(value))
        for spin, value in zip((self.box_sx, self.box_sy, self.box_sz), size):
            spin.setValue(min(60.0, float(value)))
        self.dock_progress.setText(
            f"Box covers the whole protein: {len(atoms)} atoms. A box this "
            "size searches slowly — centre it on a pocket when you know one.")

    def find_sites(self):
        path = self.rec_path.text().strip()
        if not path or not os.path.exists(path):
            QMessageBox.information(self, "BIOINTELLIGENCE",
                                    "Choose a receptor PDB file first.")
            return
        try:
            found = vina.ligand_residues(path)
        except Exception as problem:
            QMessageBox.warning(self, "BIOINTELLIGENCE", explain_error(problem))
            return
        self.site_box.clear()
        if not found:
            self.site_box.addItem("No bound ligand in this file")
            self.dock_progress.setText(
                "No HETATM group large enough to look like a bound ligand. "
                "Centre the box yourself, or cover the whole protein.")
            return
        for item in found:
            label = (f"{item.get('residue_name')} {item.get('chain', '')}"
                     f"{item.get('residue_number', '')} "
                     f"({item.get('atom_count', '?')} atoms)")
            self.site_box.addItem(label.strip(), item)
        self.dock_progress.setText(
            f"{len(found)} bound group(s) found. Choose one and centre on it.")

    def box_from_site(self):
        item = self.site_box.currentData()
        if not item:
            QMessageBox.information(
                self, "BIOINTELLIGENCE",
                "Press 'Find bound ligands' first, then choose one.")
            return
        try:
            found = vina.box_from_ligand(
                self.rec_path.text().strip(), item.get("residue_name", ""),
                chain=item.get("chain", "") or "")
        except Exception as problem:
            QMessageBox.warning(self, "BIOINTELLIGENCE", explain_error(problem))
            return
        centre = found.get("center") or found.get("centre")
        size = found.get("size")
        if centre:
            for spin, value in zip((self.box_cx, self.box_cy, self.box_cz),
                                   centre):
                spin.setValue(float(value))
        if size:
            for spin, value in zip((self.box_sx, self.box_sy, self.box_sz),
                                   size):
                spin.setValue(max(6.0, min(60.0, float(value))))
        self.dock_progress.setText(
            f"Box centred on {item.get('residue_name')}. That group is still "
            "in the receptor unless you left HETATM records out — which is "
            "the default, so by default it is not.")

    # ----------------------------------------------------------- the dock
    def run_dock(self):
        try:
            receptor = self._receptor_atoms()
        except ValueError as problem:
            QMessageBox.information(self, "BIOINTELLIGENCE", str(problem))
            return
        ligand = self.lig_smiles.text().strip()
        if not ligand:
            QMessageBox.information(
                self, "BIOINTELLIGENCE",
                "Give a ligand: a SMILES string, or a file with 3D "
                "coordinates.")
            return
        self.receptor = receptor
        self._stop_dock = False
        centre = (self.box_cx.value(), self.box_cy.value(), self.box_cz.value())
        size = (self.box_sx.value(), self.box_sy.value(), self.box_sz.value())
        self.btn_dock_stop.setEnabled(True)
        self._messages = []

        def note(message):
            self._messages.append(message)

        def work():
            return engine.dock(
                receptor, ligand, centre, size,
                conformers=self.n_conformers.value(),
                restarts=self.n_restarts.value(),
                keep_poses=self.keep_n.value(),
                spacing=self.spacing.value(),
                progress=note,
                should_stop=lambda: self._stop_dock)

        self.dock_progress.setText("Searching...")
        self.run_job(work, (), self._docked, busy="Docking...",
                     buttons=(self.btn_dock,))

    def stop_dock(self):
        self._stop_dock = True
        self.dock_progress.setText("Stopping after the current start...")

    def _docked(self, outcome):
        self.btn_dock_stop.setEnabled(False)
        if outcome.get("stopped"):
            self.dock_progress.setText("Stopped. Nothing was kept.")
            return
        self.result = outcome
        poses = outcome.get("poses") or []
        self.pose_table.setRowCount(len(poses))
        for row, pose in enumerate(poses):
            values = [str(pose["rank"]),
                      f"{pose['score_kcal_per_mol']:.3f}",
                      ("—" if not pose.get("difference_from_best")
                       else f"+{pose['difference_from_best']:.3f}"),
                      str(pose["conformer"]),
                      ", ".join(f"{v:.1f}" for v in pose["centre_of_mass"])]
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                self.pose_table.setItem(row, column, item)
        if poses:
            self.pose_table.selectRow(0)
        self.dock_progress.setText(
            f"{len(poses)} pose(s) kept from "
            f"{outcome['conformers_searched']} conformer(s) x "
            f"{outcome['starts_per_conformer']} starts.")
        self.dock_out.setHtml(_pretty(outcome))
        if self.shell:
            self.shell.set_status(f"Docking done: {len(poses)} poses")

    def _pose_chosen(self):
        pose = self.chosen_pose()
        if pose is None or not self.result:
            return
        contacts = {}
        try:
            receptor = self.result["atoms"]["receptor"]
            near = self._contacts(pose, receptor)
            contacts = {"residues_within_4A": near}
        except Exception:
            contacts = {}
        if contacts and self.shell:
            self.shell.set_status(
                f"Pose {pose['rank']}: {len(contacts['residues_within_4A'])} "
                "receptor atoms within 4 A")

    @staticmethod
    def _contacts(pose, receptor, cutoff=4.0):
        import numpy as np
        coords = pose["coords"]
        close = []
        for index, position in enumerate(receptor.coords):
            distance = float(np.sqrt(((coords - position) ** 2).sum(axis=1)).min())
            if distance <= cutoff:
                name = (receptor.names[index] if index < len(receptor.names)
                        else "?")
                close.append({"atom": name, "distance": round(distance, 2)})
        close.sort(key=lambda item: item["distance"])
        return close[:40]

    def chosen_pose(self):
        if not self.result or not self.result.get("poses"):
            return None
        row = self.pose_table.currentRow()
        poses = self.result["poses"]
        if row < 0 or row >= len(poses):
            return poses[0]
        return poses[row]

    def save_pose(self):
        pose = self.chosen_pose()
        if pose is None:
            QMessageBox.information(self, "BIOINTELLIGENCE",
                                    "Dock something first.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Save the pose", f"pose_{pose['rank']}.pdb", "PDB (*.pdb)")
        if not path:
            return
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(engine.pose_pdb(pose, self.result["atoms"]["ligand"]))
        if self.shell:
            self.shell.set_status(f"Pose written to {path}")

    def pose_to_structure(self):
        pose = self.chosen_pose()
        if pose is None:
            QMessageBox.information(self, "BIOINTELLIGENCE",
                                    "Dock something first.")
            return
        panel = getattr(self.shell, "struct_panel", None)
        if panel is None or not hasattr(panel, "show_structure"):
            QMessageBox.information(
                self, "BIOINTELLIGENCE",
                "Save the pose and open it on the Structure page — this build "
                "has no direct hand-off.")
            return
        # Receptor plus the pose in one file, so the Structure page shows the
        # complex rather than either half of it.
        with open(self.rec_path.text().strip(), encoding="utf-8",
                  errors="replace") as handle:
            receptor_text = handle.read()
        ligand_text = engine.pose_pdb(pose, self.result["atoms"]["ligand"])
        kept = [line for line in receptor_text.splitlines()
                if not line.startswith(("END", "CONECT", "MASTER"))]
        combined = "\n".join(kept) + "\n" + ligand_text
        folder = os.path.join(os.path.expanduser("~"), "BIOINTELLIGENCE Data",
                              "docking")
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, f"complex_pose_{pose['rank']}.pdb")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(combined)
        try:
            panel.open_file(path)
        except Exception as problem:
            QMessageBox.warning(self, "BIOINTELLIGENCE", explain_error(problem))
            return
        if self.shell is not None and hasattr(self.shell, "go"):
            from .shell import PAGE_INDEX
            index = PAGE_INDEX.get("Structure")
            if index is not None:
                self.shell.go(index)

    # ------------------------------------------------------- stability run
    def run_stability(self):
        pose = self.chosen_pose()
        if pose is None or not self.result:
            QMessageBox.information(self, "BIOINTELLIGENCE",
                                    "Dock something first, then choose a pose.")
            return
        grids = self.result.get("grids")
        ligand = self.result["atoms"]["ligand"]
        receptor = self.result["atoms"]["receptor"]

        def work():
            return engine.simulate_pose(
                pose, receptor, ligand, grids,
                perturbations=self.st_trials.value(),
                displacement=self.st_shift.value(),
                rotation=self.st_turn.value())

        self.run_job(work, (),
                     lambda out: self.st_out.setHtml(_pretty(out)),
                     busy="Pushing the pose...")

    # ------------------------------------------------------------- the MC
    def run_mc(self):
        pose = self.chosen_pose()
        if pose is None or not self.result:
            QMessageBox.information(self, "BIOINTELLIGENCE",
                                    "Dock something first, then choose a pose.")
            return
        self._stop_mc = False
        self._mc_live = []
        self.btn_mc.setEnabled(False)
        self.btn_mc_stop.setEnabled(True)
        self.mc_bar.setValue(0)
        total = self.mc_steps.value()
        grids = self.result.get("grids")
        ligand = self.result["atoms"]["ligand"]

        def frame(info):
            # Collected on the worker thread, drained by the timer below, so
            # the view updates while the run is still going.
            self._mc_live.append((info["step"], info["score"],
                                  info["displacement"]))

        def work():
            return engine.mc_simulation(
                pose, ligand, grids,
                steps=total, temperature=self.mc_temp.value(),
                step_angstrom=self.mc_shift.value(),
                step_radian=self.mc_turn.value(),
                record_every=self.mc_every.value(),
                should_stop=lambda: self._stop_mc,
                on_frame=frame)

        self._mc_timer = QTimer(self)
        # A full redraw of the plot is not cheap, and the run is on a worker
        # thread: refreshing four times a second was spending more time
        # drawing than sampling.
        self._mc_timer.setInterval(600)
        self._mc_timer.timeout.connect(lambda: self._mc_tick(total))
        self._mc_timer.start()
        self.run_job(work, (), self._mc_done, busy="Sampling...")

    def _mc_tick(self, total):
        if not self._mc_live:
            return
        steps = [row[0] for row in self._mc_live]
        scores = [row[1] for row in self._mc_live]
        distances = [row[2] for row in self._mc_live]
        self.mc_bar.setValue(int(100 * steps[-1] / max(1, total)))
        self.mc_live.setText(
            f"Step {steps[-1]:,} of {total:,}  •  score {scores[-1]:.2f} "
            f"kcal/mol  •  {distances[-1]:.2f} A from the starting pose")
        axis = self.mc_plot.fresh()
        axis.plot(steps, scores, lw=1.0, color="#1f77b4", label="score")
        axis.set_xlabel("Monte Carlo step (not time)")
        axis.set_ylabel("score (kcal/mol)", color="#1f77b4")
        twin = axis.twinx()
        twin.plot(steps, distances, lw=1.0, color="#d62728",
                  label="displacement")
        twin.set_ylabel("RMSD from the start (A)", color="#d62728")
        self.mc_plot.draw_idle()

    def stop_mc(self):
        self._stop_mc = True
        self.mc_live.setText("Stopping...")

    def _mc_done(self, outcome):
        if self._mc_timer is not None:
            self._mc_timer.stop()
            self._mc_timer = None
        self.btn_mc.setEnabled(True)
        self.btn_mc_stop.setEnabled(False)
        self._mc_frames = outcome.get("frames") or []
        self.mc_bar.setValue(100)
        trace = outcome.get("trace") or {}
        if trace.get("step"):
            axis = self.mc_plot.fresh()
            axis.plot(trace["step"], trace["score"], lw=1.0, color="#1f77b4")
            axis.set_xlabel("Monte Carlo step (not time)")
            axis.set_ylabel("score (kcal/mol)", color="#1f77b4")
            twin = axis.twinx()
            twin.plot(trace["step"], trace["displacement"], lw=1.0,
                      color="#d62728")
            twin.set_ylabel("RMSD from the start (A)", color="#d62728")
            self.mc_plot.draw_idle()
        self.mc_live.setText(
            f"Finished: {outcome.get('steps_run', 0):,} steps, "
            f"{outcome.get('frames_recorded', 0)} frames, acceptance "
            f"{outcome.get('acceptance_rate')}")
        self.mc_out.setHtml(_pretty(outcome))

    def save_frames(self):
        if not self._mc_frames:
            QMessageBox.information(self, "BIOINTELLIGENCE",
                                    "Run the simulation first.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Save the frames", "mc_frames.pdb", "PDB (*.pdb)")
        if not path:
            return
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(engine.frames_pdb(self._mc_frames,
                                           self.result["atoms"]["ligand"]))
        if self.shell:
            self.shell.set_status(f"{len(self._mc_frames)} frames written")

    # -------------------------------------------------------------- vina
    def _pick_into(self, edit, filt):
        path, _ = QFileDialog.getOpenFileName(self, "Choose a file", "", filt)
        if path:
            edit.setText(path)

    def check_vina(self):
        import shutil
        wanted = self.vina_exe.text().strip()
        found = shutil.which(wanted) or (wanted if os.path.isfile(wanted)
                                         else None)
        if not found:
            self.vina_out.setHtml(
                "<p><b>Not found.</b> AutoDock Vina is a separate program and "
                "is not installed here. The Dock tab does not need it.</p>"
                "<p>If you install it, put the executable on your PATH or "
                "give its full path above.</p>")
            return
        version = vina.tool_version(found)
        reference = vina.VINA_REFERENCE
        self.vina_out.setHtml(
            f"<p><b>Found:</b> {html.escape(found)}</p>"
            f"<p><b>Version reported:</b> {html.escape(str(version))}</p>"
            "<p>Scores from Vina and from the Dock tab are not "
            "interchangeable. Both use the same published function, but the "
            "Dock tab is a separate implementation that has not been "
            "benchmarked against Vina.</p>"
            f"<p style='color:#667'>{html.escape(reference['authors'])}. "
            f"{html.escape(reference['title'])}. "
            f"{html.escape(reference['journal'])} {reference['year']}; "
            f"{html.escape(str(reference['volume']))}:"
            f"{html.escape(str(reference['pages']))}. "
            f"doi:{html.escape(reference['doi'])}</p>")

    def prepare_pdbqt(self):
        """Convert the Dock tab's receptor and ligand to PDBQT."""
        receptor = self.rec_path.text().strip()
        ligand = self.lig_smiles.text().strip()
        if not receptor or not os.path.isfile(receptor):
            QMessageBox.information(
                self, "BIOINTELLIGENCE",
                "Choose a receptor file on the Dock tab first.")
            return
        if not ligand or not os.path.isfile(ligand):
            QMessageBox.information(
                self, "BIOINTELLIGENCE",
                "Vina needs a ligand file, not a SMILES string. Save the "
                "ligand as .sdf or .mol and choose it on the Dock tab.")
            return
        folder = os.path.join(os.path.expanduser("~"), "BIOINTELLIGENCE Data",
                              "docking")
        os.makedirs(folder, exist_ok=True)
        rec_out = os.path.join(folder, "receptor.pdbqt")
        lig_out = os.path.join(folder, "ligand.pdbqt")

        def work():
            first = vina.prepare_pdbqt(
                receptor, rec_out, is_receptor=True, ph=self.vina_ph.value(),
                keep_waters=self.keep_water.isChecked())
            second = vina.prepare_pdbqt(
                ligand, lig_out, is_receptor=False, ph=self.vina_ph.value())
            return {"receptor": first, "ligand": second}

        def done(outcome):
            self.vina_rec.setText(rec_out)
            self.vina_lig.setText(lig_out)
            self.vina_out.setHtml(_pretty(outcome))

        self.run_job(work, (), done, busy="Preparing PDBQT...")

    def run_vina(self):
        receptor = self.vina_rec.text().strip()
        ligand = self.vina_lig.text().strip()
        if not receptor or not ligand:
            QMessageBox.information(
                self, "BIOINTELLIGENCE",
                "Give a receptor and a ligand PDBQT, or press 'Prepare "
                "PDBQT' to make them from the Dock tab files.")
            return
        folder = os.path.join(os.path.expanduser("~"), "BIOINTELLIGENCE Data",
                              "docking")
        os.makedirs(folder, exist_ok=True)
        output = os.path.join(folder, "vina_out.pdbqt")
        centre = (self.box_cx.value(), self.box_cy.value(), self.box_cz.value())
        size = (self.box_sx.value(), self.box_sy.value(), self.box_sz.value())
        seed = self.vina_seed.value() or None
        try:
            args = vina.build_vina_command(
                self.vina_exe.text().strip(), receptor, ligand, output,
                centre, size, exhaustiveness=self.vina_exhaust.value(),
                num_modes=self.vina_modes.value(),
                energy_range=self.vina_range.value(), seed=seed)
        except Exception as problem:
            QMessageBox.warning(self, "BIOINTELLIGENCE", explain_error(problem))
            return

        def done(outcome):
            outcome = dict(outcome)
            outcome["limitations"] = vina.SCORE_LIMITATIONS
            self.vina_out.setHtml(_pretty(outcome))
            if self.shell:
                self.shell.set_status(
                    f"Vina finished with code {outcome.get('returncode')}")

        self.run_job(lambda: vina.run_vina(args, output), (), done,
                     busy="Running Vina...", buttons=(self.btn_vina_run,))
