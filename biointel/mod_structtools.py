"""MODULE 04b — Structure analysis: superposition, pockets, accessibility, contacts."""
from __future__ import annotations

import os
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QDoubleSpinBox, QFileDialog, QHBoxLayout, QHeaderView,
    QLabel, QMessageBox, QPushButton, QSpinBox, QSplitter, QTableWidget,
    QTableWidgetItem, QTabWidget, QTextBrowser, QVBoxLayout, QWidget,
)

from . import core_interactions
from . import core_data as cd
from . import core_structtools as stt
from .widgets import JobMixin, Plot, explain_error, safe_name
from .ui_tabs import ScrollTabWidget, ScrollSplitter
from .mod_nim_panel import NimPanel


class StructToolsPanel(QWidget, JobMixin):
    TITLE = "Structure Lab"

    def __init__(self, shell):
        super().__init__()
        self.shell = shell
        self.pdbs: dict[str, str] = {}
        self.sup = None
        self.pockets = []
        self._build()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        h = QLabel("Structure Lab")
        h.setObjectName("h1")
        root.addWidget(h)
        sub = QLabel("Compare structures, find pockets, measure solvent accessibility and "
                     "contacts, and look at the environment of a residue you plan to mutate. "
                     "Runs offline.")
        sub.setObjectName("hint")
        sub.setWordWrap(True)
        root.addWidget(sub)

        bar = QHBoxLayout()
        b = QPushButton("Load PDB / mmCIF...")
        b.clicked.connect(self.load_file)
        bar.addWidget(b)
        b = QPushButton("Take from Structure module")
        b.clicked.connect(self.from_structure)
        bar.addWidget(b)
        bar.addWidget(QLabel("Loaded:"))
        self.loaded = QLabel("none")
        self.loaded.setObjectName("hint")
        bar.addWidget(self.loaded, 1)
        b = QPushButton("Clear")
        b.clicked.connect(self.clear)
        bar.addWidget(b)
        root.addWidget(_row(bar))

        self.tabs = ScrollTabWidget()
        self.tabs.addTab(self._align_tab(), "Superpose && compare")
        self.tabs.addTab(self._pocket_tab(), "Pockets")
        self.tabs.addTab(self._sasa_tab(), "Accessibility && structure")
        self.tabs.addTab(self._contact_tab(), "Contacts && interfaces")
        self.tabs.addTab(self._advanced_interface_tab(), "Advanced PPI")
        self.tabs.addTab(self._ligand_tab(), "Ligand contacts")
        self.tabs.addTab(self._mutate_tab(), "Mutation context")
        self.tabs.addTab(self._notes_tab(), "Methods and limits")
        root.addWidget(self.tabs, 1)

    # ------------------------------------------------------------ loading
    def load_file(self, path=None):
        if not isinstance(path, (str, list, tuple)):
            paths, _ = QFileDialog.getOpenFileNames(
                self, "Load structures", "", "Structures (*.pdb *.ent *.cif *.mmcif);;All files (*)")
        else:
            paths = [path] if isinstance(path, str) else list(path)
        for p in paths:
            try:
                from . import core_struct as cs
                import os
                with open(p, encoding="utf-8", errors="replace") as fh:
                    text = fh.read()
                if p.lower().endswith((".cif", ".mmcif")):
                    text = cs.cif_to_pdb(text)
                self.pdbs[os.path.basename(p)] = text
            except Exception as e:
                QMessageBox.warning(self, "BIOINTELLIGENCE", f"Could not read {p}:\n{e}")
        self._refresh()

    def from_structure(self):
        st = getattr(self.shell.struct_panel, "st", None)
        if st is None:
            QMessageBox.information(self, "BIOINTELLIGENCE",
                                    "Load or predict a structure in the Structure module first.")
            return
        self.pdbs[st.title] = st.pdb_text
        self._refresh()

    def clear(self):
        self.pdbs = {}
        self._refresh()

    def _refresh(self):
        names = list(self.pdbs)
        self.loaded.setText(", ".join(names) if names else "none")
        for combo in (self.ref_box, self.mob_box, self.pocket_src, self.sasa_src,
                      self.contact_src, self.mut_src, self.advanced_src,
                      self.ligand_src):
            cur = combo.currentText()
            combo.blockSignals(True)
            combo.clear()
            combo.addItems(names)
            combo.setCurrentText(cur if cur in names else (names[0] if names else ""))
            combo.blockSignals(False)
        if len(names) > 1:
            self.mob_box.setCurrentIndex(1)
        self._refresh_chains()
        self._advanced_chains_refresh()

    def _refresh_chains(self):
        name = self.contact_src.currentText()
        if not name or name not in self.pdbs:
            return
        try:
            chains = stt.chains_of(stt.load_atoms(self.pdbs[name]))
        except Exception:
            return
        for combo, idx in ((self.chain_a, 0), (self.chain_b, 1), (self.mut_chain, 0)):
            combo.blockSignals(True)
            combo.clear()
            combo.addItems(chains)
            if len(chains) > idx:
                combo.setCurrentIndex(idx)
            combo.blockSignals(False)

    def _pdb(self, combo):
        name = combo.currentText()
        if name not in self.pdbs:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Load a structure first.")
            return None
        return self.pdbs[name]

    # ---------------------------------------------------------- superpose
    def _align_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        r = QHBoxLayout()
        r.addWidget(QLabel("Reference"))
        self.ref_box = QComboBox()
        self.ref_box.setMinimumWidth(170)
        r.addWidget(self.ref_box)
        r.addWidget(QLabel("Move"))
        self.mob_box = QComboBox()
        self.mob_box.setMinimumWidth(170)
        r.addWidget(self.mob_box)
        r.addWidget(QLabel("Match residues by"))
        self.match = QComboBox()
        self.match.addItems(["sequence", "resid", "order"])
        self.match.setToolTip("sequence: align the two sequences first (handles mutants and "
                              "different constructs)\nresid: pair identical residue numbers\n"
                              "order: pair the first N residues in order")
        r.addWidget(self.match)
        self.btn_align = QPushButton("Superpose")
        self.btn_align.setObjectName("primary")
        self.btn_align.clicked.connect(self.run_align)
        r.addWidget(self.btn_align)
        b = QPushButton("All-against-all RMSD")
        b.clicked.connect(self.run_matrix)
        r.addWidget(b)
        b = QPushButton("Save moved PDB")
        b.clicked.connect(self.save_moved)
        r.addWidget(b)
        r.addStretch(1)
        lay.addLayout(r)
        self.align_plot = Plot(height=3.0)
        lay.addWidget(self.align_plot, 1)
        self.align_out = QTextBrowser()
        lay.addWidget(self.align_out, 1)
        return w

    def run_align(self):
        ref, mob = self._pdb(self.ref_box), self._pdb(self.mob_box)
        if ref is None or mob is None:
            return
        if self.ref_box.currentText() == self.mob_box.currentText():
            QMessageBox.information(self, "BIOINTELLIGENCE",
                                    "Pick two different structures (loading the same file "
                                    "twice gives RMSD 0, which is a useful sanity check but "
                                    "not a comparison).")
            return
        self.run_job(stt.superimpose, (ref, mob, "", "", self.match.currentText()),
                     self._aligned, "Superposing...", (self.btn_align,))

    def _aligned(self, sp):
        self.sup = sp
        ax = self.align_plot.fresh()
        ax.plot(sp.res_ids, sp.per_residue, color="#22d3ee", lw=1.2)
        ax.fill_between(sp.res_ids, sp.per_residue, color="#22d3ee", alpha=0.2)
        ax.axhline(sp.rmsd, color="#fbbf24", ls="--", lw=1,
                   label=f"overall RMSD {sp.rmsd:.2f} Å")
        worst = sorted(zip(sp.per_residue, sp.res_ids), reverse=True)[:6]
        for v, rid in worst:
            ax.annotate(str(rid), (rid, v), fontsize=6, xytext=(0, 4),
                        textcoords="offset points", ha="center")
        ax.set_xlabel("Residue")
        ax.set_ylabel("Deviation (Å)")
        ax.set_title(f"{self.mob_box.currentText()} vs {self.ref_box.currentText()}")
        ax.legend(fontsize=7)
        ax.grid(alpha=0.3)
        self.align_plot.draw_idle()
        verdict = ("essentially identical" if sp.rmsd < 0.5 else
                   "very similar — same fold, small differences" if sp.rmsd < 1.5 else
                   "same fold with real differences" if sp.rmsd < 3.0 else
                   "substantially different" if sp.rmsd < 6.0 else
                   "different structures, or badly matched residues")
        pr = np.array(sp.per_residue)
        self.align_out.setHtml(
            _CSS + f"<h2>RMSD = {sp.rmsd:.3f} Å</h2><p>{verdict}</p><table>"
            f"<tr><td><b>Residues aligned</b></td><td>{sp.n_aligned}</td></tr>"
            f"<tr><td><b>Matching method</b></td><td>{sp.method}</td></tr>"
            f"<tr><td><b>Largest deviation</b></td><td>{pr.max():.2f} Å at residue "
            f"{sp.res_ids[int(pr.argmax())]}</td></tr>"
            f"<tr><td><b>Median deviation</b></td><td>{np.median(pr):.2f} Å</td></tr>"
            f"<tr><td><b>Residues over 2 Å</b></td><td>{int((pr > 2).sum())}</td></tr></table>"
            + (f"<p class=hint>{sp.note}</p>" if sp.note else "")
            + "<p class=hint>RMSD is dominated by the worst-fitting parts. Two structures with "
              "an identical core and one flexible loop can show a high overall RMSD — read the "
              "per-residue plot, not just the single number. Values below about 2 Å between "
              "related proteins usually mean the same fold.</p>")
        if self.shell.project:
            self.shell.project.log_analysis(
                "Structure Lab", f"Superposition: {self.mob_box.currentText()} vs "
                                 f"{self.ref_box.currentText()}",
                params={"match": sp.method},
                result={"rmsd": sp.rmsd, "n_aligned": sp.n_aligned},
                provenance="Kabsch superposition (Biotite)")
            self.shell.refresh_history()
        self.shell.set_status(f"RMSD {sp.rmsd:.3f} Å over {sp.n_aligned} residues")

    def run_matrix(self):
        if len(self.pdbs) < 2:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Load at least 2 structures.")
            return
        m, names = stt.rmsd_matrix(self.pdbs, self.match.currentText())
        ax = self.align_plot.fresh()
        im = ax.imshow(m, cmap="viridis_r")
        ax.set_xticks(range(len(names)))
        ax.set_xticklabels(names, rotation=45, ha="right", fontsize=7)
        ax.set_yticks(range(len(names)))
        ax.set_yticklabels(names, fontsize=7)
        for i in range(len(names)):
            for j in range(len(names)):
                if np.isfinite(m[i, j]):
                    ax.text(j, i, f"{m[i, j]:.2f}", ha="center", va="center", fontsize=7,
                            color="white" if m[i, j] > np.nanmax(m) / 2 else "#0b2033")
        ax.set_title("All-against-all RMSD (Å)")
        self.align_plot.fig.colorbar(im, ax=ax, fraction=0.045)
        self.align_plot.draw_idle()
        self.shell.set_status("RMSD matrix computed")

    def save_moved(self):
        if not self.sup:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Superpose first.")
            return
        path = self.shell.ask_save(f"{safe_name(self.mob_box.currentText())}_superposed.pdb",
                                   "PDB (*.pdb)")
        if path:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(self.sup.moved_pdb)
            self.shell.saved(path, "superposed structure")

    # ------------------------------------------------------------ pockets
    def _pocket_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        r = QHBoxLayout()
        r.addWidget(QLabel("Structure"))
        self.pocket_src = QComboBox()
        self.pocket_src.setMinimumWidth(180)
        r.addWidget(self.pocket_src)
        r.addWidget(QLabel("Grid (Å)"))
        self.grid = QDoubleSpinBox()
        self.grid.setRange(0.5, 2.0)
        self.grid.setSingleStep(0.1)
        self.grid.setValue(1.0)
        r.addWidget(self.grid)
        r.addWidget(QLabel("Min volume (Å³)"))
        self.min_vol = QSpinBox()
        self.min_vol.setRange(10, 5000)
        self.min_vol.setValue(60)
        r.addWidget(self.min_vol)
        r.addWidget(QLabel("Enclosure (of 7)"))
        self.min_psp = QSpinBox()
        self.min_psp.setRange(2, 7)
        self.min_psp.setValue(5)
        self.min_psp.setToolTip("How many of the 7 scan directions must hit protein on both "
                                "sides. Higher = only deep, enclosed pockets.")
        r.addWidget(self.min_psp)
        self.btn_pocket = QPushButton("Find pockets")
        self.btn_pocket.setObjectName("primary")
        self.btn_pocket.clicked.connect(self.run_pockets)
        r.addWidget(self.btn_pocket)
        b = QPushButton("Export CSV")
        b.clicked.connect(self.export_pockets)
        r.addWidget(b)
        r.addStretch(1)
        lay.addLayout(r)
        split = ScrollSplitter(Qt.Horizontal)
        self.pocket_table = QTableWidget(0, 5)
        self.pocket_table.setHorizontalHeaderLabels(
            ["Rank", "Volume (Å³)", "Buriedness", "Residues", "Lining residues"])
        self.pocket_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.pocket_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.pocket_table.verticalHeader().hide()
        self.pocket_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)
        self.pocket_table.cellClicked.connect(self._show_pocket)
        split.addWidget(self.pocket_table)
        self.pocket_plot = Plot(height=3.2)
        split.addWidget(self.pocket_plot)
        split.setSizes([700, 480])
        lay.addWidget(split, 1)
        self.pocket_out = QTextBrowser()
        self.pocket_out.setMaximumHeight(150)
        lay.addWidget(self.pocket_out)
        return w

    def run_pockets(self):
        pdb = self._pdb(self.pocket_src)
        if pdb is None:
            return
        self.run_job(stt.find_pockets,
                     (pdb, self.grid.value(), 1.6, float(self.min_vol.value()), 8,
                      self.min_psp.value()),
                     self._found_pockets, "Scanning the surface for pockets...",
                     (self.btn_pocket,))

    def _found_pockets(self, pockets):
        self.pockets = pockets
        self.pocket_table.setRowCount(len(pockets))
        for i, p in enumerate(pockets):
            lining = ", ".join(f"{r[1]}{r[0]}" for r in p.residues[:10])
            for c, v in enumerate([str(p.rank), f"{p.volume:,.0f}", f"{p.buriedness:.2f}",
                                   str(len(p.residues)), lining]):
                self.pocket_table.setItem(i, c, QTableWidgetItem(v))
        self.pocket_table.resizeColumnsToContents()
        self.pocket_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)
        ax = self.pocket_plot.fresh()
        if pockets:
            ax.bar([f"#{p.rank}" for p in pockets], [p.volume for p in pockets],
                   color="#22d3ee")
            ax.set_ylabel("Volume (Å³)")
            ax.set_xlabel("Pocket")
            ax.set_title("Pockets by volume")
            ax.grid(axis="y", alpha=0.3)
        else:
            self.pocket_plot.placeholder("No pocket above the minimum volume")
        self.pocket_plot.draw_idle()
        if pockets:
            msg = (f"<h2>{len(pockets)} pocket(s)</h2><p>Largest: "
                   f"{pockets[0].volume:,.0f} Å³, buriedness {pockets[0].buriedness:.2f}. "
                   "Click a row to see all its lining residues.</p>")
        else:
            msg = ("<h2>No pockets found</h2><p>At this setting nothing enclosed enough and "
                   "large enough was found. For a small compact domain that is often the "
                   "correct answer. To look for shallower sites, lower 'Enclosure' to 4 or "
                   "lower the minimum volume.</p>")
        self.pocket_out.setHtml(_CSS + msg +
            "<p class=hint>This is a geometric scan (LIGSITE-style): it finds concave, enclosed "
            "space. It knows nothing about chemistry and does not score druggability. The "
            "largest pocket is not necessarily the active site, and a real binding site can be "
            "shallow. Use fpocket or SiteMap for a scored assessment.</p>")
        if self.shell.project and pockets:
            self.shell.project.log_analysis(
                "Structure Lab", f"Pocket detection: {self.pocket_src.currentText()}",
                subject=self.pocket_src.currentText(),
                params={"grid": self.grid.value(), "min_volume": self.min_vol.value(),
                        "min_enclosure": self.min_psp.value()},
                result={"n_pockets": len(pockets),
                        "largest_volume": pockets[0].volume,
                        "lining": [f"{r[1]}{r[0]}" for r in pockets[0].residues[:10]]},
                provenance="LIGSITE-style geometric buriedness scan, computed locally")
            self.shell.refresh_history()
        self.shell.set_status(f"{len(pockets)} pockets found")

    def _show_pocket(self, row, _c):
        if 0 <= row < len(self.pockets):
            p = self.pockets[row]
            self.pocket_out.setHtml(
                _CSS + f"<h2>Pocket #{p.rank}</h2><table>"
                f"<tr><td><b>Volume</b></td><td>{p.volume:,.0f} Å³</td></tr>"
                f"<tr><td><b>Grid points</b></td><td>{p.n_points:,}</td></tr>"
                f"<tr><td><b>Buriedness</b></td><td>{p.buriedness:.3f} "
                "(1.0 = fully enclosed)</td></tr>"
                f"<tr><td><b>Centre</b></td><td>{np.round(p.centre, 1).tolist()}</td></tr>"
                "</table><h3>Lining residues</h3><p>"
                + ", ".join(f"{r[1]}{r[0]}({r[2]})" for r in p.residues) + "</p>")

    def export_pockets(self):
        if not self.pockets:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Find pockets first.")
            return
        path = self.shell.ask_save("pockets.csv", "CSV (*.csv)")
        if not path:
            return
        rows = [[p.rank, f"{p.volume:.1f}", p.n_points, f"{p.buriedness:.4f}",
                 f"{p.centre[0]:.2f}", f"{p.centre[1]:.2f}", f"{p.centre[2]:.2f}",
                 " ".join(f"{r[1]}{r[0]}:{r[2]}" for r in p.residues)]
                for p in self.pockets]
        text = cd.rows_to_csv(["Rank", "Volume_A3", "GridPoints", "Buriedness",
                               "Centre_X", "Centre_Y", "Centre_Z", "LiningResidues"], rows)
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        self.shell.saved(path, "pocket table")

    # -------------------------------------------------------------- SASA
    def _sasa_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        r = QHBoxLayout()
        r.addWidget(QLabel("Structure"))
        self.sasa_src = QComboBox()
        self.sasa_src.setMinimumWidth(180)
        r.addWidget(self.sasa_src)
        self.btn_sasa = QPushButton("Compute accessibility and secondary structure")
        self.btn_sasa.setObjectName("primary")
        self.btn_sasa.clicked.connect(self.run_sasa)
        r.addWidget(self.btn_sasa)
        b = QPushButton("Export CSV")
        b.clicked.connect(self.export_sasa)
        r.addWidget(b)
        b = QPushButton("Save plot")
        b.clicked.connect(lambda: self._save(self.sasa_plot, "sasa"))
        r.addWidget(b)
        r.addStretch(1)
        lay.addLayout(r)
        self.sasa_plot = Plot(height=3.2)
        lay.addWidget(self.sasa_plot, 2)
        self.sasa_out = QTextBrowser()
        lay.addWidget(self.sasa_out, 1)
        return w

    def run_sasa(self):
        pdb = self._pdb(self.sasa_src)
        if pdb is None:
            return
        self.run_job(self._sasa_job, (pdb,), self._show_sasa,
                     "Computing solvent accessibility...", (self.btn_sasa,))

    @staticmethod
    def _sasa_job(pdb):
        return stt.solvent_accessibility(pdb), stt.secondary_structure(pdb)

    def _show_sasa(self, out):
        sasa, sse = out
        self.sasa_rows, self.sse_rows = sasa, sse
        ids = [s["res_id"] for s in sasa]
        rel = [s["relative"] for s in sasa]
        ax = self.sasa_plot.fresh()
        ax.bar(ids, rel, color=["#fb7185" if r < 20 else "#fbbf24" if r < 50 else "#22d3ee"
                                for r in rel], width=1.0)
        ax.axhline(20, color="#8fa8ba", ls="--", lw=0.8)
        ax.axhline(50, color="#8fa8ba", ls="--", lw=0.8)
        sse_map = {(s["res_id"]): s["sse"] for s in sse}
        for i, rid in enumerate(ids):
            if sse_map.get(rid) == "helix":
                ax.axvspan(rid - 0.5, rid + 0.5, color="#818cf8", alpha=0.12, lw=0)
            elif sse_map.get(rid) == "sheet":
                ax.axvspan(rid - 0.5, rid + 0.5, color="#34d399", alpha=0.12, lw=0)
        ax.set_xlabel("Residue  (purple band = helix, green band = sheet)")
        ax.set_ylabel("Relative accessibility (%)")
        ax.set_title("Solvent accessibility — red buried, amber intermediate, blue exposed")
        ax.grid(axis="y", alpha=0.3)
        self.sasa_plot.draw_idle()
        counts = {}
        for s in sasa:
            counts[s["exposure"]] = counts.get(s["exposure"], 0) + 1
        ss_counts = {}
        for s in sse:
            ss_counts[s["sse"]] = ss_counts.get(s["sse"], 0) + 1
        total = sum(s["sasa"] for s in sasa)
        exposed_hydrophobic = [s for s in sasa
                               if s["exposure"] == "exposed" and s["one"] in "AVLIMFWC"]
        h = [_CSS, "<h2>Accessibility</h2><table>",
             f"<tr><td><b>Total SASA</b></td><td>{total:,.0f} Å²</td></tr>",
             f"<tr><td><b>Residues</b></td><td>{len(sasa)}</td></tr>"]
        for k in ("buried", "intermediate", "exposed"):
            h.append(f"<tr><td><b>{k.capitalize()}</b></td><td>{counts.get(k, 0)} "
                     f"({100 * counts.get(k, 0) / max(1, len(sasa)):.0f}%)</td></tr>")
        h.append("</table><h3>Secondary structure</h3><table>")
        for k, v in sorted(ss_counts.items(), key=lambda kv: -kv[1]):
            h.append(f"<tr><td><b>{k}</b></td><td>{v} residues "
                     f"({100 * v / max(1, len(sse)):.0f}%)</td></tr>")
        h.append("</table>")
        if exposed_hydrophobic:
            h.append(f"<h3>Exposed hydrophobic residues ({len(exposed_hydrophobic)})</h3><p>"
                     + ", ".join(f"{s['res_name']}{s['res_id']}"
                                 for s in exposed_hydrophobic[:25]) + "</p>"
                     "<p class=hint>A patch of these often marks a binding interface, or a "
                     "region that is normally covered by a partner that is missing from this "
                     "structure. Scattered single residues usually mean nothing.</p>")
        h.append("<p class=hint>Relative accessibility is the residue's SASA divided by its "
                 "maximum possible value (Tien et al. 2013). Below 20% is buried, above 50% "
                 "exposed — conventions, not sharp boundaries. Secondary structure is assigned "
                 "by P-SEA from CA geometry, which is close to but not identical to DSSP.</p>")
        self.sasa_out.setHtml("".join(h))
        self.shell.set_status(f"Total SASA {total:,.0f} Å², {counts.get('buried', 0)} buried")

    def export_sasa(self):
        rows = getattr(self, "sasa_rows", None)
        if not rows:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Compute accessibility first.")
            return
        path = self.shell.ask_save("accessibility.csv", "CSV (*.csv)")
        if not path:
            return
        sse_map = {s["res_id"]: s["sse"] for s in getattr(self, "sse_rows", [])}
        data = [[r["res_id"], r["res_name"], r["one"], f"{r['sasa']:.2f}",
                 f"{r['relative']:.2f}", r["exposure"], sse_map.get(r["res_id"], "")]
                for r in rows]
        text = cd.rows_to_csv(["Residue_no", "Residue", "One_letter", "SASA_A2",
                               "Relative_percent", "Exposure", "Secondary_structure"], data)
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        self.shell.saved(path, "accessibility table")

    # ------------------------------------------------------------ contacts
    def _contact_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        r = QHBoxLayout()
        r.addWidget(QLabel("Structure"))
        self.contact_src = QComboBox()
        self.contact_src.setMinimumWidth(170)
        self.contact_src.currentIndexChanged.connect(self._refresh_chains)
        r.addWidget(self.contact_src)
        r.addWidget(QLabel("Cutoff (Å)"))
        self.cutoff = QDoubleSpinBox()
        self.cutoff.setRange(3, 20)
        self.cutoff.setValue(8.0)
        r.addWidget(self.cutoff)
        b = QPushButton("Contact map")
        b.setObjectName("primary")
        b.clicked.connect(self.run_contacts)
        r.addWidget(b)
        r.addWidget(QLabel("Interface:"))
        self.chain_a = QComboBox()
        r.addWidget(self.chain_a)
        r.addWidget(QLabel("with"))
        self.chain_b = QComboBox()
        r.addWidget(self.chain_b)
        b = QPushButton("Find interface")
        b.clicked.connect(self.run_interface)
        r.addWidget(b)
        b = QPushButton("Export residue pairs CSV")
        b.clicked.connect(self.export_interface_pairs)
        r.addWidget(b)
        r.addStretch(1)
        lay.addLayout(r)
        self.contact_plot = Plot(height=3.6)
        lay.addWidget(self.contact_plot, 2)
        self.interface_table = QTableWidget()
        self.interface_table.setColumnCount(7)
        self.interface_table.setHorizontalHeaderLabels([
            "Chain A residue", "Chain B residue", "Min distance (Å)",
            "Atom pairs", "Contact class", "Atom A", "Atom B"])
        self.interface_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.interface_table.setMaximumHeight(220)
        lay.addWidget(self.interface_table, 1)
        self.contact_out = QTextBrowser()
        lay.addWidget(self.contact_out, 1)
        self.interface_detail = None
        return w

    def run_contacts(self):
        pdb = self._pdb(self.contact_src)
        if pdb is None:
            return
        try:
            cm = stt.contact_map(pdb, self.cutoff.value())
        except Exception as e:
            QMessageBox.warning(self, "BIOINTELLIGENCE", explain_error(e))
            return
        ax = self.contact_plot.fresh()
        ax.imshow(cm["contacts"], cmap="Blues", origin="lower", interpolation="nearest")
        ax.set_xlabel("Residue index")
        ax.set_ylabel("Residue index")
        ax.set_title(f"Contact map, CA-CA under {cm['cutoff']:g} Å "
                     f"({cm['n_contacts']} contacts)")
        self.contact_plot.draw_idle()
        d = cm["distance"]
        long_range = int(((d < cm["cutoff"]) &
                          (np.abs(np.subtract.outer(np.arange(len(d)),
                                                    np.arange(len(d)))) > 12)).sum() // 2)
        self.contact_out.setHtml(
            _CSS + f"<h2>Contacts</h2><table>"
            f"<tr><td><b>Residues</b></td><td>{len(cm['res_ids'])}</td></tr>"
            f"<tr><td><b>Contacts under {cm['cutoff']:g} Å</b></td>"
            f"<td>{cm['n_contacts']}</td></tr>"
            f"<tr><td><b>Long-range contacts</b></td><td>{long_range} "
            "(more than 12 residues apart in sequence)</td></tr></table>"
            "<p class=hint>Bands parallel to the diagonal are helices; bands perpendicular to "
            "it are beta sheets (antiparallel) and parallel off-diagonal streaks are parallel "
            "sheets. Long-range contacts are what hold a fold together — a predicted structure "
            "with very few of them is probably extended or disordered.</p>")
        self.shell.set_status(f"{cm['n_contacts']} contacts")

    def run_interface(self):
        pdb = self._pdb(self.contact_src)
        if pdb is None:
            return
        a, b = self.chain_a.currentText(), self.chain_b.currentText()
        if not a or not b or a == b:
            QMessageBox.information(self, "BIOINTELLIGENCE",
                                    "This structure needs at least two different chains.")
            return
        try:
            inf = stt.detailed_interface_contacts(pdb, a, b, self.cutoff.value())
        except Exception as e:
            QMessageBox.warning(self, "BIOINTELLIGENCE", explain_error(e))
            return
        self.interface_detail = inf
        self.interface_table.setRowCount(0)
        for pair in inf["residue_pairs"]:
            row = self.interface_table.rowCount()
            self.interface_table.insertRow(row)
            values = [
                f"{pair['res_name_a']}{pair['res_id_a']}",
                f"{pair['res_name_b']}{pair['res_id_b']}",
                f"{pair['min_distance_A']:.2f}",
                str(pair["atom_pair_count"]), "Residue proximity", "", ""
            ]
            for col, value in enumerate(values):
                self.interface_table.setItem(row, col, QTableWidgetItem(value))
        # Candidate polar and salt-bridge rows are displayed separately so the
        # user cannot mistake distance-only candidates for confirmed bonds.
        for candidate in inf["polar_candidates"]:
            row = self.interface_table.rowCount()
            self.interface_table.insertRow(row)
            values = [candidate["residue_a"], candidate["residue_b"],
                      f"{candidate['distance_A']:.2f}", "1",
                      "Polar candidate", candidate["atom_a"], candidate["atom_b"]]
            for col, value in enumerate(values):
                self.interface_table.setItem(row, col, QTableWidgetItem(value))
        for candidate in inf["salt_bridge_candidates"]:
            row = self.interface_table.rowCount()
            self.interface_table.insertRow(row)
            values = [candidate["positive"].split(":")[0],
                      candidate["negative"].split(":")[0],
                      f"{candidate['distance_A']:.2f}", "1",
                      "Salt-bridge candidate",
                      candidate["positive"].split(":")[-1],
                      candidate["negative"].split(":")[-1]]
            for col, value in enumerate(values):
                self.interface_table.setItem(row, col, QTableWidgetItem(value))

        ax = self.contact_plot.fresh()
        ids_a = [r[0] for r in inf["residues_a"]]
        ids_b = [r[0] for r in inf["residues_b"]]
        ax.scatter(ids_a, [1] * len(ids_a), s=28, color="#22d3ee", label=f"chain {a}")
        ax.scatter(ids_b, [2] * len(ids_b), s=28, color="#fbbf24", label=f"chain {b}")
        ax.set_yticks([1, 2])
        ax.set_yticklabels([f"chain {a}", f"chain {b}"])
        ax.set_xlabel("Residue number")
        ax.set_title(f"Interface residues within {inf['cutoff']:g} Å")
        ax.legend(fontsize=7)
        ax.grid(axis="x", alpha=0.3)
        self.contact_plot.draw_idle()
        self.contact_out.setHtml(
            _CSS + f"<h2>Interface {a} – {b}</h2><table>"
            f"<tr><td><b>Residues in {a}</b></td><td>{len(inf['residues_a'])}</td></tr>"
            f"<tr><td><b>Residues in {b}</b></td><td>{len(inf['residues_b'])}</td></tr>"
            f"<tr><td><b>Residue-pair contacts</b></td><td>{len(inf['residue_pairs'])}</td></tr>"
            f"<tr><td><b>Atom pairs under {inf['cutoff']:g} Å</b></td>"
            f"<td>{inf['n_atom_pairs']}</td></tr>"
            f"<tr><td><b>Polar contact candidates</b></td><td>{len(inf['polar_candidates'])}</td></tr>"
            f"<tr><td><b>Salt-bridge candidates</b></td><td>{len(inf['salt_bridge_candidates'])}</td></tr>"
            f"<tr><td><b>Closest approach</b></td><td>{inf['min_distance']:.2f} Å</td></tr></table>"
            "<p class=hint>Polar contacts are N/O/S distance candidates only. Hydrogen-bond "
            "donor/acceptor identity and angular geometry are not fully evaluated. Salt-bridge "
            "candidates use conventional side-chain atom names and distance only. Neither is a "
            "confirmed bond. Coordinate proximity alone cannot establish a biological interaction; "
            "review biological assembly, crystal contacts, conservation and experimental evidence.</p>")
        if self.shell.project:
            self.shell.project.log_analysis(
                "Structure Lab", f"Detailed interface {a}-{b}: {self.contact_src.currentText()}",
                params={"cutoff_A": inf["cutoff"], "chain_a": a, "chain_b": b,
                        "structure_sha256": __import__("hashlib").sha256(pdb.encode("utf-8")).hexdigest()},
                result={"n_residues_a": len(inf["residues_a"]),
                        "n_residues_b": len(inf["residues_b"]),
                        "n_residue_pairs": len(inf["residue_pairs"]),
                        "n_atom_pairs": inf["n_atom_pairs"],
                        "n_polar_candidates": len(inf["polar_candidates"]),
                        "n_salt_bridge_candidates": len(inf["salt_bridge_candidates"]),
                        "min_distance_A": inf["min_distance"]},
                provenance="Local all-atom distance analysis; polar and salt bridge outputs are geometry-based candidates.")
            self.shell.refresh_history()
        self.shell.set_status(f"Interface: {len(inf['residues_a'])} + "
                              f"{len(inf['residues_b'])} residues")

    def export_interface_pairs(self):
        if not self.interface_detail:
            QMessageBox.information(self, "Export", "Run Find interface first.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export interface contacts", "interface_contacts.csv", "CSV (*.csv)")
        if not path:
            return
        import csv
        rows = []
        for pair in self.interface_detail["residue_pairs"]:
            rows.append({"class": "residue_contact",
                "chain_a": pair["chain_a"], "residue_a": f"{pair['res_name_a']}{pair['res_id_a']}",
                "chain_b": pair["chain_b"], "residue_b": f"{pair['res_name_b']}{pair['res_id_b']}",
                "atom_a": "", "atom_b": "", "distance_A": pair["min_distance_A"],
                "atom_pair_count": pair["atom_pair_count"],
                "interpretation": "distance-defined residue-pair contact"})
        for candidate in self.interface_detail["polar_candidates"]:
            rows.append({"class": "polar_candidate", "chain_a": self.interface_detail["chain_a"],
                "residue_a": candidate["residue_a"], "chain_b": self.interface_detail["chain_b"],
                "residue_b": candidate["residue_b"], "atom_a": candidate["atom_a"],
                "atom_b": candidate["atom_b"], "distance_A": candidate["distance_A"],
                "atom_pair_count": 1, "interpretation": candidate["interpretation"]})
        for candidate in self.interface_detail["salt_bridge_candidates"]:
            rows.append({"class": "salt_bridge_candidate", "chain_a": self.interface_detail["chain_a"],
                "residue_a": candidate["positive"].split(":")[0],
                "chain_b": self.interface_detail["chain_b"],
                "residue_b": candidate["negative"].split(":")[0],
                "atom_a": candidate["positive"].split(":")[-1],
                "atom_b": candidate["negative"].split(":")[-1],
                "distance_A": candidate["distance_A"], "atom_pair_count": 1,
                "interpretation": "distance-defined side-chain charge-pair candidate"})
        fields = ["class", "chain_a", "residue_a", "chain_b", "residue_b",
                  "atom_a", "atom_b", "distance_A", "atom_pair_count", "interpretation"]
        with open(path, "w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
        self.shell.saved(path, "interface contact table")

    # ------------------------------------------------------------- mutate
    # ------------------------------------------------------ ligand contacts
    def _ligand_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        r = QHBoxLayout()
        r.addWidget(QLabel("Structure"))
        self.ligand_src = QComboBox()
        self.ligand_src.setMinimumWidth(180)
        r.addWidget(self.ligand_src)
        b_list = QPushButton("List hetero residues")
        b_list.clicked.connect(self.list_ligands)
        r.addWidget(b_list)
        r.addWidget(QLabel("Ligand"))
        self.ligand_box = QComboBox()
        self.ligand_box.setMinimumWidth(200)
        r.addWidget(self.ligand_box)
        r.addWidget(QLabel("Cutoff (Å)"))
        self.ligand_cut = QDoubleSpinBox()
        self.ligand_cut.setRange(0.1, 20.0)
        self.ligand_cut.setSingleStep(0.5)
        self.ligand_cut.setValue(4.0)
        r.addWidget(self.ligand_cut)
        self.btn_ligand = QPushButton("Find contacts")
        self.btn_ligand.setObjectName("primary")
        self.btn_ligand.clicked.connect(self.run_ligand_contacts)
        r.addWidget(self.btn_ligand)
        r.addStretch(1)
        lay.addLayout(r)

        self.ligand_note = QLabel("Load a structure, list its hetero residues, then pick one. "
                                  "Waters and standard amino acids are excluded; a modified "
                                  "residue built into the chain is not a ligand and will not "
                                  "be listed.")
        self.ligand_note.setObjectName("hint")
        self.ligand_note.setWordWrap(True)
        lay.addWidget(self.ligand_note)

        self.ligand_table = QTableWidget(0, 8)
        self.ligand_table.setHorizontalHeaderLabels(
            ["Chain", "Residue", "Number", "Min distance (Å)", "Atom pairs",
             "Free SASA (Å²)", "Buried by ligand (Å²)", "Closest pair"])
        self.ligand_table.verticalHeader().hide()
        self.ligand_table.horizontalHeader().setStretchLastSection(True)
        lay.addWidget(self.ligand_table, 1)
        self.ligand_limits = QLabel("")
        self.ligand_limits.setObjectName("hint")
        self.ligand_limits.setWordWrap(True)
        lay.addWidget(self.ligand_limits)
        return w

    def list_ligands(self):
        pdb = self._pdb(self.ligand_src)
        if not pdb:
            return
        try:
            res = core_interactions.list_ligand_residues(pdb)
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, "Ligand contacts", explain_error(exc))
            return
        self.ligand_box.clear()
        for lig in res["ligands"]:
            label = (f"{lig['residue_name']} {lig['chain']}{lig['residue_number']}"
                     f"{lig['insertion_code']} ({lig['heavy_atom_count']} heavy atoms)")
            self.ligand_box.addItem(label, lig)
        if not res["ligands"]:
            self.ligand_note.setText(
                f"<b>{res['structure']}</b> has no hetero residue that qualifies. "
                "That is a real answer for a structure solved without a bound ligand — "
                "it is not a parsing failure.")
        else:
            self.ligand_note.setText(
                f"<b>{len(res['ligands'])} hetero residue(s)</b> in {res['structure']}. "
                f"{res['limitations']}")

    def run_ligand_contacts(self):
        pdb = self._pdb(self.ligand_src)
        if not pdb:
            return
        lig = self.ligand_box.currentData()
        if not lig:
            QMessageBox.information(self, "Ligand contacts",
                                    "List the hetero residues first, then pick one.")
            return
        self.run_job(core_interactions.analyze_ligand_contacts,
                     (pdb, lig["residue_name"], lig["chain"], lig["residue_number"],
                      self.ligand_cut.value(), lig["insertion_code"]),
                     self._ligand_done, "Measuring contacts...", (self.btn_ligand,))

    def _ligand_done(self, res):
        contacts = res["protein_residue_contacts"]
        lig = res["ligand"]
        self.ligand_note.setText(
            f"<b>{res['contacting_residue_count']} protein residue(s)</b> within "
            f"{res['cutoff_angstrom']} Å of {lig['residue_name']} "
            f"{lig['chain']}{lig['residue_number']} "
            f"({lig['heavy_atom_count']} heavy atoms) in {res['structure']}, "
            f"burying {res['total_protein_sasa_loss_A2']:.0f} Å² of protein surface. "
            "Geometry only — proximity and burial do not say the ligand binds there.")
        self.ligand_table.setRowCount(len(contacts))
        for i, c in enumerate(contacts):
            free = c.get("free_protein_sasa_A2")
            cells = [c["chain"], c["residue_name"],
                     f"{c['residue_number']}{c['insertion_code']}",
                     f"{c['minimum_distance_angstrom']:.3f}",
                     str(c["heavy_atom_pairs_within_cutoff"]),
                     "-" if free is None else f"{free:.1f}",
                     f"{c.get('protein_sasa_loss_A2', 0.0):.1f}",
                     f"{c['closest_protein_atom']} ‒ {c['closest_ligand_atom']}"]
            for j, text in enumerate(cells):
                self.ligand_table.setItem(i, j, QTableWidgetItem(text))
        self.ligand_limits.setText(f"<b>Method.</b> {res['method']}. "
                                   f"<b>Limitations.</b> {res['limitations']}")
        if self.shell and self.shell.project:
            self.shell.project.log_analysis(
                "Structure Lab",
                f"Ligand contacts: {lig['residue_name']} in {res['structure']}",
                subject=res["structure"],
                params={"cutoff_angstrom": res["cutoff_angstrom"], "ligand": lig},
                result={"contacting_residue_count": res["contacting_residue_count"],
                        "method": res["method"], "limitations": res["limitations"]},
                provenance="local Biopython heavy-atom distance measurement")
            self.shell.refresh_history()


    # --------------------------------------------------------- advanced PPI
    def _advanced_interface_tab(self):
        """Buried surface area, polar and salt-bridge candidates, HADDOCK template."""
        w = QWidget()
        lay = QVBoxLayout(w)
        r = QHBoxLayout()
        r.addWidget(QLabel("Structure"))
        self.advanced_src = QComboBox()
        self.advanced_src.setMinimumWidth(170)
        self.advanced_src.currentIndexChanged.connect(self._advanced_chains_refresh)
        r.addWidget(self.advanced_src)
        r.addWidget(QLabel("Chain"))
        self.adv_chain_a = QComboBox()
        self.adv_chain_a.setMinimumWidth(60)
        r.addWidget(self.adv_chain_a)
        r.addWidget(QLabel("against"))
        self.adv_chain_b = QComboBox()
        self.adv_chain_b.setMinimumWidth(60)
        r.addWidget(self.adv_chain_b)
        r.addWidget(QLabel("Probe (Å)"))
        self.adv_probe = QDoubleSpinBox()
        self.adv_probe.setRange(0.5, 3.0)
        self.adv_probe.setSingleStep(0.1)
        self.adv_probe.setValue(1.4)
        r.addWidget(self.adv_probe)
        r.addWidget(QLabel("SASA points"))
        self.adv_points = QSpinBox()
        self.adv_points.setRange(50, 2000)
        self.adv_points.setSingleStep(50)
        self.adv_points.setValue(200)
        self.adv_points.setToolTip("Shrake-Rupley sampling density. More points = "
                                   "steadier numbers and a slower run.")
        r.addWidget(self.adv_points)
        r.addStretch(1)
        lay.addLayout(r)

        r2 = QHBoxLayout()
        r2.addWidget(QLabel("Contact cutoff (Å)"))
        self.adv_cutoff = QDoubleSpinBox()
        self.adv_cutoff.setRange(1.0, 20.0)
        self.adv_cutoff.setSingleStep(0.5)
        self.adv_cutoff.setValue(5.0)
        r2.addWidget(self.adv_cutoff)
        r2.addWidget(QLabel("Polar ≤"))
        self.adv_polar = QDoubleSpinBox()
        self.adv_polar.setRange(1.0, 20.0)
        self.adv_polar.setSingleStep(0.1)
        self.adv_polar.setValue(3.5)
        r2.addWidget(self.adv_polar)
        r2.addWidget(QLabel("Salt bridge ≤"))
        self.adv_salt = QDoubleSpinBox()
        self.adv_salt.setRange(1.0, 20.0)
        self.adv_salt.setSingleStep(0.1)
        self.adv_salt.setValue(4.0)
        r2.addWidget(self.adv_salt)
        self.btn_adv = QPushButton("Analyse interface")
        self.btn_adv.setObjectName("primary")
        self.btn_adv.clicked.connect(self.run_advanced_interface)
        r2.addWidget(self.btn_adv)
        self.btn_adv_haddock = QPushButton("HADDOCK restraint template…")
        self.btn_adv_haddock.clicked.connect(self.export_haddock_template)
        r2.addWidget(self.btn_adv_haddock)
        r2.addStretch(1)
        lay.addLayout(r2)

        self.adv_note = QLabel("Pick two different chains of one loaded structure. "
                               "Buried area is geometric: it says how much surface the "
                               "two chains hide from solvent, not how strongly they bind.")
        self.adv_note.setObjectName("hint")
        self.adv_note.setWordWrap(True)
        lay.addWidget(self.adv_note)

        self.adv_tabs = ScrollTabWidget()
        self.adv_burial = QTableWidget(0, 5)
        self.adv_burial.setHorizontalHeaderLabels(
            ["Chain", "Residue", "Free SASA (Å²)", "In complex (Å²)", "Buried (Å²)"])
        self.adv_burial.verticalHeader().hide()
        self.adv_burial.horizontalHeader().setStretchLastSection(True)
        self.adv_tabs.addTab(self.adv_burial, "Buried per residue")

        self.adv_pairs = QTableWidget(0, 4)
        self.adv_pairs.setHorizontalHeaderLabels(
            ["Residue A", "Residue B", "Min distance (Å)", "Atom pairs"])
        self.adv_pairs.verticalHeader().hide()
        self.adv_pairs.horizontalHeader().setStretchLastSection(True)
        self.adv_tabs.addTab(self.adv_pairs, "Residue pairs")

        self.adv_polar_view = QTextBrowser()
        self.adv_tabs.addTab(self.adv_polar_view, "Polar && salt-bridge candidates")
        self.adv_tabs.addTab(NimPanel("proteinmpnn", self.shell), "ProteinMPNN (NVIDIA)")
        self.adv_tabs.addTab(NimPanel("rfdiffusion", self.shell), "RFdiffusion (NVIDIA)")
        lay.addWidget(self.adv_tabs, 1)

        self.adv_limits = QLabel("")
        self.adv_limits.setObjectName("hint")
        self.adv_limits.setWordWrap(True)
        lay.addWidget(self.adv_limits)
        return w

    def _advanced_chains_refresh(self):
        name = self.advanced_src.currentText()
        if not name or name not in self.pdbs:
            return
        try:
            chains = stt.chains_of(stt.load_atoms(self.pdbs[name]))
        except Exception:
            return
        for combo, idx in ((self.adv_chain_a, 0), (self.adv_chain_b, 1)):
            combo.blockSignals(True)
            combo.clear()
            combo.addItems(chains)
            if len(chains) > idx:
                combo.setCurrentIndex(idx)
            combo.blockSignals(False)
        if len(chains) < 2:
            self.adv_note.setText(
                f"<b>{name}</b> has one chain ({', '.join(chains) or 'none'}). "
                "An interface needs two, so load a multi-chain structure "
                "or a complex for this tab.")

    def run_advanced_interface(self):
        pdb = self._pdb(self.advanced_src)
        if not pdb:
            return
        chain_a = self.adv_chain_a.currentText()
        chain_b = self.adv_chain_b.currentText()
        if not chain_a or not chain_b or chain_a == chain_b:
            QMessageBox.information(self, "Advanced PPI",
                                    "Choose two different chains.")
            return
        self.run_job(self._advanced_worker,
                     (pdb, chain_a, chain_b, self.adv_probe.value(),
                      self.adv_points.value(), self.adv_cutoff.value(),
                      self.adv_polar.value(), self.adv_salt.value()),
                     self._advanced_done, "Measuring interface...", (self.btn_adv,))

    @staticmethod
    def _advanced_worker(pdb, chain_a, chain_b, probe, points, cutoff, polar, salt):
        area = stt.interface_buried_surface_area(pdb, chain_a, chain_b, probe, points)
        contacts = stt.detailed_interface_contacts(pdb, chain_a, chain_b,
                                                   cutoff, polar, salt)
        return {"area": area, "contacts": contacts}

    def _advanced_done(self, res):
        area, contacts = res["area"], res["contacts"]
        self.advanced = res
        if area["total_buried_sasa_A2"] <= 0.0:
            self.adv_note.setText(
                f"Chains <b>{area['chain_a']}</b> and <b>{area['chain_b']}</b> bury no "
                "surface from each other at this probe radius — they are not in contact. "
                "That is a result, not a failure.")
        else:
            self.adv_note.setText(
                f"<b>{area['interface_area_A2']:.0f} Å² interface</b> between chains "
                f"{area['chain_a']} and {area['chain_b']} "
                f"({area['total_buried_sasa_A2']:.0f} Å² buried in total; "
                f"{area['buried_sasa_a_A2']:.0f} Å² from {area['chain_a']}, "
                f"{area['buried_sasa_b_A2']:.0f} Å² from {area['chain_b']}). "
                f"{contacts['n_atom_pairs']} atom pairs within "
                f"{contacts['cutoff']:.1f} Å; closest approach "
                f"{contacts['min_distance']:.2f} Å.")

        rows = area["residues"]
        self.adv_burial.setRowCount(len(rows))
        for i, row in enumerate(rows):
            cells = [row["chain"], f"{row['res_name']}{row['res_id']}",
                     f"{row['isolated_sasa_A2']:.1f}", f"{row['complex_sasa_A2']:.1f}",
                     f"{row['buried_sasa_A2']:.1f}"]
            for j, text in enumerate(cells):
                self.adv_burial.setItem(i, j, QTableWidgetItem(text))

        pairs = contacts["residue_pairs"]
        self.adv_pairs.setRowCount(len(pairs))
        for i, pair in enumerate(pairs):
            cells = [f"{pair['res_name_a']}{pair['res_id_a']}",
                     f"{pair['res_name_b']}{pair['res_id_b']}",
                     f"{pair['min_distance_A']:.2f}",
                     str(pair["atom_pair_count"])]
            for j, text in enumerate(cells):
                self.adv_pairs.setItem(i, j, QTableWidgetItem(text))

        def table(title, items, cols, keys):
            if not items:
                return f"<h3>{title}</h3><p class=hint>None within the cutoff.</p>"
            head = "".join(f"<th align=left>{c}</th>" for c in cols)
            body = "".join("<tr>" + "".join(f"<td>{item[k]}</td>" for k in keys) + "</tr>"
                           for item in items)
            return (f"<h3>{title}</h3><table cellpadding=4><tr>{head}</tr>{body}</table>")

        self.adv_polar_view.setHtml(
            table("Candidate polar contacts", contacts["polar_candidates"],
                  ["Residue A", "Atom A", "Residue B", "Atom B", "Distance (Å)"],
                  ["residue_a", "atom_a", "residue_b", "atom_b", "distance_A"])
            + table("Candidate salt bridges", contacts["salt_bridge_candidates"],
                    ["Positive", "Negative", "Distance (Å)"],
                    ["positive", "negative", "distance_A"])
            + "<p style='color:#64748b;font-size:11px'>Both lists are distance-based "
              "candidates. Hydrogens, donor and acceptor state, protonation and angular "
              "geometry are not evaluated, so a row here is a pair worth inspecting, "
              "not a confirmed hydrogen bond or salt bridge.</p>")

        self.adv_limits.setText(f"<b>Method.</b> {area['method']}. "
                                f"<b>Interpretation.</b> {area['interpretation']}")
        if self.shell and self.shell.project:
            self.shell.project.log_analysis(
                "Structure Lab",
                f"Interface {area['chain_a']}–{area['chain_b']} in "
                f"{self.advanced_src.currentText()}",
                subject=self.advanced_src.currentText(),
                params={"probe_A": area["probe_A"], "points": area["points"],
                        "cutoff": contacts["cutoff"]},
                result={"interface_area_A2": area["interface_area_A2"],
                        "n_atom_pairs": contacts["n_atom_pairs"],
                        "method": area["method"],
                        "limitations": area["interpretation"]},
                provenance="local Biotite SASA difference and atom-pair distances")
            self.shell.refresh_history()

    def export_haddock_template(self):
        res = getattr(self, "advanced", None)
        if not res:
            QMessageBox.information(self, "HADDOCK template",
                                    "Analyse an interface first — the template is built "
                                    "from the residues found at it.")
            return
        contacts = res["contacts"]
        active_a = [rid for rid, _ in contacts["residues_a"]]
        active_b = [rid for rid, _ in contacts["residues_b"]]
        try:
            text = stt.haddock_air_restraint_template(
                contacts["chain_a"], contacts["chain_b"], active_a, active_b)
        except ValueError as exc:
            QMessageBox.warning(self, "HADDOCK template", explain_error(exc))
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Save HADDOCK restraint template", "haddock_air_template.txt",
            "Text (*.txt);;All files (*)")
        if not path:
            return
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        self.shell.set_status(f"Template written to {os.path.basename(path)} — "
                              "check the segment IDs and numbering before using it.")

    def _mutate_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        r = QHBoxLayout()
        r.addWidget(QLabel("Structure"))
        self.mut_src = QComboBox()
        self.mut_src.setMinimumWidth(170)
        r.addWidget(self.mut_src)
        r.addWidget(QLabel("Chain"))
        self.mut_chain = QComboBox()
        r.addWidget(self.mut_chain)
        r.addWidget(QLabel("Residue number"))
        self.mut_resid = QSpinBox()
        self.mut_resid.setRange(-9999, 99999)
        self.mut_resid.setValue(1)
        r.addWidget(self.mut_resid)
        b = QPushButton("Describe this position")
        b.setObjectName("primary")
        b.clicked.connect(self.run_mutate)
        r.addWidget(b)
        r.addStretch(1)
        lay.addLayout(r)
        self.mut_out = QTextBrowser()
        lay.addWidget(self.mut_out, 1)
        return w

    def run_mutate(self):
        pdb = self._pdb(self.mut_src)
        if pdb is None:
            return
        try:
            mr = stt.mutate_report(pdb, self.mut_chain.currentText(), self.mut_resid.value())
        except Exception as e:
            QMessageBox.warning(self, "BIOINTELLIGENCE", explain_error(e))
            return
        burial = mr["exposure"]
        advice = {
            "buried": "A buried position. Substitutions that change size or charge here are "
                      "the most likely to destabilise the protein. Putting a charged residue "
                      "into a hydrophobic core is usually badly tolerated.",
            "intermediate": "Partly buried. Tolerance depends on what it packs against — read "
                            "the neighbour list.",
            "exposed": "A surface position. Usually tolerant of substitution, unless it is part "
                       "of a binding interface or an active site.",
        }.get(burial, "")
        h = [_CSS, f"<h2>{mr['res_name']}{mr['res_id']} (chain {mr['chain']})</h2><table>",
             f"<tr><td><b>Amino acid</b></td><td>{mr['res_name']} ({mr['one_letter']})</td></tr>",
             f"<tr><td><b>SASA</b></td><td>{mr['sasa']:.1f} Å²</td></tr>",
             f"<tr><td><b>Relative exposure</b></td><td>{mr['relative_exposure']:.1f}% — "
             f"<b>{burial}</b></td></tr>",
             f"<tr><td><b>Secondary structure</b></td><td>{mr['secondary_structure']}</td></tr>",
             f"<tr><td><b>Residues within 5 Å</b></td><td>{mr['n_contacts']}</td></tr></table>",
             f"<p>{advice}</p>",
             "<h3>Neighbours within 5 Å</h3><table>"
             "<tr><th>Residue</th><th>Chain</th><th>Closest distance</th></tr>"]
        for n in mr["neighbours"]:
            h.append(f"<tr><td>{n['res_name']}{n['res_id']}</td><td>{n['chain']}</td>"
                     f"<td>{n['distance']:.2f} Å</td></tr>")
        h.append("</table>")
        if mr["secondary_structure"] == "helix" and mr["one_letter"] != "P":
            h.append("<p class=hint>This residue is in a helix — introducing a proline here "
                     "would break it.</p>")
        h.append("<p class=hint><b>This describes the position, it does not predict the "
                 "mutation.</b> No side chain is rebuilt and no stability change is "
                 "calculated. For a ΔΔG prediction use FoldX, Rosetta ddg_monomer or a trained "
                 "predictor; for conservation, align homologues. Geometry is one input to that "
                 "judgement, not the answer.</p>")
        self.mut_out.setHtml("".join(h))
        self.shell.set_status(f"{mr['res_name']}{mr['res_id']}: {burial}, "
                              f"{mr['n_contacts']} neighbours")

    def _notes_tab(self):
        t = QTextBrowser()
        t.setHtml(_NOTES)
        return t

    def _save(self, plot, tag):
        path = self.shell.ask_save(f"{safe_name(tag)}.png",
                                   "PNG (*.png);;PDF (*.pdf);;SVG (*.svg)")
        if path:
            plot.save(path)
            self.shell.saved(path, "plot")


def _row(layout):
    w = QWidget()
    w.setLayout(layout)
    return w


_CSS = ("<style>td,th{padding:3px 9px;vertical-align:top;text-align:left} h2{margin:6px 0 4px 0} "
        "h3{margin:10px 0 4px 0;font-size:14px} .hint{color:#8fa8ba;font-size:11px} "
        "p.hint{color:#8fa8ba;font-size:11px} a{color:#22d3ee}</style>")

_NOTES = _CSS + """
<h1>Methods and limits</h1>

<h2>Superposition</h2>
<p>Kabsch least-squares fit on CA atoms. Three ways to decide which residues correspond:</p>
<ul>
<li><b>sequence</b> — aligns the two sequences with BLOSUM62 first, then superimposes the
matched residues. Use this for mutants, orthologues and different constructs.</li>
<li><b>resid</b> — pairs residues with the same number. Correct when both files use the same
numbering, wrong when they do not.</li>
<li><b>order</b> — pairs the first N residues of each. Only safe when you know they correspond.</li>
</ul>
<p>RMSD is an average dominated by the worst region. Always read the per-residue plot.</p>

<h2>Solvent accessibility</h2>
<p>Shrake-Rupley with a 1.4 Å probe. Relative accessibility divides by the residue's theoretical
maximum (Tien et al. 2013). Secondary structure comes from P-SEA, which uses CA geometry — close
to DSSP but not identical, and DSSP is what most papers report.</p>

<h2>Pocket detection</h2>
<p>A LIGSITE-style scan: the protein is placed on a grid, and each empty grid point is tested
along 7 lines (3 axes, 4 diagonals) for protein on both sides. Points enclosed in enough
directions are clustered into pockets and ranked by volume.</p>
<p>It finds <b>concave geometry</b>. It does not know about hydrophobicity, hydrogen bonding or
electrostatics, so it cannot tell a druggable site from a cleft full of water. The largest
pocket is frequently not the functional one. A small compact domain legitimately has no pocket
above the default threshold — that result is information, not a failure.</p>

<h2>Contacts and interfaces</h2>
<p>Contact maps use CA-CA distance; interfaces use all-atom distance. Both measure proximity
only. A short distance is not a hydrogen bond (that needs donor-acceptor geometry), and a
crystal contact is indistinguishable from a biological interface by coordinates alone.</p>

<h2>Mutation context</h2>
<p>This reports where a residue sits: how buried it is, what secondary structure it is in, and
what it touches. It does <b>not</b> model the mutation. No side chain is rebuilt, nothing is
repacked, and no ΔΔG is predicted — those need FoldX, Rosetta or a trained model.</p>

<h2>Predicted structures</h2>
<p>Everything here assumes the coordinates are meaningful. On an AlphaFold or ESMFold model,
check the pLDDT first: a pocket or an interface found in a region below pLDDT 70 is probably an
artefact of the prediction, not a feature of the protein. Minimising the structure in the
Dynamics module first removes clashes that would otherwise distort these measurements.</p>
"""
