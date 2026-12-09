"""BiOmni AI — the user's own Biomni agent, asked from inside the application.

The panel is deliberately thin. :mod:`core_biomni` knows the API; this knows
how to ask for a key without storing it, how to keep the window responsive
while a task runs, and how to label an external agent's answer so it is not
mistaken for one of this application's own results.

Three things it will not do:

* **It will not store the API key.** The key lives in the ``PHYLO_API_KEY``
  environment variable or in this field for the length of the session. Writing
  it to a settings file would put a credential that can act as the user into
  a plain-text file beside their data.
* **It will not ship a session.** There is no default project and no default
  task. An identifier compiled into an installer would point every other
  installation at one person's account.
* **It will not present the answer as a result of this application.** It is
  labelled as an external agent's answer, unvalidated, every time.
"""
from __future__ import annotations

from PySide6.QtCore import Qt, QUrl
from PySide6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from . import core_biomni as biomni
from . import core_biomni_tools as biomni_tools
from .widgets import JobMixin, explain_error

LAB_URL = "https://biomni.phylo.bio"


class BiOmniPanel(QWidget, JobMixin):
    """Ask the user's Biomni agent a question and show what comes back."""

    TITLE = "BiOmni AI"

    def __init__(self, shell=None):
        super().__init__()
        self.shell = shell
        self._last = None
        self._build()

    # -- interface ----------------------------------------------------
    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)

        head = QLabel("BiOmni AI")
        head.setObjectName("h1")
        root.addWidget(head)

        sub = QLabel(
            "Ask your own Biomni agent from here. Biomni is Phylo's "
            "biomedical AI agent and runs on your Phylo account, not in this "
            "application: an answer below is the agent's, and nothing here "
            "checks whether it is right. It needs an API key you create in "
            "Biomni Lab under Settings → API Keys, and it draws on that "
            "account's prepaid balance. Phylo say task sessions may be used "
            "to train their models, so do not send unpublished or "
            "confidential data.")
        sub.setObjectName("hint")
        sub.setWordWrap(True)
        root.addWidget(sub)

        key_row = QHBoxLayout()
        key_row.addWidget(QLabel("API key"))
        self.key_edit = QLineEdit()
        self.key_edit.setEchoMode(QLineEdit.Password)
        self.key_edit.setPlaceholderText(
            "paste a Phylo API key, or set PHYLO_API_KEY and leave this empty")
        self.key_edit.setToolTip(
            "Held for this session only and never written to disk.")
        key_row.addWidget(self.key_edit, 1)
        self.btn_lab = QPushButton("Open Biomni Lab")
        self.btn_lab.setToolTip(
            "Opens biomni.phylo.bio in your browser, where API keys are made.")
        self.btn_lab.clicked.connect(self.open_lab)
        key_row.addWidget(self.btn_lab)
        root.addLayout(key_row)

        project_row = QHBoxLayout()
        project_row.addWidget(QLabel("Project"))
        self.project_edit = QLineEdit()
        self.project_edit.setPlaceholderText(
            "leave empty and a project is created for you")
        project_row.addWidget(self.project_edit, 1)
        self.btn_projects = QPushButton("List my projects")
        self.btn_projects.clicked.connect(self.list_projects)
        project_row.addWidget(self.btn_projects)
        root.addLayout(project_row)

        self.question = QPlainTextEdit()
        self.question.setPlaceholderText(
            "Ask the agent something, in your own words.")
        self.question.setMaximumHeight(90)
        root.addWidget(self.question)

        actions = QHBoxLayout()
        self.btn_ask = QPushButton("Ask BiOmni")
        self.btn_ask.setObjectName("primary")
        self.btn_ask.clicked.connect(self.ask)
        actions.addWidget(self.btn_ask)
        self.btn_poll = QPushButton("Check again")
        self.btn_poll.setEnabled(False)
        self.btn_poll.setToolTip(
            "A task can run for hours. This asks how it is getting on.")
        self.btn_poll.clicked.connect(self.poll)
        actions.addWidget(self.btn_poll)
        self.btn_open_task = QPushButton("Open this task in Biomni Lab")
        self.btn_open_task.setEnabled(False)
        self.btn_open_task.clicked.connect(self.open_task)
        actions.addWidget(self.btn_open_task)
        self.log_it = QCheckBox("Log the answer in the project history")
        self.log_it.setChecked(True)
        actions.addWidget(self.log_it)
        actions.addStretch(1)
        root.addLayout(actions)

        self.status_label = QLabel(
            "Nothing asked yet. No key is stored in this application and no "
            "request is made until you supply one.")
        self.status_label.setObjectName("hint")
        self.status_label.setWordWrap(True)
        root.addWidget(self.status_label)

        self.answer = QPlainTextEdit()
        self.answer.setReadOnly(True)
        self.answer.setPlaceholderText(
            "The agent's answer appears here, as returned.")
        root.addWidget(self.answer, 1)

        self._build_catalogue(root)

    def _build_catalogue(self, root):
        """What the agent can be asked to do.

        The Biomni repository describes each of its tools; this lists them so
        a question can be aimed at something the agent actually has. Nothing
        here runs: every one of these executes on the user's Phylo account,
        which is why the list is a reference and not a row of buttons.
        """
        try:
            facts = biomni_tools.summary()
        except Exception as error:               # noqa: BLE001
            label = QLabel(f"The Biomni tool catalogue could not be read: "
                           f"{error}")
            label.setObjectName("hint")
            label.setWordWrap(True)
            root.addWidget(label)
            return
        if not facts["count"]:
            label = QLabel(
                "The Biomni tool catalogue is not installed in this build, so "
                "there is no list of what the agent can be asked to do.")
            label.setObjectName("hint")
            label.setWordWrap(True)
            root.addWidget(label)
            return

        head = QLabel(f"What Biomni can be asked to do — "
                      f"{facts['count']} tools in {len(facts['modules'])} areas")
        head.setObjectName("h2")
        root.addWidget(head)

        note = QLabel(
            f"Read from the Biomni repository's own tool descriptions "
            f"({facts['code_licence']}, {facts['source_repo']}). None of them "
            f"runs inside this application. {facts['data_licence_note']}")
        note.setObjectName("hint")
        note.setWordWrap(True)
        root.addWidget(note)

        find = QHBoxLayout()
        find.addWidget(QLabel("Find a tool"))
        self.tool_search = QLineEdit()
        self.tool_search.setPlaceholderText(
            "docking, crispr, pubmed, flow cytometry…")
        self.tool_search.textChanged.connect(self._refresh_tools)
        find.addWidget(self.tool_search, 1)
        self.tool_count = QLabel("")
        self.tool_count.setObjectName("hint")
        find.addWidget(self.tool_count)
        root.addLayout(find)

        self.tool_list = QPlainTextEdit()
        self.tool_list.setReadOnly(True)
        self.tool_list.setMinimumHeight(170)
        root.addWidget(self.tool_list, 1)
        self._refresh_tools("")

    def _refresh_tools(self, text):
        try:
            found = biomni_tools.search(text or "", limit=60)
        except Exception as error:               # noqa: BLE001
            self.tool_list.setPlainText(explain_error(error))
            return
        total = biomni_tools.summary()["count"]
        if not found:
            self.tool_count.setText(f"0 of {total}")
            self.tool_list.setPlainText(
                "No tool in the catalogue uses those words. The catalogue is "
                "searched by wording, so try the name of a technique or a "
                "database instead.")
            return
        self.tool_count.setText(f"showing {len(found)} of {total}")
        lines = []
        for tool in found:
            needs = ", ".join(tool.required) or "no required parameters"
            lines.append(f"{tool.name}   [{tool.subject}]\n"
                         f"    {tool.description}\n"
                         f"    needs: {needs}\n"
                         f"    {tool.status}")
        self.tool_list.setPlainText("\n".join(lines))

    # -- actions ------------------------------------------------------
    def _key(self) -> str:
        return self.key_edit.text().strip()

    def open_lab(self):
        from PySide6.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl(LAB_URL))

    def open_task(self):
        if not self._last or not self._last.get("task_url"):
            return
        from PySide6.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl(self._last["task_url"]))

    def list_projects(self):
        try:
            found = biomni.list_projects(key=self._key())
        except biomni.NoApiKey:
            QMessageBox.information(self, "API key needed", biomni.KEY_HELP)
            return
        except Exception as error:
            self.status_label.setText(explain_error(error))
            return
        if not found:
            self.status_label.setText(
                "That key reached Phylo and the account has no projects yet. "
                "Leave the project field empty and one will be created.")
            return
        names = [f"{row['title']}  ({row['id']})" for row in found]
        from PySide6.QtWidgets import QInputDialog
        chosen, accepted = QInputDialog.getItem(
            self, "Your Biomni projects", "Ask inside which project?",
            names, 0, False)
        if accepted and chosen in names:
            self.project_edit.setText(found[names.index(chosen)]["id"])

    def ask(self):
        text = self.question.toPlainText().strip()
        if not text:
            QMessageBox.information(
                self, "Ask BiOmni", "Type a question first.")
            return
        try:
            report = biomni.ask(text, project_id=self.project_edit.text(),
                                key=self._key())
        except biomni.NoApiKey:
            QMessageBox.information(self, "API key needed", biomni.KEY_HELP)
            self.status_label.setText(biomni.KEY_HELP)
            return
        except (ValueError, biomni.BiomniProblem) as error:
            self.status_label.setText(str(error))
            return
        except Exception as error:
            self.status_label.setText(explain_error(error))
            return
        self._show(report)

    def poll(self):
        if not self._last or not self._last.get("task_id"):
            return
        try:
            state = biomni.task_status(self._last["task_id"], key=self._key())
        except Exception as error:
            self.status_label.setText(explain_error(error))
            return
        report = dict(self._last, status=state["status"],
                      finished=state["finished"],
                      answer=state["answer"] or self._last.get("answer", ""))
        report.pop("still_running", None)
        if not state["finished"]:
            report["still_running"] = (
                f"Still running. A task can run for hours; this is not a "
                f"failure.")
        self._show(report)

    # -- rendering ----------------------------------------------------
    def _show(self, report: dict):
        self._last = report
        self.btn_poll.setEnabled(bool(report.get("task_id"))
                                 and not report.get("finished"))
        self.btn_open_task.setEnabled(bool(report.get("task_url")))
        if report.get("project_id"):
            self.project_edit.setText(report["project_id"])

        answer = (report.get("answer") or "").strip()
        if answer:
            self.answer.setPlainText(
                "ANSWER FROM AN EXTERNAL AI AGENT (Biomni, on your Phylo "
                "account). Not produced or checked by this application.\n"
                f"{'-' * 70}\n{answer}")
        elif report.get("still_running"):
            self.answer.setPlainText("")

        parts = [f"Task {report.get('task_id', '?')}, "
                 f"status: {report.get('status', '?')}."]
        if report.get("created_project"):
            parts.append("A project was created for this question.")
        for key in ("still_running", "error"):
            if report.get(key):
                parts.append(str(report[key]))
        if answer and report.get("finished"):
            parts.append("The answer is the agent's, reproduced as returned; "
                         "nothing here validates it.")
        self.status_label.setText("  ".join(parts))

        if (answer and self.log_it.isChecked() and self.shell is not None
                and getattr(self.shell, "project", None) is not None):
            try:
                self.shell.project.log_analysis(
                    "BiOmni AI (external agent)",
                    {"question": report.get("question", ""),
                     "task_id": report.get("task_id", ""),
                     "task_url": report.get("task_url", ""),
                     "status": report.get("status", ""),
                     "answer": answer,
                     "method": report.get("method", ""),
                     "limitations": biomni.LIMITATIONS})
            except Exception:
                # A logging failure must not lose the answer on screen.
                pass
