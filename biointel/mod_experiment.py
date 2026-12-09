"""EXPERIMENT AI workspace.

A partial idea and a list of what is on the bench, turned into a comparison of
methods that could do the job — each tied to the paper it comes from — plus the
reagents that are missing and a protocol to take to someone who has run it.
"""
from __future__ import annotations

import html
import json

from PySide6.QtWidgets import (QComboBox, QFileDialog, QHBoxLayout, QHeaderView,
                               QLabel, QMessageBox, QPlainTextEdit, QPushButton,
                               QTableWidget, QTableWidgetItem, QTabWidget,
                               QTextBrowser, QVBoxLayout, QWidget)

from . import core_experiment as ex
from .ui_tabs import ScrollTabWidget

HINT = ("Start with whatever you have. Anything missing is listed rather than "
        "filled in, and every method shown names the paper it comes from.")


class ExperimentPanel(QWidget):
    TITLE = "Experiment AI"

    def __init__(self, shell=None):
        super().__init__()
        self.shell = shell
        self.intent = None
        self.ranking = None
        self.selected_key = None
        self.protocol = None
        self._build()

    # ------------------------------------------------------------------ ui
    def _build(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 10, 10, 10)
        title = QLabel("<b>Experiment AI</b>")
        title.setObjectName("h1")
        lay.addWidget(title)
        sub = QLabel(HINT)
        sub.setObjectName("hint")
        sub.setWordWrap(True)
        lay.addWidget(sub)

        self.tabs = ScrollTabWidget()
        self.tabs.addTab(self._input_tab(), "Experiment idea")
        self.tabs.addTab(self._methods_tab(), "Discover methods")
        self.tabs.addTab(self._compare_tab(), "Best method comparison")
        self.tabs.addTab(self._missing_tab(), "Missing materials")
        self.tabs.addTab(self._protocol_tab(), "Protocol builder")
        self.tabs.addTab(self._safety_tab(), "Safety review")
        self.tabs.addTab(self._evidence_tab(), "Literature evidence")
        self.tabs.addTab(self._notes_tab(), "What this cannot do")
        lay.addWidget(self.tabs, 1)

    def _input_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(QLabel("<b>Scientific objective</b> — what are you trying "
                             "to make, measure or separate?"))
        self.objective = QPlainTextEdit(
            "Extract total RNA from mouse brain tissue for RT-qPCR")
        self.objective.setMaximumHeight(70)
        lay.addWidget(self.objective)

        row = QHBoxLayout()
        left = QVBoxLayout()
        left.addWidget(QLabel("<b>Available materials</b> — one per line"))
        self.materials = QPlainTextEdit("guanidinium thiocyanate\nphenol\n"
                                        "chloroform\nisopropanol")
        left.addWidget(self.materials)
        row.addLayout(left)

        middle = QVBoxLayout()
        middle.addWidget(QLabel("<b>Equipment</b> — one per line"))
        self.equipment = QPlainTextEdit("microcentrifuge\nfume hood\n"
                                        "spectrophotometer")
        middle.addWidget(self.equipment)
        row.addLayout(middle)

        right = QVBoxLayout()
        right.addWidget(QLabel("<b>Sample / source organism</b>"))
        self.sample = QPlainTextEdit("Mouse brain, fresh-frozen")
        self.sample.setMaximumHeight(60)
        right.addWidget(self.sample)
        right.addWidget(QLabel("<b>Constraints</b> — budget, time, anything fixed"))
        self.constraints = QPlainTextEdit("")
        right.addWidget(self.constraints)
        row.addLayout(right)
        lay.addLayout(row, 1)

        buttons = QHBoxLayout()
        self.btn_read = QPushButton("Read the request and find methods")
        self.btn_read.setObjectName("primary")
        self.btn_read.clicked.connect(self.run_match)
        buttons.addWidget(self.btn_read)
        buttons.addStretch(1)
        lay.addLayout(buttons)

        self.intent_view = QTextBrowser()
        self.intent_view.setMaximumHeight(170)
        lay.addWidget(self.intent_view)
        return w

    def _methods_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        self.methods_note = QLabel("Nothing matched yet.")
        self.methods_note.setObjectName("hint")
        self.methods_note.setWordWrap(True)
        lay.addWidget(self.methods_note)
        self.methods_table = QTableWidget(0, 7)
        self.methods_table.setHorizontalHeaderLabels(
            ["Method", "Score", "Missing reagents", "Missing equipment",
             "Cost", "Purity", "Hours"])
        header = self.methods_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        # The counted columns were narrower than their own titles, so
        # "Missing reagents" and "Missing equipment" were drawn clipped.
        # Sizing them to their contents includes the header text.
        for column in range(1, self.methods_table.columnCount()):
            header.setSectionResizeMode(column, QHeaderView.ResizeToContents)
        self.methods_table.verticalHeader().hide()
        self.methods_table.itemSelectionChanged.connect(self._method_chosen)
        lay.addWidget(self.methods_table, 1)
        self.methods_limits = QLabel("")
        self.methods_limits.setObjectName("hint")
        self.methods_limits.setWordWrap(True)
        lay.addWidget(self.methods_limits)
        return w

    def _compare_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        self.compare_view = QTextBrowser()
        lay.addWidget(self.compare_view, 1)
        return w

    def _missing_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        self.missing_view = QTextBrowser()
        lay.addWidget(self.missing_view, 1)
        return w

    def _protocol_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        row = QHBoxLayout()
        row.addWidget(QLabel("Method"))
        self.protocol_pick = QComboBox()
        self.protocol_pick.setMinimumWidth(380)
        row.addWidget(self.protocol_pick)
        self.btn_protocol = QPushButton("Build protocol")
        self.btn_protocol.setObjectName("primary")
        self.btn_protocol.clicked.connect(self.run_protocol)
        row.addWidget(self.btn_protocol)
        self.btn_export_md = QPushButton("Export markdown…")
        self.btn_export_md.clicked.connect(lambda: self.export("md"))
        row.addWidget(self.btn_export_md)
        self.btn_export_json = QPushButton("Export JSON…")
        self.btn_export_json.clicked.connect(lambda: self.export("json"))
        row.addWidget(self.btn_export_json)
        row.addStretch(1)
        lay.addLayout(row)
        self.protocol_view = QTextBrowser()
        lay.addWidget(self.protocol_view, 1)
        return w

    def _safety_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        self.safety_view = QTextBrowser()
        lay.addWidget(self.safety_view, 1)
        return w

    def _evidence_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        note = QLabel(
            "Every method in the library is listed here with its primary source. "
            "These references were checked against the publication record; the "
            "Literature module searches PubMed live for anything beyond them.")
        note.setObjectName("hint")
        note.setWordWrap(True)
        lay.addWidget(note)
        self.evidence_view = QTextBrowser()
        self.evidence_view.setOpenExternalLinks(True)
        lay.addWidget(self.evidence_view, 1)
        self.evidence_view.setHtml(self._library_html())
        return w

    def _notes_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        view = QTextBrowser()
        view.setHtml(
            "<h3>What this does</h3>"
            "<p>Compares a small, hand-curated library of established methods "
            "against the objective you typed and the materials you listed, and "
            "assembles a protocol from the one you pick.</p>"
            "<h3>What it does not do</h3>"
            "<ul>"
            "<li><b>It does not understand your objective.</b> The objective is "
            "matched against a fixed vocabulary of techniques. A phrasing "
            "outside that vocabulary returns nothing rather than a guess.</li>"
            "<li><b>It does not search the literature.</b> The references here "
            "are the ones curated into the library. Use the Literature module "
            "for a live PubMed search.</li>"
            "<li><b>It does not invent conditions.</b> Volumes, speeds and times "
            "are not stated, because they belong to the cited paper and to your "
            "apparatus. Steps not taken from the cited source are labelled.</li>"
            "<li><b>Scores are not probabilities.</b> They weigh convenience — "
            "reagents on hand, equipment, cost, time — and say nothing about "
            "whether an experiment will work.</li>"
            "<li><b>The safety notes are not a risk assessment.</b> The safety "
            "data sheet is the authoritative document for every reagent, and the "
            "list of refused combinations is short and incomplete.</li>"
            "<li><b>It has run no experiments.</b> Nothing here has been tested "
            "at a bench by this software.</li>"
            "</ul>"
            "<h3>Before you run anything</h3>"
            "<p>Read the cited paper and have the protocol reviewed by someone "
            "who has run the method.</p>")
        lay.addWidget(view, 1)
        return w

    # --------------------------------------------------------------- logic
    @staticmethod
    def _lines(widget) -> list[str]:
        return [line.strip() for line in widget.toPlainText().splitlines()
                if line.strip()]

    def run_match(self):
        self.intent = ex.read_request(
            self.objective.toPlainText(),
            materials=self._lines(self.materials),
            equipment=self._lines(self.equipment),
            sample=self.sample.toPlainText().strip(),
            constraints=self.constraints.toPlainText().strip())
        self.ranking = ex.rank_methods(self.intent)
        self._show_intent()
        self._show_methods()
        self._show_comparison()
        self.tabs.setCurrentIndex(1)
        if self.shell:
            self.shell.set_status(
                f"{len(self.ranking['ranked'])} candidate method(s)")

    def _show_intent(self):
        intent = self.intent
        missing = "".join(f"<li>{html.escape(item)}</li>"
                          for item in intent["missing_information"])
        categories = ", ".join(c.replace("_", " ") for c in intent["categories"])
        self.intent_view.setHtml(
            f"<b>Recognised categories:</b> {html.escape(categories) or 'none'}<br>"
            + ("<p style='color:#a33'>No technique was recognised in that "
               "objective. Name the method or the material you have in mind "
               "— nothing is guessed from the text.</p>"
               if intent["unrecognised"] else "")
            + (f"<b>Still missing:</b><ul>{missing}</ul>" if missing else "")
            + f"<p style='color:#64748b;font-size:11px'><b>How this was read.</b> "
              f"{html.escape(intent['interpretation_method'])}. "
              f"{html.escape(intent['limitations'])}</p>")

    def _show_methods(self):
        ranked = self.ranking["ranked"]
        self.methods_table.setRowCount(len(ranked))
        self.protocol_pick.clear()
        for row, candidate in enumerate(ranked):
            cells = [candidate["name"], f"{candidate['score']:.1f}",
                     ", ".join(candidate["missing_reagents"]) or "—",
                     ", ".join(candidate["missing_equipment"]) or "—",
                     candidate["cost"], candidate["purity"],
                     f"{candidate['time_hours']:g}"]
            for column, text in enumerate(cells):
                self.methods_table.setItem(row, column, QTableWidgetItem(text))
            self.protocol_pick.addItem(candidate["name"], candidate["method_key"])
        self.methods_note.setText(
            f"<b>{len(ranked)} method(s)</b> match the recognised categories; "
            f"{len(self.ranking['runnable_today'])} could run with what you "
            "listed. Select a row to see how its score was reached."
            if ranked else
            "No method in the library matches that objective. That is a gap in "
            "the library, not a judgement that no method exists.")
        self.methods_limits.setText(
            f"<b>Score.</b> A {self.ranking['score_label']}. "
            f"{self.ranking['method']}. "
            f"<b>Limitations.</b> {self.ranking['limitations']}")

    def _method_chosen(self):
        rows = {i.row() for i in self.methods_table.selectedItems()}
        if not rows or not self.ranking:
            return
        candidate = self.ranking["ranked"][min(rows)]
        self.selected_key = candidate["method_key"]
        index = self.protocol_pick.findData(self.selected_key)
        if index >= 0:
            self.protocol_pick.setCurrentIndex(index)
        self._show_missing(self.selected_key)
        self._show_safety(self.selected_key)

    def _show_comparison(self):
        result = self.ranking
        if not result["ranked"]:
            self.compare_view.setHtml(
                "<p>Nothing to compare: no method in the library matched the "
                "objective.</p>")
            return

        shown: dict[str, str] = {}

        def block(label, candidate, note):
            if candidate is None:
                return f"<h3>{label}</h3><p>None in the library.</p>"
            if candidate["method_key"] in shown:
                # Repeating an identical table would imply the library offered a
                # choice here when it did not.
                return (f"<h3>{label}</h3><p>Also "
                        f"<b>{html.escape(candidate['name'])}</b> — the same "
                        f"method as under &ldquo;{shown[candidate['method_key']]}"
                        f"&rdquo;. The library holds no other method for this "
                        f"objective that scores differently on this criterion.</p>")
            shown[candidate["method_key"]] = label
            parts = "".join(
                f"<tr><td>{html.escape(p['criterion'])}</td>"
                f"<td>{html.escape(p['detail'])}</td>"
                f"<td align=right>{p['points']:.1f}</td></tr>"
                for p in candidate["explanation"])
            ref = candidate["reference"]
            locator = (f"PMID {ref['pmid']}" if ref.get("pmid")
                       else f"doi:{ref['doi']}" if ref.get("doi") else "")
            serves = ", ".join(c.replace("_", " ") for c in candidate.get("serves", []))
            return (f"<h3>{label}</h3><p><b>{html.escape(candidate['name'])}</b> "
                    f"&mdash; score {candidate['score']:.1f}"
                    + (f", for <i>{html.escape(serves)}</i>" if serves else "")
                    + f". {html.escape(note)}</p>"
                    "<table cellpadding=4><tr><th align=left>Criterion</th>"
                    "<th align=left>Finding</th><th>Points</th></tr>"
                    + parts + "</table>"
                    f"<p style='font-size:11px;color:#64748b'>"
                    f"{html.escape(ref['authors'])}. {html.escape(ref['title'])}. "
                    f"<i>{html.escape(ref['journal'])}</i> {ref['year']};"
                    f"{ref['volume']}:{ref['pages']}. {locator}</p>")

        rejected = "".join(
            f"<li><b>{html.escape(item['name'])}</b> &mdash; "
            f"{html.escape(item['reason'])}</li>"
            for item in result["not_recommended"])
        self.compare_view.setHtml(
            block("Best overall match", result["best_overall"],
                  "Highest total score across every criterion.")
            + block("Best low-cost option", result["best_low_cost"],
                    "Highest scoring among methods recorded as low cost.")
            + block("Best for purity", result["best_high_purity"],
                    "Highest recorded expected purity, which is a property of "
                    "the method rather than a measurement of your sample.")
            + block("Best alternative", result["best_alternative"],
                    "The next option, worth holding in reserve.")
            + f"<h3>Not recommended for this objective</h3><ul>{rejected}</ul>"
            + f"<p style='color:#64748b;font-size:11px'><b>Scores are "
              f"{html.escape(result['score_label'])}.</b> "
              f"{html.escape(result['limitations'])}</p>")

    def _show_missing(self, key):
        gaps = ex.missing_materials(key, self._lines(self.materials))
        if not gaps["missing"]:
            self.missing_view.setHtml(
                f"<p>Every reagent named for <b>{html.escape(gaps['method_name'])}"
                "</b> is on your list. That covers the reagents this library "
                "names, not everything a bench protocol needs.</p>")
            return
        items = []
        for gap in gaps["missing"]:
            alts = "".join(
                f"<li><b>{html.escape(alt['material'])}</b><br>"
                f"<i>Evidence.</i> {html.escape(alt['evidence'])}<br>"
                f"<i>What changes.</i> {html.escape(alt['changes_to_method'])}</li>"
                for alt in gap["alternatives"])
            items.append(
                f"<h3>{html.escape(gap['material'])}</h3>"
                f"<p><i>Role.</i> {html.escape(gap['role'])}</p>"
                + (f"<p><i>Recorded substitutes:</i></p><ul>{alts}</ul>" if alts
                   else f"<p style='color:#a33'>"
                        f"{html.escape(gap['no_alternative_reason'])}</p>"))
        self.missing_view.setHtml(
            f"<p><b>{gaps['missing_count']} reagent(s)</b> missing for "
            f"{html.escape(gaps['method_name'])}.</p>" + "".join(items)
            + f"<p style='color:#64748b;font-size:11px'>"
              f"{html.escape(gaps['limitations'])}</p>")

    def _show_safety(self, key):
        review = ex.safety_review(key, self._lines(self.materials))
        blocked = ("<p style='color:#b00;font-weight:bold'>Refused: "
                   + " ".join(html.escape(r) for r in review["blocking_reasons"])
                   + "</p>") if review["blocked"] else ""
        hazards = "".join(
            f"<tr><td><b>{html.escape(h['material'])}</b></td>"
            f"<td>{html.escape(h['hazard'])}</td>"
            f"<td>{html.escape(h['handling'])}</td></tr>"
            for h in review["hazards"])
        self.safety_view.setHtml(
            blocked
            + ("<h3>Hazards</h3><table cellpadding=4>"
               "<tr><th align=left>Material</th><th align=left>Hazard</th>"
               "<th align=left>Handling</th></tr>" + hazards + "</table>"
               if hazards else "<p>No reagent in this method carries a recorded "
                               "hazard above routine handling.</p>")
            + ("<h3>Protective equipment</h3><ul>"
               + "".join(f"<li>{html.escape(p)}</li>" for p in review["ppe"])
               + "</ul>" if review["ppe"] else "")
            + ("<h3>Waste</h3><ul>"
               + "".join(f"<li>{html.escape(x)}</li>" for x in review["waste"])
               + "</ul>" if review["waste"] else "")
            + f"<p>{html.escape(review['containment'])}</p>"
            + f"<p style='color:#64748b;font-size:11px'><b>Limitations.</b> "
              f"{html.escape(review['limitations'])}</p>")

    def run_protocol(self):
        key = self.protocol_pick.currentData()
        if not key:
            QMessageBox.information(self, "Protocol builder",
                                    "Find methods first, then pick one.")
            return
        if self.intent is None:
            self.intent = ex.read_request(self.objective.toPlainText(),
                                          self._lines(self.materials),
                                          self._lines(self.equipment))
        review = ex.safety_review(key, self._lines(self.materials))
        if review["blocked"]:
            QMessageBox.critical(
                self, "Refused on safety grounds",
                " ".join(review["blocking_reasons"])
                + "\n\nNo protocol will be built while those materials are "
                  "listed together.")
            self._show_safety(key)
            self.tabs.setCurrentIndex(5)
            return
        self.protocol = ex.build_protocol(key, self.intent,
                                          self._lines(self.materials))
        self.selected_key = key
        self._show_missing(key)
        self._show_safety(key)
        markdown = ex.protocol_markdown(self.protocol)
        self.protocol_view.setMarkdown(markdown)
        self.tabs.setCurrentIndex(4)
        if self.shell and self.shell.project:
            self.shell.project.log_analysis(
                "Experiment AI", f"Protocol assembled: {self.protocol['title']}",
                subject=self.intent["objective"][:120],
                params={"method_key": key,
                        "materials": self._lines(self.materials)},
                result={"missing_materials": len(self.protocol["missing_materials"]),
                        "reference": self.protocol["references"][0],
                        "method": self.protocol["method"],
                        "limitations": self.protocol["limitations"]},
                provenance=self.protocol["provenance"])
            self.shell.refresh_history()

    def export(self, fmt: str):
        if not self.protocol:
            QMessageBox.information(self, "Export", "Build a protocol first.")
            return
        suffix = "md" if fmt == "md" else "json"
        path, _ = QFileDialog.getSaveFileName(
            self, "Save protocol", f"protocol.{suffix}",
            "Markdown (*.md)" if fmt == "md" else "JSON (*.json)")
        if not path:
            return
        text = (ex.protocol_markdown(self.protocol) if fmt == "md"
                else json.dumps(self.protocol, indent=2, default=str))
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        if self.shell:
            self.shell.saved(path, "protocol")

    @staticmethod
    def _library_html() -> str:
        rows = []
        for key, method in sorted(ex.METHODS.items(),
                                  key=lambda kv: kv[1]["name"]):
            ref = method["reference"]
            if ref.get("pmid"):
                link = (f"<a href='https://pubmed.ncbi.nlm.nih.gov/{ref['pmid']}/'>"
                        f"PMID {ref['pmid']}</a>")
            elif ref.get("doi"):
                link = f"<a href='https://doi.org/{ref['doi']}'>doi:{ref['doi']}</a>"
            else:
                link = ""
            rows.append(
                f"<tr><td><b>{html.escape(method['name'])}</b></td>"
                f"<td>{html.escape(ref['authors'])}. "
                f"{html.escape(ref['title'])}. "
                f"<i>{html.escape(ref['journal'])}</i> {ref['year']};"
                f"{ref['volume']}:{ref['pages']}.</td>"
                f"<td>{link}</td></tr>")
        return ("<table cellpadding=5><tr><th align=left>Method</th>"
                "<th align=left>Primary source</th><th align=left>Locator</th>"
                "</tr>" + "".join(rows) + "</table>")  # noqa: E501
