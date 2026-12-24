"""MODULE 17 — PubMed search, with an optional assistant that reads the abstracts."""
from __future__ import annotations

import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox,
    QPlainTextEdit, QPushButton, QSpinBox, QSplitter, QTableWidget, QTableWidgetItem,
    QTabWidget, QTextBrowser, QVBoxLayout, QWidget,
)

from . import core_assistant, core_literature
from .widgets import JobMixin
from .ui_tabs import ScrollTabWidget, ScrollSplitter


class LiteraturePanel(QWidget, JobMixin):
    TITLE = "Literature"

    def __init__(self, shell):
        super().__init__()
        self.shell = shell
        self.articles = []
        self._build()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        h = QLabel("Literature")
        h.setObjectName("h1")
        root.addWidget(h)
        sub = QLabel("Search PubMed and read the abstracts here. Needs an internet "
                     "connection.")
        sub.setObjectName("hint")
        sub.setWordWrap(True)
        root.addWidget(sub)
        self.tabs = ScrollTabWidget()
        self.tabs.addTab(self._search_tab(), "PubMed search")
        self.tabs.addTab(self._assistant_tab(), "Assistant (optional)")
        self.tabs.addTab(self._notes_tab(), "How to read these")
        root.addWidget(self.tabs, 1)

    # -------------------------------------------------------------- search
    def _search_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        row = QHBoxLayout()
        self.query = QLineEdit("TP53 missense variant structural consequence")
        self.query.returnPressed.connect(self.run_search)
        row.addWidget(QLabel("Query"))
        row.addWidget(self.query, 1)
        row.addWidget(QLabel("Results"))
        self.max_results = QSpinBox()
        self.max_results.setRange(1, 20)
        self.max_results.setValue(10)
        row.addWidget(self.max_results)
        self.btn_search = QPushButton("Search PubMed")
        self.btn_search.setObjectName("primary")
        self.btn_search.clicked.connect(self.run_search)
        row.addWidget(self.btn_search)
        lay.addLayout(row)

        self.summary = QLabel("No search run yet.")
        self.summary.setObjectName("hint")
        self.summary.setWordWrap(True)
        lay.addWidget(self.summary)

        split = ScrollSplitter(Qt.Horizontal)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["PMID", "Title", "Journal", "Date", "DOI"])
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.verticalHeader().hide()
        self.table.itemSelectionChanged.connect(self._show_abstract)
        split.addWidget(self.table)
        self.abstract = QTextBrowser()
        self.abstract.setOpenExternalLinks(True)
        self.abstract.setHtml("<i>Select a paper to read its abstract.</i>")
        split.addWidget(self.abstract)
        split.setSizes([800, 560])
        lay.addWidget(split, 1)
        return w

    def run_search(self):
        self.run_job(core_literature.search_pubmed,
                     (self.query.text(), self.max_results.value()),
                     self._searched, "Searching PubMed...", (self.btn_search,))

    def _searched(self, res):
        self.articles = res["articles"]
        self.summary.setText(
            f"<b>{len(self.articles)} shown</b> of {res['total_matches']:,} PubMed matches "
            f"for “{res['query']}”.<br><span style='font-size:11px'>{res['limitations']}</span>")
        self.table.setRowCount(len(self.articles))
        for r, a in enumerate(self.articles):
            for c, text in enumerate([a["pmid"], a["title"], a["journal"], a["pubdate"],
                                      a["doi"] or ""]):
                self.table.setItem(r, c, QTableWidgetItem(text))
        if self.articles:
            self.table.selectRow(0)
        if self.shell and self.shell.project:
            self.shell.project.log_analysis(
                "Literature", f"PubMed: {res['query'][:60]}",
                subject=f"{len(self.articles)} of {res['total_matches']} matches",
                params={"query": res["query"], "max_results": len(self.articles)},
                result={"pmids": [a["pmid"] for a in self.articles],
                        "method": res["method"], "limitations": res["limitations"]},
                provenance="NCBI PubMed E-utilities")
            self.shell.refresh_history()

    def _show_abstract(self):
        rows = {i.row() for i in self.table.selectedIndexes()}
        if not rows:
            return
        a = self.articles[min(rows)]
        authors = ", ".join(a["authors"]) or "—"
        body = a["abstract"] or "<i>No abstract is available for this record in PubMed.</i>"
        self.abstract.setHtml(
            f"<h3>{a['title']}</h3><p><b>{authors}</b><br>{a['journal']} · {a['pubdate']}"
            f"<br>PMID <a href='{a['url']}'>{a['pmid']}</a>"
            + (f" · DOI {a['doi']}" if a["doi"] else "") + "</p><hr><p>" + body + "</p>")

    # ----------------------------------------------------------- assistant
    def _assistant_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        banner = QLabel(
            "This is the only part of BIOINTELLIGENCE that sends anything outside your "
            "computer and NCBI. Your question and the abstracts from the search are sent "
            "to OpenAI. It does nothing unless you set BIOINTELLIGENCE_OPENAI_API_KEY in "
            "your environment, and it is never called on its own.")
        banner.setWordWrap(True)
        banner.setStyleSheet("background:#10405f; color:#d7ecf8; border:1px solid #1d79c4;"
                             "border-radius:6px; padding:9px;")
        lay.addWidget(banner)

        row = QHBoxLayout()
        row.addWidget(QLabel("Model"))
        self.model = QLineEdit(os.environ.get("BIOINTELLIGENCE_OPENAI_MODEL", ""))
        self.model.setPlaceholderText("a model your OpenAI account can use")
        row.addWidget(self.model, 1)
        lay.addLayout(row)

        lay.addWidget(QLabel("<b>Question</b> — answered only from the abstracts in the "
                             "search tab"))
        self.question = QPlainTextEdit(
            "What structural consequences of TP53 missense variants do these papers report?")
        self.question.setMaximumHeight(80)
        lay.addWidget(self.question)

        self.btn_ask = QPushButton("Ask, using the search results as the only source")
        self.btn_ask.setObjectName("primary")
        self.btn_ask.clicked.connect(self.run_ask)
        lay.addWidget(self.btn_ask)

        self.answer = QTextBrowser()
        self.answer.setOpenExternalLinks(True)
        self.answer.setHtml("<i>Run a PubMed search first, then ask.</i>")
        lay.addWidget(self.answer, 1)
        return w

    def run_ask(self):
        if not self.articles:
            QMessageBox.information(self, "Assistant",
                                    "Search PubMed first so there is something to read.")
            return
        self.run_job(core_assistant.answer_with_pubmed,
                     (self.question.toPlainText(), self.articles, None,
                      self.model.text().strip() or None),
                     self._answered, "Asking the model...", (self.btn_ask,))

    def _answered(self, res):
        cites = "".join(
            f"<li><a href='{s['url']}'>PMID {s['pmid']}</a> — {s['title']}</li>"
            for s in res["sources"])
        self.answer.setHtml(
            f"<p>{res['answer'].replace(chr(10), '<br>')}</p><hr>"
            f"<p><b>Sources it was given</b></p><ul>{cites}</ul>"
            f"<p style='font-size:11px'>Model: {res.get('model', '?')}. "
            f"{res['limitations']}</p>")
        if self.shell and self.shell.project:
            self.shell.project.log_analysis(
                "Literature", "Assistant answer",
                subject=res["question"][:80],
                params={"model": res.get("model", ""),
                        "pmids": [s["pmid"] for s in res["sources"]]},
                result={"answer": res["answer"], "method": res["method"],
                        "limitations": res["limitations"]},
                provenance=f"OpenAI {res.get('model', '')} over PubMed abstracts")
            self.shell.refresh_history()

    # --------------------------------------------------------------- notes
    def _notes_tab(self):
        w = QTextBrowser()
        w.setHtml("""
<h3>PubMed search</h3>
<p>This calls NCBI's E-utilities for the search, the summary records and the abstracts.
What you get back is bibliographic metadata and the abstract text — not the full paper,
not the figures, and not any assessment of quality.</p>
<p>PubMed's relevance ranking is not a measure of how good or how relevant a paper is to
your question. Ten results is ten results, not the ten best papers. For a real review you
need a search strategy you can state, screening criteria, and usually more than one
database.</p>

<h3>The assistant</h3>
<p><b>This sends data to OpenAI.</b> Your question and the abstracts from your search
leave your computer. If your question contains anything unpublished, confidential or
patient-related, do not use this tab. Everything else in BIOINTELLIGENCE either runs on
your machine or talks only to the public scientific databases named on each page.</p>
<p>It is switched off until you set <code>BIOINTELLIGENCE_OPENAI_API_KEY</code> yourself,
and it never runs unless you press the button. There is no default model: set
<code>BIOINTELLIGENCE_OPENAI_MODEL</code> or type one, because guessing a model name just
produces an API error.</p>
<p>The model is instructed to use only the abstracts you retrieved and to cite each claim
by PMID. That constrains it; it does not make it reliable. It can still misread an
abstract, flatten a hedge into a fact, or miss the one paper that contradicts the rest —
and the papers it was given are only the ones your search happened to return. Treat the
answer as a reading aid for abstracts you are going to read anyway, and check every claim
against the linked source before you repeat it.</p>
""")
        return w
