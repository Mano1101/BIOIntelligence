"""One panel for every hosted NVIDIA model, built from a description of it.

Nine models, each on the page that owns its subject. Writing nine tab
builders would have produced nine near-identical blocks that drift apart --
the defect this codebase has just had removed twice over (draw_icon in two
modules, 96% the same, one of them unable to draw a cell). So each model is
described here as fields, and the panel is built from the description.

Every panel says the same two things, because they are true of all of them:
the work happens on NVIDIA's machines, and what you type leaves this
computer. Neither is buried in a tooltip.
"""
from __future__ import annotations

import html

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QDoubleSpinBox, QGridLayout,
                               QGroupBox, QLabel, QLineEdit, QPlainTextEdit,
                               QPushButton, QSpinBox, QTextBrowser,
                               QVBoxLayout, QWidget)

from . import core_nim as nim
from .widgets import JobMixin


class Field:
    """One input: how to draw it, and how to read it back."""

    def __init__(self, key, label, kind="text", default=None, hint="",
                 low=None, high=None, step=1):
        self.key, self.label, self.kind = key, label, kind
        self.default, self.hint = default, hint
        self.low, self.high, self.step = low, high, step

    def build(self):
        if self.kind == "int":
            w = QSpinBox()
            w.setRange(int(self.low), int(self.high))
            w.setValue(int(self.default))
        elif self.kind == "float":
            w = QDoubleSpinBox()
            w.setRange(float(self.low), float(self.high))
            w.setSingleStep(self.step)
            w.setDecimals(3)
            w.setValue(float(self.default))
        elif self.kind == "bool":
            w = QCheckBox()
            w.setChecked(bool(self.default))
        elif self.kind == "long":
            w = QPlainTextEdit()
            w.setPlaceholderText(self.hint)
            if self.default:
                w.setPlainText(str(self.default))
            w.setMinimumHeight(90)
        else:
            w = QLineEdit()
            w.setPlaceholderText(self.hint)
            if self.default:
                w.setText(str(self.default))
        return w

    def read(self, w):
        if self.kind == "int":
            return w.value()
        if self.kind == "float":
            return w.value()
        if self.kind == "bool":
            return w.isChecked()
        if self.kind == "long":
            return w.toPlainText().strip()
        return w.text().strip()


#: What each model asks for, and how its answer is worth showing. `call`
#: turns the read fields into the client call; `show` turns the result into
#: the lines under the table. Both stay here so a page only has to say which
#: model it wants.
def _lines(items, limit=25):
    out = [html.escape(str(x)) for x in list(items)[:limit]]
    if len(list(items)) > limit:
        out.append(f"... and {len(list(items)) - limit} more")
    return "<br>".join(out)


SPECS = {
    "evo2": dict(
        title="Evo 2 — continue a DNA sequence",
        fields=[Field("sequence", "DNA", "long",
                      hint="ACGT... the sequence to continue"),
                Field("num_tokens", "Bases to generate", "int", 100, low=1,
                      high=4096),
                Field("temperature", "Temperature", "float", 0.7, low=0.0,
                      high=1.3, step=0.05),
                Field("top_k", "Top-k", "int", 3, low=0, high=6)],
        call=lambda v, key: nim.evo2(
            v["sequence"], num_tokens=v["num_tokens"],
            temperature=v["temperature"], top_k=v["top_k"], key=key),
        show=lambda r: f"<pre>{html.escape(str(r['generated'])[:4000])}</pre>",
    ),
    "genmol": dict(
        title="GenMol — generate molecules from a SAFE string",
        fields=[Field("safe_smiles", "SAFE string", "text",
                      hint="e.g. C1=CC=CC=C1[*{1-5}]"),
                Field("num_molecules", "How many", "int", 30, low=1,
                      high=1000),
                Field("temperature", "Temperature", "float", 1.0, low=0.01,
                      high=10.0, step=0.1),
                Field("unique", "Drop duplicates", "bool", True)],
        call=lambda v, key: nim.genmol(
            v["safe_smiles"], num_molecules=v["num_molecules"],
            temperature=v["temperature"], unique=v["unique"], key=key),
        show=lambda r: _lines(
            m.get("smiles", m) if isinstance(m, dict) else m
            for m in r["molecules"]),
    ),
    "molmim": dict(
        title="MolMIM — optimise around a seed molecule",
        fields=[Field("smiles", "Seed SMILES", "text",
                      hint="e.g. CC(=O)OC1=CC=CC=C1C(=O)O"),
                Field("num_molecules", "How many", "int", 30, low=1,
                      high=1000),
                Field("iterations", "Iterations", "int", 10, low=1,
                      high=100)],
        call=lambda v, key: nim.molmim(
            v["smiles"], num_molecules=v["num_molecules"],
            iterations=v["iterations"], key=key),
        show=lambda r: _lines(
            m.get("smiles", m) if isinstance(m, dict) else m
            for m in r["molecules"]),
    ),
    "msa_search": dict(
        title="MSA-Search — build an alignment for one sequence",
        fields=[Field("sequence", "Protein sequence", "long",
                      hint="One sequence, 1 to 4096 residues"),
                Field("max_msa_sequences", "Depth", "int", 500, low=1,
                      high=500)],
        call=lambda v, key: nim.msa_search(
            v["sequence"], max_msa_sequences=v["max_msa_sequences"], key=key),
        show=lambda r: f"<pre>{html.escape(str(r['alignments'])[:4000])}</pre>",
    ),
    "openfold3": dict(
        title="OpenFold3 — predict a complex structure",
        fields=[Field("sequence", "Protein sequence", "long",
                      hint="One chain; 2 to 4096 residues"),
                Field("smiles", "Ligand SMILES (optional)", "text",
                      hint="Leave empty for the protein alone")],
        call=lambda v, key: nim.openfold3(
            [{"type": "protein", "sequence": v["sequence"]}]
            + ([{"type": "ligand", "smiles": v["smiles"]}]
               if v["smiles"] else []),
            key=key),
        show=lambda r: f"<pre>{html.escape(str(r['structures'])[:2000])}</pre>",
    ),
    "proteinmpnn": dict(
        title="ProteinMPNN — design sequences for a backbone",
        fields=[Field("input_pdb", "Backbone (PDB text)", "long",
                      hint="Paste the PDB, or load it on the Structure page"),
                Field("num_seq_per_target", "Sequences", "int", 4, low=1,
                      high=100),
                Field("temperature", "Sampling temperature", "float", 0.1,
                      low=0.0, high=1.0, step=0.05)],
        call=lambda v, key: nim.proteinmpnn(
            v["input_pdb"], num_seq_per_target=v["num_seq_per_target"],
            sampling_temp=(v["temperature"],), key=key),
        show=lambda r: f"<pre>{html.escape(str(r['designs'])[:4000])}</pre>",
    ),
    "rfdiffusion": dict(
        title="RFdiffusion — generate a protein backbone",
        fields=[Field("contigs", "Contigs", "text", "50-50",
                      hint="e.g. 50-50 for a 50-residue de novo backbone"),
                Field("input_pdb", "Starting structure (optional)", "long",
                      hint="Leave empty for a de novo design"),
                Field("diffusion_steps", "Steps", "int", 50, low=1, high=50)],
        call=lambda v, key: nim.rfdiffusion(
            v["contigs"], input_pdb=v["input_pdb"],
            diffusion_steps=v["diffusion_steps"], key=key),
        show=lambda r: f"<pre>{html.escape(str(r['backbone'])[:4000])}</pre>",
    ),
    "boltz2": dict(
        title="Boltz-2 — co-fold a complex, with affinity for a ligand",
        fields=[Field("sequence", "Protein sequence", "long",
                      hint="One chain"),
                Field("smiles", "Ligand SMILES (optional)", "text",
                      hint="Given one, an affinity is predicted too"),
                Field("sampling_steps", "Sampling steps", "int", 50, low=10,
                      high=1000)],
        call=lambda v, key: nim.boltz2(
            [{"id": "A", "molecule_type": "protein",
              "sequence": v["sequence"]}],
            ligands=([{"id": "L", "smiles": v["smiles"]}]
                     if v["smiles"] else []),
            sampling_steps=v["sampling_steps"], key=key),
        show=lambda r: f"<pre>{html.escape(str(r['structures'])[:2000])}</pre>",
    ),
}


class NimPanel(QWidget, JobMixin):
    """The panel for one hosted model."""

    def __init__(self, model: str, shell=None):
        super().__init__()
        self.shell = shell
        self.model = model
        try:
            self.spec = SPECS[model]
        except KeyError:
            raise KeyError(f"No panel is described for {model!r}. "
                           f"Described: {', '.join(sorted(SPECS))}")
        self.widgets = {}
        self.result = None

        lay = QVBoxLayout(self)
        head = QLabel(self.spec["title"])
        head.setObjectName("h2")
        lay.addWidget(head)
        lay.addWidget(QLabel(
            "This model runs on NVIDIA's machines, not on this computer. "
            "What you enter below is sent there over the network. It needs "
            "your own key from build.nvidia.com; the key is kept for this "
            "session only and is never written to disk."))

        box = QGroupBox("Input")
        grid = QGridLayout(box)
        grid.setColumnStretch(1, 1)
        row = 0
        self.key_edit = QLineEdit()
        self.key_edit.setEchoMode(QLineEdit.Password)
        self.key_edit.setPlaceholderText(
            "Paste your key, or set NGC_API_KEY before starting")
        grid.addWidget(QLabel("API key"), row, 0, Qt.AlignRight | Qt.AlignTop)
        grid.addWidget(self.key_edit, row, 1)
        row += 1
        for field in self.spec["fields"]:
            widget = field.build()
            self.widgets[field.key] = (field, widget)
            label = QLabel(field.label)
            label.setWordWrap(True)
            grid.addWidget(label, row, 0, Qt.AlignRight | Qt.AlignTop)
            grid.addWidget(widget, row, 1)
            row += 1
        lay.addWidget(box)

        self.button = QPushButton("Send to NVIDIA")
        self.button.clicked.connect(self.run)
        lay.addWidget(self.button)

        self.out = QTextBrowser()
        self.out.setHtml("<p style='color:#8899aa'>Nothing sent yet.</p>")
        lay.addWidget(self.out, 1)

    def values(self) -> dict:
        return {key: field.read(widget)
                for key, (field, widget) in self.widgets.items()}

    def run(self):
        values = self.values()
        key = self.key_edit.text().strip()
        call = self.spec["call"]

        def work():
            return call(values, key)

        self.run_job(work, (), self._done,
                     busy=f"Running {self.model} on NVIDIA's servers...",
                     buttons=(self.button,))

    def _done(self, result, error):
        if error:
            self.out.setHtml("<p><b>Not run.</b></p><p>"
                             + html.escape(str(error)) + "</p>")
            return
        self.result = result
        self.out.setHtml(
            "<p><b>" + html.escape(nim.MODELS.get(self.model, self.model))
            + "</b></p>"
            + self.spec["show"](result)
            + f"<p><b>Method.</b> {html.escape(result['method'])}</p>"
            + f"<p><b>What this cannot tell you.</b> "
              f"{html.escape(result['limitations'])}</p>"
            + f"<p><b>Reference.</b> {html.escape(result['reference'])}</p>")
