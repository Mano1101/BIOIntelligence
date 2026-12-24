"""In-app Packages centre: download reference-data bundles with presets.

Sits on top of :mod:`core_data_download` and the catalogue. What it adds:

* **Preset bundles.** The catalogue profiles surfaced as the sizes the user
  thinks in — Essential (about 21 GB), Research (about 60 GB), Complete.
* **Chunked, resumable transfer.** Every file already goes through
  ``core_data_download.fetch``, which streams in chunks and keeps ``.part``
  files. A pause flips the shared stop flag; the current file stops at the
  next chunk boundary and the part file is kept, so Resume continues the
  same byte rather than starting over.
* **A disk-space guard.** ``download.install`` already refuses to start when
  the plan does not fit the disk and skips a file that would not fit; the
  centre surfaces that to the user before and during the run.
* **Honest progress.** Bytes, speed and an ETA from what has actually been
  transferred — never a fake percentage.

The download runs in a QThread, so the window stays responsive; closing the
panel stops the worker cleanly.
"""

from __future__ import annotations

import shutil
import threading
import time
from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from . import core_cache as cache
from . import core_data_catalogue as catalogue
from . import core_data_download as download
from . import core_stage_resources as stages
from .install_data import remember
from .widgets import explain_error

#: The presets the Packages centre offers, in the sizes the user thinks in.
#: Each one is backed by a catalogue profile, so upgrading downloads only the
#: difference.
PRESETS = (
    ("essential", "Essential — about 21 GB",
     "Models and what the modules iterate over; everything the app needs offline."),
    ("research", "Research — about 60 GB",
     "Adds model organisms, predicted structures, chemistry and metabolic models."),
    ("complete", "Complete — the bulk archives",
     "Adds everything. Measured in terabytes; only for very large disks."),
)


def human_bytes(count: float) -> str:
    count = float(count)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(count) < 1000 or unit == "TB":
            return f"{count:,.1f} {unit}" if unit != "B" else f"{int(count)} B"
        count /= 1000
    return f"{count:,.1f} TB"


def free_bytes(folder: str) -> int:
    return shutil.disk_usage(folder or ".").free


class DownloadWorker(QThread):
    """Runs ``download.install`` off the UI thread."""

    progress = Signal(str)            # one line per step
    file_progress = Signal(int, int)  # bytes written, bytes total
    finished_ok = Signal(dict)
    failed = Signal(str)

    def __init__(self, profile: str, folder: str, parent=None,
                 only: list | None = None, what: str = "") -> None:
        super().__init__(parent)
        self.profile = profile
        self.folder = folder
        #: Catalogue keys to fetch, or None for the whole profile. The stage
        #: picker uses this: the transfer, the allowlist, the resume and the
        #: disk guard are the profile download's, unchanged -- only the list
        #: of files is narrowed.
        self.only = list(only) if only else None
        self.what = what or profile
        self._stop = threading.Event()

    def stop(self) -> None:
        self._stop.set()

    @property
    def stopped(self) -> bool:
        return self._stop.is_set()

    def run(self) -> None:
        try:
            self._run()
        except download.DownloadStopped:
            self.progress.emit(
                "Paused. The partial file is kept, so the next Download "
                "continues from the same byte."
            )
            self.failed.emit("paused")
        except Exception as exc:
            self.failed.emit(explain_error(exc))

    def _run(self) -> None:
        self.progress.emit(f"Reading the real sizes for {self.what}...")
        plan = catalogue.plan(self.profile, self.folder)
        for warning in plan.get("warnings", [])[:3]:
            self.progress.emit(str(warning))
        rows = plan.get("to_download", [])
        if self.only is not None:
            wanted = set(self.only)
            rows = [r for r in rows if r.get("key") in wanted]
            already = len(wanted) - len(rows)
            if already > 0:
                self.progress.emit(
                    f"{already} of the {len(wanted)} file sets these stages "
                    f"need {'is' if already == 1 else 'are'} already on "
                    f"disk.")
        self.progress.emit(
            f"{len(rows)} files to fetch; anything already on disk is skipped."
        )

        def on_progress(name: str, done: int, total: int, index: int, count: int) -> None:
            self.progress.emit(f"[{index}/{count}] {name}")
            self.file_progress.emit(int(done), int(total))

        outcome = download.install(
            self.profile, self.folder,
            progress=on_progress,
            should_stop=self._stop.is_set,
            only=self.only,
        )
        if not self._stop.is_set():
            # Only a whole profile is recorded as installed. A stage
            # collection is a slice of one, and writing it down as the
            # profile would tell the next run that files it never fetched
            # are present.
            if self.only is None:
                remember(self.folder, self.profile)
            self.finished_ok.emit(outcome if isinstance(outcome, dict) else {})


class PackagesPanel(QWidget):
    """The Packages tab: presets, disk guard, progress, pause/resume."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.worker: DownloadWorker | None = None
        self._t0 = 0.0
        self._build()

    # -- UI ------------------------------------------------------------
    def _build(self) -> None:
        lay = QVBoxLayout(self)
        intro = QLabel(
            "Download the reference data once, then work offline. Sizes are "
            "read from the servers before anything is written, and an "
            "interrupted download resumes from the same byte — nothing is "
            "fetched twice."
        )
        intro.setWordWrap(True)
        intro.setObjectName("hint")
        lay.addWidget(intro)

        presets = QGroupBox("Package")
        form = QFormLayout(presets)
        form.setRowWrapPolicy(QFormLayout.WrapLongRows)
        self.preset = QComboBox()
        for key, label, about in PRESETS:
            self.preset.addItem(label, key)
        self.preset.setToolTip(" | ".join(about for _, _, about in PRESETS))
        form.addRow("Bundle", self.preset)

        folder_row = QHBoxLayout()
        self.folder = QLineEdit()
        self.folder.setPlaceholderText(str(Path.home() / "BIOINTELLIGENCE" / "data"))
        folder_row.addWidget(self.folder, 1)
        browse = QPushButton("Choose disk or folder...")
        browse.clicked.connect(self._pick_folder)
        folder_row.addWidget(browse)
        holder = QWidget()
        holder.setLayout(folder_row)
        form.addRow("Data folder", holder)

        self.disk = QLabel("Choose a folder to see the free space here.")
        self.disk.setWordWrap(True)
        # Room for two lines: the QFormLayout row would otherwise clip the
        # wrapped text to one line.
        self.disk.setMinimumHeight(36)
        form.addRow("This disk", self.disk)
        self.folder.textChanged.connect(self._disk_report)
        self.preset.currentIndexChanged.connect(self._disk_report)
        lay.addWidget(presets)

        lay.addWidget(self._stage_box())
        lay.addWidget(self._downloads_box())

        self.plan_box = QLabel("")
        self.plan_box.setWordWrap(True)
        self.plan_box.setObjectName("hint")
        lay.addWidget(self.plan_box)

        buttons = QHBoxLayout()
        self.plan_btn = QPushButton("Check sizes and free space")
        self.plan_btn.clicked.connect(self.make_plan)
        buttons.addWidget(self.plan_btn)
        self.go_btn = QPushButton("Download")
        self.go_btn.setObjectName("primary")
        self.go_btn.clicked.connect(self.start)
        buttons.addWidget(self.go_btn)
        self.pause_btn = QPushButton("Pause")
        self.pause_btn.setEnabled(False)
        self.pause_btn.clicked.connect(self.pause)
        buttons.addWidget(self.pause_btn)
        self.stop_btn = QPushButton("Stop")
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self.stop)
        buttons.addWidget(self.stop_btn)
        buttons.addStretch(1)
        lay.addLayout(buttons)

        self.bar = QProgressBar()
        self.bar.setRange(0, 1)
        self.bar.setValue(0)
        self.bar.setFormat("idle")
        lay.addWidget(self.bar)

        self.log = QLabel("Nothing downloading.")
        self.log.setWordWrap(True)
        lay.addWidget(self.log)
        lay.addStretch(1)

    def _stage_box(self):
        """Pick the stages you are working at, and collect only their data.

        A bundle is sized for setting a machine up once. This is for someone
        working on one thing: tick the stages, and the download is the union
        of what those stages read and nothing else. The depth ladder is the
        same one the bundles use, and it cuts the list down rather than
        adding to it -- without it, ticking structural biology asks for the
        whole PDB archive.
        """
        box = QGroupBox("Or collect by stage")
        outer = QVBoxLayout(box)
        hint = QLabel(
            "Which stages are you working at? Only the reference data those "
            "stages read is collected. A stage with nothing mapped says so "
            "rather than quietly fetching nothing.")
        hint.setWordWrap(True)
        hint.setObjectName("hint")
        outer.addWidget(hint)

        problems = stages.check()
        if problems:
            warn = QLabel("The stage map does not agree with the data "
                          "catalogue: " + " ".join(problems))
            warn.setWordWrap(True)
            outer.addWidget(warn)

        grid = QHBoxLayout()
        left = QVBoxLayout()
        right = QVBoxLayout()
        self.stage_boxes = {}
        names = stages.stages()
        for index, name in enumerate(names):
            # "&" in a QCheckBox label is a keyboard mnemonic, so
            # "Molecular & Genomic" rendered as "Molecular _Genomic".
            tick = QCheckBox(name.replace("&", "&&"))
            tick.setToolTip(stages.reason_for(name))
            tick.stateChanged.connect(self._stage_plan)
            self.stage_boxes[name] = tick
            (left if index < (len(names) + 1) // 2 else right).addWidget(tick)
        grid.addLayout(left)
        grid.addLayout(right)
        outer.addLayout(grid)

        row = QHBoxLayout()
        row.addWidget(QLabel("Depth"))
        self.stage_depth = QComboBox()
        for key in catalogue.PROFILE_ORDER:
            self.stage_depth.addItem(key.title(), key)
        self.stage_depth.setCurrentIndex(
            catalogue.PROFILE_ORDER.index("research"))
        self.stage_depth.currentIndexChanged.connect(self._stage_plan)
        row.addWidget(self.stage_depth)
        self.stage_go = QPushButton("Collect these stages")
        self.stage_go.clicked.connect(self.start_stages)
        row.addWidget(self.stage_go)
        row.addStretch(1)
        outer.addLayout(row)

        self.stage_plan_label = QLabel("")
        self.stage_plan_label.setWordWrap(True)
        self.stage_plan_label.setObjectName("hint")
        outer.addWidget(self.stage_plan_label)
        self._stage_plan()
        return box

    # -- what has been fetched, and getting rid of it ----------------------

    def _downloads_box(self):
        """Everything fetched from online, with a way to delete it.

        The bundles above are the planned downloads. This is the other kind:
        a gene pulled up while reading a method, a structure fetched to look
        at once. Each is small and none of them was decided on in advance,
        which is exactly how a disk fills -- so the question this answers is
        "what is in there, and can I get rid of it".

        Marking something as kept protects it from both the age limit and
        the size limit, so a structure you are in the middle of working on
        does not disappear when the folder goes over its cap.
        """
        box = QGroupBox("Downloaded data \u2014 what is on this disk")
        outer = QVBoxLayout(box)
        hint = QLabel(
            "Everything fetched from online while using the application. "
            "Tick Keep for anything you are still working with: kept items "
            "are never removed to save room, and never expire. Everything "
            "else can go at any time.")
        hint.setWordWrap(True)
        hint.setObjectName("hint")
        outer.addWidget(hint)

        self.downloads_table = QTableWidget(0, 5)
        self.downloads_table.setHorizontalHeaderLabels(
            ["Keep", "Source", "What was fetched", "Fetched", "Size"])
        self.downloads_table.verticalHeader().setVisible(False)
        self.downloads_table.setMinimumHeight(190)
        self.downloads_table.setSelectionBehavior(QTableWidget.SelectRows)
        header = self.downloads_table.horizontalHeader()
        header.setSectionResizeMode(2, header.ResizeMode.Stretch)
        outer.addWidget(self.downloads_table, 1)

        self.downloads_summary = QLabel("")
        self.downloads_summary.setObjectName("hint")
        self.downloads_summary.setWordWrap(True)
        outer.addWidget(self.downloads_summary)

        row = QHBoxLayout()
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.refresh_downloads)
        row.addWidget(refresh)
        self.delete_selected = QPushButton("Delete selected")
        self.delete_selected.clicked.connect(self.delete_selected_downloads)
        row.addWidget(self.delete_selected)
        self.delete_unkept = QPushButton("Delete everything not kept")
        self.delete_unkept.clicked.connect(self.delete_unkept_downloads)
        row.addWidget(self.delete_unkept)
        row.addStretch(1)
        outer.addLayout(row)

        self.refresh_downloads()
        return box

    def refresh_downloads(self) -> None:
        try:
            report = cache.status()
        except Exception as error:                # noqa: BLE001
            self.downloads_summary.setText(explain_error(error))
            return
        rows = sorted(report["rows"],
                      key=lambda r: -(r.get("kilobytes") or 0))
        table = self.downloads_table
        table.blockSignals(True)
        table.setRowCount(len(rows))
        self._download_names = []
        for index, row in enumerate(rows):
            self._download_names.append(row["name"])
            tick = QTableWidgetItem()
            tick.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled
                          | Qt.ItemIsSelectable)
            tick.setCheckState(Qt.Checked if row["keep"] else Qt.Unchecked)
            table.setItem(index, 0, tick)
            table.setItem(index, 1, QTableWidgetItem(row["resource"]))
            what = row["url"]
            table.setItem(index, 2, QTableWidgetItem(what))
            table.item(index, 2).setToolTip(what)
            age = row.get("age_days")
            when = row.get("retrieved") or "unrecorded"
            if age is not None:
                when = f"{when}  ({age:g} days ago)"
            table.setItem(index, 3, QTableWidgetItem(when))
            size = row.get("kilobytes") or 0
            table.setItem(index, 4, QTableWidgetItem(
                f"{size / 1024:.1f} MB" if size >= 1024 else f"{size:.0f} KB"))
        # Connected once, and blocked while the table is being filled:
        # setCheckState fires itemChanged, so reconnecting on every refresh
        # meant each refresh wrote every row's keep flag back to disk.
        if not getattr(self, "_keep_connected", False):
            table.itemChanged.connect(self._keep_changed)
            self._keep_connected = True

        table.blockSignals(False)

        self.downloads_summary.setText(
            f"{report['entries']} items, {report['megabytes']:g} MB in "
            f"{report['folder']}. {report['kept']} kept "
            f"({report['kept_megabytes']:g} MB) and never removed "
            f"automatically; the rest are dropped once older than "
            f"{report['ttl_days']:g} days or when the folder passes "
            f"{report['limit_megabytes']:g} MB.")
        self.delete_selected.setEnabled(bool(rows))
        self.delete_unkept.setEnabled(report["entries"] > report["kept"])

    def _keep_changed(self, item) -> None:
        if item.column() != 0:
            return
        name = self._download_names[item.row()]
        cache.set_keep(name, item.checkState() == Qt.Checked)
        self.refresh_downloads()

    def selected_downloads(self) -> list:
        rows = {index.row() for index in
                self.downloads_table.selectedIndexes()}
        return [self._download_names[r] for r in sorted(rows)
                if r < len(self._download_names)]

    def delete_selected_downloads(self) -> None:
        names = self.selected_downloads()
        if not names:
            QMessageBox.information(self, "Downloaded data",
                                    "Select the rows to delete first.")
            return
        kept = [n for n, row in zip(self._download_names,
                                    cache.status()["rows"]) if row["keep"]]
        marked = [n for n in names if n in kept]
        question = f"Delete {len(names)} downloaded item(s)?"
        if marked:
            question += (f"\n\n{len(marked)} of them you marked to keep. "
                         f"Deleting is not undoable; they would be fetched "
                         f"again next time they are needed.")
        if QMessageBox.question(self, "Downloaded data", question) \
                != QMessageBox.Yes:
            return
        freed = sum(cache.remove(name)["megabytes_freed"] for name in names)
        self.refresh_downloads()
        self._log(f"Deleted {len(names)} downloaded item(s), "
                  f"{freed:.2f} MB freed.")

    def delete_unkept_downloads(self) -> None:
        report = cache.status()
        going = report["entries"] - report["kept"]
        if not going:
            QMessageBox.information(self, "Downloaded data",
                                    "Everything here is marked to keep.")
            return
        if QMessageBox.question(
                self, "Downloaded data",
                f"Delete {going} item(s) and free about "
                f"{report['megabytes'] - report['kept_megabytes']:.2f} MB?\n\n"
                f"{report['kept']} marked to keep stay. Anything deleted is "
                f"fetched again next time it is needed.") != QMessageBox.Yes:
            return
        outcome = cache.purge_unkept()
        self.refresh_downloads()
        self._log(f"Deleted {outcome['removed']} item(s), "
                  f"{outcome['megabytes_freed']:g} MB freed.")

    def chosen_stages(self) -> list:
        return [name for name, tick in self.stage_boxes.items()
                if tick.isChecked()]

    def stage_plan(self) -> dict:
        return stages.plan(self.chosen_stages(),
                           depth=self.stage_depth.currentData())

    def _stage_plan(self, *_args) -> None:
        try:
            plan = self.stage_plan()
        except Exception as exc:                  # noqa: BLE001
            self.stage_plan_label.setText(explain_error(exc))
            return
        text = stages.describe(plan)
        licences = plan["licences"]
        if licences:
            text += (" Licences in this selection: "
                     + "; ".join(licences[:6])
                     + ("; and others." if len(licences) > 6 else ""))
        self.stage_plan_label.setText(text)
        self.stage_go.setEnabled(bool(plan["downloadable"]))

    def start_stages(self) -> None:
        folder = self.folder.text().strip()
        if not folder:
            QMessageBox.information(self, "Packages",
                                    "Choose a data folder first.")
            return
        if self.worker and self.worker.isRunning():
            QMessageBox.information(self, "Packages",
                                    "A download is already running.")
            return
        plan = self.stage_plan()
        keys = [s.key for s in plan["downloadable"]]
        if not keys:
            QMessageBox.information(
                self, "Packages",
                "Nothing to download for the stages ticked. " +
                stages.describe(plan))
            return
        self.worker = DownloadWorker(
            self.stage_depth.currentData(), folder, self, only=keys,
            what=f"{len(keys)} file sets for "
                 f"{len(plan['stages'])} stage(s)")
        self.worker.progress.connect(self._log)
        self.worker.file_progress.connect(self._file_progress)
        self.worker.finished_ok.connect(self._done)
        self.worker.failed.connect(self._failed)
        self._set_running(True)
        self.bar.setRange(0, 0)
        self.bar.setFormat("starting\u2026")
        self._t0 = time.time()
        self.worker.start()

    # -- helpers -------------------------------------------------------
    def _pick_folder(self) -> None:
        chosen = QFileDialog.getExistingDirectory(self, "Where should the data live?")
        if chosen:
            self.folder.setText(chosen)

    def _disk_report(self) -> None:
        folder = self.folder.text().strip()
        if not folder:
            self.disk.setText("Choose a folder to see the free space here.")
            return
        try:
            free = free_bytes(folder)
        except OSError as exc:
            self.disk.setText(f"Cannot read that folder: {exc}")
            return
        summary = catalogue.profile_summary(self.preset.currentData())
        need = float(summary.get("size_total_gb") or 0) * 1e9
        verdict = "enough" if free >= need else "NOT enough"
        self.disk.setText(
            f"{human_bytes(free)} free — {verdict} for {summary['label']} "
            f"({human_bytes(need)})."
        )

    def make_plan(self) -> None:
        folder = self.folder.text().strip()
        if not folder:
            QMessageBox.information(self, "Packages", "Choose a data folder first.")
            return
        try:
            plan = catalogue.plan(self.preset.currentData(), folder)
        except Exception as exc:
            QMessageBox.warning(self, "Packages", explain_error(exc))
            return
        to_fetch = plan.get("to_download", [])
        need = float(plan.get("estimated_download_gb") or 0)
        free = free_bytes(folder)
        self.plan_box.setText(
            f"{len(to_fetch)} files, about {need:.1f} GB to transfer; "
            f"{human_bytes(free)} free on that disk. Files already there with "
            "the right size are skipped."
        )

    def start(self) -> None:
        folder = self.folder.text().strip()
        if not folder:
            QMessageBox.information(self, "Packages", "Choose a data folder first.")
            return
        if self.worker and self.worker.isRunning():
            QMessageBox.information(self, "Packages", "A download is already running.")
            return
        self.worker = DownloadWorker(self.preset.currentData(), folder, self)
        self.worker.progress.connect(self._log)
        self.worker.file_progress.connect(self._file_progress)
        self.worker.finished_ok.connect(self._done)
        self.worker.failed.connect(self._failed)
        self._set_running(True)
        self.bar.setRange(0, 0)
        self.bar.setFormat("starting…")
        self._t0 = time.time()
        self.worker.start()

    def pause(self) -> None:
        if self.worker and self.worker.isRunning():
            self.worker.stop()
            self.log.setText("Pausing at the end of the current chunk…")

    def stop(self) -> None:
        self.pause()

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt name
        if self.worker and self.worker.isRunning():
            self.worker.stop()
            self.worker.wait(5000)
        super().closeEvent(event)

    # -- worker signals -------------------------------------------------
    def _file_progress(self, written: int, total: int) -> None:
        if total <= 0:
            self.bar.setRange(0, 0)
            return
        self.bar.setRange(0, 100)
        self.bar.setValue(min(int(written * 100 / total), 100))
        elapsed = max(time.time() - self._t0, 1e-6)
        speed = written / elapsed
        eta = max(total - written, 0) / speed if speed > 1 else 0
        self.bar.setFormat(
            f"{human_bytes(written)} of {human_bytes(total)} · "
            f"{human_bytes(speed)}/s · {int(eta // 60)} min left"
        )

    def _log(self, message: str) -> None:
        self.log.setText(message)

    def _done(self, outcome: dict) -> None:
        self._set_running(False)
        self.bar.setRange(0, 1)
        self.bar.setValue(1)
        self.bar.setFormat("downloaded")
        self._log("Done. The data folder is recorded, so every module finds it.")

    def _failed(self, message: str) -> None:
        self._set_running(False)
        self.bar.setRange(0, 1)
        self.bar.setValue(0)
        if message == "paused":
            self.bar.setFormat("paused — the partial file is kept")
        else:
            self.bar.setFormat("failed")
            self._log(message)

    def _set_running(self, running: bool) -> None:
        self.go_btn.setEnabled(not running)
        self.plan_btn.setEnabled(not running)
        self.pause_btn.setEnabled(running)
        self.stop_btn.setEnabled(running)
        self.preset.setEnabled(not running)
        self.folder.setEnabled(not running)
