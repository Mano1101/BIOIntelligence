"""Unified research hub connecting BIOINTELLIGENCE's existing scientific engines.

This is an orchestration workspace: each tool remains responsible for its own
scientific computation and labels predictions, evidence and measured data.
"""
from __future__ import annotations
import json, os, webbrowser
from pathlib import Path
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QProgressBar, QWidget,QVBoxLayout,QHBoxLayout,QLabel,QLineEdit,
    QPushButton,QTextBrowser,QTabWidget,QFormLayout,QGroupBox,QComboBox,
    QPlainTextEdit,QDoubleSpinBox,QSpinBox,QFileDialog,QMessageBox,QGridLayout,QInputDialog,QCheckBox,QTableWidget,QTableWidgetItem,QHeaderView)
from .ui_tabs import ScrollTabWidget
from . import ui_blueprint
from .widgets import explain_error, moved_notice, JobMixin
from .core_advanced_suite import (orchestrate_query, LocalKnowledgeGraph,
    resource_report, check_md_readiness)
from .core_universal_intelligence import search_workspace
from .core_technique_intelligence import search_techniques
from .core_antibody_model import analyse_antibody
from . import core_strain_engineering as strain_engineering
from .core_digital_twin import DigitalTwin, MolecularObservation
from .core_cell_communication import score_cell_communication
from .core_spatial_biology import spatial_neighborhoods
from .core_gene_editing import enumerate_spcas9_sites
from .core_metabolic import run_fba
from .core_data_packs import DataPackManager
from . import core_data_catalogue as catalogue
from . import core_data_download as downloader
from .core_universal_research import run_research, classify_input, CONNECTORS
from .core_gene_intelligence import build_gene_intelligence
from .core_cross_dataset import search_cross_datasets, source_health_report
from .core_dataset_workflow import (list_dataset_files, download_dataset_file,
    compare_dataset_records, synthesize_dataset_evidence)
from .core_dataset_ingestion import ingest_file

class ResearchHubPanel(QWidget, JobMixin):
    TITLE = "Research Intelligence Hub"
    def __init__(self, shell=None):
        super().__init__(); self.shell=shell; self.graph=None; self._build()

    def _build(self):
        root=QVBoxLayout(self); root.setContentsMargins(14,12,14,12)
        h=QLabel("BIOINTELLIGENCE Research Intelligence Hub"); h.setObjectName("h1"); root.addWidget(h)
        sub=QLabel("One workspace connecting molecular, cell, structure, antibody, omics, imaging, neuroscience and experimental research engines. Outputs retain evidence class and validation status.")
        sub.setObjectName("hint"); sub.setWordWrap(True); root.addWidget(sub)
        shortcuts=QGroupBox("Connected research modules")
        grid=QGridLayout(shortcuts)
        for i, name in enumerate(["Sequence Analysis","Protein Analysis","Structure","Dynamics","Pathways","Cell Stimulation","Transcriptomics","Proteomics","Imaging","Multi-omics","Discovery Lab","Literature"]):
            btn=QPushButton(name)
            btn.clicked.connect(lambda checked=False, n=name: self._open_module(n))
            grid.addWidget(btn, i//4, i%4)
        root.addWidget(shortcuts)
        self.tabs=ScrollTabWidget()
        # The project's own sequences, analysis history and files. Off
        # Overview at MM's request; this page's subject is the project's work,
        # so it belongs here. The shell built it, so the tables it fills are
        # the ones shown: this reparents that one widget, it does not copy it.
        if getattr(self.shell, "project_record", None) is not None:
            self.tabs.addTab(self.shell.project_record, "This project")
        self.tabs.addTab(self._digital_twin(),"Digital Twin Cell")
        self.tabs.addTab(self._universal(),"Universal search")
        self.tabs.addTab(self._cross_dataset_explorer(),"Cross-dataset explorer")
        self.tabs.addTab(self._knowledge(),"Knowledge graph")
        self.tabs.addTab(self._antibody(),"Antibody lab")
        self.tabs.addTab(moved_notice(
            self.shell, "Simulation", "Running a cell model",
            why=("The model this tab ran is now a preset on the Simulation "
                 "page, where it can be edited, perturbed and fitted to your "
                 "own time course. The 3D cell is on the Cell Viewer page, "
                 "drawn in the application instead of written out as an HTML "
                 "file."),
            button_text="Open Simulation"), "Virtual cell")
        self.tabs.addTab(moved_notice(
            self.shell, "Cell Stimulation", "Designing a stimulation experiment",
            why=("That page plans the same experiment from the same inputs "
                 "and goes further: doses, plate layout, power for your "
                 "replicate count, and the metadata and analysis lists this "
                 "tab produced."),
            button_text="Open Cell Stimulation"), "Experiment design")
        self.tabs.addTab(self._techniques(),"Techniques")
        self.tabs.addTab(self._resources(),"Compute && tools")
        self.tabs.addTab(self._advanced_engines(),"Advanced engines")
        self.tabs.addTab(self._strain(),"Strain engineering")
        self.tabs.addTab(self._deep_research(),"Deep research")
        self.tabs.addTab(self._gene_intelligence(),"Gene intelligence")
        self.tabs.addTab(self._data_packs(),"Data packs")
        root.addWidget(self.tabs,1)


    def _digital_twin(self):
        w=QWidget(); l=QVBoxLayout(w)
        intro=QLabel("Compose a cell-context digital twin from measured observations and explicitly labelled research scenarios. No unmeasured values are fabricated."); intro.setWordWrap(True); intro.setObjectName("hint"); l.addWidget(intro)
        box=QGroupBox("Cell identity and context"); f=QFormLayout(box)
        self.dt_cell=QLineEdit("RAW 264.7 macrophage"); self.dt_org=QLineEdit("Mus musculus"); self.dt_context=QLineEdit("in-vitro stimulation")
        f.addRow("Cell model",self.dt_cell); f.addRow("Organism",self.dt_org); f.addRow("Context",self.dt_context); l.addWidget(box)
        obs=QGroupBox("Add measured or source-backed molecular observation"); of=QFormLayout(obs)
        self.dt_entity=QLineEdit(); self.dt_entity.setPlaceholderText("e.g. NFKB1 or IL6")
        self.dt_type=QComboBox(); self.dt_type.addItems(["gene_expression","protein_abundance","phosphorylation","cytokine","metabolite","phenotype"])
        self.dt_value=QDoubleSpinBox(); self.dt_value.setRange(-1e12,1e12); self.dt_value.setDecimals(6)
        self.dt_unit=QLineEdit("relative_expression"); self.dt_assay=QLineEdit("qPCR"); self.dt_rep=QLineEdit("replicate_1")
        self.dt_evidence=QComboBox(); self.dt_evidence.addItems(["measured","curated","predicted","inferred","user_hypothesis"])
        of.addRow("Entity",self.dt_entity); of.addRow("Measurement type",self.dt_type); of.addRow("Value",self.dt_value); of.addRow("Unit",self.dt_unit); of.addRow("Assay / method",self.dt_assay); of.addRow("Replicate ID",self.dt_rep); of.addRow("Evidence class",self.dt_evidence); l.addWidget(obs)
        row=QHBoxLayout(); a=QPushButton("Add observation"); a.clicked.connect(self.dt_add_observation); row.addWidget(a)
        self.dt_perturb=QLineEdit(); self.dt_perturb.setPlaceholderText("e.g. siRNA knockdown"); row.addWidget(self.dt_perturb)
        self.dt_target=QLineEdit(); self.dt_target.setPlaceholderText("Target gene/protein"); row.addWidget(self.dt_target)
        self.dt_direction=QComboBox(); self.dt_direction.addItems(["decrease","increase","knockout","inhibit","activate","control"]); row.addWidget(self.dt_direction)
        b=QPushButton("Add scenario"); b.clicked.connect(self.dt_add_scenario); row.addWidget(b); l.addLayout(row)
        actions=QHBoxLayout(); snap=QPushButton("Build twin snapshot"); snap.setObjectName("primary"); snap.clicked.connect(self.dt_snapshot); actions.addWidget(snap)
        save=QPushButton("Export JSON"); save.clicked.connect(self.dt_export); actions.addWidget(save); actions.addStretch(1); l.addLayout(actions)
        self.dt_out=self._output(); l.addWidget(self.dt_out,1); self._dt_model=None
        return w

    def _dt_get(self):
        if self._dt_model is None or self._dt_model.cell_model != self.dt_cell.text().strip():
            self._dt_model=DigitalTwin(self.dt_cell.text(),self.dt_org.text(),self.dt_context.text())
        return self._dt_model
    def dt_add_observation(self):
        try:
            m=self._dt_get(); m.add_observation(MolecularObservation(self.dt_entity.text(),self.dt_type.currentText(),self.dt_value.value(),self.dt_unit.text(),self.dt_assay.text(),self.dt_evidence.currentText(),"user_supplied",self.dt_rep.text() or None))
            self.dt_out.setPlainText(json.dumps(m.snapshot(),indent=2,default=str))
        except Exception as e: QMessageBox.warning(self,"Digital Twin",explain_error(e))
    def dt_add_scenario(self):
        try:
            m=self._dt_get(); m.add_scenario(self.dt_perturb.text(),self.dt_perturb.text(),self.dt_target.text(),self.dt_direction.currentText())
            self.dt_out.setPlainText(json.dumps(m.snapshot(),indent=2,default=str))
        except Exception as e: QMessageBox.warning(self,"Digital Twin",explain_error(e))
    def dt_snapshot(self):
        try: self.dt_out.setPlainText(json.dumps(self._dt_get().snapshot(),indent=2,default=str))
        except Exception as e: QMessageBox.warning(self,"Digital Twin",explain_error(e))
    def dt_export(self):
        try:
            p=QFileDialog.getSaveFileName(self,"Export Digital Twin","biointel_digital_twin.json","JSON (*.json)")[0]
            if p: self.dt_out.setPlainText("Exported: "+self._dt_get().export_json(p))
        except Exception as e: QMessageBox.warning(self,"Digital Twin",explain_error(e))

    def _advanced_engines(self):
        w=QWidget(); l=QVBoxLayout(w); note=QLabel("These are transparent analysis helpers. Provide appropriately normalized, versioned inputs; candidate scores are not functional validation."); note.setWordWrap(True); note.setObjectName("hint"); l.addWidget(note)
        self.adv_mode=QComboBox(); self.adv_mode.addItems(["Cell-cell communication","Spatial neighbourhoods","SpCas9 guide-site scan","Flux balance analysis"]); l.addWidget(self.adv_mode)
        self.adv_input=QPlainTextEdit(); self.adv_input.setPlaceholderText('JSON input. Examples are documented in docs/ADVANCED_ENGINES_v1.7.0.md'); l.addWidget(self.adv_input,1)
        b=QPushButton("Run selected engine"); b.setObjectName("primary"); b.clicked.connect(self.run_advanced_engine); l.addWidget(b)
        self.adv_out=self._output(); l.addWidget(self.adv_out,1); return w
    def run_advanced_engine(self):
        try:
            d=json.loads(self.adv_input.toPlainText()); mode=self.adv_mode.currentText()
            if mode=="Cell-cell communication": r=score_cell_communication(d["expression"],d["interactions"],d["source_cell"],d["target_cell"])
            elif mode=="Spatial neighbourhoods": r=spatial_neighborhoods(d["cells"],float(d["radius"]))
            elif mode=="SpCas9 guide-site scan": r=enumerate_spcas9_sites(d["sequence"],int(d.get("guide_length",20)))
            else: r=run_fba(d["stoichiometry"],d["bounds"],d["objective"])
            self.adv_out.setPlainText(json.dumps(r,indent=2,default=str))
        except Exception as e: QMessageBox.warning(self,"Advanced engines",explain_error(e))

    def _data_packs(self):
        """One place that decides what lives on disk and what stays online.

        The rule is not size, it is round trips: a single lookup belongs
        online, a loop over every gene belongs on disk. Each source in the
        catalogue carries which of the two it is and why.
        """
        w=QWidget(); l=QVBoxLayout(w)
        intro=QLabel("Three profiles, each one a superset of the last, so upgrading a disk "
                     "means downloading the difference rather than starting again. "
                     "Nothing is fetched until you ask for it, and the real size is read "
                     "from the server before anything is written.")
        intro.setWordWrap(True); intro.setObjectName("hint"); l.addWidget(intro)

        box=QGroupBox("Where it goes"); f=QFormLayout(box)
        # The installer asked which disk the data should go on and recorded
        # the answer. Opening this page on a different folder would make it
        # look as though nothing had been downloaded.
        from .install_data import remembered
        recorded = remembered()
        self.pack_root=QLineEdit(recorded.get("folder")
                                 or str(Path.home()/"BIOINTELLIGENCE"/"data"))
        # The folder this machine remembers, or this machine's own home. Not
        # a layout value, so it is not written into the exported .ui file.
        self.pack_root.setProperty(ui_blueprint.RUNTIME_TEXT, True)
        row=QHBoxLayout(); row.addWidget(self.pack_root,1)
        pick=QPushButton("Choose disk or folder...")
        pick.clicked.connect(self.pack_pick_folder); row.addWidget(pick)
        holder=QWidget(); holder.setLayout(row)
        f.addRow("Data folder",holder)
        self.pack_profile=QComboBox()
        for key in catalogue.PROFILE_ORDER:
            summary=catalogue.profile_summary(key)
            self.pack_profile.addItem(
                f"{summary['label']} — about {summary['size_total_gb']:.0f} GB, "
                f"{summary['downloads']} files", key)
        chosen = recorded.get("profile")
        if chosen in catalogue.PROFILE_ORDER:
            self.pack_profile.setCurrentIndex(
                catalogue.PROFILE_ORDER.index(chosen))
        else:
            self.pack_profile.setCurrentIndex(1)
        if recorded.get("edition"):
            note = QLabel(
                f"Installed as the {recorded['edition']} edition, with the "
                f"data on {recorded.get('folder', 'the folder above')}. "
                "Choosing a larger profile here downloads the difference; "
                "nothing already present is fetched twice.")
            note.setObjectName("hint")
            note.setWordWrap(True)
            # This names the edition and folder recorded on *this* machine, so
            # it must not be frozen into the exported .ui file and shipped as
            # if it were everyone's.
            note.setProperty(ui_blueprint.RUNTIME_TEXT, True)
            l.addWidget(note)
        self.pack_profile.currentIndexChanged.connect(self.pack_describe)
        f.addRow("Profile",self.pack_profile)
        self.pack_replace=QCheckBox("Replace files that are already there "
                                    "(otherwise they are skipped)")
        f.addRow("",self.pack_replace)
        self.pack_disk=QLabel("Choose a folder to see the free space.")
        self.pack_disk.setWordWrap(True)
        # Free space measured on whichever machine this is running on.
        self.pack_disk.setProperty(ui_blueprint.RUNTIME_TEXT, True)
        f.addRow("This disk",self.pack_disk)
        l.addWidget(box)

        row=QHBoxLayout()
        for label,slot in (("What is in this profile?",self.pack_describe),
                           ("Plan the download",self.pack_plan),
                           ("Check for updates",self.pack_updates),
                           ("Bulk archives (not in any profile)",self.pack_bulk),
                           ("Cache: what it holds",self.pack_cache),
                           ("Storage in use",self.pack_usage),
                           ("Install from a manifest...",self.pack_install)):
            b=QPushButton(label); b.clicked.connect(slot); row.addWidget(b)
        row.addStretch(1); l.addLayout(row)

        go=QHBoxLayout()
        self.pack_go=QPushButton("Download this profile now")
        self.pack_go.setObjectName("primary")
        self.pack_go.clicked.connect(self.pack_download)
        go.addWidget(self.pack_go)
        self.pack_stop=QPushButton("Stop")
        self.pack_stop.setEnabled(False)
        self.pack_stop.clicked.connect(self.pack_request_stop)
        go.addWidget(self.pack_stop)
        self.pack_bar=QProgressBar(); self.pack_bar.setRange(0,100)
        self.pack_bar.setFormat("%p%  %v")
        go.addWidget(self.pack_bar,1)
        l.addLayout(go)
        self.pack_now=QLabel("")
        self.pack_now.setObjectName("hint"); self.pack_now.setWordWrap(True)
        l.addWidget(self.pack_now)

        self.pack_out=self._output(); l.addWidget(self.pack_out,1)
        tip=QLabel("Sources marked live are queried each time and never stored. "
                   "Without an NCBI API key E-utilities allows three requests a "
                   "second, which is why anything that loops is a download "
                   "rather than a live query.")
        tip.setWordWrap(True); tip.setObjectName("hint"); l.addWidget(tip)
        self.pack_describe()
        return w

    def pack_pick_folder(self):
        folder=QFileDialog.getExistingDirectory(
            self,"Where should the reference data live?",self.pack_root.text())
        if folder:
            self.pack_root.setText(folder)
            self.pack_show_disk()

    def pack_show_disk(self):
        try:
            disk=catalogue.inspect_disk(self.pack_root.text())
            where = ("" if disk["measured_at_is_the_folder"] else
                     f" (measured at {disk['measured_at']} — the folder does "
                     f"not exist yet)")
            self.pack_disk.setText(
                f"{disk['free_gb']:.0f} GB free of {disk['total_gb']:.0f} GB"
                f"{where}. "
                + (f"{disk['already_installed']} source(s) already here, "
                   f"{disk['installed_gb']:.1f} GB."
                   if disk['already_installed'] else "Nothing installed here yet."))
        except Exception as exc:
            self.pack_disk.setText(explain_error(exc))

    def pack_describe(self):
        key=self.pack_profile.currentData() or "essential"
        payload=catalogue.profile_summary(key)
        payload["sources"]=[s.as_row() for s in catalogue.sources_for(key)]
        payload["ncbi_rate_limit"]=catalogue.rate_limit_note(False)
        self.pack_out.setPlainText(json.dumps(payload,indent=2,default=str))
        self.pack_show_disk()

    def pack_request_stop(self):
        self._pack_stop_flag = True
        self.pack_now.setText("Stopping after the current block; the part file "
                              "is kept so this resumes where it left off.")

    def pack_download(self):
        """Fetch the chosen profile. This is the part that writes to disk."""
        profile = self.pack_profile.currentData() or "essential"
        folder = self.pack_root.text()
        replace = self.pack_replace.isChecked()
        try:
            plan = catalogue.plan(profile, folder, replace=replace)
        except Exception as exc:
            QMessageBox.warning(self, "Data", explain_error(exc)); return
        if not plan["to_download"]:
            QMessageBox.information(
                self, "Data",
                "Everything in this profile is already in that folder. Tick "
                "replace if you want them fetched again."); return
        if not plan["fits"]:
            QMessageBox.warning(self, "Data", " ".join(plan["warnings"])); return
        size = plan["estimated_download_gb"]
        answer = QMessageBox.question(
            self, "Download",
            f"Fetch {len(plan['to_download'])} file(s), about {size:.1f} GB, "
            f"into {plan['folder']}?\n\nEstimated sizes; the real size is read "
            f"from each server. You can stop at any point and resume later.")
        if answer != QMessageBox.Yes:
            return

        self._pack_stop_flag = False
        self.pack_go.setEnabled(False); self.pack_stop.setEnabled(True)
        self.pack_bar.setValue(0)

        def on_progress(name, done, total, index, count):
            percent = int(100 * done / total) if total else 0
            self._pack_state = (name, index, count, done, total, percent)

        def work():
            return downloader.install(
                profile, folder, replace=replace, progress=on_progress,
                should_stop=lambda: self._pack_stop_flag)

        self._pack_timer = QTimer(self)
        self._pack_timer.timeout.connect(self._pack_tick)
        self._pack_timer.start(250)
        self.run_job(work, (), self._pack_done, "Downloading...")

    def _pack_tick(self):
        state = getattr(self, "_pack_state", None)
        if not state:
            return
        name, index, count, done, total, percent = state
        self.pack_bar.setValue(percent)
        self.pack_bar.setFormat(f"%p%  {done / 1e6:.0f} MB")
        self.pack_now.setText(
            f"{index} of {count}: {name} — {done / 1e6:.1f} MB"
            + (f" of {total / 1e6:.1f} MB" if total else ""))

    def _pack_done(self, result):
        if getattr(self, "_pack_timer", None):
            self._pack_timer.stop()
        self.pack_go.setEnabled(True); self.pack_stop.setEnabled(False)
        self.pack_bar.setValue(100 if not result.get("stopped") else
                               self.pack_bar.value())
        self.pack_out.setPlainText(json.dumps(result, indent=2, default=str))
        # Record what was chosen here too, so the next start opens on it --
        # the installer is not the only way the folder gets set.
        if not result.get("stopped"):
            try:
                from .install_data import remember
                remember(self.pack_root.text(),
                         self.pack_profile.currentData() or "essential")
            except Exception:
                pass                    # a note on disk is not worth an error
        self.pack_now.setText(
            f"{result['installed_count']} installed, "
            f"{result['failed_count']} failed, "
            f"{result['skipped_count']} already there."
            + (" Stopped early." if result.get("stopped") else ""))
        self.pack_show_disk()

    def pack_bulk(self):
        """The complete archives, and what to use instead of each."""
        self.pack_out.setPlainText(
            json.dumps(catalogue.bulk_archives(),indent=2,default=str))

    def pack_cache(self):
        """What the fetched-on-demand files add up to, and what would go."""
        try:
            self.pack_out.setPlainText(json.dumps(
                catalogue.cache_status(self.pack_root.text()),
                indent=2,default=str))
        except Exception as exc:
            QMessageBox.warning(self,"Data",explain_error(exc))

    def pack_plan(self):
        try:
            result=catalogue.plan(self.pack_profile.currentData() or "essential",
                                  self.pack_root.text(),
                                  replace=self.pack_replace.isChecked())
            self.pack_out.setPlainText(json.dumps(result,indent=2,default=str))
            self.pack_show_disk()
        except Exception as exc:
            QMessageBox.warning(self,"Data",explain_error(exc))

    def pack_updates(self):
        folder=self.pack_root.text()
        def work():
            return catalogue.check_updates(folder)
        self.run_job(work,(),lambda r:self.pack_out.setPlainText(
            json.dumps(r,indent=2,default=str)),"Asking each server...")

    def _pack_manager(self): return DataPackManager(self.pack_root.text(),self.pack_budget.value())
    def pack_usage(self):
        try: self.pack_out.setPlainText(json.dumps(self._pack_manager().usage(),indent=2))
        except Exception as e: QMessageBox.warning(self,"Data packs",explain_error(e))
    def pack_install(self):
        try:
            mf=QFileDialog.getOpenFileName(self,"Select data-pack manifest","","JSON (*.json)")[0]
            if not mf:return
            packs=DataPackManager.load_manifest(mf)
            names=[f"{p['id']} · {p['version']} · {p.get('description','')}" for p in packs]
            selected,ok=QInputDialog.getItem(self,"Select data pack","Pack",names,0,False)
            if not ok:return
            pack=packs[names.index(selected)]; result=self._pack_manager().install(pack)
            self.pack_out.setPlainText(json.dumps(result,indent=2))
        except Exception as e: QMessageBox.warning(self,"Data packs",explain_error(e))

    def _open_module(self, name):
        if self.shell is not None and hasattr(self.shell, "_page_selected"):
            self.shell._page_selected("page:" + name)

    def _output(self):
        b=QTextBrowser(); b.setOpenExternalLinks(True); b.setMinimumHeight(220); return b

    def _universal(self):
        w=QWidget(); l=QVBoxLayout(w); box=QGroupBox("Ask a biological question or enter any entity"); f=QFormLayout(box)
        self.query=QLineEdit(); self.query.setPlaceholderText("e.g. LPS + RAW 264.7, TP53, antibody-antigen docking, Golgi-Cox")
        f.addRow("Keyword / question",self.query); l.addWidget(box)
        row=QHBoxLayout(); b=QPushButton("Analyse and route"); b.setObjectName("primary"); b.clicked.connect(self.run_search); row.addWidget(b)
        c=QPushButton("Clear"); c.clicked.connect(lambda:self.search_out.clear()); row.addWidget(c); row.addStretch(1); l.addLayout(row)
        self.search_out=self._output(); l.addWidget(self.search_out,1)
        return w

    def run_search(self):
        q=self.query.text().strip()
        if not q: return
        try:
            route=orchestrate_query(q); result=search_workspace(q)
            self.search_out.setPlainText(json.dumps({"orchestration":route,"universal_search":result},indent=2,ensure_ascii=False,default=str))
        except Exception as e: QMessageBox.warning(self,"Research search",explain_error(e))

    def _cross_dataset_explorer(self):
        """Unified live search across independent public biological repositories."""
        w=QWidget(); l=QVBoxLayout(w)
        intro=QLabel(
            "Search multiple biological repositories in one run. Each hit keeps its accession, "
            "source, evidence type and destination. Double-click a row to open the original record; "
            "select a row and use Open in module to continue analysis inside BIOINTELLIGENCE.")
        intro.setWordWrap(True); intro.setObjectName("hint"); l.addWidget(intro)
        box=QGroupBox("Cross-dataset query"); f=QFormLayout(box)
        self.dx_query=QLineEdit()
        self.dx_query.setPlaceholderText("e.g. TP53, hippocampal neuron, LPS macrophage, Alzheimer disease, confocal microscopy")
        self.dx_organism=QComboBox()
        self.dx_organism.addItems(["Not specified","Homo sapiens","Mus musculus","Rattus norvegicus","Danio rerio","Saccharomyces cerevisiae","Escherichia coli"])
        self.dx_scope=QComboBox()
        self.dx_scope.addItem("All connected sources","all")
        self.dx_scope.addItem("Datasets, sequencing and imaging","datasets")
        self.dx_scope.addItem("Single-cell atlases","single_cell")
        self.dx_scope.addItem("Genomics and proteins","molecular")
        self.dx_scope.addItem("Pathways and interaction networks","pathways")
        self.dx_scope.addItem("Literature","literature")
        self.dx_scope.addItem("Chemicals and disease associations","chemistry")
        self.dx_limit=QComboBox()
        self.dx_limit.addItems(["5","10","12","20","30"])
        self.dx_online=QCheckBox("Search live APIs (internet required)")
        self.dx_online.setChecked(True)
        f.addRow("Search term / biological question",self.dx_query)
        f.addRow("Organism context",self.dx_organism)
        f.addRow("Source group",self.dx_scope)
        f.addRow("Maximum results per source",self.dx_limit)
        f.addRow("",self.dx_online)
        l.addWidget(box)
        row=QHBoxLayout()
        self.dx_search=QPushButton("Search all selected databases"); self.dx_search.setObjectName("primary")
        self.dx_search.clicked.connect(self.run_cross_dataset_search); row.addWidget(self.dx_search)
        health=QPushButton("Show connector coverage")
        health.clicked.connect(lambda:self.dx_detail.setPlainText(json.dumps(source_health_report(),indent=2,ensure_ascii=False)))
        row.addWidget(health)
        self.dx_open_source=QPushButton("Open source record"); self.dx_open_source.clicked.connect(self.dx_open_selected)
        self.dx_open_source.setEnabled(False); row.addWidget(self.dx_open_source)
        self.dx_open_module=QPushButton("Open in BIOINTELLIGENCE module"); self.dx_open_module.clicked.connect(self.dx_route_selected)
        self.dx_open_module.setEnabled(False); row.addWidget(self.dx_open_module)
        self.dx_browse_files=QPushButton("Browse dataset files"); self.dx_browse_files.clicked.connect(self.dx_browse_selected); self.dx_browse_files.setEnabled(False); row.addWidget(self.dx_browse_files)
        self.dx_compare=QPushButton("Compare datasets"); self.dx_compare.clicked.connect(self.dx_compare_records); row.addWidget(self.dx_compare)
        self.dx_synth=QPushButton("Synthesize evidence"); self.dx_synth.clicked.connect(self.dx_synthesize_records); row.addWidget(self.dx_synth)
        l.addLayout(row)
        self.dx_status=QLabel("No search has been run."); self.dx_status.setObjectName("hint"); l.addWidget(self.dx_status)
        self.dx_table=QTableWidget(0,5)
        self.dx_table.setHorizontalHeaderLabels(["Database","Data type","Result","Accession","Evidence"])
        self.dx_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.dx_table.setSelectionMode(QTableWidget.SingleSelection)
        self.dx_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.dx_table.setAlternatingRowColors(True)
        self.dx_table.horizontalHeader().setSectionResizeMode(0,QHeaderView.ResizeToContents)
        self.dx_table.horizontalHeader().setSectionResizeMode(1,QHeaderView.ResizeToContents)
        self.dx_table.horizontalHeader().setSectionResizeMode(2,QHeaderView.Stretch)
        self.dx_table.horizontalHeader().setSectionResizeMode(3,QHeaderView.ResizeToContents)
        self.dx_table.horizontalHeader().setSectionResizeMode(4,QHeaderView.ResizeToContents)
        self.dx_table.itemSelectionChanged.connect(self.dx_show_selected)
        self.dx_table.cellDoubleClicked.connect(lambda r,c:self.dx_open_selected())
        l.addWidget(self.dx_table,3)
        file_head=QLabel("Dataset files (select a concrete file to import)"); file_head.setObjectName("h2"); l.addWidget(file_head)
        self.dx_file_table=QTableWidget(0,5)
        self.dx_file_table.setHorizontalHeaderLabels(["File","Format","Size (bytes)","Source","Download"])
        self.dx_file_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.dx_file_table.setSelectionMode(QTableWidget.SingleSelection)
        self.dx_file_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.dx_file_table.horizontalHeader().setSectionResizeMode(0,QHeaderView.Stretch)
        for c in (1,2,3,4): self.dx_file_table.horizontalHeader().setSectionResizeMode(c,QHeaderView.ResizeToContents)
        l.addWidget(self.dx_file_table,1)
        file_actions=QHBoxLayout()
        self.dx_import_file=QPushButton("Import selected file to project folder"); self.dx_import_file.clicked.connect(self.dx_import_selected_file); self.dx_import_file.setEnabled(False); file_actions.addWidget(self.dx_import_file)
        self.dx_clear_files=QPushButton("Clear file list"); self.dx_clear_files.clicked.connect(lambda:self.dx_file_table.setRowCount(0)); file_actions.addWidget(self.dx_clear_files); file_actions.addStretch(1)
        l.addLayout(file_actions)
        self.dx_detail=QTextBrowser(); self.dx_detail.setMinimumHeight(145)
        self.dx_detail.setPlaceholderText("Select a result to inspect its metadata, provenance and suggested next step.")
        l.addWidget(self.dx_detail,2)
        self._dx_records=[]; self._dx_files=[]; self._dx_file_manifest={}
        return w

    def run_cross_dataset_search(self):
        query=self.dx_query.text().strip()
        if not query: return
        scope=self.dx_scope.currentData()
        groups={
            "all":["datasets","single_cell","imaging","literature","genomics","proteins","pathways","networks","chemistry","disease"],
            "datasets":["datasets","imaging"],
            "single_cell":["single_cell"],
            "molecular":["genomics","proteins"],
            "pathways":["pathways","networks"],
            "literature":["literature"],
            "chemistry":["chemistry","disease"],
        }
        organism=self.dx_organism.currentText()
        if organism=="Not specified": organism=None
        categories=groups.get(scope,groups["all"])
        limit=int(self.dx_limit.currentText())
        online=self.dx_online.isChecked()
        cache=self._cache_path("biointel_cross_dataset.sqlite")
        def work():
            return search_cross_datasets(query,organism=organism,categories=categories,
                limit_per_source=limit,online=online,cache_path=cache,include_portals=True)
        self.run_job(work,(),self._cross_dataset_done,"Searching independent biological databases...",buttons=(self.dx_search,))

    def _cross_dataset_done(self,result):
        self._dx_last_result=result
        self._dx_records=result.get("records",[])
        self.dx_table.setRowCount(0)
        for idx,record in enumerate(self._dx_records):
            row=self.dx_table.rowCount(); self.dx_table.insertRow(row)
            vals=[record.get("source_database",""),record.get("record_type",""),
                  record.get("title",""),record.get("source_record_id",""),
                  record.get("evidence_type","")]
            for col,value in enumerate(vals):
                item=QTableWidgetItem(str(value))
                item.setData(Qt.UserRole,idx)
                self.dx_table.setItem(row,col,item)
        summary=result.get("summary",{})
        self.dx_status.setText(
            f"{summary.get('total_records',0)} records · {summary.get('live_records',0)} live metadata hits · "
            f"{summary.get('portal_links',0)} repository entry points · "
            f"{len(result.get('source_status',{}))} APIs checked")
        if not self._dx_records:
            self.dx_detail.setPlainText(json.dumps(result.get("source_status",{}),indent=2,ensure_ascii=False))
        else:
            self.dx_table.selectRow(0)
        self.dx_source_status=result.get("source_status",{})

    def _dx_selected_record(self):
        row=self.dx_table.currentRow()
        if row<0 or row>=len(self._dx_records): return None
        item=self.dx_table.item(row,0)
        idx=item.data(Qt.UserRole) if item else row
        return self._dx_records[idx] if isinstance(idx,int) and 0<=idx<len(self._dx_records) else None

    def dx_show_selected(self):
        record=self._dx_selected_record()
        enabled=record is not None
        self.dx_open_source.setEnabled(enabled and bool(record.get("url")))
        self.dx_open_module.setEnabled(enabled and bool(record.get("module_route")))
        self.dx_browse_files.setEnabled(enabled and record.get("record_type")!="repository_portal")
        if not record: return
        detail={
            "database":record.get("source_database"),
            "accession":record.get("source_record_id"),
            "title":record.get("title"),
            "summary":record.get("summary"),
            "record_type":record.get("record_type"),
            "modality":record.get("modality"),
            "organism":record.get("organism"),
            "evidence_type":record.get("evidence_type"),
            "source_url":record.get("url"),
            "download_url":record.get("download_url") or "Not supplied by metadata search; open source record to inspect files and terms.",
            "suggested_module":record.get("module_route"),
            "source_data":record.get("data",{}),
            "important":"A metadata hit is not a local download or proof that the dataset contains every requested measurement."
        }
        self.dx_detail.setPlainText(json.dumps(detail,indent=2,ensure_ascii=False,default=str))

    def dx_open_selected(self):
        record=self._dx_selected_record()
        if record and record.get("url"):
            webbrowser.open(record["url"])

    def dx_route_selected(self):
        record=self._dx_selected_record()
        if not record: return
        route=record.get("module_route") or "Research Hub"
        self._open_module(route)

    def dx_browse_selected(self):
        record=self._dx_selected_record()
        if not record: return
        self.dx_file_table.setRowCount(0); self._dx_files=[]; self._dx_file_manifest={}
        def work(): return list_dataset_files(record)
        self.run_job(work,(),self._dx_files_done,"Inspecting repository file manifest...",buttons=(self.dx_browse_files,))

    def _dx_files_done(self,manifest):
        self._dx_file_manifest=manifest or {}; self._dx_files=manifest.get("files",[])
        self.dx_file_table.setRowCount(0)
        for idx,f in enumerate(self._dx_files):
            row=self.dx_file_table.rowCount(); self.dx_file_table.insertRow(row)
            vals=[f.get("name"),f.get("file_type"),f.get("size_bytes") or "unknown",f.get("source"),"Available" if f.get("url") else "Portal only"]
            for col,value in enumerate(vals):
                item=QTableWidgetItem(str(value)); item.setData(Qt.UserRole,idx); self.dx_file_table.setItem(row,col,item)
        self.dx_import_file.setEnabled(bool(self._dx_files))
        self.dx_detail.setPlainText(json.dumps({k:v for k,v in manifest.items() if k!="files"}|{"files":self._dx_files},indent=2,ensure_ascii=False,default=str))
        if manifest.get("notes"):
            self.dx_status.setText("File browser: "+" ".join(manifest["notes"]))
        else: self.dx_status.setText(f"File browser: {len(self._dx_files)} downloadable file(s) found.")

    def _dx_selected_file(self):
        row=self.dx_file_table.currentRow()
        if row<0: return None
        item=self.dx_file_table.item(row,0)
        idx=item.data(Qt.UserRole) if item else row
        return self._dx_files[idx] if isinstance(idx,int) and 0<=idx<len(self._dx_files) else None

    def dx_import_selected_file(self):
        f=self._dx_selected_file()
        if not f: return
        folder=QFileDialog.getExistingDirectory(self,"Choose BIOINTELLIGENCE project data folder",str(Path.home()/"BIOINTELLIGENCE"/"projects"))
        if not folder: return
        self.dx_import_file.setEnabled(False)
        def work(): return download_dataset_file(f,folder)
        self.run_job(work,(),self._dx_import_done,"Downloading selected dataset file and verifying checksum...",buttons=(self.dx_import_file,))

    def _dx_import_done(self,result):
        self.dx_detail.setPlainText(json.dumps(result,indent=2,ensure_ascii=False))
        self.dx_status.setText(f"Imported {Path(result['path']).name} · {result['size_bytes']:,} bytes · SHA256 verified/computed")
        record=self._dx_selected_record() or {}
        ask=QMessageBox.question(self,"Dataset imported",f"File saved to:\n{result['path']}\n\nValidate its format and pass it to the suggested analysis module?",QMessageBox.Yes|QMessageBox.No)
        if ask==QMessageBox.Yes and self.shell is not None:
            try:
                handoff=ingest_file(self.shell,result["path"],metadata={
                    "source_database":record.get("source_database"),
                    "source_record_id":record.get("source_record_id"),
                    "source_url":record.get("url"),
                    "title":record.get("title")})
                self.dx_detail.setPlainText(json.dumps({"download":result,"ingestion":handoff},indent=2,ensure_ascii=False,default=str))
                warnings="\n".join(handoff.get("warnings",[]))
                QMessageBox.information(self,"Dataset handoff",f"Format: {handoff['format']}\nModule: {handoff['module_route']}\nHandoff: {handoff['handoff']}\n\n{warnings or 'File passed to the module loader.'}")
            except Exception as exc:
                QMessageBox.warning(self,"Dataset handoff",f"The file was downloaded, but automatic module loading failed:\n{exc}\n\nThe imported file remains available at:\n{result['path']}")

    def dx_compare_records(self):
        if not self._dx_records:
            QMessageBox.information(self,"Dataset comparison","Run a cross-dataset search first."); return
        result=compare_dataset_records(self._dx_records,self.dx_query.text().strip(),getattr(self,"dx_source_status",{}))
        self.dx_detail.setPlainText(json.dumps(result,indent=2,ensure_ascii=False,default=str))
        self.dx_status.setText(f"Comparison: {result['dataset_record_count']} dataset records across {result['source_count']} sources. Metadata-level only.")

    def dx_synthesize_records(self):
        if not self._dx_records:
            QMessageBox.information(self,"Evidence synthesis","Run a cross-dataset search first."); return
        result=synthesize_dataset_evidence(self._dx_records,self.dx_query.text().strip(),getattr(self,"dx_source_status",{}))
        self.dx_detail.setPlainText(json.dumps(result,indent=2,ensure_ascii=False,default=str))
        self.dx_status.setText("Evidence synthesis complete. Confidence is not scored unless structured claims support a transparent heuristic review.")

    def _knowledge(self):
        w=QWidget(); l=QVBoxLayout(w); box=QGroupBox("Local evidence knowledge graph (SQLite)"); f=QFormLayout(box)
        self.kg_db=QLineEdit(str(Path.home()/"BIOINTELLIGENCE"/"knowledge_graph.sqlite")); f.addRow("Database",self.kg_db)
        self.kg_id=QLineEdit(); self.kg_id.setPlaceholderText("e.g. NCBIGene:7097")
        self.kg_kind=QComboBox(); self.kg_kind.addItems(["gene","protein","cell","pathway","chemical","disease","technique","antibody","other"])
        self.kg_label=QLineEdit(); self.kg_org=QLineEdit(); self.kg_context=QLineEdit()
        f.addRow("Entity ID",self.kg_id); f.addRow("Type",self.kg_kind); f.addRow("Label",self.kg_label); f.addRow("Organism",self.kg_org); f.addRow("Context",self.kg_context); l.addWidget(box)
        row=QHBoxLayout(); a=QPushButton("Save entity"); a.clicked.connect(self.save_entity); row.addWidget(a)
        self.kg_query=QLineEdit(); self.kg_query.setPlaceholderText("Entity ID to explore") ; row.addWidget(self.kg_query)
        b=QPushButton("Explore neighbourhood"); b.clicked.connect(self.query_graph); row.addWidget(b); l.addLayout(row)
        self.kg_out=self._output(); l.addWidget(self.kg_out,1); return w

    def save_entity(self):
        try:
            g=LocalKnowledgeGraph(self.kg_db.text()); eid=g.add_entity(self.kg_id.text().strip(),self.kg_kind.currentText(),self.kg_label.text().strip(),self.kg_org.text().strip() or None,self.kg_context.text().strip() or None)
            self.kg_out.setPlainText(f"Saved entity: {eid}\nDatabase: {self.kg_db.text()}")
        except Exception as e: QMessageBox.warning(self,"Knowledge graph",explain_error(e))
    def query_graph(self):
        try:
            g=LocalKnowledgeGraph(self.kg_db.text()); self.kg_out.setPlainText(json.dumps(g.neighborhood(self.kg_query.text().strip(),2),indent=2,default=str))
        except Exception as e: QMessageBox.warning(self,"Knowledge graph",explain_error(e))

    def _antibody(self):
        w=QWidget(); l=QVBoxLayout(w); box=QGroupBox("Antibody / antigen sequence analysis"); f=QFormLayout(box)
        self.ab_heavy=QPlainTextEdit(); self.ab_heavy.setPlaceholderText("Paste heavy-chain amino-acid sequence"); self.ab_heavy.setMaximumHeight(90)
        self.ab_light=QPlainTextEdit(); self.ab_light.setPlaceholderText("Optional light-chain sequence"); self.ab_light.setMaximumHeight(70)
        self.ab_antigen=QPlainTextEdit(); self.ab_antigen.setPlaceholderText("Optional antigen sequence"); self.ab_antigen.setMaximumHeight(90)
        f.addRow("Heavy chain",self.ab_heavy); f.addRow("Light chain",self.ab_light); f.addRow("Antigen",self.ab_antigen); l.addWidget(box)
        row=QHBoxLayout(); b=QPushButton("Validate and prepare modelling report"); b.setObjectName("primary"); b.clicked.connect(self.run_antibody); row.addWidget(b); row.addStretch(1); l.addLayout(row)
        self.ab_out=self._output(); l.addWidget(self.ab_out,1); return w
    def run_antibody(self):
        try:
            r=analyse_antibody(self.ab_heavy.toPlainText(),self.ab_light.toPlainText() or None,self.ab_antigen.toPlainText() or None)
            self.ab_out.setPlainText(json.dumps(r,indent=2,default=str))
        except Exception as e: QMessageBox.warning(self,"Antibody analysis",explain_error(e))

    def _techniques(self):
        w=QWidget(); l=QVBoxLayout(w); row=QHBoxLayout(); self.tech_query=QLineEdit(); self.tech_query.setPlaceholderText("e.g. Golgi-Cox, ELISA, flow cytometry, confocal")
        b=QPushButton("Search technique catalogue"); b.clicked.connect(self.run_techniques); row.addWidget(self.tech_query,1); row.addWidget(b); l.addLayout(row)
        self.tech_out=self._output(); l.addWidget(self.tech_out,1); return w
    def run_techniques(self):
        try: self.tech_out.setPlainText(json.dumps(search_techniques(self.tech_query.text().strip()),indent=2,default=str))
        except Exception as e: QMessageBox.warning(self,"Technique search",explain_error(e))

    def _strain(self):
        """Chassis, parts, a compatibility check and biosynthetic routes.

        The compatibility check is the useful half: it catches the design
        errors that cost a week, such as a T7 construct in a cloning strain
        or ampicillin selection in a fermenter.
        """
        w=QWidget(); l=QVBoxLayout(w)
        intro=QLabel("Pick a host and the parts of a construct, and the rules say whether it can work. "
                     "Or name a product and see the published routes to it. Nothing here predicts a titre.")
        intro.setWordWrap(True); intro.setObjectName("hint"); l.addWidget(intro)

        box=QGroupBox("Construct check"); f=QFormLayout(box)
        self.se_chassis=QComboBox()
        for c in sorted(strain_engineering.CHASSIS.values(), key=lambda c: c.name):
            self.se_chassis.addItem(c.name, c.key)
        f.addRow("Host chassis", self.se_chassis)
        self.se_parts=QLineEdit("T7 promoter, pUC, KanR, His6 tag")
        self.se_parts.setToolTip("Comma separated. Anything not in the catalogue is reported, not guessed at.")
        f.addRow("Parts", self.se_parts)
        self.se_toxic=QCheckBox("The product is toxic to the host")
        f.addRow("", self.se_toxic)
        self.se_scale=QComboBox(); self.se_scale.addItems(["shake flask","bioreactor","fermenter"])
        f.addRow("Scale", self.se_scale)
        l.addWidget(box)
        row=QHBoxLayout()
        b=QPushButton("Check this construct"); b.clicked.connect(self.run_strain_check); row.addWidget(b)
        c=QPushButton("List parts for this host"); c.clicked.connect(self.run_strain_parts); row.addWidget(c)
        l.addLayout(row)

        box2=QGroupBox("Biosynthetic route"); f2=QFormLayout(box2)
        self.se_target=QLineEdit("n-butanol")
        self.se_target.setToolTip("A product name. Routes are published knowledge; unheld targets are refused, not invented.")
        f2.addRow("Target product", self.se_target)
        l.addWidget(box2)
        d=QPushButton("Find routes to this product"); d.clicked.connect(self.run_strain_route); l.addWidget(d)
        self.se_out=self._output(); l.addWidget(self.se_out,1); return w

    def run_strain_check(self):
        try:
            parts=[p.strip() for p in self.se_parts.text().split(",") if p.strip()]
            r=strain_engineering.check_design(
                self.se_chassis.currentData(), parts,
                product_is_toxic=self.se_toxic.isChecked(),
                scale=self.se_scale.currentText())
            self.se_out.setPlainText(json.dumps(r,indent=2,default=str))
        except Exception as e: QMessageBox.warning(self,"Strain engineering",explain_error(e))

    def run_strain_parts(self):
        try:
            host=strain_engineering.get_chassis(self.se_chassis.currentData())
            out={"chassis":host.as_row(),
                 "available_parts":{kind:[p.as_row() for p in
                                          strain_engineering.parts_of_kind(kind, host.kind)]
                                    for kind in ("promoter","origin","marker",
                                                 "terminator","tag","signal")}}
            self.se_out.setPlainText(json.dumps(out,indent=2,default=str))
        except Exception as e: QMessageBox.warning(self,"Strain engineering",explain_error(e))

    def run_strain_route(self):
        try:
            r=strain_engineering.design_pathway(self.se_target.text().strip(),
                                                self.se_chassis.currentData())
            self.se_out.setPlainText(json.dumps(r,indent=2,default=str))
        except Exception as e: QMessageBox.warning(self,"Strain engineering",explain_error(e))

    def _deep_research(self):
        """One query, every connector that answers, with provenance kept."""
        w=QWidget(); l=QVBoxLayout(w)
        intro=QLabel("Ask about any entity. Each source is queried separately and every record "
                     "keeps its database, record id, evidence type and licence, so a claim can be "
                     "traced back. Nothing is merged into an unattributed summary.")
        intro.setWordWrap(True); intro.setObjectName("hint"); l.addWidget(intro)
        box=QGroupBox("Query"); f=QFormLayout(box)
        self.dr_query=QLineEdit("TP53")
        self.dr_query.setPlaceholderText("gene, protein, pathway, disease, drug, dataset id or a question")
        self.dr_org=QLineEdit("Homo sapiens")
        self.dr_online=QCheckBox("Query the sources now (needs the internet)")
        self.dr_online.setChecked(True)
        f.addRow("Search",self.dr_query); f.addRow("Organism",self.dr_org)
        f.addRow("",self.dr_online); l.addWidget(box)
        row=QHBoxLayout()
        b=QPushButton("Run deep research"); b.setObjectName("primary")
        b.clicked.connect(self.run_deep_research); row.addWidget(b)
        c=QPushButton("What kind of input is this?")
        c.clicked.connect(self.run_classify); row.addWidget(c)
        d=QPushButton("Which sources are wired up?")
        d.clicked.connect(lambda: self.dr_out.setPlainText(json.dumps(
            {"connectors":sorted(CONNECTORS),
             "note":"A connector that is not listed is not queried. "
                    "Offline, only what has already been cached is returned, "
                    "and the report says so per source."},indent=2)))
        row.addWidget(d); row.addStretch(1); l.addLayout(row)
        self.dr_out=self._output(); l.addWidget(self.dr_out,1); return w

    def run_classify(self):
        try:
            self.dr_out.setPlainText(json.dumps(
                classify_input(self.dr_query.text().strip()),indent=2,default=str))
        except Exception as e: QMessageBox.warning(self,"Deep research",explain_error(e))

    def run_deep_research(self):
        query=self.dr_query.text().strip()
        org=self.dr_org.text().strip() or None
        online=self.dr_online.isChecked()
        cache=self._cache_path("biointel_research_cache.sqlite")
        def work():
            return run_research(query,organism=org,online=online,cache_path=cache)
        self.run_job(work,(),self._deep_done,"Querying the sources...")

    def _deep_done(self,result):
        self.dr_out.setPlainText(json.dumps(result,indent=2,default=str))

    def _gene_intelligence(self):
        """One gene in, the layers that are actually retrievable out."""
        w=QWidget(); l=QVBoxLayout(w)
        intro=QLabel("One gene symbol builds a map across Ensembl, Reactome, STRING, ClinVar and GEO. "
                     "Each layer reports its own status, so a layer that did not answer is shown as "
                     "unavailable rather than quietly left out.")
        intro.setWordWrap(True); intro.setObjectName("hint"); l.addWidget(intro)
        box=QGroupBox("Gene"); f=QFormLayout(box)
        self.gi_symbol=QLineEdit("TP53"); self.gi_org=QLineEdit("Homo sapiens")
        self.gi_degree=QSpinBox(); self.gi_degree.setRange(1,2); self.gi_degree.setValue(1)
        self.gi_limit=QSpinBox(); self.gi_limit.setRange(5,100); self.gi_limit.setValue(20)
        self.gi_online=QCheckBox("Query the sources now (needs the internet)")
        self.gi_online.setChecked(True)
        self.gi_variants=QCheckBox("Include ClinVar variants"); self.gi_variants.setChecked(True)
        self.gi_datasets=QCheckBox("Include GEO datasets"); self.gi_datasets.setChecked(True)
        f.addRow("Gene symbol",self.gi_symbol); f.addRow("Organism",self.gi_org)
        f.addRow("Network degree",self.gi_degree); f.addRow("Interaction limit",self.gi_limit)
        f.addRow("",self.gi_online); f.addRow("",self.gi_variants); f.addRow("",self.gi_datasets)
        l.addWidget(box)
        row=QHBoxLayout()
        b=QPushButton("Build the gene map"); b.setObjectName("primary")
        b.clicked.connect(self.run_gene_intelligence); row.addWidget(b)
        c=QPushButton("Send this gene to Pathways")
        c.clicked.connect(self._gene_to_pathways); row.addWidget(c)
        row.addStretch(1); l.addLayout(row)
        self.gi_out=self._output(); l.addWidget(self.gi_out,1); return w

    def _gene_to_pathways(self):
        gene=self.gi_symbol.text().strip()
        if gene and self.shell and hasattr(self.shell,"send_genes_to_pathway"):
            self.shell.send_genes_to_pathway([gene])

    def run_gene_intelligence(self):
        symbol=self.gi_symbol.text().strip()
        org=self.gi_org.text().strip() or "Homo sapiens"
        online=self.gi_online.isChecked()
        degree=self.gi_degree.value(); limit=self.gi_limit.value()
        variants=self.gi_variants.isChecked(); datasets=self.gi_datasets.isChecked()
        cache=self._cache_path("biointel_gene_cache.sqlite")
        def work():
            return build_gene_intelligence(symbol,organism=org,online=online,
                cache_path=cache,network_degree=degree,interaction_limit=limit,
                include_variants=variants,include_expression_datasets=datasets)
        self.run_job(work,(),lambda r:self.gi_out.setPlainText(
            json.dumps(r,indent=2,default=str)),"Building the gene map...")

    def _cache_path(self,filename):
        """Keep caches with the project when there is one, next to the app otherwise."""
        if self.shell and getattr(self.shell,"project",None):
            folder=getattr(self.shell.project,"folder",None) or os.getcwd()
            return os.path.join(folder,filename)
        return filename

    def _resources(self):
        w=QWidget(); l=QVBoxLayout(w); row=QHBoxLayout(); b=QPushButton("Scan CPU / RAM / GPU / tools"); b.clicked.connect(self.run_resources); row.addWidget(b)
        c=QPushButton("Check GROMACS readiness"); c.clicked.connect(lambda:self.show_resource(check_md_readiness("gromacs"))); row.addWidget(c)
        d=QPushButton("Check OpenMM readiness"); d.clicked.connect(lambda:self.show_resource(check_md_readiness("openmm"))); row.addWidget(d); l.addLayout(row)
        self.res_out=self._output(); l.addWidget(self.res_out,1); return w
    def run_resources(self): self.show_resource(resource_report())
    def show_resource(self,r): self.res_out.setPlainText(json.dumps(r,indent=2,default=str))
