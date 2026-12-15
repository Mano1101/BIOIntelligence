"""MODULE 17 — Experimental design: sample size, power and test selection."""
from __future__ import annotations

import numpy as np
from PySide6.QtWidgets import (
    QComboBox, QDoubleSpinBox, QGroupBox, QHBoxLayout, QLabel, QMessageBox, QPlainTextEdit, QLineEdit, QFileDialog, QCheckBox,
    QPushButton, QSpinBox, QSplitter, QTabWidget, QTextBrowser, QVBoxLayout, QWidget,
)
from PySide6.QtCore import Qt

from . import core_data as cd
from . import core_stats as cs
from . import core_advanced_design as advdesign
from .widgets import JobMixin, Plot, code_block_style, explain_error
from .ui_tabs import ScrollTabWidget, ScrollSplitter


class DesignPanel(QWidget, JobMixin):
    TITLE = "Experimental Design"

    def __init__(self, shell):
        super().__init__()
        self.shell = shell
        self.last = None
        self._build()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        h = QLabel("Experimental Design")
        h.setObjectName("h1")
        root.addWidget(h)
        sub = QLabel("How many samples do you need, and which test should you use? "
                     "Plan this before you run the experiment, not after. Runs offline.")
        sub.setObjectName("hint")
        sub.setWordWrap(True)
        root.addWidget(sub)
        tabs = ScrollTabWidget()
        tabs.addTab(self._power_tab(), "Sample size && power")
        tabs.addTab(self._test_tab(), "Which test should I use?")
        tabs.addTab(self._guide_tab(), "Design checklist")
        tabs.addTab(self._advanced_design_tab(), "Advanced design && randomisation")
        root.addWidget(tabs, 1)

    # ============================================================ power
    def _power_tab(self):
        w = QWidget()
        split = ScrollSplitter(Qt.Horizontal)
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 8, 0, 0)

        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 8, 0)

        box = QGroupBox("1. How big an effect do you expect?")
        bl = QVBoxLayout(box)
        r = QHBoxLayout()
        r.addWidget(QLabel("Enter as"))
        self.eff_mode = QComboBox()
        self.eff_mode.addItems(["Cohen's d directly", "Two means and a pilot SD",
                                "Percent change and CV"])
        self.eff_mode.currentIndexChanged.connect(self._mode_changed)
        r.addWidget(self.eff_mode, 1)
        bl.addLayout(r)

        self.d_row = QHBoxLayout()
        self.d_row.addWidget(QLabel("Cohen's d"))
        self.d_spin = QDoubleSpinBox()
        self.d_spin.setRange(0.05, 10)
        self.d_spin.setSingleStep(0.1)
        self.d_spin.setValue(0.8)
        self.d_spin.setToolTip("0.2 small · 0.5 medium · 0.8 large")
        self.d_row.addWidget(self.d_spin, 1)
        bl.addLayout(self.d_row)

        self.m_widget = QWidget()
        ml = QVBoxLayout(self.m_widget)
        ml.setContentsMargins(0, 0, 0, 0)
        for label, attr, val in [("Control mean", "m1", 100.0), ("Expected treated mean", "m2", 130.0),
                                 ("SD (from pilot data)", "sd", 25.0)]:
            r = QHBoxLayout()
            r.addWidget(QLabel(label))
            sp = QDoubleSpinBox()
            sp.setRange(-1e9, 1e9)
            sp.setDecimals(4)
            sp.setValue(val)
            setattr(self, attr, sp)
            r.addWidget(sp, 1)
            ml.addLayout(r)
        bl.addWidget(self.m_widget)

        self.p_widget = QWidget()
        pl = QVBoxLayout(self.p_widget)
        pl.setContentsMargins(0, 0, 0, 0)
        for label, attr, val in [("Percent change to detect", "pct", 30.0),
                                 ("Coefficient of variation (%)", "cv", 25.0)]:
            r = QHBoxLayout()
            r.addWidget(QLabel(label))
            sp = QDoubleSpinBox()
            sp.setRange(0.01, 1000)
            sp.setDecimals(2)
            sp.setValue(val)
            setattr(self, attr, sp)
            r.addWidget(sp, 1)
            pl.addLayout(r)
        bl.addWidget(self.p_widget)
        ll.addWidget(box)

        box2 = QGroupBox("2. Design")
        b2 = QVBoxLayout(box2)
        r = QHBoxLayout()
        r.addWidget(QLabel("Comparison"))
        self.design = QComboBox()
        self.design.addItems(["Two groups (t-test)", "More than two groups (one-way ANOVA)"])
        self.design.currentIndexChanged.connect(self._mode_changed)
        r.addWidget(self.design, 1)
        b2.addLayout(r)
        self.k_row = QHBoxLayout()
        self.k_row.addWidget(QLabel("Number of groups"))
        self.k_spin = QSpinBox()
        self.k_spin.setRange(2, 20)
        self.k_spin.setValue(3)
        self.k_row.addWidget(self.k_spin, 1)
        b2.addLayout(self.k_row)
        for label, attr, val, dec in [("Power (1 − β)", "power", 0.80, 2),
                                      ("Significance α", "alpha", 0.05, 3)]:
            r = QHBoxLayout()
            r.addWidget(QLabel(label))
            sp = QDoubleSpinBox()
            sp.setRange(0.001, 0.999)
            sp.setDecimals(dec)
            sp.setSingleStep(0.01)
            sp.setValue(val)
            setattr(self, attr, sp)
            r.addWidget(sp, 1)
            b2.addLayout(r)
        r = QHBoxLayout()
        r.addWidget(QLabel("Expected attrition (%)"))
        self.attrition = QDoubleSpinBox()
        self.attrition.setRange(0, 90)
        self.attrition.setValue(10)
        self.attrition.setToolTip("Animals or samples you expect to lose — "
                                  "ethics committees ask for this.")
        r.addWidget(self.attrition, 1)
        b2.addLayout(r)
        ll.addWidget(box2)

        b = QPushButton("Calculate sample size")
        b.setObjectName("primary")
        b.setMinimumHeight(36)
        b.clicked.connect(self.run_power)
        ll.addWidget(b)
        ll.addStretch(1)
        split.addWidget(left)

        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(8, 0, 0, 0)
        self.power_out = QTextBrowser()
        rl.addWidget(self.power_out, 1)
        self.power_plot = Plot(height=3.0)
        rl.addWidget(self.power_plot, 1)
        b = QPushButton("Save power curve")
        b.clicked.connect(lambda: self._save(self.power_plot, "power_curve"))
        rl.addWidget(b)
        split.addWidget(right)
        split.setSizes([430, 830])
        split.setChildrenCollapsible(False)
        lay.addWidget(split, 1)
        self._mode_changed()
        return w

    def _mode_changed(self):
        mode = self.eff_mode.currentIndex()
        for i in range(self.d_row.count()):
            it = self.d_row.itemAt(i).widget()
            if it:
                it.setVisible(mode == 0)
        self.m_widget.setVisible(mode == 1)
        self.p_widget.setVisible(mode == 2)
        anova = self.design.currentIndex() == 1
        for i in range(self.k_row.count()):
            it = self.k_row.itemAt(i).widget()
            if it:
                it.setVisible(anova)

    def _effect_size(self) -> tuple[float, str]:
        mode = self.eff_mode.currentIndex()
        if mode == 0:
            return self.d_spin.value(), "entered directly"
        if mode == 1:
            d = cs.effect_from_means(self.m1.value(), self.m2.value(), self.sd.value())
            return d, (f"from means {self.m1.value():g} vs {self.m2.value():g} "
                       f"with SD {self.sd.value():g}")
        # percent change with CV: d = %change / CV
        cv = self.cv.value()
        d = self.pct.value() / cv if cv else float("nan")
        return d, f"from a {self.pct.value():g}% change with CV {cv:g}%"

    def run_power(self):
        d, how = self._effect_size()
        if not np.isfinite(d) or d <= 0:
            QMessageBox.warning(self, "BIOINTELLIGENCE",
                                "The effect size works out to zero or is not valid. "
                                "Check the numbers you entered.")
            return
        alpha, power = self.alpha.value(), self.power.value()
        anova = self.design.currentIndex() == 1
        try:
            if anova:
                k = self.k_spin.value()
                # Cohen's f from d for the two most extreme groups: f = d/2
                f = d / 2.0
                n = cs.sample_size_anova(f, k, power, alpha)
                groups = k
                test_name = f"one-way ANOVA, {k} groups (Cohen's f = {f:.3f})"
            else:
                n = cs.sample_size_ttest(d, power, alpha)
                groups = 2
                test_name = "two-sample t-test"
        except Exception as e:
            QMessageBox.warning(self, "BIOINTELLIGENCE", f"Could not compute sample size:\n{e}")
            return
        import math
        n_round = max(2, math.ceil(n))
        an = cs.animal_numbers(n_round, groups, self.attrition.value())
        achieved = cs.power_ttest(d, n_round, alpha) if not anova else power

        h = [_CSS, "<h2>Sample size</h2>",
             f"<p style='font-size:17px'>You need <b style='color:#22d3ee'>{n_round}</b> "
             f"per group &nbsp;·&nbsp; <b>{groups}</b> groups &nbsp;·&nbsp; "
             f"<b>{n_round * groups}</b> in total</p>",
             f"<p>With {self.attrition.value():g}% attrition allowance: "
             f"<b>{an['per_group']} per group, {an['total']} in total</b>.</p>",
             "<table>",
             f"<tr><td><b>Effect size (Cohen's d)</b></td><td>{d:.4f} — {how}</td></tr>",
             f"<tr><td><b>Interpretation</b></td><td>{_d_words(d)}</td></tr>",
             f"<tr><td><b>Test assumed</b></td><td>{test_name}, two-sided</td></tr>",
             f"<tr><td><b>Power (1 − β)</b></td><td>{power:.2f}</td></tr>",
             f"<tr><td><b>Significance (α)</b></td><td>{alpha:.3f}</td></tr>",
             f"<tr><td><b>Exact n</b></td><td>{n:.2f} → rounded up to {n_round}</td></tr>"]
        if not anova:
            h.append(f"<tr><td><b>Power actually achieved at n={n_round}</b></td>"
                     f"<td>{achieved:.3f}</td></tr>")
        h.append("</table>")
        h.append("<h3>Sentence for your methods or ethics application</h3>"
                 f"<p style='{code_block_style()}padding:9px;border-radius:6px'>"
                 f"A power analysis was performed for a two-sided {('one-way ANOVA' if anova else 'two-sample t-test')} "
                 f"with α = {alpha:g} and power = {power:g}. Assuming an effect size of "
                 f"Cohen's d = {d:.2f} ({how}), {n_round} subjects per group are required "
                 f"({n_round * groups} in total). Allowing for {self.attrition.value():g}% "
                 f"attrition, {an['per_group']} per group ({an['total']} in total) will be used.</p>")
        h.append("<p class=hint>Power analysis is only as good as the effect size you assume. "
                 "Take the SD from your own pilot data or from a published study using the same "
                 "assay — not from the effect you hope to see. For ANOVA this uses Cohen's f = d/2, "
                 "which treats d as the difference between the two most extreme groups.</p>")
        self.power_out.setHtml("".join(h))

        ns, pw = cs.power_curve(d, alpha, 60)
        ax = self.power_plot.fresh()
        ax.plot(ns, pw, color="#22d3ee", lw=1.5)
        ax.axhline(power, color="#fbbf24", ls="--", lw=0.9, label=f"target power {power:g}")
        ax.axvline(n_round, color="#fb7185", ls="--", lw=0.9, label=f"n = {n_round}")
        ax.set_xlabel("n per group")
        ax.set_ylabel("Power")
        ax.set_ylim(0, 1.02)
        ax.set_title(f"Power vs sample size (d = {d:.2f}, α = {alpha:g})")
        ax.legend(fontsize=7, loc="lower right")
        ax.grid(alpha=0.3)
        self.power_plot.draw_idle()

        self.last = {"d": d, "n_per_group": n_round, "groups": groups,
                     "total": n_round * groups, "with_attrition": an}
        if self.shell.project:
            self.shell.project.log_analysis(
                "Experimental Design", f"Sample size: n = {n_round} per group",
                params={"effect_size_d": d, "power": power, "alpha": alpha,
                        "design": test_name},
                result=self.last,
                provenance="statsmodels TTestIndPower / FTestAnovaPower")
            self.shell.refresh_history()
        self.shell.set_status(f"n = {n_round} per group ({an['total']} total with attrition)")

    # ======================================================== test chooser
    def _test_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 8, 0, 0)
        lay.addWidget(QLabel("<b>Paste your groups and let the app check the assumptions</b>"))
        hint = QLabel("One group per line: a name, then the values. "
                      "The app runs Shapiro-Wilk for normality and Levene's test for equal "
                      "variances, then picks a test and runs it.")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        split = ScrollSplitter(Qt.Horizontal)
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 8, 0)
        self.groups_text = QPlainTextEdit(
            "Control, 12.1, 11.8, 12.5, 11.9, 12.3\n"
            "Low dose, 13.9, 14.2, 13.5, 14.0, 13.7\n"
            "High dose, 16.8, 17.2, 16.1, 17.5, 16.9")
        self.groups_text.setStyleSheet("font-family: Consolas, 'DejaVu Sans Mono', monospace;")
        ll.addWidget(self.groups_text, 1)
        r = QHBoxLayout()
        r.addWidget(QLabel("Test"))
        self.test_box = QComboBox()
        self.test_box.addItems(cs.TEST_NAMES)
        r.addWidget(self.test_box, 1)
        self.paired = QComboBox()
        self.paired.addItems(["Independent samples", "Paired / repeated measures"])
        r.addWidget(self.paired, 1)
        ll.addLayout(r)
        b = QPushButton("Check assumptions and compare")
        b.setObjectName("primary")
        b.setMinimumHeight(34)
        b.clicked.connect(self.run_compare)
        ll.addWidget(b)
        split.addWidget(left)
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(8, 0, 0, 0)
        self.cmp_plot = Plot(height=2.9)
        rl.addWidget(self.cmp_plot, 1)
        self.cmp_out = QTextBrowser()
        rl.addWidget(self.cmp_out, 1)
        b = QPushButton("Save plot")
        b.clicked.connect(lambda: self._save(self.cmp_plot, "group_comparison"))
        rl.addWidget(b)
        split.addWidget(right)
        split.setSizes([440, 820])
        split.setChildrenCollapsible(False)
        lay.addWidget(split, 1)
        return w

    def run_compare(self):
        groups, labels = [], []
        for line in self.groups_text.toPlainText().splitlines():
            line = line.strip()
            if not line:
                continue
            parts = [p.strip() for p in line.replace("\t", ",").split(",")]
            nums = cd.parse_numbers(",".join(p for p in parts if _isnum(p)))
            name = " ".join(p for p in parts if not _isnum(p)) or f"Group {len(groups) + 1}"
            if nums:
                groups.append(nums)
                labels.append(name)
        if len(groups) < 2:
            QMessageBox.information(self, "BIOINTELLIGENCE",
                                    "Enter at least two groups, one per line.")
            return
        paired = self.paired.currentIndex() == 1
        res = cs.compare_groups(groups, labels, self.test_box.currentText(), paired)
        if len(groups) > 2:
            res["posthoc"] = cs.posthoc_pairwise(
                groups, labels, parametric=res["test"] == "One-way ANOVA")

        ax = self.cmp_plot.fresh()
        from .widgets import SERIES
        ax.boxplot(groups, tick_labels=labels, widths=0.55, patch_artist=True,
                   boxprops=dict(facecolor="#14364d", color="#8fa8ba"),
                   medianprops=dict(color="#22d3ee", linewidth=1.6),
                   whiskerprops=dict(color="#8fa8ba"), capprops=dict(color="#8fa8ba"),
                   flierprops=dict(markeredgecolor="#fb7185"))
        for i, g in enumerate(groups):
            jitter = (np.random.default_rng(i).random(len(g)) - 0.5) * 0.18
            ax.scatter(np.full(len(g), i + 1) + jitter, g, s=20, zorder=3,
                       color=SERIES[i % len(SERIES)], edgecolors="white", linewidths=0.5)
        ax.set_ylabel("Value")
        ax.set_title(f"{res['test']} — p = {res['p']:.4g} ({res['stars']})")
        ax.grid(axis="y", alpha=0.3)
        self.cmp_plot.draw_idle()

        h = [_CSS, "<h2>Assumption checks</h2><table><tr><th>Group</th><th>n</th><th>mean</th>"
             "<th>SD</th><th>SEM</th><th>95% CI</th><th>Shapiro-Wilk p</th></tr>"]
        for g in res["groups"]:
            lo, hi = g["ci95"]
            ci = f"{lo:.4g} – {hi:.4g}" if np.isfinite(lo) else "—"
            npv = g["normality_p"]
            ntxt = ("—" if not np.isfinite(npv) else
                    f"<span style='color:{'#34d399' if npv >= 0.05 else '#fbbf24'}'>{npv:.4g}</span>")
            h.append(f"<tr><td>{g['label']}</td><td>{g['n']}</td><td>{g['mean']:.4g}</td>"
                     f"<td>{g['sd']:.4g}</td><td>{g['sem']:.4g}</td><td>{ci}</td>"
                     f"<td>{ntxt}</td></tr>")
        h.append("</table>")
        h.append(f"<h2>Result</h2><p><b>{res['test']}</b> "
                 f"{'(chosen automatically)' if self.test_box.currentText() == 'Auto' else ''}<br>"
                 f"statistic = {res['statistic']:.4g}, <b>p = {res['p']:.4g}</b> "
                 f"({res['stars']})</p>")
        if "cohens_d" in res and np.isfinite(res["cohens_d"]):
            h.append(f"<p>Cohen's d = {res['cohens_d']:.3f} ({_d_words(abs(res['cohens_d']))}) · "
                     f"fold change = {res['fold_change']:.3f}</p>")
        if res.get("note"):
            h.append(f"<p class=hint>{res['note']}</p>")
        if res.get("posthoc"):
            h.append("<h3>Pairwise comparisons (Benjamini-Hochberg FDR)</h3><table>"
                     "<tr><th>Comparison</th><th>p</th><th>q</th><th></th><th>d</th></tr>")
            for d in res["posthoc"]:
                h.append(f"<tr><td>{d['a']} vs {d['b']}</td><td>{d['p']:.4g}</td>"
                         f"<td>{d['q']:.4g}</td><td>{d['stars']}</td>"
                         f"<td>{d['cohens_d']:.2f}</td></tr>")
            h.append("</table><p class=hint>Pairwise tests with FDR control — not Tukey HSD "
                     "or Dunn's test.</p>")
        h.append("<p class=hint>Shapiro-Wilk has little power at n below about 8, so a "
                 "non-significant result there does not prove normality. With small n, a "
                 "non-parametric test is the safer choice.</p>")
        self.cmp_out.setHtml("".join(h))
        if self.shell.project:
            self.shell.project.log_analysis(
                "Experimental Design", f"Group comparison ({res['test']})",
                params={"test": res["test"], "paired": paired, "groups": labels},
                result={"p": res["p"], "statistic": res["statistic"]},
                provenance="scipy.stats; Benjamini-Hochberg via statsmodels")
            self.shell.refresh_history()
        self.shell.set_status(f"{res['test']}: p = {res['p']:.4g}")

    def _advanced_design_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        hint = QLabel(
            "Advanced planning tools: paired/independent/factorial power estimates, factorial "
            "group construction, and seeded allocation of animal IDs. Choose the statistical "
            "design that matches the true experimental unit.")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        lay.addWidget(hint)

        power_box = QGroupBox("Power analysis")
        pl = QVBoxLayout(power_box)
        row = QHBoxLayout()
        row.addWidget(QLabel("Design"))
        self.adv_power_design = QComboBox()
        self.adv_power_design.addItem("Independent two-group t-test", "independent")
        self.adv_power_design.addItem("Paired t-test", "paired")
        self.adv_power_design.addItem("Factorial omnibus approximation", "factorial")
        row.addWidget(self.adv_power_design, 2)
        row.addWidget(QLabel("Effect size"))
        self.adv_effect = QDoubleSpinBox()
        self.adv_effect.setRange(0.001, 10)
        self.adv_effect.setDecimals(4)
        self.adv_effect.setValue(0.8)
        row.addWidget(self.adv_effect)
        row.addWidget(QLabel("α"))
        self.adv_alpha = QDoubleSpinBox()
        self.adv_alpha.setRange(0.001, 0.5)
        self.adv_alpha.setDecimals(3)
        self.adv_alpha.setValue(0.05)
        row.addWidget(self.adv_alpha)
        row.addWidget(QLabel("Power"))
        self.adv_power = QDoubleSpinBox()
        self.adv_power.setRange(0.5, 0.99)
        self.adv_power.setDecimals(2)
        self.adv_power.setValue(0.8)
        row.addWidget(self.adv_power)
        row.addWidget(QLabel("Groups/cells"))
        self.adv_groups = QSpinBox()
        self.adv_groups.setRange(2, 20)
        self.adv_groups.setValue(4)
        row.addWidget(self.adv_groups)
        calc = QPushButton("Calculate")
        calc.setObjectName("primary")
        calc.clicked.connect(self._run_advanced_power)
        row.addWidget(calc)
        pl.addLayout(row)
        self.adv_power_out = QTextBrowser()
        self.adv_power_out.setMaximumHeight(130)
        pl.addWidget(self.adv_power_out)
        lay.addWidget(power_box)

        factorial_box = QGroupBox("Factorial group builder")
        fl = QVBoxLayout(factorial_box)
        row = QHBoxLayout()
        row.addWidget(QLabel("Factor A"))
        self.factor_a_name = QLineEdit("Diet")
        row.addWidget(self.factor_a_name)
        row.addWidget(QLabel("Levels"))
        self.factor_a_levels = QLineEdit("Normal,High-fat")
        row.addWidget(self.factor_a_levels, 2)
        row.addWidget(QLabel("Factor B"))
        self.factor_b_name = QLineEdit("Exposure")
        row.addWidget(self.factor_b_name)
        row.addWidget(QLabel("Levels"))
        self.factor_b_levels = QLineEdit("Vehicle,Compound")
        row.addWidget(self.factor_b_levels, 2)
        build = QPushButton("Build factorial groups")
        build.setObjectName("primary")
        build.clicked.connect(self._build_factorial_groups)
        row.addWidget(build)
        fl.addLayout(row)
        self.factorial_out = QTextBrowser()
        self.factorial_out.setMaximumHeight(110)
        fl.addWidget(self.factorial_out)
        lay.addWidget(factorial_box)

        rand_box = QGroupBox("Reproducible animal allocation")
        rl = QVBoxLayout(rand_box)
        row = QHBoxLayout()
        row.addWidget(QLabel("Group labels (comma-separated)"))
        self.alloc_groups = QLineEdit("Control,Treatment")
        row.addWidget(self.alloc_groups, 2)
        row.addWidget(QLabel("Seed"))
        self.alloc_seed = QSpinBox()
        self.alloc_seed.setRange(0, 2147483647)
        self.alloc_seed.setValue(17)
        row.addWidget(self.alloc_seed)
        row.addWidget(QLabel("Allocation unit"))
        self.alloc_unit = QComboBox()
        self.alloc_unit.addItem("Individual animal", "animal")
        self.alloc_unit.addItem("Whole cage", "cage")
        row.addWidget(self.alloc_unit)
        rl.addLayout(row)
        row = QHBoxLayout()
        row.addWidget(QLabel("Stratify by"))
        self.alloc_sex = QCheckBox("Sex")
        self.alloc_sex.setChecked(True)
        self.alloc_litter = QCheckBox("Litter")
        row.addWidget(self.alloc_sex)
        row.addWidget(self.alloc_litter)
        rl.addLayout(row)
        self.alloc_input = QPlainTextEdit()
        self.alloc_input.setPlaceholderText(
            "Paste CSV with header: animal_id,sex,litter_id,cage_id\n"
            "M01,M, litter1,cage1\nF01,F,litter1,cage1")
        self.alloc_input.setMaximumHeight(110)
        rl.addWidget(self.alloc_input)
        row = QHBoxLayout()
        randomize = QPushButton("Randomise subjects")
        randomize.clicked.connect(self._run_allocation)
        row.addWidget(randomize)
        self.alloc_export = QPushButton("Export allocation CSV")
        self.alloc_export.setEnabled(False)
        self.alloc_export.clicked.connect(self._export_allocation)
        row.addWidget(self.alloc_export)
        rl.addLayout(row)
        self.alloc_out = QTextBrowser()
        self.alloc_out.setMaximumHeight(150)
        rl.addWidget(self.alloc_out)
        lay.addWidget(rand_box, 1)
        self._advanced_allocation_result = None
        self._advanced_factorial_result = None
        return w

    def _run_advanced_power(self):
        try:
            design = self.adv_power_design.currentData()
            effect = self.adv_effect.value()
            alpha, power = self.adv_alpha.value(), self.adv_power.value()
            if design == "independent":
                result = advdesign.sample_size_ttest(effect, alpha, power)
                ntext = (f"{result['n_group1']} per group; total "
                         f"{result['n_group1'] + result['n_group2']}")
                exact = f"{result['n_group1_exact']:.2f} per group"
            elif design == "paired":
                result = advdesign.sample_size_paired_t(effect, alpha, power)
                ntext = f"{result['n_pairs']} matched pairs"
                exact = f"{result['n_pairs_exact']:.2f} pairs"
            else:
                result = advdesign.sample_size_factorial(
                    effect, self.adv_groups.value(), alpha, power)
                ntext = (f"{result['per_cell']} per cell; "
                         f"{result['total_n_balanced']} total")
                exact = f"{result['total_n_exact']:.2f} total before rounding"
            self.adv_power_out.setHtml(
                f"<h3>{result['method']}</h3><p><b>{ntext}</b></p>"
                f"<p>Exact estimate: {exact} · α={alpha:g} · target power={power:g}</p>"
                f"<p>{result['assumptions']}</p>")
            if self.shell.project:
                self.shell.project.log_analysis(
                    "Experimental Design", "Advanced power calculation",
                    params={"design": design, "effect_size": effect,
                            "alpha": alpha, "power": power,
                            "groups": self.adv_groups.value()},
                    result=result, provenance="statsmodels power analysis")
                self.shell.refresh_history()
        except Exception as exc:
            QMessageBox.warning(self, "Advanced power analysis", explain_error(exc))

    def _build_factorial_groups(self):
        try:
            la = [x.strip() for x in self.factor_a_levels.text().split(",")]
            lb = [x.strip() for x in self.factor_b_levels.text().split(",")]
            result = advdesign.factorial_2x2(
                self.factor_a_name.text(), la, self.factor_b_name.text(), lb)
            self._advanced_factorial_result = result
            rows = "".join("<tr><td>{}</td><td>{}</td><td>{}</td></tr>".format(
                x["group_id"], x[result["factor_a"]], x[result["factor_b"]])
                for x in result["cells"])
            self.factorial_out.setHtml(
                f"<p>{result['n_cells']} factorial cells</p><table border='1' cellpadding='4'>"
                f"<tr><th>Group</th><th>{result['factor_a']}</th><th>{result['factor_b']}</th></tr>"
                f"{rows}</table>")
        except Exception as exc:
            QMessageBox.warning(self, "Factorial design", explain_error(exc))

    def _run_allocation(self):
        try:
            import csv, io
            raw = self.alloc_input.toPlainText().strip()
            if not raw:
                raise ValueError("Paste subject metadata CSV first.")
            rows = list(csv.DictReader(io.StringIO(raw)))
            if not rows:
                raise ValueError("The pasted CSV contains no subjects.")
            groups = [x.strip() for x in self.alloc_groups.text().split(",") if x.strip()]
            strata = []
            if self.alloc_sex.isChecked():
                strata.append("sex")
            if self.alloc_litter.isChecked():
                strata.append("litter_id")
            result = advdesign.randomize_subjects(
                rows, groups, self.alloc_seed.value(), strata,
                self.alloc_unit.currentData())
            self._advanced_allocation_result = result
            self.alloc_export.setEnabled(True)
            lines = []
            for group, summary in result["group_summary"].items():
                lines.append(f"<li><b>{group}</b>: {summary['n_animals']} animals; "
                             f"sex counts {summary['sex_counts']}</li>")
            self.alloc_out.setHtml(
                f"<p>Seed: {result['seed']} · allocation unit: {result['allocation_unit']} · "
                f"stratification: {', '.join(result['stratify_by']) or 'none'}</p><ul>"
                + "".join(lines) + "</ul><p>{}</p>".format(result["interpretation"]))
            if self.shell.project:
                self.shell.project.log_analysis(
                    "Experimental Design", "Randomised animal allocation",
                    params={"seed": result["seed"], "allocation_unit": result["allocation_unit"],
                            "stratify_by": result["stratify_by"], "groups": groups},
                    result={"group_summary": result["group_summary"],
                            "assignments": result["assignments"]},
                    provenance="Seeded allocation from user-provided subject metadata")
                self.shell.refresh_history()
        except Exception as exc:
            QMessageBox.warning(self, "Animal allocation", explain_error(exc))

    def _export_allocation(self):
        if not self._advanced_allocation_result:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export randomised allocation", "",
                                               "CSV files (*.csv)")
        if path:
            try:
                advdesign.export_allocation_csv(self._advanced_allocation_result, path)
                self.shell.saved(path, "data")
            except Exception as exc:
                QMessageBox.warning(self, "Export allocation", explain_error(exc))

    def _guide_tab(self):
        t = QTextBrowser()
        t.setHtml(_GUIDE)
        return t

    def _save(self, plot, tag):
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


def _d_words(d: float) -> str:
    d = abs(d)
    return ("very large" if d >= 1.2 else "large" if d >= 0.8 else
            "medium" if d >= 0.5 else "small" if d >= 0.2 else "very small")


_CSS = ("<style>td,th{padding:3px 9px;vertical-align:top;text-align:left} h2{margin:8px 0 4px 0} "
        "h3{margin:10px 0 4px 0;font-size:14px} .hint{color:#8fa8ba;font-size:11px} "
        "p.hint{color:#8fa8ba;font-size:11px} a{color:#22d3ee}</style>")

_GUIDE = _CSS + """
<h1>Design checklist</h1>

<h2>Before the experiment</h2>
<ul>
<li><b>Write the hypothesis down first</b>, with the primary outcome measure. One primary outcome.
Everything else is exploratory and must be labelled as such.</li>
<li><b>Decide the sample size now.</b> Running until you see significance inflates your false
positive rate badly.</li>
<li><b>Know your biological vs technical replicates.</b> Three wells from one culture is n = 1,
not n = 3. Your n is the number of independent biological units.</li>
<li><b>Randomise</b> which animal or sample gets which treatment, and <b>blind</b> the person who
scores the outcome. These two steps remove more bias than any statistical correction.</li>
<li><b>Plan the controls</b>: untreated, vehicle, and a positive control if one exists.</li>
</ul>

<h2>Choosing a test</h2>
<table>
<tr><th>Situation</th><th>Parametric</th><th>Non-parametric</th></tr>
<tr><td>Two independent groups</td><td>Unpaired t-test (Welch's if variances differ)</td>
    <td>Mann-Whitney U</td></tr>
<tr><td>Two measurements on the same subject</td><td>Paired t-test</td>
    <td>Wilcoxon signed-rank</td></tr>
<tr><td>Three or more groups</td><td>One-way ANOVA</td><td>Kruskal-Wallis</td></tr>
<tr><td>Two factors (e.g. genotype × diet)</td><td>Two-way ANOVA</td><td>—</td></tr>
<tr><td>Counts in categories</td><td>Chi-square</td><td>Fisher's exact (small n)</td></tr>
</table>
<p class=hint>Factorial group construction and an omnibus power approximation are available in
Advanced design &amp; randomisation. For contrast-specific interaction power, use a justified
simulation or dedicated statistical model.</p>

<h2>Multiple comparisons</h2>
<p>If you test many genes, many time points or many groups, correct for it. Benjamini-Hochberg
(FDR) is the usual choice in omics; Bonferroni is stricter and suits a handful of planned
comparisons. Reporting 20 uncorrected tests and highlighting the one with p &lt; 0.05 is the
most common way good data becomes an unreproducible paper.</p>

<h2>Reporting</h2>
<ul>
<li>Report the exact p value, not just "p &lt; 0.05". Report n for every group.</li>
<li>Say whether error bars are SD, SEM or a 95% CI — they are not interchangeable.</li>
<li>Show the individual data points when n is small. A bar chart of two means hides everything.</li>
<li>Report the effect size, not only the p value. A tiny effect can be significant with a large n
and still mean nothing biologically.</li>
<li>State which test you used and why, including how you handled multiple comparisons.</li>
</ul>

<h2>For an animal ethics application</h2>
<p>Committees normally want: the power calculation with its assumed effect size and where that
assumption came from, the total animal number including attrition, the randomisation and blinding
plan, and the humane endpoints. The Sample size tab writes the power sentence for you — replace
the assumed effect size with one justified by your own pilot or a cited study.</p>
"""
