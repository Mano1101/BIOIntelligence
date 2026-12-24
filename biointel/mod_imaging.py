"""MODULE 15 — Microscopy image analysis: segmentation, counting, colocalisation."""
from __future__ import annotations

import os
import csv

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QGroupBox,
    QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QSpinBox,
    QSplitter, QTableWidget, QTableWidgetItem, QTabWidget, QTextBrowser, QVBoxLayout, QWidget, QPlainTextEdit,
)

from . import core_data as cd
from . import core_image as ci
from . import core_batch_images as batch_images
from . import core_histology as ch
from . import core_dl_segmentation as dl
from . import core_microscopy_3d as m3d
from . import core_image_quality as iq
from . import core_neuron_3d as n3d
from . import core_atlas_registration as atlas3d
from . import core_neuro_results as neurores
from . import core_neuro_visualization as neuroviz
from . import core_neuro_report as neuroreport
from .widgets import JobMixin, Plot, explain_error, safe_name
from .ui_tabs import ScrollTabWidget, scrollable, ScrollSplitter


class ImagingPanel(QWidget, JobMixin):
    TITLE = "Imaging"

    def __init__(self, shell):
        super().__init__()
        self.shell = shell
        self.raw = None
        self.name = ""
        self.gray = None
        self.seg = None
        self.table = None
        self.second = None
        self._build()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        h = QLabel("Microscopy Image Analysis")
        h.setObjectName("h1")
        root.addWidget(h)
        sub = QLabel("Count and measure objects, quantify intensity and test colocalisation. "
                     "Classical segmentation (thresholding plus watershed) — runs offline, "
                     "no GPU needed.")
        sub.setObjectName("hint")
        sub.setWordWrap(True)
        root.addWidget(sub)
        split = ScrollSplitter(Qt.Horizontal)
        # The control column is taller than the window on a 1366x768 laptop,
        # and a splitter pane that is handed less height than it needs does not
        # stop at its children's minimum sizes -- it keeps squeezing until the
        # rows are drawn on top of each other. Scrolling it keeps every row at
        # its real height and adds a scrollbar instead.
        split.addWidget(scrollable(self._controls()))
        self.tabs = ScrollTabWidget()
        self.tabs.addTab(self._image_tab(), "Image && segmentation")
        self.tabs.addTab(self._objects_tab(), "Objects")
        self.tabs.addTab(self._coloc_tab(), "Colocalisation")
        self.tabs.addTab(self._histology_tab(), "Histology quantification")
        self.tabs.addTab(self._deep_tools_tab(), "Deep learning && external tools")
        self.tabs.addTab(self._volume_tab(), "3D Z-stack analysis")
        self.tabs.addTab(self._neuron_3d_tab(), "3D neuron && brain regions")
        self.tabs.addTab(self._atlas_tab(), "Atlas registration && mapping")
        self.tabs.addTab(self._neuro_results_tab(), "Neuroscience results")
        self.tabs.addTab(self._notes_tab(), "Method and limits")
        split.addWidget(self.tabs)
        split.setSizes([330, 980])
        split.setChildrenCollapsible(False)
        root.addWidget(split, 1)

    def _controls(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 8, 8, 0)
        r = QHBoxLayout()
        b = QPushButton("Open image...")
        b.clicked.connect(self.open_image)
        r.addWidget(b)
        b = QPushButton("Demo image")
        b.clicked.connect(self.load_demo)
        r.addWidget(b)
        b = QPushButton("Batch image inventory...")
        b.setToolTip("Create a metadata-preserving manifest for all microscopy images in a folder")
        b.clicked.connect(self.batch_image_inventory)
        r.addWidget(b)
        lay.addLayout(r)
        self.info = QLabel("No image loaded.")
        self.info.setObjectName("hint")
        self.info.setWordWrap(True)
        lay.addWidget(self.info)

        box = QGroupBox("Channel and scale")
        bl = QVBoxLayout(box)
        r = QHBoxLayout()
        r.addWidget(QLabel("Segment channel"))
        self.channel = QComboBox()
        self.channel.currentIndexChanged.connect(self._channel_changed)
        r.addWidget(self.channel, 1)
        bl.addLayout(r)
        r = QHBoxLayout()
        r.addWidget(QLabel("Second channel"))
        self.channel2 = QComboBox()
        r.addWidget(self.channel2, 1)
        bl.addLayout(r)
        r = QHBoxLayout()
        r.addWidget(QLabel("Pixel size"))
        self.pixel_size = QDoubleSpinBox()
        self.pixel_size.setRange(0.0001, 1000)
        self.pixel_size.setDecimals(4)
        self.pixel_size.setValue(1.0)
        r.addWidget(self.pixel_size)
        self.unit = QLineEdit("px")
        self.unit.setMaximumWidth(60)
        r.addWidget(self.unit)
        bl.addLayout(r)
        lay.addWidget(box)

        box = QGroupBox("Pre-processing")
        bl = QVBoxLayout(box)
        for label, attr, lo, hi, val, dec in (("Gaussian blur σ", "denoise", 0, 20, 1.5, 2),
                                              ("Background disk", "background", 0, 200, 0, 0)):
            r = QHBoxLayout()
            r.addWidget(QLabel(label))
            sp = QDoubleSpinBox() if dec else QSpinBox()
            sp.setRange(lo, hi)
            if dec:
                sp.setDecimals(dec)
                sp.setSingleStep(0.5)
            sp.setValue(val)
            setattr(self, attr, sp)
            r.addWidget(sp, 1)
            bl.addLayout(r)
        self.equalise = QCheckBox("Enhance contrast (CLAHE)")
        bl.addWidget(self.equalise)
        lay.addWidget(box)

        box = QGroupBox("Segmentation")
        bl = QVBoxLayout(box)
        r = QHBoxLayout()
        r.addWidget(QLabel("Threshold"))
        self.method = QComboBox()
        self.method.addItems(ci.THRESHOLD_METHODS)
        r.addWidget(self.method, 1)
        bl.addLayout(r)
        r = QHBoxLayout()
        r.addWidget(QLabel("Manual level"))
        self.manual = QDoubleSpinBox()
        self.manual.setRange(0, 1)
        self.manual.setDecimals(4)
        self.manual.setSingleStep(0.02)
        self.manual.setValue(0.3)
        r.addWidget(self.manual, 1)
        bl.addLayout(r)
        r = QHBoxLayout()
        r.addWidget(QLabel("Min object size (px)"))
        self.min_size = QSpinBox()
        self.min_size.setRange(0, 100000)
        self.min_size.setValue(60)
        r.addWidget(self.min_size, 1)
        bl.addLayout(r)
        self.split_touch = QCheckBox("Split touching objects (watershed)")
        self.split_touch.setChecked(True)
        bl.addWidget(self.split_touch)
        r = QHBoxLayout()
        r.addWidget(QLabel("Min distance between centres"))
        self.min_dist = QSpinBox()
        self.min_dist.setRange(1, 200)
        self.min_dist.setValue(12)
        r.addWidget(self.min_dist, 1)
        bl.addLayout(r)
        self.fill_holes = QCheckBox("Fill holes")
        self.fill_holes.setChecked(True)
        bl.addWidget(self.fill_holes)
        self.clear_edges = QCheckBox("Discard objects touching the edge")
        bl.addWidget(self.clear_edges)
        self.count_cells = QCheckBox(
            "Count cells, not objects (uses the second channel)")
        self.count_cells.setToolTip(
            "Segments the second channel as cell outlines and assigns each "
            "object to a cell, so a cell with two nuclei counts once and "
            "debris outside every cell counts as none.")
        bl.addWidget(self.count_cells)
        lay.addWidget(box)

        box = QGroupBox("Comparing images")
        bl = QVBoxLayout(box)
        note = QLabel(
            "An automatic threshold adapts to each image, so two conditions "
            "thresholded automatically were not measured the same way. Pick "
            "the set here and one threshold is chosen for all of them.")
        note.setObjectName("hint")
        note.setWordWrap(True)
        bl.addWidget(note)
        self.btn_fixed = QPushButton("Fix one threshold across images...")
        self.btn_fixed.clicked.connect(self.run_fixed_threshold)
        bl.addWidget(self.btn_fixed)
        self.batch_out = QPlainTextEdit()
        self.batch_out.setReadOnly(True)
        self.batch_out.setMinimumHeight(120)
        bl.addWidget(self.batch_out)
        lay.addWidget(box)

        self.btn_run = QPushButton("Segment and measure")
        self.btn_run.setObjectName("primary")
        self.btn_run.setMinimumHeight(36)
        self.btn_run.clicked.connect(self.run)
        lay.addWidget(self.btn_run)
        lay.addStretch(1)
        return w

    # ---------------------------------------------------------------- tabs
    def _image_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        self.view = Plot(height=4.6)
        lay.addWidget(self.view, 1)
        r = QHBoxLayout()
        r.addWidget(QLabel("Show"))
        self.display = QComboBox()
        self.display.addItems(["Original", "Pre-processed", "Mask", "Outlines", "Labels"])
        self.display.setCurrentText("Outlines")
        self.display.currentIndexChanged.connect(self._redraw)
        r.addWidget(self.display)
        b = QPushButton("Save view")
        b.clicked.connect(lambda: self._save_plot(self.view, "segmentation"))
        r.addWidget(b)
        r.addStretch(1)
        lay.addLayout(r)
        self.seg_info = QLabel("")
        self.seg_info.setObjectName("hint")
        self.seg_info.setWordWrap(True)
        lay.addWidget(self.seg_info)
        self.quality_note = QLabel("")
        self.quality_note.setWordWrap(True)
        self.quality_note.setTextFormat(Qt.RichText)
        self.quality_note.setStyleSheet(
            "background:#f3f6fa;border:1px solid #c9d6e4;padding:6px;"
            "border-radius:4px")
        lay.addWidget(self.quality_note)
        return w

    def _objects_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        self.obj_table = QTableWidget(0, 0)
        self.obj_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.obj_table.verticalHeader().hide()
        lay.addWidget(self.obj_table, 2)
        r = QHBoxLayout()
        r.addWidget(QLabel("Histogram of"))
        self.hist_col = QComboBox()
        self.hist_col.currentIndexChanged.connect(self._draw_hist)
        r.addWidget(self.hist_col, 1)
        b = QPushButton("Export objects (CSV)")
        b.clicked.connect(self.export_objects)
        r.addWidget(b)
        b = QPushButton("Save histogram")
        b.clicked.connect(lambda: self._save_plot(self.hist_plot, "objects"))
        r.addWidget(b)
        lay.addLayout(r)
        self.hist_plot = Plot(height=2.8)
        lay.addWidget(self.hist_plot, 1)
        self.obj_summary = QTextBrowser()
        self.obj_summary.setMaximumHeight(150)
        lay.addWidget(self.obj_summary)
        return w

    def _coloc_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        r = QHBoxLayout()
        r.addWidget(QLabel("Channel A"))
        self.coloc_a = QComboBox()
        r.addWidget(self.coloc_a)
        r.addWidget(QLabel("Channel B"))
        self.coloc_b = QComboBox()
        r.addWidget(self.coloc_b)
        self.coloc_mask = QCheckBox("Only inside segmented objects")
        self.coloc_mask.setChecked(True)
        r.addWidget(self.coloc_mask)
        self.coloc_shuffle = QCheckBox("Run block-shuffle control")
        self.coloc_shuffle.setChecked(True)
        r.addWidget(self.coloc_shuffle)
        self.btn_coloc = QPushButton("Measure colocalisation")
        self.btn_coloc.setObjectName("primary")
        self.btn_coloc.clicked.connect(self.run_coloc)
        r.addWidget(self.btn_coloc)
        r.addStretch(1)
        lay.addLayout(r)
        self.coloc_plot = Plot(height=3.4)
        lay.addWidget(self.coloc_plot, 2)
        self.coloc_out = QTextBrowser()
        lay.addWidget(self.coloc_out, 1)
        b = QPushButton("Save scatter")
        b.clicked.connect(lambda: self._save_plot(self.coloc_plot, "colocalisation"))
        lay.addWidget(b)
        return w

    def _histology_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        intro = QLabel("Quantify a selected channel using the current segmented ROI. "
                       "If no segmentation exists, the whole image is used. Review ROI and threshold visually.")
        intro.setWordWrap(True)
        intro.setObjectName("hint")
        lay.addWidget(intro)
        r = QHBoxLayout()
        r.addWidget(QLabel("Measurement channel"))
        self.hist_channel = QComboBox()
        r.addWidget(self.hist_channel, 1)
        r.addWidget(QLabel("Stain threshold"))
        self.hist_threshold = QComboBox()
        self.hist_threshold.addItems(["Otsu", "Li", "Yen"])
        r.addWidget(self.hist_threshold)
        self.hist_dark = QCheckBox("Positive stain is darker (e.g. chromogen/LFB)")
        self.hist_dark.setChecked(True)
        r.addWidget(self.hist_dark)
        lay.addLayout(r)
        r = QHBoxLayout()
        self.btn_fluor = QPushButton("Measure fluorescence")
        self.btn_fluor.clicked.connect(self.run_fluorescence_metrics)
        r.addWidget(self.btn_fluor)
        self.btn_stain = QPushButton("Measure stain-positive area")
        self.btn_stain.clicked.connect(self.run_stain_metrics)
        r.addWidget(self.btn_stain)
        self.btn_sholl = QPushButton("Sholl on current binary mask")
        self.btn_sholl.clicked.connect(self.run_sholl_metrics)
        r.addWidget(self.btn_sholl)
        lay.addLayout(r)
        r = QHBoxLayout()
        r.addWidget(QLabel("Soma centre Y"))
        self.sholl_y = QSpinBox(); self.sholl_y.setRange(0, 100000); self.sholl_y.setValue(256)
        r.addWidget(self.sholl_y)
        r.addWidget(QLabel("X"))
        self.sholl_x = QSpinBox(); self.sholl_x.setRange(0, 100000); self.sholl_x.setValue(256)
        r.addWidget(self.sholl_x)
        r.addWidget(QLabel("Radius step (px)"))
        self.sholl_step = QSpinBox(); self.sholl_step.setRange(1, 500); self.sholl_step.setValue(10)
        r.addWidget(self.sholl_step)
        lay.addLayout(r)
        self.histology_out = QTextBrowser()
        lay.addWidget(self.histology_out, 1)
        note = QLabel("Important: this is threshold/ROI quantification, not automatic GFAP or c-Fos "
                      "cell identity detection. Luxol Fast Blue area is a stain-intensity proxy, "
                      "not a validated myelin diagnosis. Sholl requires a manually checked neuronal trace.")
        note.setWordWrap(True); note.setObjectName("hint")
        lay.addWidget(note)
        return w

    def _deep_tools_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        intro = QLabel("Optional external segmentation and interoperability. Cellpose runs only when its CLI is installed. StarDist, QuPath and Fiji adapters generate scripts for your separately installed environments.")
        intro.setWordWrap(True); intro.setObjectName("hint")
        lay.addWidget(intro)
        self.dl_input = QLineEdit("")
        self.dl_output = QLineEdit("")
        for label, edit, choose_input in (("Input image folder", self.dl_input, True), ("Output folder", self.dl_output, False)):
            r = QHBoxLayout(); r.addWidget(QLabel(label)); r.addWidget(edit, 1)
            b = QPushButton("Browse...")
            b.clicked.connect(lambda checked=False, e=edit, inp=choose_input: self._choose_dl_folder(e, inp))
            r.addWidget(b); lay.addLayout(r)
        r = QHBoxLayout()
        r.addWidget(QLabel("Cellpose model")); self.dl_model = QComboBox()
        self.dl_model.setEditable(True); self.dl_model.addItems(["cyto3", "cyto", "nuclei", "tissue"])
        r.addWidget(self.dl_model, 1)
        r.addWidget(QLabel("Diameter (0 = auto)")); self.dl_diameter = QDoubleSpinBox()
        self.dl_diameter.setRange(0, 1000); self.dl_diameter.setValue(0); r.addWidget(self.dl_diameter)
        lay.addLayout(r)
        r = QHBoxLayout()
        b = QPushButton("Run Cellpose batch"); b.setObjectName("primary"); b.clicked.connect(self.run_cellpose_batch); r.addWidget(b)
        b = QPushButton("Detect OME channels..."); b.clicked.connect(self.detect_batch_channels); r.addWidget(b)
        b = QPushButton("Quantify label masks..."); b.clicked.connect(self.quantify_batch_labels); r.addWidget(b)
        b = QPushButton("Export StarDist script"); b.clicked.connect(self.export_stardist_script); r.addWidget(b)
        b = QPushButton("Export QuPath script"); b.clicked.connect(self.export_qupath_script); r.addWidget(b)
        b = QPushButton("Export Fiji macro"); b.clicked.connect(self.export_fiji_macro); r.addWidget(b)
        lay.addLayout(r)
        self.dl_status = QTextBrowser(); lay.addWidget(self.dl_status, 1)
        self._refresh_dl_tools()
        return w

    def detect_batch_channels(self):
        folder = QFileDialog.getExistingDirectory(self, "Select microscopy image folder")
        if not folder: return
        try:
            images = dl.list_images([folder])
            rows=[]
            for path in images:
                try: rows.append(batch_images.detect_image_channels(path))
                except Exception as exc: rows.append({"path":path,"error":str(exc)})
            import pandas as pd
            frame=pd.DataFrame(rows)
            output, _ = QFileDialog.getSaveFileName(self, "Save channel inventory", "channel_inventory.csv", "CSV (*.csv)")
            if not output: return
            frame.to_csv(output,index=False)
            self.dl_status.append(f"<p>Channel inventory saved: {len(frame)} images. OME channel names are reported only when present in metadata; channel identity is not inferred from colour.</p>")
            self.shell.saved(output,"microscopy channel inventory")
        except Exception as exc: QMessageBox.warning(self,"Channel detection",explain_error(exc))

    def quantify_batch_labels(self):
        folder = QFileDialog.getExistingDirectory(self, "Select Cellpose/StarDist label-mask folder")
        if not folder: return
        output, _ = QFileDialog.getSaveFileName(self, "Save object quantification", "batch_object_quantification.csv", "CSV (*.csv)")
        if not output: return
        try:
            frame=batch_images.quantify_label_images(folder,output)
            self.dl_status.append(f"<p>Label-mask quantification saved: {len(frame)} files. Reports instance count and pixel-area summaries per image.</p>")
            self.shell.saved(output,"batch segmentation object measurements")
        except Exception as exc: QMessageBox.warning(self,"Batch quantification",explain_error(exc))

    def _choose_dl_folder(self, edit, input_folder):
        path = QFileDialog.getExistingDirectory(self, "Select image folder" if input_folder else "Select output folder")
        if path: edit.setText(path)

    def _refresh_dl_tools(self):
        tools = dl.discover_tools()
        self.dl_status.setHtml("<h3>External tool availability</h3><pre>" + "\n".join(
            f"{name}: {path or 'not found on PATH'}" for name, path in tools.items()) +
            "</pre><p class='hint'>Tool availability is checked locally. Model downloads, GPU drivers and compatibility are managed by the user.</p>")

    def _dl_folders(self):
        src, dst = self.dl_input.text().strip(), self.dl_output.text().strip()
        if not src or not os.path.isdir(src): raise ValueError("Select a valid input image folder")
        if not dst: raise ValueError("Select an output folder")
        return src, dst

    def run_cellpose_batch(self):
        try:
            src, dst = self._dl_folders()
            cmd = dl.cellpose_command([src], dst, self.dl_model.currentText(), self.dl_diameter.value())
            if not dl.discover_tools().get("cellpose"):
                raise RuntimeError("Cellpose CLI was not found. Install Cellpose in the environment used to launch BIOINTELLIGENCE, then restart the application.")
            self.run_job(lambda: dl.run_command(cmd), (), self._cellpose_finished,
                         "Running Cellpose batch segmentation...", ())
        except Exception as e:
            QMessageBox.warning(self, "Cellpose", explain_error(e))

    def _cellpose_finished(self, result):
        self.dl_status.append("<h3>Cellpose run</h3><pre>" +
            f"Exit code: {result['returncode']}\nCommand: {' '.join(result['command'])}\n" +
            result['stdout'][-5000:] + "\n" + result['stderr'][-5000:] + "</pre>")
        if self.shell.project:
            self.shell.project.log_analysis("Imaging", "Cellpose batch segmentation", subject=self.dl_input.text(),
                params={"model": self.dl_model.currentText(), "diameter": self.dl_diameter.value()},
                result={"returncode": result["returncode"], "output_dir": self.dl_output.text()},
                provenance="External Cellpose CLI; command and output recorded in application session")
            self.shell.refresh_history()

    def export_stardist_script(self):
        try:
            src, dst = self._dl_folders()
            path = self.shell.ask_save("biointelligence_stardist_batch.py", "Python (*.py)")
            if path:
                dl.write_text(path, dl.stardist_batch_script(src, dst)); self.shell.saved(path, "StarDist script")
        except Exception as e: QMessageBox.warning(self, "StarDist", explain_error(e))

    def export_qupath_script(self):
        path = self.shell.ask_save("biointelligence_qupath_export.groovy", "Groovy (*.groovy)")
        if path:
            dl.write_text(path, dl.qupath_measurement_script()); self.shell.saved(path, "QuPath script")

    def export_fiji_macro(self):
        try:
            src, dst = self._dl_folders()
            path = self.shell.ask_save("biointelligence_fiji_batch.ijm", "ImageJ Macro (*.ijm)")
            if path:
                dl.write_text(path, dl.fiji_batch_macro(src, dst)); self.shell.saved(path, "Fiji macro")
        except Exception as e: QMessageBox.warning(self, "Fiji", explain_error(e))

    def _histology_roi(self):
        if self.gray is None:
            raise ValueError("Open an image first")
        if self.seg is not None:
            roi = np.asarray(self.seg["mask"], dtype=bool)
        else:
            roi = np.ones(self.gray.shape, dtype=bool)
        return roi

    def raw_channel(self):
        """The segment channel as it came off the detector.

        The saturation check has to look at the raw values: `to_gray` rescales
        to 0-1, which makes a clipped 16-bit image look like a well-exposed
        float one.
        """
        if self.raw is None:
            raise ValueError("Open an image first")
        arr = np.asarray(self.raw)
        if arr.ndim == 3 and ci.channel_count(self.raw) > 1:
            index = min(self.channel.currentIndex(), arr.shape[2] - 1)
            return arr[:, :, index]
        return arr if arr.ndim == 2 else arr[:, :, 0]

    @property
    def cell_labels(self):
        """Cell outlines from the second channel, when one is chosen.

        Without them an object count is a count of objects. With them the
        nuclei can be assigned to cells, which is what the user actually
        wanted to know.
        """
        if not getattr(self, "count_cells", None) or not self.count_cells.isChecked():
            return None
        if self.second is None:
            return None
        try:
            outlines = ci.segment(self.second, method="Otsu",
                                  min_size=max(self.min_size.value() * 2, 100),
                                  split=False, fill_holes=True)
            return outlines["labels"]
        except Exception:
            return None

    def _show_quality(self):
        """Put the two checks that decide trust next to the count."""
        quality = getattr(self, "quality", None)
        cells = getattr(self, "cells", None)
        if quality is None:
            self.quality_note.setText("")
            return
        colour = {"ok": "#1d6f42", "warn": "#9a6700", "refuse": "#b00020"}[
            quality["verdict"]]
        parts = [f"<p style='color:{colour};margin:0'><b>Exposure:</b> "
                 f"{quality['message']}</p>"]
        if cells:
            if cells["cells_counted"] is None:
                parts.append(
                    f"<p style='margin:4px 0 0 0'><b>Count:</b> "
                    f"{cells['what_this_number_is']} {cells['to_count_cells']}</p>")
            else:
                parts.append(
                    f"<p style='margin:4px 0 0 0'><b>Count:</b> "
                    f"{cells['objects_counted']} objects map to "
                    f"{cells['cells_counted']} cell(s). "
                    + " ".join(cells["notes"]) + "</p>")
        self.quality_note.setText("".join(parts))

    def run_fixed_threshold(self):
        """One threshold for a set of images, so a comparison is a comparison."""
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Images to compare (two or more)", "",
            "Images (*.tif *.tiff *.png *.jpg *.jpeg)")
        if len(paths) < 2:
            if paths:
                QMessageBox.information(
                    self, "Imaging",
                    "Choose at least two images. A fixed threshold is for "
                    "comparing them.")
            return

        def work():
            frames, names = [], []
            for path in paths:
                image = ci.load_image(path)
                frames.append(ci.to_gray(
                    image, self.channel.currentIndex()
                    if ci.channel_count(image) > 1 else None))
                names.append(os.path.basename(path))
            report = iq.fixed_threshold_for_batch(
                frames, method=self.method.currentText(), names=names)
            report["saturation"] = [
                iq.saturation_report(ci.load_image(p), os.path.basename(p))
                for p in paths]
            return report

        self.run_job(work, (), self._fixed_threshold_done,
                     "Reading the images...")

    def _fixed_threshold_done(self, report):
        import json
        self.batch_out.setPlainText(json.dumps(report, indent=2, default=str))
        if report["safe_to_fix"]:
            index = self.method.findText("Manual")
            if index >= 0:
                self.method.setCurrentIndex(index)
            self.manual.setValue(float(report["fixed_threshold"]))
            self.shell.set_status(
                f"Threshold fixed at {report['fixed_threshold']:.4f} — "
                f"segment every image in the set with this.")
        else:
            self.shell.set_status("The images disagree too much to share a "
                                  "threshold; read the advice.")

    def _histology_channel(self):
        if self.raw is None:
            raise ValueError("Open an image first")
        idx = self.hist_channel.currentIndex()
        return ci.to_gray(self.raw, idx if ci.channel_count(self.raw) > 1 else None)

    def run_fluorescence_metrics(self):
        try:
            roi = self._histology_roi()
            bg = ~roi
            if not bg.any():
                # With a full-field ROI, use border pixels as a transparent background estimate.
                bg = np.zeros(roi.shape, bool); bg[[0, -1], :] = True; bg[:, [0, -1]] = True
            result = ch.fluorescence_roi_metrics(self._histology_channel(), roi, bg,
                                                 self.pixel_size.value(), self.unit.text() or "px")
            self.histology_out.setHtml("<h3>Background-corrected fluorescence</h3><pre>" +
                                       "\n".join(f"{k}: {v}" for k, v in result.items()) + "</pre>")
            self._log_histology("Fluorescence ROI", result)
        except Exception as e:
            QMessageBox.warning(self, "Histology quantification", explain_error(e))

    def run_stain_metrics(self):
        try:
            result = ch.stain_area_metrics(self._histology_channel(), self._histology_roi(),
                    self.hist_threshold.currentText(), positive_bright=not self.hist_dark.isChecked(),
                    pixel_size=self.pixel_size.value(), unit=self.unit.text() or "px")
            self.histology_out.setHtml("<h3>Stain-positive area</h3><pre>" +
                                       "\n".join(f"{k}: {v}" for k, v in result.items()) + "</pre>")
            self._log_histology("Stain area", result)
        except Exception as e:
            QMessageBox.warning(self, "Histology quantification", explain_error(e))

    def run_sholl_metrics(self):
        try:
            if self.seg is None:
                raise ValueError("Run segmentation on a traced neuron image first")
            cy, cx = self.sholl_y.value(), self.sholl_x.value()
            max_r = int(np.hypot(*self.seg["mask"].shape))
            radii = range(self.sholl_step.value(), max_r, self.sholl_step.value())
            result = ch.sholl_intersections(self.seg["mask"], (cy, cx), radii,
                                            self.pixel_size.value())
            self.histology_out.setHtml("<h3>Sholl intersections</h3><pre>" +
                "\n".join(f"{p['radius']:.4g}: {p['intersections']}" for p in result['points']) +
                "</pre><p>" + result["method"] + "</p>")
            self._log_histology("Sholl analysis", {"n_radii": len(result["points"]),
                                                       "center_y": cy, "center_x": cx})
        except Exception as e:
            QMessageBox.warning(self, "Histology quantification", explain_error(e))

    def _log_histology(self, title, result):
        if self.shell.project:
            self.shell.project.log_analysis("Imaging", f"{title}: {self.name}", subject=self.name,
                params={"pixel_size": self.pixel_size.value(), "unit": self.unit.text()},
                result=result, provenance="BIOINTELLIGENCE histology ROI quantification v0.40.0")
            self.shell.refresh_history()

    def _notes_tab(self):
        t = QTextBrowser()
        t.setHtml(_NOTES)
        return t

    # ------------------------------------------------------------- loading
    def open_image(self, path=None):
        if not isinstance(path, (str, list, tuple)):
            path, _ = QFileDialog.getOpenFileName(
                self, "Open image", "",
                "Images (*.tif *.tiff *.png *.jpg *.jpeg *.bmp);;All files (*)")
        else:
            path = path
        if not path:
            return
        try:
            img = ci.load_image(path)
        except Exception as e:
            QMessageBox.warning(self, "BIOINTELLIGENCE", f"Could not read the image:\n{e}")
            return
        self._set_image(img, os.path.basename(path))

    def batch_image_inventory(self):
        folder = QFileDialog.getExistingDirectory(self, "Select microscopy image folder", "")
        if not folder:
            return
        metadata, _ = QFileDialog.getOpenFileName(self, "Optional sample/slide metadata CSV (Cancel to skip)", "", "CSV (*.csv)")
        output, _ = QFileDialog.getSaveFileName(self, "Save batch image manifest", "image_manifest.csv", "CSV (*.csv)")
        if not output:
            return
        try:
            frame = batch_images.build_image_manifest(folder, recursive=True,
                metadata_csv=metadata or None, output_csv=output)
            self.info.setText(f"Batch inventory created: {len(frame):,} image(s). Metadata and file provenance preserved in {output}")
            self.shell.saved(output, "batch microscopy image manifest")
            QMessageBox.information(self, "Batch image inventory",
                f"Indexed {len(frame):,} images. No image pixels were modified and no segmentation was run.\n\nManifest: {output}")
        except Exception as exc:
            QMessageBox.warning(self, "Batch image inventory", explain_error(exc))

    def load_demo(self):
        nuc, mark, n_cells, n_pos = ci.demo_image(seed=1, n_cells=40)
        img = np.dstack([nuc, mark, np.zeros_like(nuc)])
        self._set_image(img, "demo_nuclei_marker.tif")
        self.pixel_size.setValue(0.325)
        self.unit.setText("um")
        self.shell.set_status(f"Demo image: {n_cells} nuclei placed, {n_pos} marker-positive — "
                              "press 'Segment and measure' to see whether it finds them")

    def _set_image(self, img, name):
        self.raw, self.name = np.asarray(img), name
        n = ci.channel_count(self.raw)
        chans = [f"Channel {i + 1}" for i in range(n)] if n > 1 else ["Grayscale"]
        if n == 3:
            chans = ["Channel 1 (R)", "Channel 2 (G)", "Channel 3 (B)"]
        for combo, default in ((self.channel, 0), (self.channel2, min(1, n - 1)),
                               (self.coloc_a, 0), (self.coloc_b, min(1, n - 1)),
                               (self.hist_channel, 0)):
            combo.blockSignals(True)
            combo.clear()
            combo.addItems(chans)
            combo.setCurrentIndex(default)
            combo.blockSignals(False)
        inf = ci.image_info(self.raw)
        self.info.setText(f"<b>{name}</b><br>{inf['shape'][1]} × {inf['shape'][0]} px, "
                          f"{inf['channels']} channel(s), {inf['dtype']}<br>"
                          f"intensity {inf['min']:.4g} – {inf['max']:.4g}")
        self._channel_changed()
        self.seg = self.table = None
        self._redraw()

    def _channel_changed(self):
        if self.raw is None:
            return
        n = ci.channel_count(self.raw)
        self.gray = ci.to_gray(self.raw, self.channel.currentIndex() if n > 1 else None)
        self.second = (ci.to_gray(self.raw, self.channel2.currentIndex()) if n > 1 else None)
        self._redraw()

    # ---------------------------------------------------------------- run
    def run(self):
        if self.gray is None:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Open an image first.")
            return
        self.run_job(self._segment_job, (), self._segmented,
                     "Segmenting...", (self.btn_run,))

    def _segment_job(self):
        pre = ci.preprocess(self.gray, self.denoise.value(), int(self.background.value()),
                            self.equalise.isChecked())
        seg = ci.segment(pre, self.method.currentText(), self.manual.value(),
                         self.min_size.value(), self.split_touch.isChecked(),
                         self.min_dist.value(), self.fill_holes.isChecked(),
                         self.clear_edges.isChecked())
        extra = {}
        if self.second is not None:
            extra["channel2"] = self.second
        table = ci.measure_objects(seg["labels"], self.gray, self.pixel_size.value(),
                                   self.unit.text() or "px", extra)
        # Intensity numbers are only worth anything if the image is not
        # clipped, so the check runs every time rather than on request.
        quality = iq.saturation_report(self.raw_channel(), "the segment channel")
        cells = iq.objects_to_cells(seg["labels"], self.cell_labels)
        return pre, seg, table, quality, cells

    def _segmented(self, res):
        self.pre, self.seg, self.table, self.quality, self.cells = res
        self._redraw()
        self._fill_objects()
        n = self.seg["n_objects"]
        t = self.seg["threshold"]
        self.seg_info.setText(
            f"{n} objects found. Threshold: "
            + ("adaptive (local)" if np.isnan(t) else f"{t:.4f}")
            + f". Minimum size {self.min_size.value()} px"
            + (", touching objects split by watershed" if self.split_touch.isChecked() else "")
            + ". Check the outlines before trusting the count — if objects are merged, raise "
              "the blur or lower the minimum distance; if one object is split into fragments, "
              "raise the minimum distance.")
        self._show_quality()
        if self.shell.project:
            areas = self.table.values("area")
            self.shell.project.log_analysis(
                "Imaging", f"Segmentation: {self.name} — {n} objects", subject=self.name,
                params={"threshold_method": self.method.currentText(),
                        "min_size": self.min_size.value(),
                        "watershed": self.split_touch.isChecked(),
                        "pixel_size": self.pixel_size.value(), "unit": self.unit.text()},
                result={"n_objects": n,
                        "mean_area": float(areas.mean()) if areas.size else None},
                provenance="scikit-image thresholding + watershed, computed locally")
            self.shell.refresh_history()
        self.shell.set_status(f"{n} objects segmented")

    def _redraw(self):
        if self.raw is None:
            self.view.placeholder("Open an image, or press 'Demo image'")
            return
        mode = self.display.currentText()
        ax = self.view.fresh()
        if mode == "Original":
            img = self.raw
            ax.imshow(np.clip(img, 0, None) if img.ndim == 3 else img, cmap=None
                      if img.ndim == 3 else "gray")
        elif mode == "Pre-processed":
            pre = getattr(self, "pre", None)
            ax.imshow(pre if pre is not None else self.gray, cmap="gray")
        elif self.seg is None:
            ax.imshow(self.gray, cmap="gray")
        elif mode == "Mask":
            ax.imshow(self.seg["mask"], cmap="gray")
        elif mode == "Labels":
            from matplotlib import colors
            lab = self.seg["labels"]
            rng = np.random.default_rng(0)
            cmap = colors.ListedColormap(np.vstack([[0, 0, 0],
                                                    rng.random((max(1, lab.max()), 3)) * 0.7 + 0.3]))
            ax.imshow(lab, cmap=cmap, interpolation="nearest")
        else:
            ax.imshow(ci.overlay_labels(self.gray, self.seg["labels"]))
            for r in (self.table.rows if self.table else [])[:400]:
                ax.text(r["centroid_x"], r["centroid_y"], str(r["label"]),
                        color="#fbbf24", fontsize=5, ha="center", va="center")
        ax.set_axis_off()
        ax.set_title(f"{self.name} — {mode.lower()}"
                     + (f" ({self.seg['n_objects']} objects)" if self.seg else ""))
        self.view.draw_idle()

    # ------------------------------------------------------------- objects
    def _fill_objects(self):
        rows = self.table.rows
        if not rows:
            self.obj_table.setRowCount(0)
            return
        cols = [c for c in rows[0] if c not in ("centroid_x", "centroid_y", "area_px")]
        self.obj_table.setColumnCount(len(cols))
        self.obj_table.setHorizontalHeaderLabels([c.replace("_", " ") for c in cols])
        self.obj_table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            for j, c in enumerate(cols):
                v = r[c]
                self.obj_table.setItem(i, j, QTableWidgetItem(
                    f"{v:,.4g}" if isinstance(v, float) else str(v)))
        self.obj_table.resizeColumnsToContents()
        numeric = [c for c in cols if isinstance(rows[0][c], float)]
        cur = self.hist_col.currentText()
        self.hist_col.blockSignals(True)
        self.hist_col.clear()
        self.hist_col.addItems(numeric)
        self.hist_col.setCurrentText(cur if cur in numeric else "area")
        self.hist_col.blockSignals(False)
        self._draw_hist()
        unit = self.table.unit
        h = [_CSS, f"<h2>{len(rows)} objects</h2><table>"
             "<tr><th>Measure</th><th>mean</th><th>SD</th><th>median</th>"
             "<th>min</th><th>max</th></tr>"]
        for c in ("area", "equivalent_diameter", "circularity", "aspect_ratio",
                  "mean_intensity", "integrated_intensity"):
            if c not in rows[0]:
                continue
            v = self.table.values(c)
            if not v.size:
                continue
            u = f" {unit}²" if c == "area" else f" {unit}" if "diameter" in c else ""
            h.append(f"<tr><td><b>{c.replace('_', ' ')}</b></td><td>{v.mean():,.4g}{u}</td>"
                     f"<td>{v.std(ddof=1) if v.size > 1 else 0:,.4g}</td>"
                     f"<td>{np.median(v):,.4g}</td><td>{v.min():,.4g}</td>"
                     f"<td>{v.max():,.4g}</td></tr>")
        h.append("</table>")
        if "mean_channel2" in rows[0]:
            v = np.array([r["mean_channel2"] for r in rows])
            try:
                from skimage.filters import threshold_otsu
                t = threshold_otsu(v)
                pos = int((v > t).sum())
                h.append(f"<p><b>Second channel:</b> {pos} of {len(rows)} objects "
                         f"({100 * pos / len(rows):.1f}%) are above an Otsu threshold of "
                         f"{t:.4g} on their mean second-channel intensity.</p>"
                         "<p class=hint>That split is automatic and has no control behind it. "
                         "For a real positive/negative call, set the threshold from a "
                         "secondary-antibody-only or unstained image.</p>")
            except Exception:
                pass
        self.obj_summary.setHtml("".join(h))

    def _draw_hist(self):
        if not self.table or not self.hist_col.currentText():
            return
        col = self.hist_col.currentText()
        v = self.table.values(col)
        ax = self.hist_plot.fresh()
        if v.size:
            ax.hist(v, bins=min(40, max(8, v.size // 3)), color="#22d3ee",
                    edgecolor="#0b2033", linewidth=0.5)
            ax.axvline(float(np.median(v)), color="#fbbf24", ls="--", lw=1,
                       label=f"median {np.median(v):.4g}")
            ax.legend(fontsize=7)
        unit = self.table.unit
        lab = col.replace("_", " ")
        if col == "area":
            lab += f" ({unit}²)"
        elif "diameter" in col or "axis" in col or col == "perimeter":
            lab += f" ({unit})"
        ax.set_xlabel(lab)
        ax.set_ylabel("Objects")
        ax.set_title(f"Distribution of {col.replace('_', ' ')} ({v.size} objects)")
        ax.grid(axis="y", alpha=0.3)
        self.hist_plot.draw_idle()

    def export_objects(self):
        if not self.table or not self.table.rows:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Segment an image first.")
            return
        path = self.shell.ask_save(f"{safe_name(self.name)}_objects.csv", "CSV (*.csv)")
        if not path:
            return
        cols = list(self.table.rows[0])
        text = cd.rows_to_csv(cols, [[r[c] for c in cols] for r in self.table.rows])
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        self.shell.saved(path, "object measurements")

    # -------------------------------------------------------- colocalisation
    def run_coloc(self):
        if self.raw is None:
            QMessageBox.information(self, "BIOINTELLIGENCE", "Open an image first.")
            return
        n = ci.channel_count(self.raw)
        if n < 2:
            QMessageBox.information(self, "BIOINTELLIGENCE",
                                    "Colocalisation needs at least two channels.")
            return
        a = ci.to_gray(self.raw, self.coloc_a.currentIndex())
        b = ci.to_gray(self.raw, self.coloc_b.currentIndex())
        mask = self.seg["mask"] if (self.coloc_mask.isChecked() and self.seg) else None
        self.run_job(self._coloc_job, (a, b, mask), lambda r: self._show_coloc(r, a, b, mask),
                     "Measuring colocalisation...", (self.btn_coloc,))

    def _coloc_job(self, a, b, mask):
        res = ci.colocalisation(a, b, mask)
        shuffle = None
        if self.coloc_shuffle.isChecked():
            try:
                shuffle = ci.costes_shuffle_test(a, b, n_iter=25)
            except Exception:
                shuffle = None
        return res, shuffle

    def _show_coloc(self, out, a, b, mask):
        res, shuffle = out
        x = a[mask].ravel() if mask is not None else a.ravel()
        y = b[mask].ravel() if mask is not None else b.ravel()
        step = max(1, x.size // 40000)
        ax = self.coloc_plot.fresh()
        ax.scatter(x[::step], y[::step], s=1.0, alpha=0.2, color="#22d3ee", linewidths=0)
        ax.axvline(res["threshold_a"], color="#fb7185", ls="--", lw=0.9)
        ax.axhline(res["threshold_b"], color="#fb7185", ls="--", lw=0.9)
        ax.set_xlabel(f"{self.coloc_a.currentText()} intensity")
        ax.set_ylabel(f"{self.coloc_b.currentText()} intensity")
        ax.set_title(f"Pixel intensity scatter — Pearson r = {res['pearson']:.3f}"
                     + ("  (inside objects only)" if mask is not None else ""))
        ax.grid(alpha=0.3)
        self.coloc_plot.draw_idle()

        h = [_CSS, "<h2>Colocalisation</h2><table>",
             f"<tr><td><b>Pearson r</b></td><td>{res['pearson']:.4f}</td>"
             "<td class=hint>covariance of the two channels; -1 to +1</td></tr>",
             f"<tr><td><b>Spearman ρ</b></td><td>{res['spearman']:.4f}</td>"
             "<td class=hint>rank version, less sensitive to outliers</td></tr>",
             f"<tr><td><b>Manders M1</b></td><td>{res['manders_m1']:.4f}</td>"
             "<td class=hint>fraction of A's signal that sits on B</td></tr>",
             f"<tr><td><b>Manders M2</b></td><td>{res['manders_m2']:.4f}</td>"
             "<td class=hint>fraction of B's signal that sits on A</td></tr>",
             f"<tr><td><b>Overlap coefficient</b></td><td>{res['overlap']:.4f}</td><td></td></tr>",
             f"<tr><td><b>Thresholds used</b></td>"
             f"<td>A {res['threshold_a']:.4g}, B {res['threshold_b']:.4g}</td>"
             "<td class=hint>Otsu, per channel</td></tr>",
             f"<tr><td><b>Pixels measured</b></td><td>{res['n_pixels']:,}</td>"
             f"<td class=hint>{'inside segmented objects' if mask is not None else 'whole image'}"
             "</td></tr></table>"]
        if shuffle:
            better = shuffle["pearson"] > shuffle["null_mean"] + 2 * max(shuffle["null_sd"], 1e-9)
            h.append(f"<h3>Block-shuffle control</h3><p>Real r = {shuffle['pearson']:.4f} versus "
                     f"{shuffle['null_mean']:.4f} ± {shuffle['null_sd']:.4f} after scrambling "
                     f"channel B in blocks ({shuffle['n_iter']} iterations), p = "
                     f"{shuffle['p_value']:.3f}. "
                     + ("<span style='color:#34d399'>The overlap is well above chance.</span>"
                        if better else
                        "<span style='color:#fbbf24'>The overlap is not clearly above chance.</span>")
                     + "</p><p class=hint>This is a block-shuffle control, not the full Costes "
                       "randomisation.</p>")
        h.append("""<p class=hint><b>Manders depends entirely on the thresholds</b>, which is why
they are printed above. Pearson is sensitive to background: subtract it first, and restrict the
measurement to inside the cells rather than the whole field, or empty background will inflate the
correlation. Colocalisation at the diffraction limit means 'within about 250 nm', which is far
larger than a protein complex — it is evidence of proximity, not of interaction.</p>""")
        self.coloc_out.setHtml("".join(h))
        if self.shell.project:
            self.shell.project.log_analysis(
                "Imaging", f"Colocalisation: {self.name}", subject=self.name,
                params={"channel_a": self.coloc_a.currentText(),
                        "channel_b": self.coloc_b.currentText(),
                        "masked_to_objects": mask is not None},
                result={k: res[k] for k in ("pearson", "manders_m1", "manders_m2")},
                provenance="Pearson/Manders computed locally; Otsu thresholds")
            self.shell.refresh_history()
        self.shell.set_status(f"Pearson r = {res['pearson']:.3f}")


    def _volume_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        intro = QLabel("Load a 3D TIFF Z-stack (Z, Y, X), set physical voxel spacing, "
                       "then quantify connected 3D objects and per-slice intensity.")
        intro.setWordWrap(True)
        intro.setObjectName("hint")
        lay.addWidget(intro)
        row = QHBoxLayout()
        self.vol_path = QLineEdit()
        self.vol_path.setReadOnly(True)
        row.addWidget(self.vol_path, 1)
        b = QPushButton("Load 3D TIFF…")
        b.clicked.connect(self._load_volume)
        row.addWidget(b)
        lay.addLayout(row)
        row = QHBoxLayout()
        self.vol_z = QDoubleSpinBox(); self.vol_z.setRange(0.000001, 100000); self.vol_z.setValue(1.0); self.vol_z.setDecimals(4)
        self.vol_y = QDoubleSpinBox(); self.vol_y.setRange(0.000001, 100000); self.vol_y.setValue(1.0); self.vol_y.setDecimals(4)
        self.vol_x = QDoubleSpinBox(); self.vol_x.setRange(0.000001, 100000); self.vol_x.setValue(1.0); self.vol_x.setDecimals(4)
        self.vol_min = QSpinBox(); self.vol_min.setRange(1, 100000000); self.vol_min.setValue(10)
        for label, widget in (("Voxel Z", self.vol_z), ("Voxel Y", self.vol_y), ("Voxel X", self.vol_x),
                              ("Minimum voxels/object", self.vol_min)):
            row.addWidget(QLabel(label)); row.addWidget(widget)
        self.vol_method = QComboBox(); self.vol_method.addItems(["Otsu", "Li", "Yen"])
        row.addWidget(QLabel("Threshold")); row.addWidget(self.vol_method)
        lay.addLayout(row)
        row = QHBoxLayout()
        self.vol_bright = QCheckBox("Bright objects"); self.vol_bright.setChecked(True)
        row.addWidget(self.vol_bright)
        run = QPushButton("Run 3D quantification"); run.setObjectName("primary")
        run.clicked.connect(self._run_volume)
        row.addWidget(run)
        exp = QPushButton("Export measurements CSV")
        exp.clicked.connect(self._export_volume)
        row.addWidget(exp)
        row.addStretch(1)
        lay.addLayout(row)
        self.vol_summary = QLabel("No 3D stack loaded.")
        self.vol_summary.setWordWrap(True)
        lay.addWidget(self.vol_summary)
        self.vol_table = QTableWidget(0, 0)
        self.vol_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.vol_table.verticalHeader().hide()
        lay.addWidget(self.vol_table, 1)
        self.volume = None
        self.volume_rows = []
        return w

    def _load_volume(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open 3D TIFF stack", "", "TIFF (*.tif *.tiff)")
        if not path:
            return
        try:
            import tifffile
            arr = tifffile.imread(path)
            if arr.ndim != 3:
                raise ValueError(f"Expected a grayscale Z,Y,X TIFF stack; received shape {arr.shape}")
            m3d.stack_metadata(arr)
            self.volume = arr
            self.vol_path.setText(path)
            self.vol_summary.setText(f"Loaded {arr.shape[0]} slices × {arr.shape[1]} × {arr.shape[2]} pixels; "
                                     f"dtype={arr.dtype}; SHA-256={m3d.sha256_stack_file(path)}")
            self.volume_rows = []
            self.vol_table.setRowCount(0)
        except Exception as exc:
            QMessageBox.critical(self, "3D stack load failed", explain_error(exc))

    def _run_volume(self):
        if self.volume is None:
            QMessageBox.information(self, "3D stack", "Load a 3D TIFF stack first.")
            return
        try:
            spacing = (self.vol_z.value(), self.vol_y.value(), self.vol_x.value())
            mask, threshold = m3d.threshold_stack(self.volume, self.vol_method.currentText(),
                                                  bright=self.vol_bright.isChecked())
            result = m3d.segment_3d_objects(mask, self.vol_min.value(), connectivity=3)
            self.volume_rows = m3d.measure_3d_objects(self.volume, result["labels"], spacing)
            headers = list(self.volume_rows[0]) if self.volume_rows else ["No objects detected"]
            self.vol_table.setColumnCount(len(headers)); self.vol_table.setHorizontalHeaderLabels(headers)
            self.vol_table.setRowCount(len(self.volume_rows))
            for i, row in enumerate(self.volume_rows):
                for j, key in enumerate(headers):
                    self.vol_table.setItem(i, j, QTableWidgetItem(str(row[key])))
            self.vol_table.resizeColumnsToContents()
            self.vol_summary.setText(f"Threshold={threshold:.5g}; detected objects={result['object_count']}; "
                                     f"voxel spacing (Z,Y,X)={spacing}. Review segmentation before interpretation.")
            if self.shell.project:
                self.shell.project.log_analysis("Imaging", "3D Z-stack quantification",
                    subject=os.path.basename(self.vol_path.text()),
                    params={"threshold_method": self.vol_method.currentText(),
                            "threshold": threshold, "min_voxels": self.vol_min.value(),
                            "voxel_size_zyx": spacing},
                    result={"object_count": result["object_count"]},
                    provenance="BIOINTELLIGENCE 3D connected-component quantification; source TIFF SHA-256 recorded in UI")
                self.shell.refresh_history()
        except Exception as exc:
            QMessageBox.critical(self, "3D analysis failed", explain_error(exc))

    def _export_volume(self):
        if not self.volume_rows:
            QMessageBox.information(self, "Export", "Run 3D quantification first.")
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export 3D measurements", "3d_objects.csv", "CSV (*.csv)")
        if not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=list(self.volume_rows[0]))
                writer.writeheader(); writer.writerows(self.volume_rows)
            self.shell.saved(path, "table")
        except Exception as exc:
            QMessageBox.critical(self, "Export failed", explain_error(exc))


    def _neuron_3d_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        intro = QLabel("Quantify user-reviewed 3D neuronal traces and user-defined anatomical ROI masks. "
                       "The engine does not automatically trace neurons or register an atlas.")
        intro.setWordWrap(True); intro.setObjectName("hint"); lay.addWidget(intro)
        row = QHBoxLayout()
        self.n3_trace_path = QLineEdit(); self.n3_trace_path.setReadOnly(True)
        row.addWidget(self.n3_trace_path,1)
        b = QPushButton("Load binary trace TIFF…"); b.clicked.connect(self._n3_load_trace); row.addWidget(b)
        lay.addLayout(row)
        row = QHBoxLayout()
        self.n3_z = QDoubleSpinBox(); self.n3_z.setRange(0.000001,100000); self.n3_z.setValue(1); self.n3_z.setDecimals(4)
        self.n3_y = QDoubleSpinBox(); self.n3_y.setRange(0.000001,100000); self.n3_y.setValue(1); self.n3_y.setDecimals(4)
        self.n3_x = QDoubleSpinBox(); self.n3_x.setRange(0.000001,100000); self.n3_x.setValue(1); self.n3_x.setDecimals(4)
        self.n3_cz=QDoubleSpinBox(); self.n3_cz.setRange(0,100000); self.n3_cz.setValue(10)
        self.n3_cy=QDoubleSpinBox(); self.n3_cy.setRange(0,100000); self.n3_cy.setValue(10)
        self.n3_cx=QDoubleSpinBox(); self.n3_cx.setRange(0,100000); self.n3_cx.setValue(10)
        for label,widget in (("Voxel Z",self.n3_z),("Y",self.n3_y),("X",self.n3_x),
                             ("Soma centre Z",self.n3_cz),("Y",self.n3_cy),("X",self.n3_cx)):
            row.addWidget(QLabel(label)); row.addWidget(widget)
        lay.addLayout(row)
        self.n3_radii=QLineEdit("5,10,15,20,25,30")
        row=QHBoxLayout(); row.addWidget(QLabel("Sholl radii (physical units, comma-separated)")); row.addWidget(self.n3_radii,1)
        run=QPushButton("Analyse neuron trace"); run.setObjectName("primary"); run.clicked.connect(self._n3_analyse); row.addWidget(run)
        lay.addLayout(row)
        self.n3_result=QTextBrowser(); self.n3_result.setMaximumHeight(190); lay.addWidget(self.n3_result)
        self.n3_sholl=QTableWidget(0,2); self.n3_sholl.setHorizontalHeaderLabels(["Radius","Intersections"]); self.n3_sholl.setEditTriggers(QAbstractItemView.NoEditTriggers)
        lay.addWidget(self.n3_sholl,1)
        row=QHBoxLayout()
        self.n3_region_path=QLineEdit(); self.n3_region_path.setReadOnly(True); row.addWidget(self.n3_region_path,1)
        b=QPushButton("Load brain-region label TIFF…"); b.clicked.connect(self._n3_load_region); row.addWidget(b)
        lay.addLayout(row)
        row=QHBoxLayout()
        self.n3_coords=QLineEdit(); self.n3_coords.setPlaceholderText("Cell-centre CSV (columns: z,y,x)")
        row.addWidget(self.n3_coords,1)
        self.n3_region_label=QComboBox(); row.addWidget(QLabel("Region label")); row.addWidget(self.n3_region_label)
        b=QPushButton("Load cell-centre CSV…"); b.clicked.connect(self._n3_load_coords); row.addWidget(b)
        b=QPushButton("Calculate region density"); b.clicked.connect(self._n3_region_density); row.addWidget(b)
        lay.addLayout(row)
        self.n3_region_result=QLabel("Region analysis not run."); self.n3_region_result.setWordWrap(True); lay.addWidget(self.n3_region_result)
        self.n3_trace=None; self.n3_region=None; self.n3_cell_coords=None; self.n3_sholl_rows=[]
        return w

    def _n3_load_trace(self):
        path,_=QFileDialog.getOpenFileName(self,"Open binary 3D neuronal trace","","TIFF (*.tif *.tiff)")
        if not path: return
        try:
            import tifffile
            a=tifffile.imread(path)
            if a.ndim!=3: raise ValueError("Expected Z,Y,X 3D TIFF.")
            self.n3_trace=a>0; self.n3_trace_path.setText(path)
        except Exception as exc: QMessageBox.critical(self,"Trace load failed",explain_error(exc))

    def _n3_analyse(self):
        if self.n3_trace is None:
            QMessageBox.information(self,"Neuron analysis","Load a binary neuronal trace first."); return
        try:
            spacing=(self.n3_z.value(),self.n3_y.value(),self.n3_x.value())
            center=(self.n3_cz.value(),self.n3_cy.value(),self.n3_cx.value())
            radii=[float(x.strip()) for x in self.n3_radii.text().split(",") if x.strip()]
            metrics=n3d.neuron_morphology_3d(self.n3_trace,spacing)
            sh=n3d.sholl_3d(self.n3_trace,center,radii,spacing)
            self.n3_sholl_rows=sh["points"]
            self.n3_sholl.setRowCount(len(self.n3_sholl_rows))
            for i,row in enumerate(self.n3_sholl_rows):
                self.n3_sholl.setItem(i,0,QTableWidgetItem(str(row["radius"])))
                self.n3_sholl.setItem(i,1,QTableWidgetItem(str(row["intersections"])))
            self.n3_result.setPlainText("\\n".join(f"{k}: {v}" for k,v in metrics.items()))
            if self.shell.project:
                self.shell.project.log_analysis("Imaging","3D neuron morphology",
                    subject=os.path.basename(self.n3_trace_path.text()),
                    params={"voxel_size_zyx":spacing,"center_zyx":center,"radii":radii},
                    result={"skeleton_length":metrics["skeleton_length"],
                            "branch_voxels_26n":metrics["branch_voxels_26n"]},
                    provenance="User-supplied binary trace; 3D skeleton graph and spherical-shell Sholl")
                self.shell.refresh_history()
        except Exception as exc: QMessageBox.critical(self,"Neuron analysis failed",explain_error(exc))

    def _n3_load_region(self):
        path,_=QFileDialog.getOpenFileName(self,"Open integer brain-region label TIFF","","TIFF (*.tif *.tiff)")
        if not path: return
        try:
            import tifffile
            a=tifffile.imread(path)
            if a.ndim!=3 or not np.issubdtype(a.dtype,np.integer): raise ValueError("Expected integer Z,Y,X label TIFF.")
            self.n3_region=a; self.n3_region_path.setText(path)
            self.n3_region_label.clear()
            for label in [int(v) for v in np.unique(a) if int(v)!=0]: self.n3_region_label.addItem(str(label))
        except Exception as exc: QMessageBox.critical(self,"Region load failed",explain_error(exc))

    def _n3_load_coords(self):
        path,_=QFileDialog.getOpenFileName(self,"Open cell-centre CSV","","CSV (*.csv)")
        if not path: return
        self.n3_coords.setText(path)

    def _n3_region_density(self):
        if self.n3_region is None or not self.n3_coords.text():
            QMessageBox.information(self,"Region density","Load a region label TIFF and cell-centre CSV first."); return
        try:
            import pandas as pd
            df=pd.read_csv(self.n3_coords.text())
            if not {"z","y","x"}.issubset(df.columns): raise ValueError("CSV must contain z,y,x coordinate columns.")
            if self.n3_region_label.count()==0: raise ValueError("No non-zero region labels found.")
            lab=int(self.n3_region_label.currentText()); region=self.n3_region==lab
            spacing=(self.n3_z.value(),self.n3_y.value(),self.n3_x.value())
            result=n3d.brain_region_cell_density(region,df[["z","y","x"]].to_numpy(),spacing)
            self.n3_region_result.setText(f"Selected label: {lab}; volume: {result['region_volume']:.4g} µm³; "
                f"cells inside: {result['cell_count']}; density: {result['cells_per_mm3']:.4g} cells/mm³; "
                f"outside: {result['outside_region_or_stack']}.")
        except Exception as exc: QMessageBox.critical(self,"Region density failed",explain_error(exc))


    def _atlas_tab(self):
        w=QWidget(); lay=QVBoxLayout(w)
        info=QLabel("Landmark-based affine mapping to a user-supplied integer brain-atlas label volume. "
                    "This is not automatic atlas registration; inspect landmark residuals and overlays.")
        info.setWordWrap(True); info.setObjectName("hint"); lay.addWidget(info)
        self.atlas_volume_path=QLineEdit(); self.atlas_volume_path.setReadOnly(True)
        row=QHBoxLayout(); row.addWidget(self.atlas_volume_path,1)
        b=QPushButton("Load atlas label TIFF…"); b.clicked.connect(self._atlas_load_volume); row.addWidget(b); lay.addLayout(row)
        self.atlas_landmark_path=QLineEdit(); self.atlas_landmark_path.setReadOnly(True)
        row=QHBoxLayout(); row.addWidget(self.atlas_landmark_path,1)
        b=QPushButton("Load landmark pairs CSV…"); b.clicked.connect(self._atlas_load_landmarks); row.addWidget(b); lay.addLayout(row)
        self.atlas_cells_path=QLineEdit(); self.atlas_cells_path.setReadOnly(True)
        row=QHBoxLayout(); row.addWidget(self.atlas_cells_path,1)
        b=QPushButton("Load cell centres CSV…"); b.clicked.connect(self._atlas_load_cells); row.addWidget(b); lay.addLayout(row)
        row=QHBoxLayout()
        b=QPushButton("Fit affine && map cells"); b.setObjectName("primary"); b.clicked.connect(self._atlas_run); row.addWidget(b)
        b=QPushButton("Export region counts CSV"); b.clicked.connect(self._atlas_export); row.addWidget(b)
        row.addStretch(1); lay.addLayout(row)
        self.atlas_status=QLabel("Waiting for atlas labels, landmarks and cell centres.")
        self.atlas_status.setWordWrap(True); lay.addWidget(self.atlas_status)
        self.atlas_table=QTableWidget(0,2); self.atlas_table.setHorizontalHeaderLabels(["Atlas region label","Cell count"])
        self.atlas_table.setEditTriggers(QAbstractItemView.NoEditTriggers); lay.addWidget(self.atlas_table,1)
        self.atlas_volume=None; self.atlas_landmarks=None; self.atlas_cells=None; self.atlas_rows=[]
        return w

    def _atlas_load_volume(self):
        path,_=QFileDialog.getOpenFileName(self,"Open atlas integer label TIFF","","TIFF (*.tif *.tiff)")
        if not path:return
        try:
            import tifffile
            a=tifffile.imread(path)
            if a.ndim!=3 or not np.issubdtype(a.dtype,np.integer): raise ValueError("Expected integer Z,Y,X atlas label volume.")
            self.atlas_volume=a; self.atlas_volume_path.setText(path)
            self.atlas_status.setText(f"Atlas labels loaded: shape={a.shape}; labels={len(np.unique(a))-('0' in np.unique(a))}.")
        except Exception as exc: QMessageBox.critical(self,"Atlas load failed",explain_error(exc))

    def _atlas_load_landmarks(self):
        path,_=QFileDialog.getOpenFileName(self,"Open landmark pairs CSV","","CSV (*.csv)")
        if not path:return
        try:
            import pandas as pd
            df=pd.read_csv(path)
            required={"source_z","source_y","source_x","target_z","target_y","target_x"}
            if not required.issubset(df.columns): raise ValueError("CSV requires source_z,source_y,source_x,target_z,target_y,target_x.")
            self.atlas_landmarks=df; self.atlas_landmark_path.setText(path)
        except Exception as exc: QMessageBox.critical(self,"Landmark load failed",explain_error(exc))

    def _atlas_load_cells(self):
        path,_=QFileDialog.getOpenFileName(self,"Open cell centre CSV","","CSV (*.csv)")
        if not path:return
        try:
            import pandas as pd
            df=pd.read_csv(path)
            if not {"z","y","x"}.issubset(df.columns): raise ValueError("CSV requires z,y,x columns in source-image voxel coordinates.")
            self.atlas_cells=df; self.atlas_cells_path.setText(path)
        except Exception as exc: QMessageBox.critical(self,"Cell coordinates failed",explain_error(exc))

    def _atlas_run(self):
        if self.atlas_volume is None or self.atlas_landmarks is None or self.atlas_cells is None:
            QMessageBox.information(self,"Atlas mapping","Load atlas labels, landmark pairs and cell-centre CSV first."); return
        try:
            df=self.atlas_landmarks
            src=df[["source_z","source_y","source_x"]].to_numpy(float)
            dst=df[["target_z","target_y","target_x"]].to_numpy(float)
            reg=atlas3d.fit_affine_landmarks(src,dst)
            pts=atlas3d.transform_points(self.atlas_cells[["z","y","x"]].to_numpy(float),reg)
            result=atlas3d.region_quantification(self.atlas_volume,pts)
            self.atlas_rows=result["region_counts"]
            self.atlas_table.setRowCount(len(self.atlas_rows))
            for i,row in enumerate(self.atlas_rows):
                self.atlas_table.setItem(i,0,QTableWidgetItem(str(row["region_label"])))
                self.atlas_table.setItem(i,1,QTableWidgetItem(str(row["cell_count"])))
            self.atlas_status.setText(f"Landmarks: {reg['n_landmarks']}; fit RMSE: {reg['landmark_rmse']:.3f} atlas voxels; "
              f"cells mapped: {result['cells_assigned']}/{result['total_cells']}; outside/unlabelled: {result['outside_or_unlabelled']}. "
              "Check residuals and anatomical alignment before interpretation.")
            if self.shell.project:
                self.shell.project.log_analysis("Imaging","3D atlas landmark mapping",
                  subject=os.path.basename(self.atlas_volume_path.text()),
                  params={"n_landmarks":reg["n_landmarks"],"landmark_rmse":reg["landmark_rmse"]},
                  result={"cells_assigned":result["cells_assigned"],"regions":len(self.atlas_rows)},
                  provenance="User-provided affine landmark pairs and atlas label volume")
                self.shell.refresh_history()
        except Exception as exc: QMessageBox.critical(self,"Atlas mapping failed",explain_error(exc))

    def _atlas_export(self):
        if not self.atlas_rows:
            QMessageBox.information(self,"Export","Run atlas mapping first."); return
        path,_=QFileDialog.getSaveFileName(self,"Export atlas region counts","atlas_region_counts.csv","CSV (*.csv)")
        if not path:return
        try:
            import csv
            with open(path,"w",newline="",encoding="utf-8") as f:
                writer=csv.DictWriter(f,fieldnames=list(self.atlas_rows[0]))
                writer.writeheader(); writer.writerows(self.atlas_rows)
            self.shell.saved(path,"table")
        except Exception as exc: QMessageBox.critical(self,"Export failed",explain_error(exc))

    def _neuro_results_tab(self):
        w=QWidget(); lay=QVBoxLayout(w)
        info=QLabel("Import image/section measurements, then aggregate within each animal before group summaries. "
                    "The animal is the biological replicate (n). Masks and segmentation are supplied by you; "
                    "this module does not automatically identify GFAP, c-Fos, MBP or LFB-positive structures.")
        info.setWordWrap(True); info.setObjectName("hint"); lay.addWidget(info)
        self.nr_path=QLineEdit(); self.nr_path.setReadOnly(True)
        row=QHBoxLayout(); row.addWidget(self.nr_path,1)
        b=QPushButton("Load measurements CSV…"); b.clicked.connect(self._nr_load); row.addWidget(b)
        lay.addLayout(row)
        row=QHBoxLayout()
        b=QPushButton("Aggregate to animals"); b.setObjectName("primary"); b.clicked.connect(self._nr_aggregate); row.addWidget(b)
        b=QPushButton("Export animal-level CSV"); b.clicked.connect(lambda:self._nr_export("animal_level")); row.addWidget(b)
        b=QPushButton("Export group summary CSV"); b.clicked.connect(lambda:self._nr_export("group_summary")); row.addWidget(b)
        row.addStretch(1); lay.addLayout(row)
        self.nr_status=QLabel("Expected columns: animal_id, group, brain_region, section_id, marker, metric, value, unit. Optional: sex, image_id, roi_id, image_path, method, threshold, pixel_size, pixel_unit, notes.")
        self.nr_status.setWordWrap(True); lay.addWidget(self.nr_status)
        self.nr_table=QTableWidget(0,8)
        self.nr_table.setHorizontalHeaderLabels(["Group","Region","Marker","Metric","Unit","n animals","Mean","SEM"])
        self.nr_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        lay.addWidget(self.nr_table,1)
        # Publication visualization controls
        box=QGroupBox("Publication figure: individual animals + mean ± SEM")
        bl=QVBoxLayout(box)
        row=QHBoxLayout()
        self.nr_plot_region=QComboBox(); self.nr_plot_marker=QComboBox(); self.nr_plot_metric=QComboBox()
        for label,widget in [("Brain region",self.nr_plot_region),("Marker",self.nr_plot_marker),("Metric",self.nr_plot_metric)]:
            row.addWidget(QLabel(label)); row.addWidget(widget,1)
        bl.addLayout(row)
        row=QHBoxLayout()
        b=QPushButton("Generate group plot"); b.setObjectName("primary"); b.clicked.connect(self._nr_plot); row.addWidget(b)
        b=QPushButton("Export figure…"); b.clicked.connect(self._nr_export_figure); row.addWidget(b)
        self.nr_group_a=QComboBox(); self.nr_group_b=QComboBox()
        row.addWidget(QLabel("Compare")); row.addWidget(self.nr_group_a); row.addWidget(QLabel("vs")); row.addWidget(self.nr_group_b)
        b=QPushButton("Welch test"); b.clicked.connect(self._nr_compare_groups); row.addWidget(b)
        bl.addLayout(row)
        row=QHBoxLayout()
        self.nr_region_a=QComboBox(); self.nr_region_b=QComboBox()
        row.addWidget(QLabel("Paired regions")); row.addWidget(self.nr_region_a); row.addWidget(QLabel("vs")); row.addWidget(self.nr_region_b)
        b=QPushButton("Paired region test"); b.clicked.connect(self._nr_compare_regions); row.addWidget(b)
        bl.addLayout(row)
        self.nr_plot=Plot(height=3.8); bl.addWidget(self.nr_plot,1)
        self.nr_plot_note=QLabel("Plot and optional comparison will use animal-level means.")
        self.nr_plot_note.setWordWrap(True); self.nr_plot_note.setObjectName("hint"); bl.addWidget(self.nr_plot_note)
        lay.addWidget(box,2)
        report_box=QGroupBox("Research report generator")
        rb=QVBoxLayout(report_box)
        self.nr_report_title=QLineEdit("Neuroscience experimental results")
        self.nr_report_objective=QPlainTextEdit(); self.nr_report_objective.setPlaceholderText("Study objective (optional, researcher supplied)…"); self.nr_report_objective.setMaximumHeight(58)
        self.nr_report_methods=QPlainTextEdit(); self.nr_report_methods.setPlaceholderText("Methods: staining, imaging, ROI selection, segmentation, calibration and experimental design…"); self.nr_report_methods.setMaximumHeight(75)
        self.nr_report_interpretation=QPlainTextEdit(); self.nr_report_interpretation.setPlaceholderText("Researcher interpretation (optional). Do not enter conclusions unsupported by the data…"); self.nr_report_interpretation.setMaximumHeight(58)
        rb.addWidget(QLabel("Report title")); rb.addWidget(self.nr_report_title)
        rb.addWidget(QLabel("Objective")); rb.addWidget(self.nr_report_objective)
        rb.addWidget(QLabel("Methods and acquisition details")); rb.addWidget(self.nr_report_methods)
        rb.addWidget(QLabel("Researcher interpretation")); rb.addWidget(self.nr_report_interpretation)
        row=QHBoxLayout()
        b=QPushButton("Generate HTML report…"); b.setObjectName("primary"); b.clicked.connect(lambda:self._nr_generate_report("html")); row.addWidget(b)
        b=QPushButton("Export Markdown report…"); b.clicked.connect(lambda:self._nr_generate_report("md")); row.addWidget(b)
        rb.addLayout(row); lay.addWidget(report_box)
        self.nr_dataset=None; self.nr_result=None
        return w

    def _nr_load(self):
        path,_=QFileDialog.getOpenFileName(self,"Load neuroscience measurements","","CSV (*.csv)")
        if not path:return
        try:
            data=neurores.load_measurements(path)
            self.nr_dataset=data; self.nr_result=None; self.nr_path.setText(path)
            self.nr_status.setText(f"Loaded {data['n_measurements']} measurements from {data['n_animals']} animals. "
                                   "Images/sections are nested measurements, not independent n.")
        except Exception as exc: QMessageBox.critical(self,"Measurement import failed",explain_error(exc))

    def _nr_aggregate(self):
        if self.nr_dataset is None:
            QMessageBox.information(self,"Neuroscience results","Load a measurements CSV first."); return
        try:
            result=neurores.aggregate_to_animals(self.nr_dataset); self.nr_result=result
            rows=result["group_summary"]; self.nr_table.setRowCount(len(rows))
            for i,r in enumerate(rows):
                vals=[r["group"],r["brain_region"],r["marker"],r["metric"],r["unit"],
                      str(r["n_animals"]),f"{r['mean']:.5g}",
                      "NA" if not np.isfinite(r["sem"]) else f"{r['sem']:.5g}"]
                for j,v in enumerate(vals): self.nr_table.setItem(i,j,QTableWidgetItem(v))
            self.nr_status.setText(f"Aggregated {result['n_animal_metric_records']} animal-endpoint records "
                                   f"from {result['n_animals']} animals. n is animals per group/region/marker/metric. "
                                   "Group summary is mean ± SEM across animal-level means.")
            self._nr_refresh_plot_choices()
            if self.shell.project:
                self.shell.project.log_analysis("Imaging","Neuroscience animal-level results",
                    subject=os.path.basename(self.nr_path.text()),
                    params={"aggregation":result["aggregation"]},
                    result={"n_animals":result["n_animals"],"summary_rows":len(rows)},
                    provenance="User-supplied microscopy measurements; sections/images averaged within animal")
                self.shell.refresh_history()
        except Exception as exc: QMessageBox.critical(self,"Aggregation failed",explain_error(exc))

    def _nr_refresh_plot_choices(self):
        if self.nr_result is None:return
        for widget,field in ((self.nr_plot_region,"brain_region"),(self.nr_plot_marker,"marker"),
                             (self.nr_plot_metric,"metric")):
            widget.clear(); widget.addItems(neuroviz.available_values(self.nr_result,field))
        regions=neuroviz.available_values(self.nr_result,"brain_region")
        self.nr_region_a.clear(); self.nr_region_b.clear()
        self.nr_region_a.addItems(regions); self.nr_region_b.addItems(regions)
        if len(regions)>1:self.nr_region_b.setCurrentIndex(1)
        groups=neuroviz.available_values(self.nr_result,"group")
        self.nr_group_a.clear(); self.nr_group_b.clear()
        self.nr_group_a.addItems(groups); self.nr_group_b.addItems(groups)
        if len(groups)>1:self.nr_group_b.setCurrentIndex(1)

    def _nr_selected_plot_rows(self):
        if self.nr_result is None:raise ValueError("Aggregate measurements first.")
        return neuroviz.select_animal_values(self.nr_result,self.nr_plot_marker.currentText(),
                    self.nr_plot_metric.currentText(),self.nr_plot_region.currentText())

    def _nr_plot(self):
        try:
            rows=self._nr_selected_plot_rows()
            ax=self.nr_plot.fresh()
            groups=sorted({r["group"] for r in rows})
            summaries=neuroviz.summarize_for_plot(rows)
            positions={g:i for i,g in enumerate(groups)}
            for r in rows:
                x=positions[r["group"]]
                # Stable deterministic jitter based on animal ID; no random state.
                jitter=((sum(ord(c) for c in r["animal_id"]) % 17)-8)/80.0
                ax.scatter(x+jitter,r["animal_mean"],s=34,alpha=0.82,edgecolors="black",linewidths=0.35,zorder=3)
            for summary in summaries:
                x=positions[summary["group"]]
                sem=summary["sem"] if np.isfinite(summary["sem"]) else 0
                ax.errorbar([x],[summary["mean"]],yerr=[sem],fmt="D",color="black",
                            capsize=5,markersize=6,zorder=4)
                ax.annotate(f"n={summary['n_animals']}",(x,summary["mean"]),
                            xytext=(0,10),textcoords="offset points",ha="center",fontsize=8)
            unit=rows[0]["unit"]
            ax.set_xticks(range(len(groups))); ax.set_xticklabels(groups,rotation=15,ha="right")
            ax.set_ylabel(f"{self.nr_plot_metric.currentText()} ({unit})")
            ax.set_title(f"{self.nr_plot_marker.currentText()} | {self.nr_plot_region.currentText()}")
            ax.grid(axis="y",alpha=0.22); ax.spines[["top","right"]].set_visible(False)
            self.nr_plot.draw_idle()
            self.nr_plot_note.setText("Each dot = one animal-level mean. Diamond and error bar = group mean ± SEM. "
                                      "Sections/images were averaged within animal before plotting.")
        except Exception as exc: QMessageBox.warning(self,"Plot unavailable",explain_error(exc))

    def _nr_compare_groups(self):
        try:
            rows=self._nr_selected_plot_rows()
            result=neuroviz.compare_two_groups(rows,self.nr_group_a.currentText(),self.nr_group_b.currentText())
            self.nr_plot_note.setText(f"{result['method']}: {result['group_a']} n={result['n_a']} vs "
                f"{result['group_b']} n={result['n_b']}; mean difference={result['mean_difference_a_minus_b']:.5g}; "
                f"t={result['t_statistic']:.4g}; p={result['p_value']:.4g}. {result['note']}")
            if self.shell.project:
                self.shell.project.log_analysis("Imaging","Exploratory neuroscience group comparison",
                    subject=os.path.basename(self.nr_path.text()),
                    params={"marker":self.nr_plot_marker.currentText(),"metric":self.nr_plot_metric.currentText(),
                            "region":self.nr_plot_region.currentText(),"group_a":result["group_a"],
                            "group_b":result["group_b"]},
                    result={"p_value":result["p_value"],"mean_difference":result["mean_difference_a_minus_b"]},
                    provenance="Welch test on animal-level means")
                self.shell.refresh_history()
        except Exception as exc: QMessageBox.warning(self,"Comparison unavailable",explain_error(exc))

    def _nr_compare_regions(self):
        try:
            if self.nr_result is None:raise ValueError("Aggregate measurements first.")
            result=neuroviz.paired_region_comparison(self.nr_result["animal_level"],
                self.nr_plot_marker.currentText(),self.nr_plot_metric.currentText(),
                self.nr_region_a.currentText(),self.nr_region_b.currentText())
            self.nr_plot_note.setText(f"{result['method']}: {result['region_a']} vs {result['region_b']}; "
                f"paired animals={result['n_paired_animals']}; mean difference={result['mean_difference_a_minus_b']:.5g}; "
                f"t={result['t_statistic']:.4g}; p={result['p_value']:.4g}. {result['note']}")
            if self.shell.project:
                self.shell.project.log_analysis("Imaging","Exploratory paired brain-region comparison",
                    subject=os.path.basename(self.nr_path.text()),
                    params={"marker":self.nr_plot_marker.currentText(),"metric":self.nr_plot_metric.currentText(),
                            "region_a":result["region_a"],"region_b":result["region_b"]},
                    result={"p_value":result["p_value"],"n_paired_animals":result["n_paired_animals"]},
                    provenance="Paired t-test across matched animal IDs")
                self.shell.refresh_history()
        except Exception as exc: QMessageBox.warning(self,"Region comparison unavailable",explain_error(exc))

    def _nr_export_figure(self):
        if self.nr_result is None:
            QMessageBox.information(self,"Export figure","Aggregate measurements and generate a plot first."); return
        path,_=QFileDialog.getSaveFileName(self,"Export publication figure",
                    "neuroscience_group_plot.png","PNG (*.png);;PDF (*.pdf);;SVG (*.svg)")
        if not path:return
        try:
            if not self.nr_plot.ax.has_data():
                self._nr_plot()
            self.nr_plot.save(path,dpi=600 if path.lower().endswith(".png") else 300)
            self.shell.saved(path,"image")
        except Exception as exc: QMessageBox.critical(self,"Figure export failed",explain_error(exc))

    def _nr_generate_report(self, fmt):
        if self.nr_result is None:
            QMessageBox.information(self,"Research report","Load measurements and aggregate to animals first."); return
        ext="html" if fmt=="html" else "md"
        path,_=QFileDialog.getSaveFileName(self,"Save neuroscience research report",
            f"neuroscience_results_report.{ext}",
            "HTML report (*.html)" if fmt=="html" else "Markdown report (*.md)")
        if not path:return
        if not path.lower().endswith("."+ext):path += "."+ext
        try:
            report=neuroreport.build_report(self.nr_result,
                source_file=os.path.basename(self.nr_path.text()),
                title=self.nr_report_title.text().strip() or "Neuroscience experimental results",
                objective=self.nr_report_objective.toPlainText().strip(),
                methods=self.nr_report_methods.toPlainText().strip(),
                interpretation=self.nr_report_interpretation.toPlainText().strip())
            neuroreport.write_report(path,report)
            self.shell.saved(path,"document")
            if self.shell.project:
                self.shell.project.log_analysis("Imaging","Neuroscience research report",
                    subject=os.path.basename(path),
                    params={"format":fmt,"source":os.path.basename(self.nr_path.text())},
                    result={"n_animals":report["n_animals"],
                            "group_summary_rows":report["n_group_summary_rows"]},
                    provenance="Generated from imported measurements and animal-level aggregation")
                self.shell.refresh_history()
        except Exception as exc: QMessageBox.critical(self,"Report generation failed",explain_error(exc))

    def _nr_export(self, kind):
        if self.nr_result is None:
            QMessageBox.information(self,"Export","Aggregate measurements first."); return
        rows=self.nr_result.get(kind,[])
        if not rows:
            QMessageBox.information(self,"Export","No rows available."); return
        default="neuroscience_"+kind+".csv"
        path,_=QFileDialog.getSaveFileName(self,"Export "+kind,default,"CSV (*.csv)")
        if not path:return
        try:
            neurores.export_rows(path,rows); self.shell.saved(path,"table")
        except Exception as exc: QMessageBox.critical(self,"Export failed",explain_error(exc))

    def _save_plot(self, plot, tag):
        path = self.shell.ask_save(f"{safe_name(self.name or 'image')}_{tag}.png",
                                   "PNG (*.png);;PDF (*.pdf);;SVG (*.svg)")
        if path:
            plot.save(path)
            self.shell.saved(path, "image")


_CSS = ("<style>td,th{padding:3px 9px;vertical-align:top;text-align:left} h2{margin:6px 0 4px 0} "
        "h3{margin:10px 0 4px 0;font-size:14px} .hint{color:#8fa8ba;font-size:11px} "
        "p.hint{color:#8fa8ba;font-size:11px} a{color:#22d3ee}</style>")

_NOTES = _CSS + """
<h1>How the segmentation works</h1>
<ol>
<li><b>Pre-process</b> — Gaussian blur to suppress noise; optional background removal by
morphological opening (a rolling-ball equivalent); optional CLAHE contrast enhancement.</li>
<li><b>Threshold</b> — Otsu, Li, Yen, Triangle, Mean, a manual level, or local adaptive
thresholding for uneven illumination.</li>
<li><b>Clean</b> — fill holes, drop objects below the minimum size, optionally discard objects
touching the image edge (they are cut off, so their area and shape are wrong).</li>
<li><b>Split</b> — watershed on the distance transform separates touching round objects.</li>
<li><b>Measure</b> — area, perimeter, equivalent diameter, major and minor axes, aspect ratio,
eccentricity, solidity, circularity, and intensity statistics per object.</li>
</ol>

<h2>Getting the count right</h2>
<p>Always look at the outlines before believing a number.</p>
<ul>
<li><b>Objects merged into one</b> — increase the blur slightly, or lower the minimum distance
between centres so the watershed finds both peaks.</li>
<li><b>One object broken into fragments</b> — raise the minimum distance, raise the minimum
size, or turn the watershed off.</li>
<li><b>Background counted as objects</b> — raise the minimum size, remove the background, or
switch threshold method. Li and Yen cope better than Otsu when objects cover little of the
field.</li>
<li><b>Uneven illumination</b> — use the local adaptive threshold.</li>
</ul>

<h2>Scale</h2>
<p>Set the pixel size from your objective and camera, and the unit, before measuring. Areas are
multiplied by the pixel size squared and lengths by the pixel size. If the pixel size is left at
1, every measurement is in pixels — fine for comparing within one experiment, meaningless
between microscopes.</p>

<h2>Honest limits</h2>
<ul>
<li>This is classical segmentation. For crowded, irregular or low-contrast cells, a trained model
(Cellpose, StarDist) will do better. Those need PyTorch and are not bundled here.</li>
<li>Z-stacks have their own tab (<i>3D Z-stack analysis</i>). There is still no
time series and no tracking: an object cannot be followed from one frame to the
next, so anything that needs a cell's history &mdash; division, migration speed,
a response time course measured per cell &mdash; is outside this module.</li>
<li><b>Saturation is now checked for you</b>, on every segmentation. A pixel at
the detector's maximum has an unknown true value, so above 1% of the field the
panel refuses intensity outright and says to re-acquire; between 0.1% and 1% it
warns that intensity is a lower bound. Counting and shape stay usable either
way. What the check cannot do is make two images comparable: that still needs
the same exposure, gain and illumination.</li>
<li><b>Thresholds chosen automatically adapt to each image.</b> That is convenient for looking at one field and wrong for comparing conditions, because each image then gets its own definition of an object. <i>Fix one threshold across images</i> in the control column computes the per-image thresholds, tells you how far apart they are, and sets a single value for the whole set &mdash; or refuses, when the images disagree too much to share one.</li>
<li><b>Counting objects is not counting cells</b>, and the panel now says so with
numbers. Tick <i>Count cells, not objects</i> and the second channel is segmented
as cell outlines; each object is assigned to the cell it sits in, so a binucleate
cell counts once, debris outside every cell is listed separately, and an outline
with no nucleus is flagged. Without a second channel the panel says plainly that
the figure is an object count and what it would take to turn it into a cell
count. A nucleus split in two by the watershed still looks exactly like a
binucleate cell &mdash; look at the outlines.</li>
</ul>
"""
