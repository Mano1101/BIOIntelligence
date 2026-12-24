"""MODULE 14 — Small-molecule properties and drug-likeness (RDKit)."""
from __future__ import annotations

import json

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QMessageBox, QPlainTextEdit, QPushButton, QSplitter, QTableWidget, QTableWidgetItem,
    QTabWidget, QTextBrowser, QVBoxLayout, QWidget,
)

from . import core_chem as cc
from . import core_data as cd
from .widgets import JobMixin, Plot, explain_error, safe_name
from .ui_tabs import ScrollTabWidget, ScrollSplitter
from .mod_nim_panel import NimPanel


class ChemPanel(QWidget, JobMixin):
    TITLE = "Chemistry"

    def __init__(self, shell):
        super().__init__()
        self.shell = shell
        self.mol = None
        self.desc = None
        self.sim_rows = []
        self.batch_compounds = []
        self.batch_rows = []
        self.sub_rows = []
        self._build()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        h = QLabel("Small-molecule Chemistry")
        h.setObjectName("h1")
        root.addWidget(h)
        sub = QLabel("Physicochemical descriptors, drug-likeness rules and structural similarity "
                     "for a compound. Runs offline.")
        sub.setObjectName("hint")
        sub.setWordWrap(True)
        root.addWidget(sub)

        bar = QHBoxLayout()
        bar.addWidget(QLabel("Structure"))
        self.smiles = QLineEdit()
        self.smiles.setPlaceholderText("SMILES, InChI or paste a molblock below — "
                                       "e.g. CC(=O)Oc1ccccc1C(=O)O")
        self.smiles.returnPressed.connect(self.analyse)
        bar.addWidget(self.smiles, 1)
        self.btn = QPushButton("Analyse")
        self.btn.setObjectName("primary")
        self.btn.clicked.connect(self.analyse)
        bar.addWidget(self.btn)
        bar.addWidget(QLabel("Examples"))
        self.ex_box = QComboBox()
        self.ex_box.addItem("—", "")
        for k, v in cc.EXAMPLES.items():
            self.ex_box.addItem(k, v)
        self.ex_box.currentIndexChanged.connect(self._pick_example)
        bar.addWidget(self.ex_box)
        root.addWidget(_row(bar))

        split = ScrollSplitter(Qt.Horizontal)
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 6, 8, 0)
        self.image = QLabel("No structure loaded")
        self.image.setAlignment(Qt.AlignCenter)
        self.image.setMinimumHeight(300)
        self.image.setStyleSheet("background:white;border:1px solid #27506d;border-radius:8px;color:#55606a;")
        ll.addWidget(self.image)
        br = QHBoxLayout()
        b = QPushButton("Save image")
        b.clicked.connect(self.save_image)
        br.addWidget(b)
        b = QPushButton("Export 3D (.mol)")
        b.clicked.connect(self.export_3d)
        br.addWidget(b)
        ll.addLayout(br)
        ll.addWidget(QLabel("<b>Molblock / multi-line input</b>"))
        self.block = QPlainTextEdit()
        self.block.setPlaceholderText("Paste a molblock here instead of using the box above.")
        self.block.setMaximumHeight(110)
        self.block.setStyleSheet("font-family: Consolas, 'DejaVu Sans Mono', monospace;")
        ll.addWidget(self.block)
        b = QPushButton("Analyse molblock")
        b.clicked.connect(lambda: self.analyse(from_block=True))
        ll.addWidget(b)
        split.addWidget(left)

        self.tabs = ScrollTabWidget()
        self.props = QTextBrowser()
        self.props.setHtml("<p style='color:#8899aa'>Enter a structure and press Analyse.</p>")
        self.tabs.addTab(self.props, "Properties")
        self.rules = QTextBrowser()
        self.tabs.addTab(self.rules, "Drug-likeness")
        self.radar = Plot(height=3.4)
        self.tabs.addTab(self.radar, "Property profile")
        self.tabs.addTab(self._similarity_tab(), "Similarity")
        self.tabs.addTab(self._batch_tab(), "Batch screening")
        self.tabs.addTab(self._substructure_tab(), "Substructure search")
        self.notes = QTextBrowser()
        self.notes.setHtml(_NOTES)
        self.tabs.addTab(self.notes, "What these numbers mean")
        self.tabs.addTab(NimPanel("genmol", self.shell), "GenMol (NVIDIA)")
        self.tabs.addTab(NimPanel("molmim", self.shell), "MolMIM (NVIDIA)")
        split.addWidget(self.tabs)
        split.setSizes([450, 840])
        split.setChildrenCollapsible(False)
        root.addWidget(split, 1)

    def _similarity_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(QLabel("<b>Compare the loaded molecule against a list</b>"))
        hint = QLabel("One per line: 'name, SMILES'. Tanimoto similarity on Morgan "
                      "(ECFP4-like) fingerprints.")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        self.sim_text = QPlainTextEdit(
            "Salicylic acid, OC(=O)c1ccccc1O\n"
            "Ibuprofen, CC(C)Cc1ccc(C(C)C(=O)O)cc1\n"
            "Paracetamol, CC(=O)Nc1ccc(O)cc1\n"
            "Caffeine, Cn1cnc2c1c(=O)n(C)c(=O)n2C")
        self.sim_text.setStyleSheet("font-family: Consolas, 'DejaVu Sans Mono', monospace;")
        lay.addWidget(self.sim_text, 1)
        r = QHBoxLayout()
        b = QPushButton("Load list from file...")
        b.clicked.connect(self.load_sim_list)
        r.addWidget(b)
        b = QPushButton("Compare")
        b.setObjectName("primary")
        b.clicked.connect(self.run_similarity)
        r.addWidget(b, 1)
        b = QPushButton("Export CSV")
        b.clicked.connect(self.export_similarity)
        r.addWidget(b)
        lay.addLayout(r)
        self.sim_table = QTableWidget(0, 4)
        self.sim_table.setHorizontalHeaderLabels(["Name", "Tanimoto", "MW", "logP"])
        self.sim_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.sim_table.verticalHeader().hide()
        self.sim_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        lay.addWidget(self.sim_table, 1)
        return w

    def _batch_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        top = QHBoxLayout()
        self.batch_path = QLabel("No compound file loaded")
        self.batch_path.setObjectName("hint")
        top.addWidget(self.batch_path, 1)
        b = QPushButton("Load CSV / TSV / SDF / MOL / TXT")
        b.clicked.connect(self.load_batch_file)
        top.addWidget(b)
        b = QPushButton("Analyse all")
        b.setObjectName("primary")
        b.clicked.connect(self.run_batch)
        top.addWidget(b)
        lay.addLayout(top)
        self.batch_3d = QCheckBox("Generate 3D conformers on SDF export (slower)")
        lay.addWidget(self.batch_3d)
        actions = QHBoxLayout()
        b = QPushButton("Export descriptor CSV")
        b.clicked.connect(self.export_batch_csv)
        actions.addWidget(b)
        b = QPushButton("Export valid structures as SDF")
        b.clicked.connect(self.export_batch_sdf)
        actions.addWidget(b)
        lay.addLayout(actions)
        self.batch_status = QLabel("Import a compound collection to calculate descriptors in batch.")
        self.batch_status.setObjectName("hint")
        self.batch_status.setWordWrap(True)
        lay.addWidget(self.batch_status)
        self.batch_table = QTableWidget(0, 12)
        self.batch_table.setHorizontalHeaderLabels([
            "Name", "Formula", "SMILES", "MW", "logP", "TPSA", "HBD", "HBA",
            "Rot. bonds", "QED", "InChIKey", "Status"
        ])
        self.batch_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.batch_table.verticalHeader().hide()
        self.batch_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        lay.addWidget(self.batch_table, 1)
        return w

    def _substructure_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(QLabel("<b>SMARTS substructure search</b>"))
        self.smarts_input = QLineEdit("c1ccccc1")
        self.smarts_input.setPlaceholderText("SMARTS pattern, e.g. c1ccccc1")
        lay.addWidget(self.smarts_input)
        hint = QLabel("Search the loaded batch collection or paste a list below as 'name, SMILES'. "
                      "SMARTS is a query language, not ordinary SMILES.")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        self.sub_text = QPlainTextEdit(
            "Aspirin, CC(=O)Oc1ccccc1C(=O)O\n"
            "Caffeine, Cn1cnc2c1c(=O)n(C)c(=O)n2C\n"
            "Paracetamol, CC(=O)Nc1ccc(O)cc1")
        lay.addWidget(self.sub_text, 1)
        row = QHBoxLayout()
        self.sub_chiral = QCheckBox("Use stereochemistry")
        row.addWidget(self.sub_chiral)
        b = QPushButton("Search substructure")
        b.setObjectName("primary")
        b.clicked.connect(self.run_substructure)
        row.addWidget(b)
        b = QPushButton("Export CSV")
        b.clicked.connect(self.export_substructure)
        row.addWidget(b)
        lay.addLayout(row)
        self.sub_table = QTableWidget(0, 4)
        self.sub_table.setHorizontalHeaderLabels(["Compound", "Match", "Match count", "Error"])
        self.sub_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.sub_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        lay.addWidget(self.sub_table, 1)
        return w

    # ---------------------------------------------------------------- flow
    def _pick_example(self):
        smi = self.ex_box.currentData()
        if smi:
            self.smiles.setText(smi)
            self.analyse()

    def analyse(self, from_block: bool = False):
        text = self.block.toPlainText() if from_block else self.smiles.text()
        try:
            mol = cc.parse_molecule(text)
            desc = cc.descriptors(mol)
        except Exception as e:
            QMessageBox.warning(self, "BIOINTELLIGENCE", explain_error(e))
            return
        self.mol, self.desc = mol, desc
        self._draw_structure()
        self._fill_props()
        self._fill_rules()
        self._draw_radar()
        if self.shell.project:
            self.shell.project.log_analysis(
                "Chemistry", f"Descriptors: {desc['formula']}", subject=desc["smiles"],
                result={"mw": desc["mw"], "logp": desc["logp"], "tpsa": desc["tpsa"],
                        "qed": desc["qed"], "inchikey": desc["inchikey"]},
                provenance="RDKit descriptors; Lipinski/Veber/Ghose rule sets")
            self.shell.refresh_history()
        self.shell.set_status(f"{desc['formula']} — MW {desc['mw']:.2f}, logP {desc['logp']:.2f}")

    def _draw_structure(self):
        try:
            png = cc.structure_png(self.mol, (460, 360))
        except Exception as e:
            self.image.setText(f"Could not draw: {e}")
            return
        pm = QPixmap()
        pm.loadFromData(png, "PNG")
        self.image.setPixmap(pm)

    def _fill_props(self):
        d = self.desc
        rows = [
            ("Formula", d["formula"]), ("Canonical SMILES", f"<code>{d['smiles']}</code>"),
            ("InChIKey", f"<code>{d['inchikey']}</code>"),
            ("Molecular weight", f"{d['mw']:.3f} g/mol"),
            ("Monoisotopic mass", f"{d['exact_mass']:.4f}"),
            ("Heavy atoms", d["heavy_atoms"]),
            ("logP (Crippen)", f"{d['logp']:.3f}"),
            ("Molar refractivity", f"{d['molar_refractivity']:.2f}"),
            ("TPSA", f"{d['tpsa']:.2f} Å²"),
            ("H-bond donors", d["hbd"]), ("H-bond acceptors", d["hba"]),
            ("Rotatable bonds", d["rotatable_bonds"]),
            ("Rings / aromatic", f"{d['rings']} / {d['aromatic_rings']}"),
            ("Heteroatoms", d["heteroatoms"]),
            ("Fraction sp³ carbon", f"{d['fraction_csp3']:.3f}"),
            ("Formal charge", f"{d['formal_charge']:+d}"),
            ("Stereocentres", d["stereocentres"]),
            ("QED drug-likeness", f"{d['qed']:.3f} (0–1, higher is more drug-like)"),
        ]
        h = [_CSS, f"<h2>{d['formula']}</h2><table>"]
        h += [f"<tr><td><b>{k}</b></td><td>{v}</td></tr>" for k, v in rows]
        h.append("</table>")
        alerts = cc.structural_alerts(self.mol)
        if alerts:
            h.append("<h3>Structural alerts</h3><p style='color:#fbbf24'>"
                     + ", ".join(alerts) + "</p>"
                     "<p class=hint>These substructures are often reactive or cause assay "
                     "interference. Many approved drugs contain them, so this is a prompt to "
                     "look closer, not a verdict. This is a short transparent list, not the "
                     "full PAINS catalogue.</p>")
        else:
            h.append("<p class=hint>No substructures from this app's short alert list.</p>")
        h.append("<h3>Absorption heuristics</h3><table>")
        for name, verdict, basis in cc.bbb_and_absorption(d):
            col = "#34d399" if verdict in ("plausible", "high") else \
                  "#fbbf24" if verdict in ("moderate",) else "#fb7185"
            h.append(f"<tr><td><b>{name}</b></td><td style='color:{col}'>{verdict}</td>"
                     f"<td class=hint>{basis}</td></tr>")
        h.append("</table><p class=hint>These are descriptor cut-offs from the medicinal "
                 "chemistry literature, not predictions from a trained ADMET model.</p>")
        self.props.setHtml("".join(h))

    def _fill_rules(self):
        d = self.desc
        dl = cc.drug_likeness(d)
        h = [_CSS, "<h2>Drug-likeness rule sets</h2>"]
        for name, res in dl.items():
            if name.startswith("_"):
                continue
            col = "#34d399" if res["pass"] else "#fb7185"
            verdict = "passes" if res["pass"] else f"fails {res['n_fail']} rule(s)"
            h.append(f"<h3 style='color:{col}'>{name} — {verdict}</h3><table>")
            for rule, ok, val in res["rules"]:
                mark = "✓" if ok else "✗"
                c = "#34d399" if ok else "#fb7185"
                h.append(f"<tr><td style='color:{c}'>{mark}</td><td>{rule}</td>"
                         f"<td><b>{val}</b></td></tr>")
            h.append("</table>")
        h.append(f"<p>QED (quantitative estimate of drug-likeness): "
                 f"<b>{d['qed']:.3f}</b></p>")
        h.append("""
<p class=hint><b>Read these as guidelines, not pass/fail gates.</b> Lipinski's rule of 5 was
derived from orally administered small molecules that reached phase II in the 1990s. It says
nothing useful about injectables, natural products, antibiotics, kinase inhibitors or anything
targeting the CNS, and many successful drugs break it. Lipinski himself allowed one violation.
A molecule failing these rules is not a bad molecule; it is a molecule that will probably not be
orally bioavailable by passive diffusion.</p>""")
        self.rules.setHtml("".join(h))

    def _draw_radar(self):
        d = self.desc
        axes = [("MW", d["mw"], 500), ("logP", d["logp"], 5), ("TPSA", d["tpsa"], 140),
                ("HBD", d["hbd"], 5), ("HBA", d["hba"], 10),
                ("Rot. bonds", d["rotatable_bonds"], 10)]
        import numpy as np
        self.radar.fig.clear()
        ax = self.radar.fig.add_subplot(111, projection="polar")
        n = len(axes)
        ang = np.linspace(0, 2 * np.pi, n, endpoint=False).tolist()
        vals = [max(0.0, min(1.8, v / lim)) for _, v, lim in axes]
        ang += ang[:1]
        vals += vals[:1]
        ax.plot(ang, vals, color="#22d3ee", lw=1.8)
        ax.fill(ang, vals, color="#22d3ee", alpha=0.22)
        ax.plot(ang, [1.0] * len(ang), color="#fb7185", lw=1.1, ls="--")
        ax.set_xticks(ang[:-1])
        ax.set_xticklabels([f"{n_}\n{v:.4g}" for n_, v, _ in axes], fontsize=7)
        ax.set_yticks([0.5, 1.0, 1.5])
        ax.set_yticklabels(["0.5×", "limit", "1.5×"], fontsize=6)
        ax.set_ylim(0, 1.8)
        ax.set_title("Each axis as a fraction of its rule-of-5 / Veber limit\n"
                     "(red circle = the limit)", fontsize=8, pad=18)
        self.radar.draw_idle()

    # ------------------------------------------------------ batch screening
    def load_batch_file(self, path=None):
        if not isinstance(path, (str, list, tuple)):
            path, _ = QFileDialog.getOpenFileName(
                self, "Load compound collection", "",
                "Compound files (*.csv *.tsv *.txt *.sdf *.sd *.mol);;All files (*)")
        else:
            path = path
        if not path:
            return
        try:
            self.batch_compounds = cc.read_compound_file(path)
            self.batch_path.setText(path)
            self.batch_status.setText(f"Loaded {len(self.batch_compounds):,} compound(s). Press Analyse all.")
            self.sub_text.setPlainText("\n".join(f"{n}, {s}" for n, s in self.batch_compounds))
        except Exception as e:
            QMessageBox.warning(self, "BIOINTELLIGENCE", explain_error(e))

    def run_batch(self):
        if not self.batch_compounds:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Load a compound collection first.")
            return
        self.batch_rows = cc.batch_descriptors(self.batch_compounds)
        self.batch_table.setRowCount(len(self.batch_rows))
        valid = 0
        for i, d in enumerate(self.batch_rows):
            error = d.get("error", "")
            valid += not bool(error)
            vals = [
                d.get("name", ""), d.get("formula", ""), d.get("smiles", ""),
                f"{d['mw']:.3f}" if not error else "",
                f"{d['logp']:.3f}" if not error else "",
                f"{d['tpsa']:.2f}" if not error else "",
                str(d.get("hbd", "")), str(d.get("hba", "")),
                str(d.get("rotatable_bonds", "")),
                f"{d['qed']:.3f}" if not error else "",
                d.get("inchikey", ""), "OK" if not error else error,
            ]
            for c, value in enumerate(vals):
                self.batch_table.setItem(i, c, QTableWidgetItem(str(value)))
        self.batch_table.resizeColumnsToContents()
        self.batch_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.batch_status.setText(
            f"Calculated descriptors for {valid:,}/{len(self.batch_rows):,} compounds. "
            "Invalid structures are retained in the table with an error.")
        if self.shell.project:
            self.shell.project.log_analysis(
                "Chemistry / Batch Screening", f"RDKit descriptors for {len(self.batch_rows)} compounds",
                result={"total": len(self.batch_rows), "valid": valid,
                        "invalid": len(self.batch_rows)-valid},
                provenance="RDKit physicochemical descriptor engine")
            self.shell.refresh_history()

    def export_batch_csv(self):
        if not self.batch_rows:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Run batch analysis first.")
            return
        path = self.shell.ask_save("compound_descriptors.csv", "CSV (*.csv)")
        if not path:
            return
        keys = ["name", "formula", "smiles", "inchikey", "mw", "exact_mass",
                "heavy_atoms", "logp", "molar_refractivity", "tpsa", "hbd", "hba",
                "rotatable_bonds", "rings", "aromatic_rings", "heteroatoms",
                "fraction_csp3", "formal_charge", "stereocentres", "qed", "error"]
        rows = [[d.get(k, "") for k in keys] for d in self.batch_rows]
        text = cd.rows_to_csv(keys, rows)
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        self.shell.saved(path, "batch descriptor table")

    def export_batch_sdf(self):
        if not self.batch_compounds:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Load a compound collection first.")
            return
        path = self.shell.ask_save("compounds.sdf", "Structure-data file (*.sdf)")
        if not path:
            return
        try:
            written = cc.export_sdf(self.batch_compounds, path, self.batch_3d.isChecked())
            self.shell.saved(path, f"{written} SDF structures")
        except Exception as e:
            QMessageBox.warning(self, "BIOINTELLIGENCE", explain_error(e))

    # ------------------------------------------------------ substructure
    def run_substructure(self):
        compounds = []
        for i, line in enumerate(self.sub_text.toPlainText().splitlines(), 1):
            line = line.strip()
            if not line:
                continue
            if "," in line:
                name, smi = line.split(",", 1)
            else:
                name, smi = f"Compound {i}", line
            compounds.append((name.strip(), smi.strip()))
        if not compounds:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Provide compounds to search.")
            return
        try:
            self.sub_rows = cc.substructure_matches(
                self.smarts_input.text(), compounds, self.sub_chiral.isChecked())
        except Exception as e:
            QMessageBox.warning(self, "BIOINTELLIGENCE", explain_error(e))
            return
        self.sub_table.setRowCount(len(self.sub_rows))
        for i, row in enumerate(self.sub_rows):
            vals = [row["name"], "Yes" if row["match"] else "No",
                    str(row["match_count"]), row["error"]]
            for c, value in enumerate(vals):
                self.sub_table.setItem(i, c, QTableWidgetItem(str(value)))
        self.sub_table.resizeColumnsToContents()
        self.sub_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.shell.set_status(
            f"SMARTS search: {sum(r['match'] for r in self.sub_rows)} matching compounds")

    def export_substructure(self):
        if not self.sub_rows:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Run a substructure search first.")
            return
        path = self.shell.ask_save("substructure_search.csv", "CSV (*.csv)")
        if not path:
            return
        rows = [[r["name"], r["smiles"], r["match"], r["match_count"],
                 json.dumps(r["atom_indices"]), r["error"]] for r in self.sub_rows]
        text = cd.rows_to_csv(["Name", "SMILES", "Match", "Match_count",
                               "Atom_indices", "Error"], rows)
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        self.shell.saved(path, "substructure results")

    # -------------------------------------------------------- similarity
    def load_sim_list(self, path=None):
        if not isinstance(path, (str, list, tuple)):
            path, _ = QFileDialog.getOpenFileName(
                self, "Load compound list", "", "Tables (*.csv *.tsv *.txt *.xlsx);;All files (*)")
        else:
            path = path
        if not path:
            return
        try:
            if path.lower().endswith((".csv", ".tsv", ".xlsx", ".xls")):
                df = cd.load_table(path)
                cols = list(df.columns)
                smi_col = next((c for c in cols if "smi" in str(c).lower()), cols[-1])
                name_col = next((c for c in cols if c != smi_col), cols[0])
                lines = [f"{r[name_col]}, {r[smi_col]}" for _, r in df.iterrows()]
            else:
                with open(path, encoding="utf-8", errors="replace") as fh:
                    lines = [l.strip() for l in fh if l.strip()]
            self.sim_text.setPlainText("\n".join(lines))
        except Exception as e:
            QMessageBox.warning(self, "BIOINTELLIGENCE", f"Could not read the file:\n{e}")

    def run_similarity(self):
        if self.mol is None:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Analyse a molecule first.")
            return
        others = []
        for line in self.sim_text.toPlainText().splitlines():
            line = line.strip()
            if not line:
                continue
            if "," in line:
                name, smi = line.split(",", 1)
            elif " " in line:
                name, smi = line.rsplit(" ", 1)
            else:
                name, smi = line, line
            others.append((name.strip(), smi.strip()))
        if not others:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Enter some compounds to compare.")
            return
        rows = cc.similarity_table(self.mol, others)
        self.sim_rows = rows
        from PySide6.QtGui import QColor
        self.sim_table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            if r["error"]:
                vals = [r["name"], r["error"], "", ""]
            else:
                vals = [r["name"], f"{r['similarity']:.3f}", f"{r['mw']:.1f}", f"{r['logp']:.2f}"]
            for c, v in enumerate(vals):
                it = QTableWidgetItem(v)
                if c == 1 and not r["error"] and r["similarity"] >= 0.7:
                    it.setForeground(QColor("#34d399"))
                elif r["error"]:
                    it.setForeground(QColor("#fb7185"))
                self.sim_table.setItem(i, c, it)
        self.shell.set_status(f"Compared against {len(rows)} compounds")

    def export_similarity(self):
        if not self.sim_rows:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Run a comparison first.")
            return
        path = self.shell.ask_save("similarity.csv", "CSV (*.csv)")
        if not path:
            return
        rows = [[r["name"], r.get("smiles", ""),
                 "" if r["error"] else f"{r['similarity']:.5f}",
                 "" if r["error"] else f"{r['mw']:.3f}",
                 "" if r["error"] else f"{r['logp']:.3f}", r["error"]] for r in self.sim_rows]
        text = cd.rows_to_csv(["Name", "SMILES", "Tanimoto", "MW", "logP", "Error"], rows)
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        self.shell.saved(path, "similarity table")

    # ------------------------------------------------------------ exports
    def save_image(self):
        if self.mol is None:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Analyse a molecule first.")
            return
        name = safe_name(self.desc["formula"])
        path = self.shell.ask_save(f"{name}.png", "PNG (*.png)")
        if not path:
            return
        with open(path, "wb") as fh:
            fh.write(cc.structure_png(self.mol, (1200, 950)))
        self.shell.saved(path, "structure image")

    def export_3d(self):
        if self.mol is None:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Analyse a molecule first.")
            return
        try:
            mb = cc.to_3d_molblock(self.mol)
        except Exception as e:
            QMessageBox.warning(self, "BIOINTELLIGENCE", explain_error(e))
            return
        name = safe_name(self.desc["formula"])
        path = self.shell.ask_save(f"{name}_3D.mol", "MDL molfile (*.mol *.sdf)")
        if not path:
            return
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(mb)
        self.shell.saved(path, "3D structure")


def _row(layout):
    w = QWidget()
    w.setLayout(layout)
    return w


_CSS = ("<style>td,th{padding:3px 9px;vertical-align:top;text-align:left} h2{margin:4px 0} "
        "h3{margin:11px 0 4px 0;font-size:14px} .hint{color:#8fa8ba;font-size:11px} "
        "p.hint{color:#8fa8ba;font-size:11px} code{color:#22d3ee;font-size:11px} "
        "a{color:#22d3ee}</style>")

_NOTES = _CSS + """
<h1>What these numbers mean</h1>

<h2>The descriptors</h2>
<table>
<tr><td><b>logP</b></td><td>Calculated octanol/water partition coefficient (Crippen method).
How greasy the molecule is. Above 5 usually means poor solubility and promiscuous binding.</td></tr>
<tr><td><b>TPSA</b></td><td>Topological polar surface area. Tracks with the ability to cross
membranes: under about 90 Å² for the brain, under 140 Å² for the gut.</td></tr>
<tr><td><b>Rotatable bonds</b></td><td>Conformational flexibility. More flexibility costs entropy
on binding and tends to reduce oral bioavailability.</td></tr>
<tr><td><b>Fraction sp³</b></td><td>How three-dimensional the molecule is. Flat aromatic
molecules (low value) correlate with worse solubility and higher attrition.</td></tr>
<tr><td><b>QED</b></td><td>Quantitative estimate of drug-likeness, 0 to 1, combining eight
descriptors against the distribution seen in approved oral drugs.</td></tr>
</table>

<h2>Batch screening and file formats</h2>
<p>Import CSV/TSV tables with a SMILES column, TXT lists, SDF/SD collections, or a MOL file.
Batch descriptor calculations retain invalid rows with an error message. SDF export can write
2D input structures or generate 3D conformers with ETKDG followed by MMFF/UFF minimisation when
parameters are available. A generated conformer is a computational geometry, not an experimentally
determined structure.</p>

<h2>SMARTS substructure search</h2>
<p>SMARTS patterns are atom/bond query expressions. A match indicates that the query pattern is
present in the parsed molecular graph. It does not prove biological activity, selectivity, or
binding. Stereochemical matching is optional and disabled by default.</p>

<h2>Similarity</h2>
<p>Tanimoto on Morgan fingerprints at radius 2 (comparable to ECFP4). As a rough convention,
above 0.85 is considered very similar and often shares activity; 0.4 to 0.7 shares a scaffold;
below 0.3 is unrelated. These thresholds depend on the fingerprint, so only compare numbers
computed the same way.</p>

<h2>What this module does NOT do</h2>
<ul>
<li><b>No docking.</b> There is no binding-affinity prediction here. Docking needs AutoDock Vina
or a similar engine, which is not bundled.</li>
<li><b>No trained ADMET or toxicity model.</b> The absorption lines are descriptor cut-offs from
the literature. Real ADMET prediction uses models trained on measured data (SwissADME, pkCSM,
ADMETlab are free web tools for this).</li>
<li><b>No solubility, metabolism or hERG prediction.</b></li>
<li><b>Calculated logP is not measured logP.</b> Different algorithms disagree by a full log unit
on the same molecule.</li>
</ul>

<h2>Honest use</h2>
<p>These descriptors are useful for triaging a compound list, for checking that a hit from a screen
is not a reactive artefact, and for understanding why a compound behaves as it does. They are not
evidence that a molecule will work. Nothing here replaces measuring the property.</p>
"""
