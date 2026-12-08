"""A catalogue of cell lines and primary cell types.

The specification lists twenty-four cell lines as examples. This holds the
ones a molecular or cell biology laboratory is likely to type, with the
context needed to stop a result being read across lines that do not share
it: organism, tissue, cell type, growth mode and the one property that most
often changes an experiment's outcome.

The `caution` field is the reason this is a catalogue and not a list of
names. "HEK293 expresses TLR4" and "HEK293 does not respond to LPS" are both
commonly assumed and the second is the one that matters; a platform that
routes a stimulation experiment to a line lacking the receptor should say so
before the experiment, not after.

Nothing here is a substitute for authentication. Identity is established by
STR profiling, not by a catalogue, and the misidentified-line note exists
because several entries below have a documented history of cross-
contamination.
"""
from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class CellLine:
    name: str
    organism: str
    tissue: str
    cell_type: str
    growth: str
    caution: str
    aliases: tuple = ()

    def as_row(self) -> dict:
        return {"cell line": self.name, "organism": self.organism,
                "tissue": self.tissue, "type": self.cell_type,
                "growth": self.growth, "watch out for": self.caution}


# name, aliases, organism, tissue, cell type, growth, caution
_LINES = [
 ("HeLa", ("HeLa S3",), "human", "cervix", "epithelial adenocarcinoma", "adherent",
  "Hypotriploid with a highly rearranged karyotype, and the most frequent contaminant of other lines; authenticate before trusting any identity-dependent result."),
 ("HEK293", ("293",), "human", "embryonic kidney", "epithelial-like, adenovirus-transformed", "adherent",
  "Neuronal rather than purely renal in expression profile, and it lacks functional TLR4, so it does not respond to LPS without transfected receptor and co-receptors."),
 ("HEK293T", ("293T", "HEK-293T"), "human", "embryonic kidney", "HEK293 with SV40 large T antigen", "adherent",
  "The large T antigen allows episomal replication of SV40-origin plasmids, which inflates transfection-based expression well above physiological levels."),
 ("HEK293F", ("FreeStyle 293-F",), "human", "embryonic kidney", "suspension-adapted HEK293", "suspension",
  "Adapted to serum-free suspension for protein production; glycosylation differs from the adherent parent."),
 ("A549", (), "human", "lung", "alveolar type II-like carcinoma", "adherent",
  "Retains surfactant production and is a common respiratory infection model, but it is a carcinoma line and its interferon responses are not those of primary epithelium."),
 ("RAW 264.7", ("RAW264.7", "RAW"), "mouse", "peritoneum", "macrophage-like, Abelson leukaemia virus-transformed", "adherent",
  "Responds strongly to LPS, but it lacks functional inflammasome responses in some sublines and differs from bone-marrow-derived macrophages in several pathways."),
 ("THP-1", ("THP1",), "human", "blood", "monocytic leukaemia", "suspension",
  "Requires PMA differentiation to become macrophage-like, and the PMA dose and rest period change the phenotype more than most treatments do."),
 ("U937", (), "human", "blood", "histiocytic lymphoma, monocyte-like", "suspension",
  "More immature than THP-1 and differentiates differently; the two are not interchangeable monocyte models."),
 ("Jurkat", ("Jurkat E6-1",), "human", "blood", "T lymphocyte leukaemia", "suspension",
  "PTEN-null, so PI3K-AKT signalling is constitutively elevated and does not reflect primary T cells."),
 ("SH-SY5Y", ("SHSY5Y",), "human", "bone marrow metastasis of neuroblastoma", "neuroblastoma, catecholaminergic", "adherent",
  "Undifferentiated cells are not neurons; retinoic acid or BDNF differentiation changes nearly every neuronal readout, so the differentiation state must be reported."),
 ("PC12", (), "rat", "adrenal medulla", "pheochromocytoma, chromaffin-like", "adherent, poorly",
  "Differentiates to a sympathetic-neuron-like state with NGF; attachment is weak and collagen coating is usually needed."),
 ("BV2", ("BV-2",), "mouse", "brain", "microglia, v-raf/v-myc immortalised", "adherent",
  "A widely used microglial model whose transcriptional response to LPS is blunted and partly divergent from primary microglia."),
 ("N9", (), "mouse", "brain", "immortalised microglia", "adherent",
  "An alternative microglial line; like BV2 it diverges from primary microglia in interferon responses."),
 ("HMC3", ("CHME3",), "human", "brain", "immortalised microglia", "adherent",
  "One of the few human microglial lines; retains some but not all microglial markers."),
 ("U87 MG", ("U87", "U-87 MG"), "human", "brain", "glioblastoma", "adherent",
  "The widely distributed U87 is of uncertain origin relative to the original isolate; the ATCC line is a glioblastoma of unknown patient origin."),
 ("U251", ("U-251 MG",), "human", "brain", "glioblastoma", "adherent",
  "Related to U373 by cross-contamination history; treat results across the two as from one line."),
 ("SK-N-SH", (), "human", "neuroblastoma", "mixed neuroblastic and substrate-adherent", "adherent",
  "The parent of SH-SY5Y, and morphologically heterogeneous; subcloning changes the phenotype."),
 ("Neuro-2a", ("N2a",), "mouse", "brain", "neuroblastoma", "adherent",
  "Differentiates with serum withdrawal, and the neurite outgrowth readout is strongly dependent on serum level."),
 ("Caco-2", (), "human", "colon", "colorectal adenocarcinoma, enterocyte-like on differentiation", "adherent",
  "Needs about three weeks post-confluence to polarise and form tight junctions; permeability data before that are not meaningful."),
 ("HCT116", (), "human", "colon", "colorectal carcinoma", "adherent",
  "Microsatellite-unstable and near-diploid with wild-type TP53, unlike most colorectal lines; a poor stand-in for the chromosomally unstable majority."),
 ("HT-29", (), "human", "colon", "colorectal adenocarcinoma", "adherent",
  "Mutant TP53 and chromosomally unstable, so it answers different questions from HCT116."),
 ("SW480", (), "human", "colon", "colorectal adenocarcinoma", "adherent",
  "Paired with SW620 from the same patient's metastasis, which makes the pair useful and makes mixing them up costly."),
 ("MCF-7", ("MCF7",), "human", "breast", "oestrogen receptor-positive adenocarcinoma", "adherent",
  "Caspase-3 null from a deletion, so apoptosis readouts based on caspase-3 activity are negative regardless of the treatment."),
 ("MDA-MB-231", (), "human", "breast", "triple-negative adenocarcinoma", "adherent",
  "Mesenchymal and highly migratory; commonly paired with MCF-7, and the two differ in far more than receptor status."),
 ("T47D", (), "human", "breast", "ductal carcinoma, hormone receptor-positive", "adherent",
  "Mutant TP53, unlike MCF-7, so a p53-dependent result will not replicate between them."),
 ("SKBR3", ("SK-BR-3",), "human", "breast", "HER2-amplified adenocarcinoma", "adherent",
  "The standard HER2-amplified model, used for trastuzumab work."),
 ("A431", (), "human", "skin", "epidermoid carcinoma", "adherent",
  "Massively EGFR-overexpressing, which is why it is used and why its EGF responses are not quantitatively physiological."),
 ("HepG2", (), "human", "liver", "hepatoblastoma", "adherent",
  "Low cytochrome P450 activity compared with primary hepatocytes, so metabolism and toxicity results understate first-pass effects."),
 ("Huh-7", ("Huh7",), "human", "liver", "hepatoma", "adherent",
  "The standard hepatitis C replication host; also metabolically unrepresentative of primary hepatocytes."),
 ("Hepa 1-6", (), "mouse", "liver", "hepatoma", "adherent",
  "A mouse hepatoma used where a syngeneic immune context is needed; like HepG2 it has low cytochrome P450 activity and understates hepatic metabolism."),
 ("3T3-L1", (), "mouse", "embryo", "preadipocyte fibroblast", "adherent",
  "Differentiates to adipocytes with a defined cocktail; over-confluent or over-passaged cells lose the capacity entirely."),
 ("NIH/3T3", ("3T3",), "mouse", "embryo", "fibroblast", "adherent",
  "Contact-inhibited and used for transformation assays; passaging past confluence selects for loss of that inhibition."),
 ("L929", (), "mouse", "connective tissue", "fibroblast", "adherent",
  "Supplies M-CSF-containing conditioned medium for macrophage differentiation, and is the standard TNF cytotoxicity target."),
 ("CHO-K1", ("CHO",), "hamster", "ovary", "epithelial-like", "adherent or suspension",
  "The workhorse for recombinant protein production; glycosylation differs from human in sialylation."),
 ("COS-7", (), "monkey", "kidney", "SV40-transformed fibroblast-like", "adherent",
  "High transient expression from SV40-origin plasmids, like HEK293T."),
 ("Vero", (), "monkey", "kidney", "epithelial", "adherent",
  "Interferon-deficient, which is why it supports so many viruses and why innate-response experiments in it are uninformative."),
 ("MDCK", (), "dog", "kidney", "epithelial", "adherent",
  "Polarises on transwells and is the standard model for epithelial transport and influenza."),
 ("HUVEC", (), "human", "umbilical vein", "primary endothelial", "adherent, primary",
  "Primary and finite: phenotype drifts within a few passages, so the passage number belongs in the methods."),
 ("hCMEC/D3", (), "human", "brain", "immortalised brain microvascular endothelium", "adherent",
  "A blood-brain barrier model with lower transendothelial resistance than the real barrier; permeability values are not physiological."),
 ("K562", (), "human", "blood", "chronic myelogenous leukaemia, erythroleukaemic", "suspension",
  "The standard NK cytotoxicity target because it lacks MHC class I."),
 ("HL-60", (), "human", "blood", "promyelocytic leukaemia", "suspension",
  "Differentiates to neutrophil-like with DMSO or to monocyte-like with PMA; the two routes give different cells."),
 ("MOLT-4", (), "human", "blood", "T lymphoblastic leukaemia", "suspension", "A T-cell leukaemia model alongside Jurkat."),
 ("Raji", (), "human", "blood", "Burkitt lymphoma B cell", "suspension",
  "EBV-positive and carrying the MYC translocation, so proliferation signalling is constitutive and it is a poor model of resting B cells."),
 ("A375", (), "human", "skin", "malignant melanoma", "adherent",
  "BRAF V600E-mutant, so it responds to BRAF inhibitors in a way that wild-type melanoma lines do not; resistance arises quickly in culture."),
 ("PANC-1", (), "human", "pancreas", "epithelioid carcinoma", "adherent",
  "KRAS G12D and TP53 mutant, and grown without the dense stroma that dominates pancreatic tumour drug penetration in vivo."),
 ("PC-3", ("PC3",), "human", "prostate", "grade IV adenocarcinoma", "adherent",
  "Androgen-independent and PTEN-null, so it does not model androgen-dependent disease."),
 ("LNCaP", (), "human", "prostate", "carcinoma, androgen-sensitive", "adherent",
  "Androgen-responsive with a mutated receptor of broadened specificity; it responds to ligands the wild-type receptor does not."),
 ("SK-OV-3", ("SKOV3",), "human", "ovary", "adenocarcinoma", "adherent",
  "TP53-null and HER2-overexpressing, so it is resistant to agents that act through p53 and unusually sensitive to HER2-directed ones."),
 ("A2780", (), "human", "ovary", "carcinoma", "adherent", "Used with its cisplatin-resistant derivatives for resistance work."),
 ("HT1080", (), "human", "connective tissue", "fibrosarcoma", "adherent", "High matrix metalloproteinase activity; an invasion-assay standard."),
 ("SH-EP", (), "human", "neuroblastoma", "substrate-adherent subclone of SK-N-SH", "adherent", "The non-neuronal counterpart to SH-SY5Y from the same parent."),
 ("ARPE-19", (), "human", "eye", "retinal pigment epithelium", "adherent", "Loses pigmentation and some RPE markers with passage."),
 ("Y79", (), "human", "eye", "retinoblastoma", "suspension",
  "RB1-null and grown in suspension, so adhesion-dependent assays do not transfer to it without substrate coating."),
 ("C2C12", (), "mouse", "muscle", "myoblast", "adherent",
  "Differentiates to myotubes on serum withdrawal; over-confluence before induction gives poor fusion."),
 ("H9c2", (), "rat", "heart", "cardiomyoblast", "adherent", "Cardiac-like but not contractile; not a substitute for primary cardiomyocytes."),
 ("INS-1", ("INS-1E",), "rat", "pancreas", "insulinoma, beta-cell-like", "adherent", "Glucose-responsive insulin secretion is passage-sensitive."),
 ("MIN6", (), "mouse", "pancreas", "insulinoma", "adherent", "Mouse beta-cell model; secretion declines with passage."),
 ("CaSki", (), "human", "cervix", "epidermoid carcinoma", "adherent",
  "Carries roughly 600 integrated HPV16 copies, far more than clinical lesions, so viral gene expression is not representative."),
 ("SiHa", (), "human", "cervix", "squamous carcinoma", "adherent", "HPV16-positive, with fewer viral copies than CaSki."),
 ("NCI-H460", ("H460",), "human", "lung", "large cell carcinoma", "adherent",
  "Fast-growing with wild-type TP53, which makes it unusually sensitive in cytotoxicity screens relative to most NSCLC lines."),
 ("Calu-3", (), "human", "lung", "airway epithelial adenocarcinoma", "adherent",
  "Polarises at air-liquid interface and is used for airway barrier and respiratory virus work."),
 ("BEAS-2B", (), "human", "lung", "immortalised bronchial epithelium", "adherent",
  "Non-tumour bronchial epithelium, but SV40-immortalised and serum-sensitive."),
 ("16HBE", ("16HBE14o-",), "human", "lung", "immortalised bronchial epithelium", "adherent", "Forms tight junctions; used for barrier work."),
 ("Neuro-2a N1E-115", ("N1E-115",), "mouse", "brain", "neuroblastoma", "adherent", "Differentiates with DMSO or serum withdrawal."),
 ("Primary cortical neurons", ("cortical neurons", "primary neurons", "neurons"), "rodent, usually", "cortex", "primary post-mitotic neurons", "adherent, primary",
  "Non-dividing and finite; glial contamination changes every readout, so the culture purity belongs in the methods."),
 ("Primary hippocampal neurons", ("hippocampal neurons",), "rodent, usually", "hippocampus", "primary post-mitotic neurons", "adherent, primary",
  "Density-dependent survival: the plating density affects synapse number more than most treatments."),
 ("Primary astrocytes", ("astrocytes",), "rodent or human", "brain", "primary glia", "adherent, primary",
  "Serum culture pushes astrocytes toward a reactive phenotype, so the serum condition is part of the result."),
 ("Primary microglia", ("microglia",), "rodent or human", "brain", "primary resident macrophages", "adherent, primary",
  "Isolation itself activates microglia; the time between isolation and treatment changes the baseline substantially."),
 ("Bone marrow-derived macrophages", ("BMDM",), "mouse", "bone marrow", "primary differentiated macrophages", "adherent, primary",
  "The M-CSF source, L929 conditioned medium or recombinant, changes the resulting phenotype."),
 ("Peripheral blood mononuclear cells", ("PBMC",), "human", "blood", "mixed primary leukocytes", "suspension, primary",
  "A mixture, not a cell type: donor variation is large and the composition must be measured, not assumed."),
 ("Primary T cells", ("CD3+ T cells",), "human or mouse", "blood or spleen", "primary lymphocytes", "suspension, primary",
  "Require activation to proliferate; the activation method shapes the differentiation state."),
 ("Primary B cells", (), "human or mouse", "blood or spleen", "primary lymphocytes", "suspension, primary",
  "Die within days without stimulation, so any multi-day readout is measuring survival as much as the treatment under test."),
 ("Primary fibroblasts", ("dermal fibroblasts",), "human or rodent", "skin or lung", "primary mesenchymal", "adherent, primary",
  "Senesce after a limited number of population doublings; late passages behave differently in every assay."),
 ("Primary endothelial cells", (), "human", "various vessels", "primary endothelium", "adherent, primary",
  "Vessel bed of origin matters: arterial, venous and microvascular endothelium differ substantially."),
 ("Human induced pluripotent stem cells", ("iPSC", "hiPSC"), "human", "reprogrammed somatic", "pluripotent stem cells", "adherent, colony",
  "Line-to-line variability in differentiation propensity is large; isogenic controls matter more than in any immortalised line."),
 ("Embryonic stem cells", ("ESC", "mESC", "hESC"), "human or mouse", "inner cell mass", "pluripotent stem cells", "adherent, colony",
  "Mouse and human pluripotency states differ; media and markers are not interchangeable."),
 ("Mesenchymal stromal cells", ("MSC",), "human or rodent", "marrow, adipose, cord", "multipotent stromal", "adherent, primary",
  "Defined by a marker panel and trilineage differentiation, not by source alone; potency declines with passage."),
 ("Intestinal organoids", ("gut organoids",), "human or mouse", "intestine", "stem-cell-derived 3D epithelium", "3D in matrix",
  "Matrix batch and lumen polarity affect exposure; apical treatments usually need microinjection or reversed polarity."),
 ("Cerebral organoids", ("brain organoids",), "human", "iPSC-derived", "3D neural tissue", "3D suspension",
  "Variable between batches and lacking vasculature, so the core becomes necrotic past a certain size."),
 ("Cardiac organoids", ("cardiac spheroids",), "human", "iPSC-derived", "3D cardiac tissue", "3D suspension",
  "Immature relative to adult myocardium in electrophysiology and metabolism."),
]


CELL_LINES: dict[str, CellLine] = {}
for _n, _a, _o, _t, _c, _g, _w in _LINES:
    _key = _n.lower()
    if _key in CELL_LINES:
        raise RuntimeError(f"duplicate cell line: {_n}")
    CELL_LINES[_key] = CellLine(name=_n, organism=_o, tissue=_t, cell_type=_c,
                                growth=_g, caution=_w, aliases=tuple(_a))

#: Every spelling that should route a query to a cell line.
CELL_LINE_TERMS = sorted(
    {name for name in CELL_LINES}
    | {a.lower() for line in CELL_LINES.values() for a in line.aliases})


def get(name: str) -> CellLine | None:
    key = str(name or "").strip().lower()
    if key in CELL_LINES:
        return CELL_LINES[key]
    for line in CELL_LINES.values():
        if key in (a.lower() for a in line.aliases):
            return line
    return None


_PUNCT = re.compile(r"[^a-z0-9]+")


def _squash(text: str) -> str:
    return _PUNCT.sub("", str(text).lower())


def find(query: str, limit: int = 20) -> list[CellLine]:
    """Cell lines matching a query, tolerant of punctuation.

    People write RAW264.7, RAW 264.7 and RAW-264.7 for the same line, so
    matching ignores spacing and punctuation entirely.
    """
    text = str(query or "").strip().lower()
    if not text:
        return []
    squashed = _squash(text)
    scored = []
    for line in CELL_LINES.values():
        keys = [line.name.lower(), *(a.lower() for a in line.aliases)]
        score = 0
        for key in keys:
            flat = _squash(key)
            if squashed == flat:
                score = max(score, 100)
            elif flat and flat in squashed:
                score = max(score, 60)
            elif squashed and squashed in flat:
                score = max(score, 40)
        if not score and text in (line.tissue + " " + line.cell_type).lower():
            score = 10
        if score:
            scored.append((score, line.name, line))
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [line for _s, _n, line in scored[:limit]]


def statistics() -> dict:
    organisms: dict[str, int] = {}
    for line in CELL_LINES.values():
        organisms[line.organism] = organisms.get(line.organism, 0) + 1
    primary = sum(1 for line in CELL_LINES.values() if "primary" in line.growth)
    return {"total": len(CELL_LINES), "by_organism": dict(sorted(organisms.items())),
            "primary_or_stem": primary,
            "immortalised": len(CELL_LINES) - primary}


AUTHENTICATION_NOTE = (
    "A catalogue entry is context, not identity. Cell line identity is "
    "established by STR profiling against a reference database, and several "
    "lines in wide use have a documented history of cross-contamination. "
    "Nothing here authenticates a vial on a bench.")
