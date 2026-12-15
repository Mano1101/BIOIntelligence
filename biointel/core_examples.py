"""Example data for every page, so nothing has to be found before testing.

One registry, keyed by the panel class. Each entry says which of that panel's
own fields to fill and with what, and may ask for a file to be generated
first. A single button in the header applies the entry for whatever page is
open, so the button is always in the same place and no panel needs its own.

Every example is synthetic and says so. The numbers are made to exercise the
code, not to be looked up: a result computed from them is a demonstration
that the page works, not a finding about any real gene, cell or compound.
"""
from __future__ import annotations

import math
import os
import random
import tempfile

BANNER = ("Example data: synthetic, generated for testing. Any result from it "
          "demonstrates that the page runs; it is not a finding.")

TP53_CDS = (
    "ATGGAGGAGCCGCAGTCAGATCCTAGCGTCGAGCCCCCTCTGAGTCAGGAAACATTTTCAGACCTATGGAAACTA"
    "CTTCCTGAAAACAACGTTCTGTCCCCCTTGCCGTCCCAAGCAATGGATGATTTGATGCTGTCCCCGGACGATATT"
    "GAACAATGGTTCACTGAAGACCCAGGTCCAGATGAAGCTCCCAGAATGCCAGAGGCTGCTCCCCGCGTGGCCCCT"
    "GCACCAGCAGCTCCTACACCGGCGGCCCCTGCACCAGCCCCCTCCTGGCCCCTGTCATCTTCTGTCCCTTCCCAG"
    "AAAACCTACCAGGGCAGCTACGGTTTCCGTCTGGGCTTCTTGCATTCTGGGACAGCCAAGTCTGTGACTTGCACG")

PROTEIN = ("MEEPQSDPSVEPPLSQETFSDLWKLLPENNVLSPLPSQAMDDLMLSPDDIEQWFTEDPGPDEAPRM"
           "PEAAPRVAPAPAAPTPAAPAPAPSWPLSSSVPSQKTYQGSYGFRLGFLHSGTAKSVTCTYSPALNKM")

PEPTIDE = "CYIQNCPLG"
GUIDE = "GACCTGGAGTTCGACTACAA"
PRIMER_F = "ATGGAGGAGCCGCAGTCAGA"
PRIMER_R = "AGGGGCCACGCGGGGAGCAG"
SMILES = "CC(=O)OC1=CC=CC=C1C(=O)O"          # aspirin
GENES = ["TP53", "MDM2", "CDKN1A", "BAX", "ATM", "CHEK2", "BRCA1", "RAD51"]

_MSA = (">seq_a synthetic example\n" + TP53_CDS[:150] +
        "\n>seq_b synthetic example\n" + TP53_CDS[:60] + "ATG" + TP53_CDS[63:150] +
        "\n>seq_c synthetic example\n" + TP53_CDS[:90] + "GCA" + TP53_CDS[93:150] + "\n")

_ENZYME = "\n".join(f"{t}\t{30 * (1 - math.exp(-0.12 * t)):.3f}"
                    for t in (0, 1, 2, 4, 6, 8, 10, 15, 20, 30))

_DOSE = "\n".join(f"{c}\t{100 / (1 + (c / 1.2) ** 1.4):.2f}"
                  for c in (0.01, 0.03, 0.1, 0.3, 1, 3, 10, 30))

_GROUPS = ("control\t101\t98\t105\t99\t103\t97\n"
           "treated\t118\t122\t115\t120\t124\t117\n")

_AB_HEAVY = ("QVQLVQSGAEVKKPGASVKVSCKASGYTFTSYGISWVRQAPGQGLEWMGWISAYNGNTNYAQ"
             "KLQGRVTMTTDTSTSTAYMELRSLRSDDTAVYYCARDYYGSGSFDYWGQGTLVTVSS")

_AB_LIGHT = ("DIQMTQSPSSLSASVGDRVTITCRASQSISSYLNWYQQKPGKAPKLLIYAASSLQSGVPSRF"
             "SGSGSGTDFTLTISSLQPEDFATYYCQQSYSTPLTFGGGTKVEIK")

_BOOL = ("damage = damage\n"
         "p53 = damage and not mdm2\n"
         "mdm2 = p53\n"
         "p21 = p53\n"
         "arrest = p21\n")

_FOLDER = None


def folder() -> str:
    """Where generated example files go. Made once, reused."""
    global _FOLDER
    if _FOLDER is None or not os.path.isdir(_FOLDER):
        _FOLDER = os.path.join(tempfile.gettempdir(), "biointel_examples")
        os.makedirs(_FOLDER, exist_ok=True)
    return _FOLDER


# ------------------------------------------------------------ file makers
def _write(name: str, text: str) -> str:
    path = os.path.join(folder(), name)
    if not os.path.exists(path):
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
    return path


def fasta() -> str:
    return _write("example_sequences.fasta",
                  f">TP53_fragment synthetic example\n{TP53_CDS}\n"
                  f">TP53_variant synthetic example\n"
                  f"{TP53_CDS[:200]}A{TP53_CDS[201:]}\n")


def protein_fasta() -> str:
    return _write("example_protein.fasta",
                  f">p53_fragment synthetic example\n{PROTEIN}\n")


def counts_csv() -> str:
    rng = random.Random(4)
    rows = ["gene,control_1,control_2,control_3,treated_1,treated_2,treated_3"]
    for gene in GENES + [f"GENE{i:03d}" for i in range(1, 60)]:
        base = rng.randint(50, 4000)
        up = gene in ("TP53", "CDKN1A", "BAX")
        factor = 3.0 if up else (0.3 if gene == "MDM2" else 1.0)
        values = [max(0, int(rng.gauss(base, base * 0.12))) for _ in range(3)]
        values += [max(0, int(rng.gauss(base * factor, base * 0.12)))
                   for _ in range(3)]
        rows.append(gene + "," + ",".join(str(v) for v in values))
    return _write("example_counts.csv", "\n".join(rows) + "\n")


def qpcr_csv() -> str:
    rng = random.Random(7)
    rows = ["sample,group,target,ct"]
    for group in ("control", "treated"):
        for replicate in range(1, 4):
            for target, shift in (("GAPDH", 0.0), ("TP53", -1.8 if group == "treated" else 0.0),
                                  ("MDM2", 1.2 if group == "treated" else 0.0)):
                base = 22.0 if target == "GAPDH" else 25.0
                rows.append(f"{group}_{replicate},{group},{target},"
                            f"{base + shift + rng.gauss(0, 0.15):.2f}")
    return _write("example_qpcr.csv", "\n".join(rows) + "\n")


def standard_curve_csv() -> str:
    rows = ["quantity,ct"]
    for power in range(6, 0, -1):
        quantity = 10 ** power
        ct = 40 - 3.32 * math.log10(quantity)
        rows.append(f"{quantity},{ct:.2f}")
    return _write("example_standard_curve.csv", "\n".join(rows) + "\n")


def assay_csv() -> str:
    rows = ["concentration,absorbance"]
    for conc in (0, 125, 250, 500, 1000, 1500, 2000):
        rows.append(f"{conc},{0.04 + conc * 0.00045:.4f}")
    return _write("example_standard_assay.csv", "\n".join(rows) + "\n")


def gel_image() -> str:
    path = os.path.join(folder(), "example_gel.png")
    if os.path.exists(path):
        return path
    import numpy as np
    from PIL import Image
    ladder = [10000, 5000, 3000, 2000, 1000, 500]
    lanes = [ladder, [4000, 1500], [2500], [900, 650], [1200]]
    height, width = 400, 60 * len(lanes) + 20
    image = np.full((height, width), 20.0)
    rng = np.random.default_rng(4)
    for index, sizes in enumerate(lanes):
        x0 = 20 + index * 60
        image[:, x0:x0 + 35] += 12
        for bp in sizes:
            y = int(30 + (math.log10(bp) - 4.3) / -0.0075)
            for dy in range(-3, 4):
                image[y + dy, x0:x0 + 35] += 120 * math.exp(-(dy ** 2) / 4)
    image += rng.normal(0, 3, image.shape)
    Image.fromarray(np.clip(image, 0, 255).astype("uint8")).save(path)
    return path


def crispr_reference() -> str:
    path = os.path.join(folder(), "example_reference.fasta")
    if os.path.exists(path):
        return path
    rng = random.Random(21)
    genome = "".join(rng.choice("ACGT") for _ in range(120000))
    genome = genome[:20000] + GUIDE + "TGG" + genome[20023:]
    off = GUIDE[:2] + "TG" + GUIDE[4:]
    genome = genome[:80000] + off + "AGG" + genome[80023:]
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(">example_chr1 synthetic example contig\n")
        for i in range(0, len(genome), 70):
            handle.write(genome[i:i + 70] + "\n")
    return path


def pathway_genes_txt() -> str:
    return _write("example_gene_list.txt", "\n".join(GENES) + "\n")


def smiles_txt() -> str:
    """A small compound collection as a CSV, which is what the page reads.

    A .smi file is refused by the compound reader, so the example is written
    in a format that page actually accepts.
    """
    return _write("example_compounds.csv",
                  "name,smiles\n"
                  "aspirin,CC(=O)OC1=CC=CC=C1C(=O)O\n"
                  "caffeine,CN1C=NC2=C1C(=O)N(C)C(=O)N2C\n"
                  "ibuprofen,CC(C)CC1=CC=C(C=C1)C(C)C(=O)O\n"
                  "example_ketone,CC1=CC=C(C=C1)C(=O)C2=CC=CC=C2\n")


def variants_txt() -> str:
    return _write("example_variants.txt",
                  "17:7676154 G>A\n17:7675088 C>T\n17:7674220 C>T\n")


def western_csv() -> str:
    """Densitometry in the shape the blot tab needs.

    One group column and two numeric columns: the target band and the
    loading-control band. An example that does not match what the page asks
    for is worse than no example, because the page then refuses it.
    """
    rng = random.Random(11)
    rows = ["sample,group,TP53_band,ACTB_band"]
    for group, level in (("control", 1000), ("treated", 2600)):
        for replicate in range(1, 4):
            target = int(rng.gauss(level, level * 0.08))
            loading = int(rng.gauss(5000, 5000 * 0.05))
            rows.append(f"{group}_{replicate},{group},{target},{loading}")
    return _write("example_western.csv", "\n".join(rows) + "\n")


def sc_counts_csv() -> str:
    path = os.path.join(folder(), "example_single_cell.csv")
    if os.path.exists(path):
        return path
    rng = random.Random(3)
    genes = [f"GENE{i:03d}" for i in range(1, 121)] + GENES
    cells = [f"cell_{i:03d}" for i in range(1, 181)]
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("gene," + ",".join(cells) + "\n")
        for index, gene in enumerate(genes):
            row = []
            for position, _ in enumerate(cells):
                group = position // 60          # three synthetic populations
                marked = index % 3 == group
                mean = 40 if marked else 4
                row.append(str(max(0, int(rng.gauss(mean, mean * 0.5)))))
            handle.write(gene + "," + ",".join(row) + "\n")
    return path


def spatial_coords_csv() -> str:
    rng = random.Random(9)
    rows = ["spot,x,y"]
    for i in range(1, 201):
        rows.append(f"spot_{i:03d},{rng.uniform(0, 1000):.1f},"
                    f"{rng.uniform(0, 1000):.1f}")
    return _write("example_spatial_coords.csv", "\n".join(rows) + "\n")


def helix_pdb() -> str:
    """A synthetic poly-alanine alpha helix. Geometry is idealised, not measured."""
    path = os.path.join(folder(), "example_helix.pdb")
    if os.path.exists(path):
        return path
    lines = ["REMARK   1 SYNTHETIC EXAMPLE - IDEALISED POLY-ALANINE HELIX",
             "REMARK   1 NOT AN EXPERIMENTAL OR PREDICTED STRUCTURE"]
    serial = 0
    radius, rise, turn = 2.3, 1.5, math.radians(100.0)
    for residue in range(1, 25):
        angle = turn * residue
        z = rise * residue
        offsets = {"N": (-0.6, 0.0, -0.5), "CA": (0.0, 0.0, 0.0),
                   "C": (0.7, 0.4, 0.5), "O": (0.9, 1.5, 0.7),
                   "CB": (-0.4, -1.4, 0.6)}
        for atom, (dx, dy, dz) in offsets.items():
            serial += 1
            x = (radius + dx) * math.cos(angle) - dy * math.sin(angle)
            y = (radius + dx) * math.sin(angle) + dy * math.cos(angle)
            lines.append(
                f"ATOM  {serial:5d} {atom:<4s}ALA A{residue:4d}    "
                f"{x:8.3f}{y:8.3f}{z + dz:8.3f}  1.00 20.00"
                f"          {atom[0]:>2s}")
    lines.append("TER")
    lines.append("END")
    return _write("example_helix.pdb", "\n".join(lines) + "\n")


def ode_model_txt() -> str:
    """A small model in the Simulation page's own format."""
    return _write("example_model.txt", """# A synthetic example: a signal
# rises when stimulated, then its own output damps it. The numbers are
# arbitrary model units and are not fitted to any measurement.

# species
active = 0
brake = 0

# parameters
k_on = 0.8
k_off = 0.25
k_brake = 0.4
k_make_brake = 0.3
k_lose_brake = 0.2

# reactions
switch_on: -> active ; k_on * (1 - active)
switch_off: active -> ; k_off * active
damped: active -> ; k_brake * brake * active
make_brake: -> brake ; k_make_brake * active
lose_brake: brake -> ; k_lose_brake * brake

# notes
Watch 'active' rise and then settle as 'brake' accumulates.
Raise k_brake and the overshoot disappears.
""")


def pocket_pdb() -> str:
    """A synthetic receptor with a pocket that fits the example ligand.

    Built by wrapping a shell of carbons around one conformer of aspirin and
    then discarding that conformer, so a pocket of the right size exists and
    docking has something to find. It is a test object, not a protein: no
    sequence, no fold, no biology.
    """
    path = os.path.join(folder(), "example_pocket.pdb")
    if os.path.exists(path):
        return path
    import numpy as np
    from . import core_dock_engine as engine

    rng = np.random.default_rng(17)
    _, shapes, _, _ = engine.ligand_conformers(SMILES, conformers=1)
    core = shapes[0] - shapes[0].mean(axis=0)
    shell = []
    for atom in core:
        for _ in range(16):
            direction = rng.normal(size=3)
            direction /= np.linalg.norm(direction)
            candidate = atom + direction * 4.2
            if np.linalg.norm(candidate - core, axis=1).min() <= 3.6:
                continue
            if shell and min(float(np.linalg.norm(candidate - other))
                             for other in shell) <= 3.0:
                continue
            shell.append(candidate)
    lines = ["REMARK   1 SYNTHETIC TEST RECEPTOR - A POCKET, NOT A PROTEIN",
             "REMARK   1 BUILT AROUND ONE CONFORMER OF THE EXAMPLE LIGAND",
             "REMARK   1 NO SEQUENCE, NO FOLD, NO BIOLOGICAL MEANING"]
    for serial, position in enumerate(shell, start=1):
        lines.append(
            f"ATOM  {serial:5d}  CB  ALA A{serial:4d}    "
            f"{position[0]:8.3f}{position[1]:8.3f}{position[2]:8.3f}"
            f"  1.00 20.00           C")
    lines += ["TER", "END"]
    return _write("example_pocket.pdb", "\n".join(lines) + "\n")


#: Panel class name -> what the example is and how to put it in place.
#:   fields  attribute -> value (a callable is evaluated only if used)
#:   nested  holder attribute -> {attribute: value}
#:   load    method name -> argument (a loader that takes a path)
#:   call    method name with no argument
#:   needs   what the example cannot supply, shown to the user as-is
EXAMPLES: dict[str, dict] = {
    "SequencePanel": {
        "what": "A TP53 coding fragment, with EcoRI/BamHI to look for and a "
                "motif to search.",
        "fields": {"name_edit": "TP53_fragment (example)", "seq_edit": TP53_CDS,
                   "enz_edit": "EcoRI,BamHI,HindIII", "motif_edit": "GAATTC",
                   "align_seq_edit": TP53_CDS[:120], "edits": "c.215C>G"},
    },
    "MolBioPanel": {
        "what": "A TP53 fragment, a primer pair, a guide with a synthetic "
                "reference contig, a gel photograph and oxytocin.",
        "fields": {"seq_in": TP53_CDS, "pr_template": TP53_CDS,
                   "cds_seq": TP53_CDS, "pr_f": PRIMER_F, "pr_r": PRIMER_R,
                   "cds_pos": 215, "cds_ref": "C", "cds_alt": "G",
                   "ot_guide": GUIDE, "ot_ref": crispr_reference,
                   "gel_path": gel_image, "gel_sizes": "10000,5000,3000,2000,1000,500",
                   "cl_enzymes": "EcoRI,BamHI,HindIII,BsaI",
                   "as_parts": ">backbone\n" + TP53_CDS[:150] +
                               "\n>insert\n" + TP53_CDS[120:300],
                   "pep_seq": PEPTIDE, "pep_ss": 1},
    },
    "AlignmentPanel": {
        "what": "A TP53 fragment to search, and three related sequences to "
                "align and tree.",
        "fields": {"q_text": TP53_CDS,
                   "msa_text": _MSA, "tree_text": _MSA},
    },
    "VariantPanel": {
        "what": "Three TP53 coding variants.",
        "fields": {"var_text": "17:7676154 G>A\n17:7675088 C>T\n17:7674220 C>T",
                   "acc": "NM_000546"},
    },
    "GenomePanel": {
        "what": "A sample name for the caller. The BAM and reference are "
                "yours to pick.",
        "fields": {"sample": "example_sample"},
        "needs": "A BAM file and its reference FASTA — the example cannot "
                 "supply aligned reads for your genome.",
    },
    "ChemPanel": {
        "what": "Aspirin, a four-compound batch list, and a carboxylic-acid "
                "pattern to match.",
        "fields": {"smiles": SMILES, "smarts_input": "C(=O)[OH]"},
        "load": {"load_batch_file": smiles_txt, "load_sim_list": smiles_txt},
    },
    "ProteinPanel": {
        "what": "A p53 protein fragment.",
        "fields": {"name": "p53_fragment (example)", "seq": PROTEIN,
                   "accession": "P04637"},
    },
    "StructurePanel": {
        "what": "An idealised synthetic helix, loaded as a structure.",
        "fields": {"name_edit": "example_helix", "seq_edit": "A" * 24,
                   "db_query": "p53"},
        "load": {"open_file": helix_pdb},
    },
    "StructToolsPanel": {
        "what": "The same synthetic helix, so the structure tools have "
                "something to measure.",
        "load": {"load_file": helix_pdb},
    },
    "MdPanel": {
        "what": "The synthetic helix as a starting structure, with a short run.",
        "fields": {"min_steps": 200, "md_steps": 2000, "report_every": 100},
        "load": {"open_pdb": helix_pdb},
    },
    "TranscriptomicsPanel": {
        "what": "A bulk count table (3 control, 3 treated), a qPCR Ct table "
                "and single-cell counts.",
        "fields": {"q_name": "example run", "spatial_gene": "TP53"},
        "load": {"load_counts": counts_csv, "load_qpcr_file": qpcr_csv,
                 "_sc_load_counts": sc_counts_csv},
    },
    "ProteomicsPanel": {
        "what": "The built-in protein and modified-peptide demo tables.",
        "fields": {"adv_group_a": "Control", "adv_group_b": "Treat"},
        "calls": [("load_demo", "protein"), ("load_demo", "ptm")],
        "needs": "A search engine executable and spectra, if you want to run "
                 "a search rather than analyse a results table.",
    },
    "AssayPanel": {
        "what": "A protein standard curve with unknowns, an enzyme progress "
                "curve, a dose series and a blot table.",
        "fields": {"units": "ug/mL",
                   "unk_text": "A1\t0.312\nA2\t0.455\nA3\t0.688",
                   "enzyme_text": _ENZYME, "dose_text": _DOSE,
                   "wb_name": "TP53 blot (example)"},
        "load": {"load_standards": assay_csv, "load_western": western_csv},
    },
    "FlowPanel": {
        "what": "The built-in synthetic flow sample.",
        "call": "load_demo",
    },
    "ImagingPanel": {
        "what": "A synthetic two-channel nuclei image, with the pixel size set.",
        "fields": {"pixel_size": 0.325, "unit": "um", "min_size": 30},
        "call": "load_demo",
    },
    "OmicsPanel": {
        "what": "The built-in multi-omics demo layers.",
        "call": "load_demo",
    },
    "ExpressionPanel": {
        "what": "TP53.",
        "fields": {"gene_edit": "TP53", "top_spin": 20},
    },
    "PathwayPanel": {
        "what": "Eight genes around the p53 response, and one edge for the "
                "mechanism view.",
        "fields": {"gene_text": "\n".join(GENES), "mech_source": "TP53",
                   "mech_target": "CDKN1A", "lit_query": "TP53 CDKN1A",
                   "lit_entity_a": "TP53", "lit_entity_b": "CDKN1A"},
        "nested": {"lookup": {"gene": "TP53"}},
    },
    "SimulationPanel": {
        "what": "A two-species synthetic ODE model and a small Boolean network.",
        "fields": {"t_end": 30.0, "n_points": 300, "bool_text": _BOOL,
                   "pert_parameters": "k_on = 0.4", "mol_target": "active"},
        "load": {"load_model": ode_model_txt},
    },
    "CellStimPanel": {
        "what": "A dose range and time points for a stimulation plan.",
        "fields": {"dose_lo": 0.01, "dose_hi": 10.0, "dose_unit": "uM",
                   "n_doses": 6, "times": "0,1,4,24", "n_reps": 3},
    },
    "DiscoveryPanel": {
        "what": "A target name for the ranking tab. Docking moved to its own "
                "page, which has its own example.",
        "fields": {"target": "TP53"},
    },
    "LiteraturePanel": {
        "what": "A query and a question. These go to the live services, so "
                "they need a connection.",
        "fields": {"query": "TP53 CDKN1A p21 induction",
                   "question": "What is reported to link TP53 to CDKN1A?",
                   "max_results": 10},
    },
    "DesignPanel": {
        "what": "Two groups with their own numbers, a 2x2 factor layout and "
                "units to allocate.",
        "fields": {"d_spin": 0.8, "groups_text": _GROUPS,
                   "factor_a_name": "treatment", "factor_a_levels": "vehicle,drug",
                   "factor_b_name": "time", "factor_b_levels": "4h,24h",
                   "alloc_groups": "vehicle,drug", "alloc_seed": 7,
                   "alloc_input": "\n".join(f"animal_{i:02d}" for i in range(1, 25))},
    },
    "ExperimentPanel": {
        "what": "A written objective with materials, equipment and constraints.",
        "fields": {"objective": "Test whether a 24 h treatment raises CDKN1A "
                                "transcript in a cultured line.",
                   "materials": "cultured cells, test compound, vehicle, "
                                "RNA extraction kit, reverse transcriptase, "
                                "qPCR master mix, primers for CDKN1A and GAPDH",
                   "equipment": "biosafety cabinet, CO2 incubator, "
                                "spectrophotometer, thermal cycler, "
                                "real-time PCR instrument",
                   "sample": "6-well plates, 3 biological replicates per arm",
                   "constraints": "one week; no radioactive label; "
                                  "reagents must be room-temperature stable"},
    },
    "ResearchHubPanel": {
        "what": "TP53 for the research and gene tabs, a measurement for the "
                "data tab, an antibody pair, and a construct to score.",
        "fields": {"dr_query": "TP53 CDKN1A induction", "dr_org": "human",
                   "gi_symbol": "TP53", "gi_org": "human",
                   "query": "TP53", "tech_query": "qPCR",
                   "dt_cell": "example_line", "dt_org": "human",
                   "dt_context": "24 h treatment (example)", "dt_entity": "CDKN1A",
                   "dt_value": 2.4, "dt_unit": "fold", "dt_assay": "qPCR",
                   "dt_rep": "3", "dt_perturb": "test compound",
                   "dt_target": "TP53",
                   "kg_db": "HGNC", "kg_id": "11998", "kg_label": "TP53",
                   "kg_org": "human", "kg_query": "TP53",
                   "ab_heavy": _AB_HEAVY, "ab_light": _AB_LIGHT,
                   "ab_antigen": PROTEIN[:40],
                   "se_parts": "T7 promoter, pUC origin, AmpR, His6 tag",
                   "se_target": "PHB",
                   "adv_input": TP53_CDS},
    },
    "BiOmniPanel": {
        "what": "A question for your own Biomni agent. Nothing is sent "
                "until you supply your own Phylo API key, so loading this "
                "example makes no request and costs nothing.",
        "fields": {"question": "Which pathways is EGFR part of, and what is "
                               "the evidence for each?"},
    },
    "PackagesPanel": {
        "what": "The Essential bundle, with a folder to put it in. Press "
                "'Check sizes and free space' first: it reads the real sizes "
                "from the servers before anything is written.",
        "fields": {"preset": "essential"},
    },
    "WorkflowPanel": {
        "what": "The RNA-seq quick look template on a bulk count table "
                "(3 control, 3 treated). Open the Run tab and press "
                "Run workflow.",
        "load": {"load_example": counts_csv},
    },
    "CellViewerPanel": {
        "what": "A disk budget for the dataset planner. The cell model is "
                "already drawn when the page opens.",
        "fields": {"ds_budget": 20},
    },
    "DockingPanel": {
        "what": "A synthetic pocket built to fit aspirin, with the box "
                "already on it. Docking should put the ligand back in the "
                "pocket it was shaped around.",
        "fields": {"rec_path": pocket_pdb, "lig_smiles": SMILES,
                   "box_cx": 0.0, "box_cy": 0.0, "box_cz": 0.0,
                   "box_sx": 20.0, "box_sy": 20.0, "box_sz": 20.0,
                   "n_conformers": 10, "n_restarts": 8},
    },
}

def describe(panel) -> dict:
    """What the example for this page is, without applying it."""
    entry = EXAMPLES.get(type(panel).__name__)
    if not entry:
        return {"available": False,
                "note": f"No example is registered for "
                        f"{type(panel).__name__} yet."}
    return {"available": True, "what": entry["what"],
            "needs": entry.get("needs", ""), "banner": BANNER}


def pages() -> list[str]:
    """Which panel classes have an example."""
    return sorted(EXAMPLES)


def apply(panel) -> dict:
    """Put this page's example in place. Returns what was done."""
    entry = EXAMPLES.get(type(panel).__name__)
    if not entry:
        return {"applied": False, "what": "", "needs": "",
                "note": "No example is registered for this page yet.",
                "banner": BANNER}
    filled, missing, done = [], [], []

    for attribute, value in (entry.get("fields") or {}).items():
        widget = getattr(panel, attribute, None)
        if widget is None:
            missing.append(attribute)
            continue
        if callable(value):
            value = value()
        (filled if _set(widget, value) else missing).append(attribute)

    for holder, fields in (entry.get("nested") or {}).items():
        inner = getattr(panel, holder, None)
        if inner is None:
            missing.append(holder)
            continue
        for attribute, value in fields.items():
            widget = getattr(inner, attribute, None)
            if widget is None:
                missing.append(f"{holder}.{attribute}")
            elif _set(widget, value() if callable(value) else value):
                filled.append(f"{holder}.{attribute}")

    # A loader is the page's own file-opening method, called with a path
    # instead of a dialog, so the example goes through the real code.
    for method_name, argument in (entry.get("load") or {}).items():
        method = getattr(panel, method_name, None)
        if not callable(method):
            missing.append(method_name)
            continue
        try:
            method(argument() if callable(argument) else argument)
            done.append(method_name)
        except Exception as problem:          # a bad example must not kill the page
            missing.append(f"{method_name}: {problem}")

    calls = list(entry.get("calls") or [])
    if entry.get("call"):
        calls.append((entry["call"], None))
    for method_name, argument in calls:
        method = getattr(panel, method_name, None)
        if not callable(method):
            missing.append(method_name)
            continue
        try:
            method() if argument is None else method(argument)
            done.append(method_name if argument is None
                        else f"{method_name}({argument})")
        except Exception as problem:
            missing.append(f"{method_name}: {problem}")

    return {"applied": bool(filled or done), "filled": filled,
            "called": done, "not_found": missing,
            "what": entry["what"], "needs": entry.get("needs", ""),
            "banner": BANNER}


def _set(widget, value) -> bool:
    for setter in ("setPlainText", "setText"):
        if hasattr(widget, setter):
            getattr(widget, setter)(str(value))
            return True
    if hasattr(widget, "setValue"):
        try:
            widget.setValue(type(widget.value())(value))
            return True
        except (TypeError, ValueError):
            return False
    if hasattr(widget, "setCurrentText"):
        widget.setCurrentText(str(value))
        return True
    return False
