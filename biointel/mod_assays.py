"""MODULE 03b — Lab assays: standard curves (ELISA, Bradford, BCA) and Western densitometry."""
from __future__ import annotations

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox, QDoubleSpinBox, QFileDialog, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
    QMessageBox, QPlainTextEdit, QPushButton, QSplitter, QTabWidget, QTextBrowser,
    QVBoxLayout, QWidget,
)

from . import core_data as cd
from . import core_stats as cs
from . import core_molecular_assays as cma
from .widgets import moved_notice, JobMixin, Plot, SERIES, explain_error, safe_name
from .ui_tabs import ScrollTabWidget, ScrollSplitter


class AssayPanel(QWidget, JobMixin):
    TITLE = "Lab Assays"

    def __init__(self, shell):
        super().__init__()
        self.shell = shell
        self.fit = None
        self.unknowns = []
        self.western = None
        self._build()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        h = QLabel("Lab Assays")
        h.setObjectName("h1")
        root.addWidget(h)
        sub = QLabel("Quantify what you measured at the bench: ELISA and protein-assay standard "
                     "curves, and Western blot densitometry. Runs offline.")
        sub.setObjectName("hint")
        sub.setWordWrap(True)
        root.addWidget(sub)
        tabs = ScrollTabWidget()
        tabs.addTab(self._curve_tab(), "Standard curve (ELISA / Bradford / BCA)")
        tabs.addTab(self._western_tab(), "Western blot densitometry")
        # qPCR was here and on the Transcriptomics page, with the same
        # maths behind both. Transcriptomics keeps it: that version corrects
        # for amplification efficiency, runs the statistics on dCt rather
        # than on fold change, and plots the result.
        tabs.addTab(moved_notice(
            self.shell, "Transcriptomics", "qPCR \u0394\u0394Ct",
            why=("The Transcriptomics page does this with efficiency "
                 "correction, confidence intervals and a statistical test."),
            button_text="Open Transcriptomics \u2192 qPCR"),
            "qPCR \u0394\u0394Ct")
        tabs.addTab(self._enzyme_tab(), "Enzyme kinetics")
        tabs.addTab(self._dose_tab(), "Dose-response")
        root.addWidget(tabs, 1)

    # ========================================================= standard curve
    def _curve_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 8, 0, 0)
        split = ScrollSplitter(Qt.Horizontal)

        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 8, 0)
        ll.addWidget(QLabel("<b>Standards</b> — concentration and signal, one pair per row"))
        self.std_text = QPlainTextEdit()
        self.std_text.setPlainText(cd.DEMO_ELISA)
        self.std_text.setStyleSheet("font-family: Consolas, 'DejaVu Sans Mono', monospace;")
        ll.addWidget(self.std_text, 2)

        box = QGroupBox("Curve")
        bl = QVBoxLayout(box)
        r = QHBoxLayout()
        r.addWidget(QLabel("Model"))
        self.model_box = QComboBox()
        self.model_box.addItems(["4PL", "Linear", "Quadratic", "Semi-log"])
        self.model_box.setToolTip("4PL for ELISA · Linear for Bradford in its linear range · "
                                  "Quadratic for BCA over a wide range")
        r.addWidget(self.model_box, 1)
        bl.addLayout(r)
        r = QHBoxLayout()
        r.addWidget(QLabel("Blank to subtract"))
        self.blank = QDoubleSpinBox()
        self.blank.setRange(-10, 10)
        self.blank.setDecimals(4)
        self.blank.setSingleStep(0.01)
        self.blank.setToolTip("Subtracted from every signal, standards and unknowns alike. "
                              "Leave at 0 if your reader already subtracted it.")
        r.addWidget(self.blank, 1)
        bl.addLayout(r)
        r = QHBoxLayout()
        r.addWidget(QLabel("Dilution factor"))
        self.dilution = QDoubleSpinBox()
        self.dilution.setRange(0.0001, 100000)
        self.dilution.setDecimals(4)
        self.dilution.setValue(1.0)
        self.dilution.setToolTip("Multiplies the read concentration to give the "
                                 "concentration in your original sample.")
        r.addWidget(self.dilution, 1)
        bl.addLayout(r)
        r = QHBoxLayout()
        r.addWidget(QLabel("Units"))
        self.units = QLineEdit("pg/mL")
        r.addWidget(self.units, 1)
        bl.addLayout(r)
        self.logx = QComboBox()
        self.logx.addItems(["log10 x-axis", "linear x-axis"])
        self.logx.currentIndexChanged.connect(lambda: self.run_curve() if self.fit else None)
        bl.addWidget(self.logx)
        ll.addWidget(box)

        ll.addWidget(QLabel("<b>Unknowns</b> — signals, optionally 'name, signal' per row"))
        self.unk_text = QPlainTextEdit("Sample A, 0.845\nSample B, 1.902\nSample C, 0.210")
        self.unk_text.setStyleSheet("font-family: Consolas, 'DejaVu Sans Mono', monospace;")
        self.unk_text.setMaximumHeight(120)
        ll.addWidget(self.unk_text)

        br = QHBoxLayout()
        b = QPushButton("Load from file...")
        b.clicked.connect(self.load_standards)
        br.addWidget(b)
        self.btn_curve = QPushButton("Fit curve and read unknowns")
        self.btn_curve.setObjectName("primary")
        self.btn_curve.setMinimumHeight(34)
        self.btn_curve.clicked.connect(self.run_curve)
        br.addWidget(self.btn_curve, 1)
        ll.addLayout(br)
        split.addWidget(left)

        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(8, 0, 0, 0)
        self.curve_plot = Plot(height=3.4)
        rl.addWidget(self.curve_plot, 3)
        self.curve_out = QTextBrowser()
        rl.addWidget(self.curve_out, 2)
        rr = QHBoxLayout()
        b = QPushButton("Save plot")
        b.clicked.connect(lambda: self._save_plot(self.curve_plot, "standard_curve"))
        rr.addWidget(b)
        b = QPushButton("Export results (CSV)")
        b.clicked.connect(self.export_curve)
        rr.addWidget(b)
        rr.addStretch(1)
        rl.addLayout(rr)
        split.addWidget(right)
        split.setSizes([460, 820])
        split.setChildrenCollapsible(False)
        lay.addWidget(split, 1)
        return w

    # ================================================================ qPCR

    # ============================================================ Enzyme kinetics
    def _enzyme_tab(self):
        w = QWidget(); lay = QVBoxLayout(w)
        lay.addWidget(QLabel("Enter initial-rate data as two columns: substrate concentration, rate. "
                             "Optional protein mass converts rate to specific activity."))
        self.enzyme_text = QPlainTextEdit("substrate,rate\n0.5,12\n1,20\n2,31\n4,42\n8,51\n16,58")
        self.enzyme_text.setStyleSheet("font-family: Consolas, monospace;")
        lay.addWidget(self.enzyme_text, 2)
        row = QHBoxLayout()
        self.enzyme_protein = QLineEdit(); self.enzyme_protein.setPlaceholderText("Protein mass (mg, optional)")
        row.addWidget(QLabel("Protein mass")); row.addWidget(self.enzyme_protein)
        lay.addLayout(row)
        self.enzyme_out = QTextBrowser(); lay.addWidget(self.enzyme_out, 2)
        row = QHBoxLayout()
        b = QPushButton("Fit Michaelis–Menten"); b.setObjectName("primary")
        b.clicked.connect(self.run_enzyme); row.addWidget(b)
        b = QPushButton("Export CSV"); b.clicked.connect(self.export_enzyme); row.addWidget(b)
        lay.addLayout(row); self.enzyme_result = None
        return w

    def run_enzyme(self):
        try:
            df = cd.parse_pasted(self.enzyme_text.toPlainText())
            num = cd.numeric_columns(df)
            if len(num) < 2: raise ValueError("Need two numeric columns: substrate and rate.")
            result = cma.enzyme_kinetics(df[num[0]].tolist(), df[num[1]].tolist())
            protein = self.enzyme_protein.text().strip()
            activity = cma.specific_activity(result["vmax"], float(protein)) if protein else None
        except Exception as e:
            QMessageBox.warning(self, "BIOINTELLIGENCE", f"Enzyme analysis failed:\n{e}"); return
        self.enzyme_result = result
        extra = f"<tr><td>Specific activity at Vmax</td><td>{activity:.4g} rate units/mg</td></tr>" if activity is not None else ""
        self.enzyme_out.setHtml(_CSS + f"<h2>Michaelis–Menten fit</h2><table>"
            f"<tr><td>Vmax</td><td>{result['vmax']:.5g}</td></tr>"
            f"<tr><td>Km</td><td>{result['km']:.5g}</td></tr>"
            f"<tr><td>R²</td><td>{result['r2']:.5f}</td></tr>{extra}</table>"
            "<p class=hint>Fit is descriptive and depends on initial-rate measurements, substrate range and assay conditions. Inspect residuals and replicate structure before biological conclusions.</p>")
        if self.shell.project:
            self.shell.project.log_analysis("Lab Assays", "Michaelis-Menten kinetics",
                params={"protein_mg": protein or None}, result={"Km": result["km"], "Vmax": result["vmax"], "r2": result["r2"]},
                provenance="scipy nonlinear least-squares fit")
            self.shell.refresh_history()
        self.shell.set_status("Michaelis–Menten fit complete")

    def export_enzyme(self):
        if not self.enzyme_result:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Fit enzyme data first."); return
        path = self.shell.ask_save("enzyme_kinetics.csv", "CSV (*.csv)")
        if path:
            import pandas as pd
            pd.DataFrame({"substrate": self.enzyme_result["substrate"], "observed_rate": self.enzyme_result["rate"],
                          "predicted_rate": self.enzyme_result["predicted"]}).to_csv(path, index=False)
            self.shell.saved(path, "enzyme kinetics")

    # ================================================================ Dose response
    def _dose_tab(self):
        w = QWidget(); lay = QVBoxLayout(w)
        lay.addWidget(QLabel("Enter positive concentration and measured response values. Use increasing or decreasing response direction."))
        self.dose_text = QPlainTextEdit("concentration,response\n0.01,2\n0.03,5\n0.1,15\n0.3,38\n1,68\n3,88\n10,96")
        self.dose_text.setStyleSheet("font-family: Consolas, monospace;")
        lay.addWidget(self.dose_text, 2)
        row = QHBoxLayout()
        self.dose_direction = QComboBox(); self.dose_direction.addItems(["increasing", "decreasing"])
        row.addWidget(QLabel("Response")); row.addWidget(self.dose_direction); row.addStretch(1)
        lay.addLayout(row)
        self.dose_out = QTextBrowser(); lay.addWidget(self.dose_out, 2)
        row = QHBoxLayout()
        b = QPushButton("Fit 4PL dose-response"); b.setObjectName("primary")
        b.clicked.connect(self.run_dose); row.addWidget(b)
        b = QPushButton("Export CSV"); b.clicked.connect(self.export_dose); row.addWidget(b)
        lay.addLayout(row); self.dose_result = None
        return w

    def run_dose(self):
        try:
            df = cd.parse_pasted(self.dose_text.toPlainText())
            num = cd.numeric_columns(df)
            if len(num) < 2: raise ValueError("Need concentration and response columns.")
            result = cma.dose_response(df[num[0]].tolist(), df[num[1]].tolist(),
                                      self.dose_direction.currentText())
        except Exception as e:
            QMessageBox.warning(self, "BIOINTELLIGENCE", f"Dose-response fit failed:\n{e}"); return
        self.dose_result = result
        self.dose_out.setHtml(_CSS + "<h2>4PL concentration-response fit</h2><table>"
            f"<tr><td>Bottom</td><td>{result['bottom']:.5g}</td></tr>"
            f"<tr><td>Top</td><td>{result['top']:.5g}</td></tr>"
            f"<tr><td>EC50 / midpoint</td><td><b>{result['ec50']:.5g}</b></td></tr>"
            f"<tr><td>Hill slope</td><td>{result['hill_slope']:.5g}</td></tr>"
            f"<tr><td>R²</td><td>{result['r2']:.5f}</td></tr></table>"
            f"<p class=hint>{result['note']} IC50 should only be reported when the assay and response definition support that interpretation.</p>")
        if self.shell.project:
            self.shell.project.log_analysis("Lab Assays", "4PL dose-response",
                result={"EC50": result["ec50"], "hill_slope": result["hill_slope"], "r2": result["r2"]},
                provenance="scipy nonlinear 4-parameter logistic fit")
            self.shell.refresh_history()
        self.shell.set_status("Dose-response fit complete")

    def export_dose(self):
        if not self.dose_result:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Fit dose-response data first."); return
        path = self.shell.ask_save("dose_response.csv", "CSV (*.csv)")
        if path:
            import pandas as pd
            pd.DataFrame({"concentration": self.dose_result["concentration"],
                          "observed_response": self.dose_result["response"],
                          "predicted_response": self.dose_result["predicted"]}).to_csv(path, index=False)
            self.shell.saved(path, "dose-response results")

    def load_standards(self, path=None):
        if not isinstance(path, (str, list, tuple)):
            path, _ = QFileDialog.getOpenFileName(
                self, "Load standards", "", "Tables (*.csv *.tsv *.txt *.xlsx *.xls);;All files (*)")
        else:
            path = path
        if not path:
            return
        try:
            df = cd.load_table(path)
            self.std_text.setPlainText(df.to_csv(index=False))
        except Exception as e:
            QMessageBox.warning(self, "BIOINTELLIGENCE", f"Could not read the file:\n{e}")

    def _parse_standards(self):
        try:
            df = cd.parse_pasted(self.std_text.toPlainText())
        except Exception:
            nums = cd.parse_numbers(self.std_text.toPlainText())
            if len(nums) < 6 or len(nums) % 2:
                raise ValueError("Could not read the standards. Use two columns: "
                                 "concentration and signal.")
            return nums[0::2], nums[1::2]
        num = cd.numeric_columns(df)
        if len(num) < 2:
            raise ValueError("The standards table needs two numeric columns "
                             "(concentration and signal).")
        return df[num[0]].tolist(), df[num[1]].tolist()

    def _parse_unknowns(self):
        names, sigs = [], []
        for i, line in enumerate(self.unk_text.toPlainText().splitlines()):
            line = line.strip()
            if not line:
                continue
            parts = [p.strip() for p in line.replace("\t", ",").split(",") if p.strip()]
            nums = [p for p in parts if _isnum(p)]
            if not nums:
                continue
            label = " ".join(p for p in parts if not _isnum(p)) or f"Unknown {i + 1}"
            for k, nv in enumerate(nums):
                names.append(label if len(nums) == 1 else f"{label} ({k + 1})")
                sigs.append(float(nv))
        return names, sigs

    def run_curve(self):
        try:
            conc, sig = self._parse_standards()
            blank = self.blank.value()
            sig = [s - blank for s in sig]
            fit = cs.fit_standard_curve(conc, sig, self.model_box.currentText())
            names, usig = self._parse_unknowns()
            usig_b = [s - blank for s in usig]
            unknowns = cs.interpolate_unknowns(fit, usig_b, self.dilution.value()) if usig else []
            for n, u, raw in zip(names, unknowns, usig):
                u["name"] = n
                u["raw_signal"] = raw
        except Exception as e:
            QMessageBox.warning(self, "BIOINTELLIGENCE", f"Could not fit the curve:\n{e}")
            return
        self.fit, self.unknowns = fit, unknowns
        self._draw_curve()
        if self.shell.project:
            self.shell.project.log_analysis(
                "Lab Assays", f"{fit['model']} standard curve", subject=self.units.text(),
                params={"model": fit["model"], "blank": blank,
                        "dilution": self.dilution.value()},
                result={"r2": fit["r2"], "equation": fit["equation"],
                        "n_unknowns": len(unknowns)},
                provenance="scipy curve_fit / linregress on user data")
            self.shell.refresh_history()
        self.shell.set_status(f"{fit['model']} fitted, R² = {fit['r2']:.4f}")

    def _draw_curve(self):
        fit, unk = self.fit, self.unknowns
        unit = self.units.text() or "units"
        ax = self.curve_plot.fresh()
        x = np.asarray(fit["x"], float)
        y = np.asarray(fit["y"], float)
        logx = self.logx.currentIndex() == 0 and (x > 0).sum() >= 3
        xs_pos = x[x > 0]
        if logx:
            xs = np.logspace(np.log10(xs_pos.min()), np.log10(x.max()), 200)
        else:
            xs = np.linspace(x.min(), x.max(), 200)
        ax.plot(xs, fit["predict"](xs), color="#fb7185", lw=1.4, label="fit", zorder=2)
        ax.scatter(x, y, color="#22d3ee", s=46, zorder=3, edgecolors="white", linewidths=0.6,
                   label="standards")
        for u in unk:
            c = u["concentration"]
            if np.isfinite(c) and (not logx or c > 0):
                ax.scatter([c], [u["signal"]], color="#fbbf24", marker="D", s=40, zorder=4,
                           edgecolors="#0b2033", linewidths=0.6)
                ax.annotate(u["name"], (c, u["signal"]), fontsize=6,
                            xytext=(5, 4), textcoords="offset points")
        if logx:
            ax.set_xscale("log")
        ax.set_xlabel(f"Concentration ({unit})")
        ax.set_ylabel("Signal (blank-subtracted)")
        ax.set_title(f"{fit['model']} standard curve — R² = {fit['r2']:.4f}")
        ax.legend(fontsize=7)
        ax.grid(alpha=0.3, which="both")
        self.curve_plot.draw_idle()

        r2col = "#34d399" if fit["r2"] >= 0.99 else "#fbbf24" if fit["r2"] >= 0.97 else "#fb7185"
        h = [_CSS, "<h2>Curve</h2><table>",
             f"<tr><td><b>Model</b></td><td>{fit['model']}</td></tr>",
             f"<tr><td><b>Equation</b></td><td>{fit['equation']}</td></tr>",
             f"<tr><td><b>R²</b></td><td><b style='color:{r2col}'>{fit['r2']:.5f}</b></td></tr>",
             f"<tr><td><b>Standards used</b></td><td>{fit['n_points']}</td></tr>",
             f"<tr><td><b>Working range</b></td>"
             f"<td>{fit['x_range'][0]:,.4g} – {fit['x_range'][1]:,.4g} {unit}</td></tr>"]
        if fit["model"] == "4PL":
            p = fit["params"]
            h.append(f"<tr><td><b>EC50 / midpoint</b></td><td>{p['ec50']:,.4g} {unit}</td></tr>")
            h.append(f"<tr><td><b>Hill slope</b></td><td>{p['hill']:.4g}</td></tr>")
        h.append("</table>")
        if fit["r2"] < 0.99:
            h.append("<p style='color:#fbbf24'>R² is below 0.99. Check for a bad standard, "
                     "a pipetting error, or try a different curve model.</p>")
        if unk:
            h.append(f"<h3>Unknowns</h3><table><tr><th>Sample</th><th>Signal</th>"
                     f"<th>Read ({unit})</th><th>× dilution</th><th></th></tr>")
            for u in unk:
                c = u["concentration"]
                fc = u["final_concentration"]
                flag = (f"<span style='color:#fbbf24'>{u['flag']}</span>" if u["flag"] else "")
                h.append(f"<tr><td>{u['name']}</td><td>{u['raw_signal']:.4g}</td>"
                         f"<td>{c:,.4g}</td><td><b>{fc:,.4g}</b></td><td>{flag}</td></tr>"
                         if np.isfinite(c) else
                         f"<tr><td>{u['name']}</td><td>{u['raw_signal']:.4g}</td>"
                         f"<td colspan=3 style='color:#fb7185'>{u['flag']}</td></tr>")
            h.append("</table>")
            vals = [u["final_concentration"] for u in unk if np.isfinite(u["final_concentration"])]
            if len(vals) > 1:
                h.append(f"<p>Mean {np.mean(vals):,.4g} {unit}, SD {np.std(vals, ddof=1):,.4g}, "
                         f"CV {100 * np.std(vals, ddof=1) / np.mean(vals):.1f}%</p>")
        h.append("<p class=hint>A value outside the standard range is extrapolated and should be "
                 "re-run at a different dilution rather than reported. For ELISA the 4PL curve is "
                 "the standard choice; a linear fit through a sigmoid will bias both ends.</p>")
        self.curve_out.setHtml("".join(h))

    def export_curve(self):
        if not self.fit:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Fit a curve first.")
            return
        path = self.shell.ask_save("standard_curve.csv", "CSV (*.csv)")
        if not path:
            return
        unit = self.units.text() or "units"
        rows = [["STANDARD", f"{c:g}", f"{s:g}", "", "", ""]
                for c, s in zip(self.fit["x"], self.fit["y"])]
        rows.append([])
        rows.append(["MODEL", self.fit["model"], "R2", f"{self.fit['r2']:.6f}",
                     "Equation", self.fit["equation"]])
        rows.append([])
        for u in self.unknowns:
            rows.append(["UNKNOWN", u["name"], f"{u['raw_signal']:g}",
                         f"{u['concentration']:.6g}", f"{u['final_concentration']:.6g}",
                         u["flag"]])
        text = cd.rows_to_csv(["Type", f"Concentration ({unit}) / Name", "Signal",
                               f"Read ({unit})", f"Final ({unit})", "Flag"], rows)
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        self.shell.saved(path, "standard curve results")

    # ============================================================== Western
    def _western_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 8, 0, 0)
        split = ScrollSplitter(Qt.Horizontal)

        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 8, 0)
        info = QLabel("Enter background-subtracted band intensities from ImageJ or your imager. "
                      "One row per lane. Each target band is divided by its loading-control band, "
                      "then by the control group's mean.")
        info.setObjectName("hint")
        info.setWordWrap(True)
        ll.addWidget(info)
        ll.addWidget(QLabel("<b>Lanes</b>"))
        self.wb_text = QPlainTextEdit(
            "Group,Target,Loading\n"
            "Control,10520,30100\n"
            "Control,9880,29400\n"
            "Control,10310,30500\n"
            "Treated,19800,29900\n"
            "Treated,21050,30800\n"
            "Treated,20400,30200\n")
        self.wb_text.setStyleSheet("font-family: Consolas, 'DejaVu Sans Mono', monospace;")
        ll.addWidget(self.wb_text, 1)
        r = QHBoxLayout()
        r.addWidget(QLabel("Control group"))
        self.wb_control = QComboBox()
        self.wb_control.setEditable(True)
        self.wb_control.setMinimumWidth(140)
        r.addWidget(self.wb_control, 1)
        r.addWidget(QLabel("Protein"))
        self.wb_name = QLineEdit()
        self.wb_name.setPlaceholderText("e.g. p-ERK / GAPDH")
        r.addWidget(self.wb_name, 1)
        ll.addLayout(r)
        br = QHBoxLayout()
        b = QPushButton("Load file...")
        b.clicked.connect(self.load_western)
        br.addWidget(b)
        b = QPushButton("Read groups")
        b.clicked.connect(self._read_wb_groups)
        br.addWidget(b)
        self.btn_wb = QPushButton("Analyse")
        self.btn_wb.setObjectName("primary")
        self.btn_wb.clicked.connect(self.run_western)
        br.addWidget(self.btn_wb, 1)
        ll.addLayout(br)
        split.addWidget(left)

        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(8, 0, 0, 0)
        self.wb_plot = Plot(height=3.2)
        rl.addWidget(self.wb_plot, 3)
        self.wb_out = QTextBrowser()
        rl.addWidget(self.wb_out, 2)
        rr = QHBoxLayout()
        b = QPushButton("Save plot")
        b.clicked.connect(lambda: self._save_plot(self.wb_plot, "western"))
        rr.addWidget(b)
        b = QPushButton("Export (CSV)")
        b.clicked.connect(self.export_western)
        rr.addWidget(b)
        rr.addStretch(1)
        rl.addLayout(rr)
        split.addWidget(right)
        split.setSizes([460, 820])
        split.setChildrenCollapsible(False)
        lay.addWidget(split, 1)
        return w

    def load_western(self, path=None):
        if not isinstance(path, (str, list, tuple)):
            path, _ = QFileDialog.getOpenFileName(
                self, "Load densitometry", "", "Tables (*.csv *.tsv *.txt *.xlsx *.xls);;All files (*)")
        else:
            path = path
        if not path:
            return
        try:
            df = cd.load_table(path)
            self.wb_text.setPlainText(df.to_csv(index=False))
            self._read_wb_groups()
        except Exception as e:
            QMessageBox.warning(self, "BIOINTELLIGENCE", f"Could not read the file:\n{e}")

    def _wb_frame(self):
        df = cd.parse_pasted(self.wb_text.toPlainText())
        txt = cd.text_columns(df)
        num = cd.numeric_columns(df)
        if not txt or len(num) < 2:
            raise ValueError("Need a group column and two numeric columns "
                             "(target band, loading-control band).")
        return df, txt[0], num[0], num[1]

    def _read_wb_groups(self):
        try:
            df, gcol, _, _ = self._wb_frame()
        except Exception as e:
            QMessageBox.warning(self, "BIOINTELLIGENCE", explain_error(e))
            return
        vals = list(dict.fromkeys(df[gcol].astype(str)))
        cur = self.wb_control.currentText()
        self.wb_control.clear()
        self.wb_control.addItems(vals)
        if cur in vals:
            self.wb_control.setCurrentText(cur)
        else:
            for i, v in enumerate(vals):
                if any(k in v.lower() for k in ("control", "ctrl", "untreated", "vehicle", "wt")):
                    self.wb_control.setCurrentIndex(i)
                    break

    def run_western(self):
        try:
            df, gcol, tcol, lcol = self._wb_frame()
            if not self.wb_control.currentText():
                self._read_wb_groups()
            target = cd.groups_from_long(df, gcol, tcol)
            loading = cd.groups_from_long(df, gcol, lcol)
            res = cs.western_normalise(target, loading, self.wb_control.currentText())
        except Exception as e:
            QMessageBox.warning(self, "BIOINTELLIGENCE", f"Could not analyse:\n{e}")
            return
        self.western = res
        name = self.wb_name.text().strip() or "target"
        ax = self.wb_plot.fresh()
        groups = res["groups"]
        means = [np.nanmean(res["relative"][g]) for g in groups]
        errs = [cs.sem(res["relative"][g]) for g in groups]
        ax.bar(groups, means, yerr=errs, capsize=5,
               color=[SERIES[i % len(SERIES)] for i in range(len(groups))])
        for i, g in enumerate(groups):
            pts = res["relative"][g]
            ax.scatter([i] * len(pts), pts, color="#0b2033", s=18, zorder=3,
                       edgecolors="white", linewidths=0.6)
        ax.axhline(1.0, color="#8fa8ba", ls="--", lw=0.8)
        ax.set_ylabel(f"{name} / loading control\n(relative to {res['control']})")
        ax.set_title(f"Western densitometry — {name}")
        ax.grid(axis="y", alpha=0.3)
        st = res["stats"]
        if st and len(groups) == 2 and np.isfinite(st.get("p", np.nan)):
            top = max(m + (e if np.isfinite(e) else 0) for m, e in zip(means, errs))
            ax.text(0.5, top * 1.1, st["stars"], ha="center", fontsize=11)
            ax.set_ylim(0, top * 1.3)
        self.wb_plot.draw_idle()

        h = [_CSS, f"<h2>{name}</h2><table><tr><th>Group</th><th>n</th>"
             "<th>mean target/loading</th><th>relative to control</th><th>SEM</th></tr>"]
        for g in groups:
            ratio = res["ratios"][g]
            rel = res["relative"][g]
            h.append(f"<tr><td>{g}</td><td>{len(rel)}</td><td>{np.nanmean(ratio):.4f}</td>"
                     f"<td><b>{np.nanmean(rel):.4f}</b></td><td>{cs.sem(rel):.4f}</td></tr>")
        h.append("</table>")
        if st:
            h.append(f"<h3>Statistics</h3><p>{st['test']}: statistic = {st['statistic']:.4g}, "
                     f"<b>p = {st['p']:.4g}</b> ({st['stars']})</p>")
            if "cohens_d" in st and np.isfinite(st["cohens_d"]):
                h.append(f"<p>Cohen's d = {st['cohens_d']:.3f}</p>")
            if st.get("posthoc"):
                h.append("<h3>Pairwise (Benjamini-Hochberg)</h3><table>")
                for d in st["posthoc"]:
                    h.append(f"<tr><td>{d['a']} vs {d['b']}</td><td>p = {d['p']:.4g}</td>"
                             f"<td>q = {d['q']:.4g}</td><td>{d['stars']}</td></tr>")
                h.append("</table>")
        h.append("<p class=hint>Subtract background before entering intensities, and make sure "
                 "every band is inside the detector's linear range — a saturated band makes the "
                 "ratio meaningless. A total-protein stain is a more reliable loading control "
                 "than a single housekeeping protein.</p>")
        self.wb_out.setHtml("".join(h))
        if self.shell.project:
            self.shell.project.log_analysis(
                "Lab Assays", f"Western densitometry: {name}", subject=name,
                params={"control": res["control"]},
                result={"relative_means": {g: float(np.nanmean(res["relative"][g]))
                                           for g in groups},
                        "p": st.get("p") if st else None},
                provenance="target/loading ratio normalised to control group; scipy statistics")
            self.shell.refresh_history()
        self.shell.set_status(f"Western analysis done for {name}")

    def export_western(self):
        if not self.western:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Run the analysis first.")
            return
        name = safe_name(self.wb_name.text() or "western")
        path = self.shell.ask_save(f"{name}_densitometry.csv", "CSV (*.csv)")
        if not path:
            return
        res = self.western
        rows = []
        for g in res["groups"]:
            for i, (ratio, rel) in enumerate(zip(res["ratios"][g], res["relative"][g])):
                rows.append([g, i + 1, f"{ratio:.6f}", f"{rel:.6f}"])
            rows.append([g, "MEAN", f"{np.nanmean(res['ratios'][g]):.6f}",
                         f"{np.nanmean(res['relative'][g]):.6f}"])
        st = res["stats"]
        if st:
            rows.append([])
            rows.append(["Test", st.get("test", ""), "p", f"{st.get('p', float('nan')):.6g}"])
        text = cd.rows_to_csv(["Group", "Lane", "Target/Loading", "Relative to control"], rows)
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        self.shell.saved(path, "densitometry results")

    def _save_plot(self, plot, tag):
        path = self.shell.ask_save(f"{tag}.png", "PNG (*.png);;PDF (*.pdf);;SVG (*.svg)")
        if path:
            plot.save(path)
            self.shell.saved(path, "plot")


def _isnum(s: str) -> bool:
    try:
        float(s)
        return True
    except ValueError:
        return False


_CSS = ("<style>td,th{padding:3px 9px;vertical-align:top;text-align:left} h2{margin:4px 0} "
        "h3{margin:10px 0 4px 0;font-size:14px} .hint{color:#8fa8ba;font-size:11px} "
        "p.hint{color:#8fa8ba;font-size:11px} a{color:#22d3ee}</style>")
