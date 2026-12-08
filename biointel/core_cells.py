"""BIOINTELLIGENCE — cell model and stimulus reference data (section 7).

A curated reference table for planning a stimulation experiment: what each cell
line is, which pathways a stimulus engages, and the usual working ranges.

Every concentration and time here is a STARTING POINT taken from common
practice, not a measured optimum for your cells. Titrate in your own system.
The module never predicts what the cells will do.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class CellModel:
    name: str
    species: str
    tissue: str
    description: str
    notes: str = ""
    receptors: list[str] = field(default_factory=list)
    common_uses: list[str] = field(default_factory=list)
    cautions: str = ""


CELL_MODELS = [
    CellModel("HEK293 / HEK293T", "Human", "Embryonic kidney (neuronal character)",
              "Easy to transfect, grows fast, expresses little endogenously — the standard "
              "host for over-expressing a receptor and studying it in isolation.",
              "293T adds SV40 large T antigen, which boosts episomal plasmid replication.",
              ["Low endogenous GPCR and cytokine receptor levels"],
              ["Receptor over-expression", "Reporter assays", "Protein production",
               "Lentivirus packaging (293T)"],
              "Despite the name it has neuronal characteristics, not kidney epithelial ones. "
              "Results here say what a receptor can do when over-expressed, not what it does "
              "at native levels."),
    CellModel("HeLa", "Human", "Cervical adenocarcinoma",
              "The original immortal human line. Robust, flat, easy to image.",
              "HPV-18 integrated; p53 is degraded by E6 and Rb inhibited by E7.",
              ["TNFR1", "IFNAR", "EGFR"],
              ["Imaging and cell biology", "Infection models", "Autophagy", "Cell cycle"],
              "p53 is functionally inactive, so anything downstream of p53 behaves abnormally. "
              "Heavily drifted between labs — your HeLa is not the same as theirs."),
    CellModel("A549", "Human", "Lung adenocarcinoma (alveolar type II)",
              "The standard respiratory epithelial model; produces surfactant.",
              "KRAS G12S mutant, LKB1 (STK11) null, p53 wild-type.",
              ["TLR3", "IFNAR", "TNFR1", "EGFR"],
              ["Respiratory infection and virus work", "Inflammation", "Lung cancer biology"],
              "LKB1 loss distorts AMPK and mTOR signalling — relevant if that is your pathway."),
    CellModel("MCF-7", "Human", "Breast adenocarcinoma",
              "Oestrogen receptor positive, hormone responsive, luminal A-like.",
              "ER+, PR+, HER2-, p53 wild-type, caspase-3 null.",
              ["ERα", "PR", "IGF1R", "EGFR (low)"],
              ["Hormone signalling", "Endocrine therapy resistance", "Proliferation assays"],
              "Caspase-3 is deleted, so apoptosis assays that read caspase-3 activity will be "
              "misleading. Use phenol-red-free medium with charcoal-stripped serum for any "
              "oestrogen experiment — standard medium contains oestrogenic compounds."),
    CellModel("MDA-MB-231", "Human", "Breast adenocarcinoma",
              "Triple-negative, mesenchymal, highly invasive.",
              "ER-, PR-, HER2-, KRAS G13D, BRAF G464V, p53 R280K mutant.",
              ["EGFR", "TGFβR", "CXCR4"],
              ["Invasion and migration", "EMT", "Triple-negative breast cancer"],
              "p53 is mutant, not null — it has gain-of-function activity."),
    CellModel("RAW 264.7", "Mouse", "Macrophage (BALB/c, leukaemia virus transformed)",
              "The workhorse macrophage line for innate immunity and inflammation.",
              "Responds strongly to LPS; produces NO via iNOS.",
              ["TLR4/MD2/CD14", "TLR2", "TLR3", "IFNGR", "TNFR"],
              ["LPS stimulation", "NF-κB signalling", "Nitric oxide and iNOS",
               "Cytokine release", "Phagocytosis"],
              "Scrape rather than trypsinise. It is transformed and does not polarise exactly "
              "like primary bone-marrow-derived macrophages — confirm key findings in BMDMs."),
    CellModel("THP-1", "Human", "Monocytic leukaemia",
              "Human monocyte line; differentiates to a macrophage-like state with PMA.",
              "PMA differentiation is required before most macrophage work.",
              ["TLR4", "TLR2", "NLRP3 inflammasome", "CD14"],
              ["Human innate immunity", "Inflammasome and IL-1β", "Monocyte-macrophage "
               "differentiation"],
              "PMA itself activates PKC and NF-κB strongly. Rest the cells for 24-72 h after "
              "PMA removal or the baseline is already stimulated — this is the single most "
              "common THP-1 mistake."),
    CellModel("Jurkat", "Human", "T-cell leukaemia",
              "CD4+ T-cell line used for TCR signalling.",
              "PTEN null, so PI3K-AKT signalling is constitutively elevated.",
              ["TCR/CD3", "CD28", "IL-2R"],
              ["TCR signalling", "T-cell activation", "HIV entry studies"],
              "PTEN loss means AKT conclusions do not transfer to primary T cells."),
    CellModel("SH-SY5Y", "Human", "Neuroblastoma (bone marrow metastasis)",
              "Differentiates towards a dopaminergic neuronal phenotype with retinoic acid.",
              "Catecholaminergic; expresses tyrosine hydroxylase and DAT when differentiated.",
              ["TrkA/TrkB", "D2 receptor", "nAChR"],
              ["Neurotoxicity", "Parkinson's models", "Neuronal differentiation"],
              "Undifferentiated cells are proliferating neuroblastoma, not neurons. State the "
              "differentiation protocol and confirm it with markers."),
    CellModel("PC12", "Rat", "Adrenal pheochromocytoma",
              "Stops dividing and grows neurites in response to NGF — the classic model of "
              "neuronal differentiation.",
              "Needs collagen-coated plates and horse serum.",
              ["TrkA (NGF)", "p75NTR", "nAChR"],
              ["NGF signalling and MAPK", "Neurite outgrowth", "Catecholamine release"],
              "Loosely adherent; differentiated cells detach easily."),
    CellModel("Primary BMDM", "Mouse", "Bone-marrow-derived macrophage",
              "Primary macrophages differentiated with M-CSF or L929 medium over 6-7 days.",
              "Not transformed — closer to real macrophage biology than a cell line.",
              ["TLR family", "IFNGR", "IL-4Rα", "TNFR"],
              ["M1 and M2 polarisation", "Inflammasome", "Authentic innate responses"],
              "Finite lifespan, donor-to-donor variation, and the differentiation protocol "
              "itself changes the phenotype. Report the M-CSF source and day of use."),
    CellModel("HUVEC", "Human", "Umbilical vein endothelium",
              "Primary endothelial cells for vascular biology.",
              "Needs endothelial growth medium; senesces after a few passages.",
              ["VEGFR2", "TNFR1", "TLR4", "Notch"],
              ["Angiogenesis", "Endothelial activation", "Leukocyte adhesion",
               "Barrier function"],
              "Use below passage 6 and report donor and passage — behaviour changes fast."),
    CellModel("Caco-2", "Human", "Colorectal adenocarcinoma",
              "Forms a polarised monolayer with tight junctions over about 21 days — the "
              "standard intestinal barrier and permeability model.",
              "Measure TEER to confirm the barrier before using it.",
              ["TLR4 (low)", "EGFR", "Transporters: P-gp, PEPT1"],
              ["Intestinal permeability", "Drug absorption", "Barrier integrity"],
              "Needs about 21 days to differentiate. Using it earlier measures a colon cancer "
              "cell, not an intestinal barrier."),
    CellModel("C2C12", "Mouse", "Myoblast",
              "Fuses into multinucleated myotubes in low-serum medium.",
              "Switch to 2% horse serum to differentiate.",
              ["IGF1R", "Insulin receptor", "TNFR"],
              ["Myogenesis", "Muscle insulin signalling", "Atrophy and hypertrophy"],
              "Keep below 70% confluence before differentiating or fusion is poor."),
    CellModel("3T3-L1", "Mouse", "Pre-adipocyte",
              "Differentiates into adipocytes with the IBMX / dexamethasone / insulin cocktail.",
              "Differentiation takes 8-10 days; confirm with Oil Red O.",
              ["Insulin receptor", "β-adrenergic receptors", "TNFR"],
              ["Adipogenesis", "Insulin resistance", "Lipolysis"],
              "Must reach full confluence and then be left two days before induction."),
]


@dataclass
class Stimulus:
    name: str
    category: str
    target: str
    pathway: str
    typical_conc: str
    typical_time: str
    readouts: list[str] = field(default_factory=list)
    controls: str = ""
    notes: str = ""


STIMULI = [
    Stimulus("LPS (lipopolysaccharide)", "PAMP", "TLR4 / MD-2 / CD14",
             "MyD88 → IRAK → NF-κB; TRIF → IRF3",
             "10-1000 ng/mL (100 ng/mL is a common start)", "15 min (signalling) to 24 h (cytokines)",
             ["p-IκBα, p-p65", "TNF-α, IL-6, IL-1β", "iNOS / NO (mouse)", "NF-κB reporter"],
             "Untreated cells; a TLR4 inhibitor (TAK-242) or TLR4-knockout cells to prove "
             "the receptor is responsible.",
             "Serotype and purity matter — 'ultrapure' LPS avoids TLR2 contamination. "
             "Human and mouse cells differ: mouse macrophages make NO, human ones largely "
             "do not."),
    Stimulus("TNF-α", "Cytokine", "TNFR1 / TNFR2",
             "NF-κB, MAPK; caspase-8 when NF-κB is blocked",
             "1-100 ng/mL (10 ng/mL typical)", "5-30 min signalling; 6-24 h transcription",
             ["p-p65 (Ser536)", "IκBα degradation", "NF-κB target genes", "Cell death with "
              "cycloheximide"],
             "Vehicle (carrier protein buffer); IKK inhibitor or TNFR-blocking antibody.",
             "IκBα degradation peaks around 5-15 min and then recovers — miss that window "
             "and the response looks absent."),
    Stimulus("IL-6", "Cytokine", "IL-6R / gp130", "JAK1 → STAT3",
             "10-100 ng/mL", "15-30 min for p-STAT3",
             ["p-STAT3 (Tyr705)", "SOCS3 induction", "STAT3 reporter"],
             "Vehicle; a JAK inhibitor (ruxolitinib) to confirm the route.",
             "Most cells need soluble IL-6Rα for trans-signalling — add it if the cells lack "
             "membrane IL-6R, or nothing will happen."),
    Stimulus("IFN-γ", "Cytokine", "IFNGR1/2", "JAK1/JAK2 → STAT1",
             "1-100 ng/mL (10 ng/mL typical)", "30 min (p-STAT1) to 24 h (MHC II)",
             ["p-STAT1 (Tyr701)", "CXCL9/10/11", "MHC class II", "iNOS with LPS"],
             "Vehicle; STAT1-knockout or JAK inhibitor.",
             "Species-specific — human IFN-γ does not act on mouse cells."),
    Stimulus("IL-4", "Cytokine", "IL-4Rα / γc", "JAK → STAT6",
             "10-50 ng/mL", "15-30 min signalling; 24-48 h polarisation",
             ["p-STAT6", "Arg1, Ym1, Fizz1 (mouse)", "CD206, CD163 (human)"],
             "Vehicle; unpolarised cells run in parallel.",
             "The classic M2 polarisation stimulus. M1/M2 is a simplification of a continuum "
             "— report the markers you measured rather than the label."),
    Stimulus("TGF-β1", "Growth factor", "TGFβRI / TGFβRII", "SMAD2/3",
             "1-10 ng/mL", "30-60 min (p-SMAD) to 48-72 h (EMT)",
             ["p-SMAD2 (Ser465/467)", "SMAD reporter", "α-SMA, fibronectin", "E-cadherin loss"],
             "Vehicle (acidified BSA); SB-431542 receptor inhibitor.",
             "Serum contains latent TGF-β — serum-starve first or the baseline is already "
             "stimulated."),
    Stimulus("EGF", "Growth factor", "EGFR (ErbB1)", "RAS → RAF → MEK → ERK; PI3K-AKT",
             "1-100 ng/mL (10-50 typical)", "5-15 min for p-ERK",
             ["p-EGFR", "p-ERK1/2", "p-AKT (Ser473)", "Proliferation"],
             "Vehicle; serum-starved untreated cells; an EGFR inhibitor (erlotinib).",
             "p-ERK peaks around 5-10 min and falls fast. Serum-starve 4-24 h first, "
             "otherwise there is no window to see."),
    Stimulus("Insulin", "Hormone", "Insulin receptor / IGF1R",
             "IRS → PI3K → AKT → GLUT4, mTOR",
             "1-100 nM (10 nM typical)", "5-30 min",
             ["p-AKT (Ser473, Thr308)", "p-GSK3β", "p-S6", "Glucose uptake"],
             "Vehicle; serum-starved cells; wortmannin or LY294002.",
             "Above about 10 nM insulin also hits IGF1R. Serum starvation is essential."),
    Stimulus("PMA (phorbol ester)", "Chemical", "Protein kinase C", "PKC → MAPK, NF-κB, AP-1",
             "1-100 ng/mL; THP-1 differentiation 5-100 ng/mL", "15 min to 72 h",
             ["p-ERK", "NF-κB activation", "THP-1 adherence", "Oxidative burst"],
             "DMSO vehicle at the same final concentration.",
             "A blunt, very strong activator that bypasses receptors entirely. Useful as a "
             "positive control, poor as a physiological stimulus."),
    Stimulus("Forskolin", "Chemical", "Adenylate cyclase", "cAMP → PKA → CREB",
             "1-50 µM (10 µM typical)", "5-30 min",
             ["cAMP level", "p-CREB (Ser133)", "CRE reporter"],
             "DMSO vehicle; IBMX co-treatment to block phosphodiesterases.",
             "Receptor-independent, so it is the standard positive control for any "
             "Gs-coupled GPCR experiment."),
    Stimulus("Dexamethasone", "Hormone", "Glucocorticoid receptor",
             "GR translocation → GRE transcription; NF-κB repression",
             "10 nM - 1 µM", "1-24 h (often 24 h)",
             ["GR nuclear translocation", "GILZ, FKBP5 induction", "Cytokine suppression"],
             "Ethanol or DMSO vehicle; RU-486 antagonist.",
             "Use charcoal-stripped serum — normal serum contains corticosteroids."),
    Stimulus("H₂O₂ (oxidative stress)", "Chemical", "Non-specific oxidation",
             "NRF2, MAPK, apoptosis at high dose",
             "10-500 µM (titrate — strongly cell dependent)", "15 min to 24 h",
             ["ROS (DCFDA)", "NRF2 target genes (HMOX1, NQO1)", "p-JNK, p-p38",
              "Viability"],
             "Untreated cells; N-acetylcysteine as an antioxidant control.",
             "Medium composition, cell density and catalase activity all change the effective "
             "dose dramatically. A dose that kills one line barely affects another — always "
             "titrate."),
    Stimulus("Tunicamycin", "Chemical", "N-glycosylation block", "ER stress / unfolded "
             "protein response",
             "0.1-5 µg/mL", "4-24 h",
             ["BiP/GRP78", "CHOP", "XBP1 splicing", "p-eIF2α"],
             "DMSO vehicle; thapsigargin as an alternative ER stressor.",
             "Cytotoxic over time — separate the UPR from cell death with a time course."),
    Stimulus("Poly(I:C)", "PAMP", "TLR3, MDA5, RIG-I", "TRIF → IRF3 → type I interferon",
             "1-25 µg/mL (transfected for cytosolic sensing)", "4-24 h",
             ["IFN-β", "ISGs (ISG15, MX1)", "p-IRF3", "p-STAT1"],
             "Vehicle; transfection reagent alone when transfecting.",
             "Added to the medium it engages endosomal TLR3; transfected it hits cytosolic "
             "RIG-I/MDA5. These are different experiments — say which you did."),
    Stimulus("ATP (inflammasome)", "Chemical", "P2X7", "NLRP3 inflammasome → caspase-1 → IL-1β",
             "1-5 mM", "30 min to 1 h, after priming",
             ["IL-1β release", "Caspase-1 cleavage", "ASC speck formation", "LDH release"],
             "Unprimed cells; a caspase-1 inhibitor (YVAD); NLRP3 inhibitor MCC950.",
             "Needs LPS priming first (signal 1) — ATP alone does almost nothing. This "
             "two-signal requirement is the point of the experiment."),
    Stimulus("Retinoic acid", "Hormone", "RAR / RXR", "Nuclear receptor transcription",
             "1-10 µM", "3-7 days for differentiation",
             ["Neurite outgrowth (SH-SY5Y)", "Differentiation markers", "RARE reporter"],
             "DMSO vehicle, protected from light.",
             "Light- and oxygen-sensitive; prepare fresh and work in the dark."),
    Stimulus("NGF", "Growth factor", "TrkA / p75NTR", "MAPK (sustained ERK), PI3K-AKT",
             "25-100 ng/mL", "5 min (signalling) to 7 days (neurites)",
             ["p-TrkA", "sustained p-ERK", "Neurite length", "GAP-43"],
             "Vehicle; K252a Trk inhibitor.",
             "The classic PC12 experiment: NGF gives sustained ERK and differentiation, EGF "
             "gives transient ERK and proliferation — same kinase, different duration, "
             "opposite outcome."),
    Stimulus("Thapsigargin", "Chemical", "SERCA calcium pump",
             "ER calcium depletion → UPR, store-operated calcium entry",
             "0.1-5 µM", "15 min (calcium) to 24 h (UPR)",
             ["Cytosolic Ca²⁺ (Fura-2)", "BiP, CHOP", "XBP1 splicing"],
             "DMSO vehicle.",
             "Irreversible. Used both as a calcium tool and an ER stressor — be clear which."),
]

STIMULUS_CATEGORIES = ["PAMP", "Cytokine", "Growth factor", "Hormone", "Chemical"]

PATHWAY_READOUTS = {
    "NF-κB": ["p-IκBα", "IκBα degradation", "p-p65 Ser536", "p65 nuclear translocation",
              "NF-κB luciferase reporter", "TNF-α / IL-6 / IL-1β"],
    "MAPK / ERK": ["p-ERK1/2 (Thr202/Tyr204)", "p-MEK1/2", "c-Fos, EGR1"],
    "p38 / JNK": ["p-p38 (Thr180/Tyr182)", "p-JNK", "p-c-Jun"],
    "PI3K-AKT-mTOR": ["p-AKT (Ser473, Thr308)", "p-GSK3β", "p-S6 (Ser235/236)", "p-4E-BP1"],
    "JAK-STAT": ["p-STAT1 Tyr701", "p-STAT3 Tyr705", "p-STAT6", "SOCS1/3"],
    "TGF-β / SMAD": ["p-SMAD2 Ser465/467", "p-SMAD3", "SMAD4 translocation", "SERPINE1"],
    "cAMP / PKA": ["cAMP level", "p-CREB Ser133", "CRE reporter"],
    "Calcium": ["Fura-2 or Fluo-4 ratio", "NFAT translocation", "Calcineurin activity"],
    "Oxidative stress / NRF2": ["DCFDA", "NRF2 nuclear translocation", "HMOX1, NQO1"],
    "ER stress / UPR": ["BiP/GRP78", "CHOP", "XBP1 splicing", "p-eIF2α", "ATF4"],
    "Apoptosis": ["Cleaved caspase-3/7", "Cleaved PARP", "Annexin V / PI", "TUNEL",
                  "Cytochrome c release"],
    "Cell cycle": ["Propidium iodide DNA content", "EdU or BrdU", "Cyclin D1, p21, p27"],
}


def find_cell(name: str) -> CellModel | None:
    n = (name or "").lower()
    return next((c for c in CELL_MODELS if n in c.name.lower()), None)


def find_stimulus(name: str) -> Stimulus | None:
    n = (name or "").lower()
    return next((s for s in STIMULI if n in s.name.lower()), None)


def suggest_readouts(pathway: str) -> list[str]:
    for k, v in PATHWAY_READOUTS.items():
        if pathway.lower() in k.lower():
            return v
    return []


def dose_series(low: float, high: float, n: int = 6, log: bool = True) -> list[float]:
    """A dose series for a titration — log spacing by default, as is standard."""
    import numpy as np
    if n < 2:
        return [high]
    if log and low > 0:
        return [float(x) for x in np.logspace(np.log10(low), np.log10(high), n)]
    return [float(x) for x in np.linspace(low, high, n)]
