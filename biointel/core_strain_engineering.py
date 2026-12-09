"""Host chassis, genetic parts, and whether a construct can work in them.

What makes this more than three lists is the compatibility check. Most
expression failures are not subtle: a T7 promoter in a host with no T7
polymerase, a 2-micron plasmid in a strain that cannot select for it,
ampicillin selection in a fermenter where the beta-lactamase secreted by
the first generation protects every plasmid-free cell after it. Each of
those is a rule that can be stated once and checked against a design
before anyone orders DNA.

`check_design` applies those rules and returns blocks, warnings and notes
separately. A block means the construct cannot work as described; a
warning means it can work and often does not.

On the optimisation half: `routes_to` holds published biosynthetic routes
to a set of common targets with their precursor node, the committed steps
and the bottleneck that is usually reported. It is route knowledge, not a
retrosynthesis engine — it will not invent a path to a molecule that is
not in it, and it says so rather than guessing. Flux through a route is
left to `core_metabolic.run_fba`, which solves a stoichiometric model the
user supplies.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Chassis:
    key: str
    name: str
    organism: str
    kind: str                 # bacterial | yeast | fungal | mammalian | insect | phototroph
    used_for: str
    features: tuple           # genotype or physiology that changes a design
    t7_polymerase: bool
    secretes: str
    glycosylation: str
    caution: str
    aliases: tuple = ()

    def as_row(self) -> dict:
        return {"chassis": self.name, "organism": self.organism,
                "type": self.kind, "used for": self.used_for,
                "T7 polymerase": "yes" if self.t7_polymerase else "no",
                "secretion": self.secretes, "glycosylation": self.glycosylation}


_H = [
 ("bl21_de3", "E. coli BL21(DE3)", "Escherichia coli", "bacterial",
  "the default for recombinant protein from a T7 promoter",
  ("lambda DE3 lysogen carrying T7 RNA polymerase under lacUV5",
   "lon and ompT protease deficient", "B strain, not K-12"),
  True, "cytoplasmic; periplasmic with a signal peptide", "none",
  "lacUV5 is leaky, so a toxic product accumulates before induction. Use pLysS, a tighter host, or glucose in the medium.",
  ("BL21 DE3", "BL21(DE3)")),
 ("bl21_plyss", "E. coli BL21(DE3) pLysS", "Escherichia coli", "bacterial",
  "T7 expression of products that are toxic before induction",
  ("T7 lysozyme from pLysS suppresses basal T7 polymerase",
   "chloramphenicol resistance is used by pLysS itself"),
  True, "cytoplasmic", "none",
  "pLysS occupies chloramphenicol selection, so the expression plasmid cannot also use it.",
  ("pLysS",)),
 ("rosetta", "E. coli Rosetta(DE3)", "Escherichia coli", "bacterial",
  "eukaryotic genes with codons E. coli uses rarely",
  ("supplies tRNAs for AGA, AGG, AUA, CUA, CCC and GGA",
   "the tRNA plasmid carries chloramphenicol resistance"),
  True, "cytoplasmic", "none",
  "Rare-codon supplementation does not fix a gene that needs codon optimisation for GC content or mRNA structure.",
  ()),
 ("shuffle", "E. coli SHuffle", "Escherichia coli", "bacterial",
  "proteins needing disulphide bonds folded in the cytoplasm",
  ("trxB and gor deleted", "cytoplasmic DsbC for isomerase activity",
   "available as a T7 express derivative"),
  True, "cytoplasmic, oxidising", "none",
  "Grows more slowly than BL21 and yields less; worth it only when disulphides are actually the problem.",
  ()),
 ("origami", "E. coli Origami B(DE3)", "Escherichia coli", "bacterial",
  "disulphide-bonded protein in an oxidising cytoplasm",
  ("trxB and gor mutations with kanamycin and tetracycline markers",),
  True, "cytoplasmic, oxidising", "none",
  "Its two selection markers eat two of the four common antibiotics before the construct is designed.",
  ()),
 ("c41_c43", "E. coli C41/C43(DE3)", "Escherichia coli", "bacterial",
  "membrane proteins and products toxic to BL21",
  ("mutations reducing T7 polymerase level", "tolerates membrane overexpression"),
  True, "membrane-targeted", "none",
  "Lower expression level is the mechanism, not a side effect: a well-behaved soluble protein yields less here.",
  ("C41", "C43")),
 ("k12_mg1655", "E. coli K-12 MG1655", "Escherichia coli", "bacterial",
  "metabolic engineering and physiology, as the reference wild-type K-12",
  ("the sequenced reference K-12", "complete central metabolism",
   "no T7 polymerase", "no protease deletions"),
  False, "cytoplasmic", "none",
  "A reference strain, not an expression strain: no T7 polymerase and no protease deletions, so a BL21 protocol will not transfer.",
  ("MG1655", "K-12", "K12")),
 ("dh5a", "E. coli DH5-alpha", "Escherichia coli", "bacterial",
  "cloning and plasmid propagation, not expression",
  ("recA1 and endA1 for stable plasmids and clean preps",
   "no T7 polymerase"),
  False, "n/a", "none",
  "A cloning host. Putting a T7 construct here and seeing no protein is the commonest first-week result in a molecular biology lab.",
  ("DH5a", "DH5alpha")),
 ("nissle", "E. coli Nissle 1917", "Escherichia coli", "bacterial",
  "engineered live biotherapeutics and gut colonisation",
  ("probiotic human isolate", "two cryptic plasmids", "no T7 polymerase"),
  False, "cytoplasmic", "none",
  "Regulatory, not technical, is the hard part: an engineered live organism intended for a human is a different approval path entirely.",
  ()),
 ("bsubtilis_168", "B. subtilis 168", "Bacillus subtilis", "bacterial",
  "secreted enzyme production and a Gram-positive chassis",
  ("naturally competent", "strong secretion through Sec",
   "trpC2 auxotroph", "sporulates"),
  False, "strong, into the medium", "none",
  "Wild-type secretes eight extracellular proteases that degrade the product; a protease-deficient derivative such as WB800 is usually required.",
  ("B. subtilis", "subtilis")),
 ("wb800", "B. subtilis WB800", "Bacillus subtilis", "bacterial",
  "secreted protein where host proteases are the problem",
  ("eight extracellular proteases deleted",),
  False, "strong, into the medium", "none",
  "Fewer proteases also means slower growth and some loss of robustness in fermentation.",
  ()),
 ("c_glutamicum", "C. glutamicum ATCC 13032", "Corynebacterium glutamicum",
  "bacterial", "amino acid production at industrial scale",
  ("the industrial glutamate and lysine producer", "GRAS status",
   "low extracellular protease", "no endotoxin"),
  False, "moderate", "none",
  "Genetic tools are fewer than for E. coli and transformation is harder; a design that works in E. coli needs re-tuned parts here.",
  ("Corynebacterium", "glutamicum")),
 ("p_putida", "P. putida KT2440", "Pseudomonas putida", "bacterial",
  "redox-heavy and solvent-tolerant chemistry, aromatic degradation",
  ("certified safety strain", "high NADPH regeneration",
   "tolerates aromatic solvents"),
  False, "moderate", "none",
  "Grows on substrates E. coli cannot, which is the reason to use it and also why a medium recipe does not transfer.",
  ("KT2440", "putida")),
 ("s_cerevisiae_by4741", "S. cerevisiae BY4741", "Saccharomyces cerevisiae",
  "yeast", "the standard laboratory haploid for genetics and expression",
  ("his3 leu2 met15 ura3 auxotrophies for selection",
   "S288C background", "mating type a"),
  False, "possible with a signal peptide", "high-mannose, hyperglycosylated",
  "Hyperglycosylation makes a secreted human protein immunogenic and heterogeneous; it is not a drop-in for mammalian production.",
  ("BY4741",)),
 ("cen_pk", "S. cerevisiae CEN.PK113-7D", "Saccharomyces cerevisiae", "yeast",
  "metabolic engineering and fermentation physiology",
  ("prototrophic reference for metabolic engineering",
   "well-characterised in chemostat", "good growth on defined medium"),
  False, "possible with a signal peptide", "high-mannose",
  "Prototrophic, so auxotrophic markers need a derivative; the physiology differs enough from S288C that published fluxes do not transfer.",
  ("CEN.PK",)),
 ("p_pastoris", "K. phaffii (P. pastoris) GS115", "Komagataella phaffii",
  "yeast", "high-density secreted protein production",
  ("methylotrophic: AOX1 promoter induced by methanol",
   "his4 auxotrophy", "grows to very high cell density"),
  False, "very strong, with the alpha-factor signal", "high-mannose, less than S. cerevisiae",
  "Methanol induction needs explosion-rated equipment at scale, and AOX1 is repressed by glycerol, so the two-phase feed must be right.",
  ("Pichia", "P. pastoris", "GS115")),
 ("y_lipolytica", "Y. lipolytica Po1f", "Yarrowia lipolytica", "yeast",
  "lipid and oleochemical production, hydrophobic substrates",
  ("oleaginous: accumulates lipid to a large fraction of dry weight",
   "leu2 ura3 auxotrophies", "secreted protease deleted"),
  False, "strong", "high-mannose",
  "Strictly aerobic and viscous at high cell density; oxygen transfer, not genetics, is usually the ceiling.",
  ("Yarrowia", "Po1f")),
 ("a_niger", "A. niger", "Aspergillus niger", "fungal",
  "industrial enzyme and organic acid production",
  ("secretes grams per litre of enzyme", "citric acid industry workhorse"),
  False, "exceptional", "fungal-type",
  "Filamentous growth makes the broth viscous and morphology controls productivity; it is a bioprocess problem as much as a genetic one.",
  ("Aspergillus",)),
 ("synechocystis", "Synechocystis sp. PCC 6803", "Synechocystis",
  "phototroph", "photosynthetic production from CO2",
  ("naturally competent", "oxygenic photosynthesis",
   "polyploid: many genome copies per cell"),
  False, "weak", "none",
  "Polyploidy means a knockout needs repeated segregation and must be confirmed complete; a partially segregated mutant looks like a leaky phenotype.",
  ("PCC 6803", "Synechocystis 6803")),
 ("cho_k1", "CHO-K1", "Cricetulus griseus", "mammalian",
  "therapeutic glycoprotein production",
  ("the dominant industry host for antibodies",
   "human-compatible glycosylation", "adapted to suspension and serum-free"),
  False, "strong, into the medium", "complex, human-like but not identical",
  "Lacks alpha-2,6-sialyltransferase, so sialylation differs from human; it also adds Neu5Gc, which some patients have antibodies against.",
  ("CHO",)),
 ("cho_dg44", "CHO DG44", "Cricetulus griseus", "mammalian",
  "amplified expression through DHFR selection",
  ("dhfr-null, enabling methotrexate amplification",),
  False, "strong", "complex",
  "Amplification takes months and the amplified locus can be unstable; clone stability has to be shown over the production age.",
  ("DG44",)),
 ("hek293f", "HEK293F", "Homo sapiens", "mammalian",
  "fast transient expression of human proteins",
  ("suspension-adapted HEK293", "high transient yields",
   "human glycosylation machinery"),
  False, "strong", "human",
  "Transient expression is fast and does not scale economically; a stable line is still needed for production.",
  ("293F",)),
 ("expi293", "Expi293F", "Homo sapiens", "mammalian",
  "high-yield transient expression",
  ("HEK293F derivative selected for transient yield",),
  False, "strong", "human",
  "Yields depend heavily on DNA quality and the transfection reagent lot; batch-to-batch variation is larger than most people assume.",
  ()),
 ("sf9", "Sf9", "Spodoptera frugiperda", "insect",
  "baculovirus expression of complex and membrane proteins",
  ("supports baculovirus replication", "handles large multi-subunit assemblies"),
  False, "strong", "paucimannose, not complex",
  "Insect glycosylation stops short of complex and sialylated structures, so the product is not a mammalian equivalent.",
  ()),
]

CHASSIS: dict[str, Chassis] = {}
for _row in _H:
    _c = Chassis(*_row)
    CHASSIS[_c.key] = _c


@dataclass(frozen=True)
class Part:
    key: str
    name: str
    kind: str                 # promoter | origin | marker | terminator | tag | signal
    host_types: tuple         # which chassis kinds it works in
    description: str
    induction: str
    strength: str
    caution: str
    requires: tuple = ()      # chassis features it needs
    aliases: tuple = ()

    def as_row(self) -> dict:
        return {"part": self.name, "kind": self.kind,
                "works in": ", ".join(self.host_types),
                "induction": self.induction, "strength": self.strength}


_P = [
 ("t7", "T7 promoter", "promoter", ("bacterial",),
  "Recognised only by T7 RNA polymerase, not by the host's own.",
  "IPTG, through the lacUV5-driven polymerase in a DE3 lysogen", "very strong",
  "Transcribes faster than the ribosome can keep up, which is why T7 products so often go into inclusion bodies.",
  ("t7_polymerase",), ("pT7",)),
 ("tac", "tac promoter", "promoter", ("bacterial",),
  "A trp-lac hybrid read by the host's own RNA polymerase.",
  "IPTG", "strong",
  "Leaky without lacIq; a toxic product needs glucose repression as well.",
  (), ("Ptac",)),
 ("trc", "trc promoter", "promoter", ("bacterial",),
  "Close relative of tac with a one-base spacer difference.",
  "IPTG", "strong",
  "Same leakiness as tac: without lacIq it expresses before induction, which matters for anything the cell would rather not make.", (), ()),
 ("arabad", "araBAD promoter", "promoter", ("bacterial",),
  "Arabinose-inducible, with glucose repression available.",
  "L-arabinose", "tunable",
  "All-or-none induction across the population in wild-type strains: the average looks graded while individual cells are on or off. A transport-deficient strain gives true tuning.",
  (), ("pBAD", "araBAD")),
 ("rhabad", "rhaBAD promoter", "promoter", ("bacterial",),
  "Rhamnose-inducible, more graded than araBAD in wild-type hosts.",
  "L-rhamnose", "moderate",
  "Rhamnose is metabolised, so induction fades during a long culture.",
  (), ("pRha",)),
 ("lac", "lac promoter", "promoter", ("bacterial",),
  "The native lactose operon promoter.",
  "IPTG or lactose", "weak",
  "Weak and catabolite-repressed; mostly of historical interest for expression.",
  (), ()),
 ("constitutive_j23", "Constitutive synthetic promoter (J23 family)",
  "promoter", ("bacterial",),
  "A characterised family spanning roughly two orders of magnitude, no inducer.",
  "none", "weak to strong depending on the member",
  "Constitutive expression of a burdensome product selects for escape mutants over a long culture.",
  (), ("J23100", "Anderson promoter")),
 ("gal1", "GAL1 promoter", "promoter", ("yeast",),
  "Galactose-inducible, glucose-repressed.",
  "galactose, with glucose removed", "strong",
  "Glucose must be exhausted or removed first; raffinose is the usual non-repressing carbon source before induction.",
  (), ("pGAL1",)),
 ("tef1", "TEF1 promoter", "promoter", ("yeast",),
  "Strong constitutive promoter from translation elongation factor 1.",
  "none", "strong",
  "Constitutive, so a toxic product cannot be withheld until the culture is dense.",
  (), ("pTEF1",)),
 ("tdh3", "TDH3/GPD promoter", "promoter", ("yeast",),
  "The strongest common constitutive yeast promoter.",
  "none", "very strong",
  "Activity depends on carbon source despite being called constitutive.",
  (), ("GPD", "pGPD")),
 ("aox1", "AOX1 promoter", "promoter", ("yeast",),
  "Alcohol oxidase 1 promoter, the basis of Pichia expression.",
  "methanol, after glycerol is exhausted", "very strong",
  "Needs methanol, which at scale means explosion-rated equipment, and it is repressed by glycerol, so the feed has two phases.",
  (), ("pAOX1",)),
 ("cmv", "CMV promoter", "promoter", ("mammalian",),
  "Strong viral promoter used in most transient mammalian vectors.",
  "none", "very strong",
  "Silenced over time in stable lines by methylation, so a transient yield does not predict a stable one.",
  (), ("pCMV",)),
 ("ef1a", "EF-1alpha promoter", "promoter", ("mammalian",),
  "Human housekeeping promoter, less prone to silencing than CMV.",
  "none", "strong",
  "Weaker than CMV transiently, which is why it loses the comparison that matters least.",
  (), ("EF1a",)),
 ("tet_on", "Tet-On / TRE promoter", "promoter", ("mammalian", "yeast"),
  "Doxycycline-dependent, for controllable expression.",
  "doxycycline", "tunable",
  "Needs the transactivator in the same cell, and serum contains enough tetracycline to cause leak unless it is certified free.",
  (), ("TRE", "Tet-On")),
 ("puc_ori", "pUC origin", "origin", ("bacterial",),
  "High copy number, roughly a few hundred per cell.",
  "n/a", "high copy",
  "High copy multiplies the metabolic burden; for a toxic or large product a lower-copy origin often yields more protein.",
  (), ("pUC",)),
 ("p15a_ori", "p15A origin", "origin", ("bacterial",),
  "Medium copy, around ten per cell, and compatible with ColE1-type.",
  "n/a", "medium copy",
  "Compatible with pUC-type plasmids, which is the reason to choose it for a two-plasmid system.",
  (), ("p15A",)),
 ("psc101_ori", "pSC101 origin", "origin", ("bacterial",),
  "Low copy, a handful per cell, and tightly partitioned.",
  "n/a", "low copy",
  "Low copy makes screening harder because a prep yields much less DNA.",
  (), ("pSC101",)),
 ("two_micron", "2-micron origin", "origin", ("yeast",),
  "High-copy yeast episome.",
  "n/a", "high copy, variable",
  "Copy number varies cell to cell and the plasmid is lost without selection, so a population measurement averages over very different cells.",
  (), ("2 micron", "2u")),
 ("cen_ars", "CEN/ARS origin", "origin", ("yeast",),
  "Single-copy centromeric plasmid.",
  "n/a", "one or two copies",
  "Stable and low-yield; chosen when dosage matters more than amount.",
  (), ("CEN6/ARSH4", "CEN")),
 ("genome_integration", "Genomic integration", "origin",
  ("bacterial", "yeast", "fungal", "mammalian", "phototroph"),
  "The construct is placed in the chromosome rather than on a plasmid.",
  "n/a", "one to a few copies",
  "Stable without selection, which is what production needs, but locus choice changes expression severalfold and the screen is slower.",
  (), ("integration", "knock-in")),
 ("amp", "Ampicillin resistance (bla)", "marker", ("bacterial",),
  "Beta-lactamase, the commonest cloning marker.",
  "n/a", "n/a",
  "Secreted beta-lactamase clears ampicillin from the medium, so plasmid-free cells grow once the culture is dense. Unsuitable for fermentation.",
  (), ("AmpR", "bla")),
 ("kan", "Kanamycin resistance", "marker", ("bacterial",),
  "Aminoglycoside phosphotransferase.",
  "n/a", "n/a",
  "Intracellular and not cleared from the medium, so selection holds in dense culture; the usual choice over ampicillin at scale.",
  (), ("KanR", "neo")),
 ("cam", "Chloramphenicol resistance", "marker", ("bacterial",),
  "Chloramphenicol acetyltransferase.",
  "n/a", "n/a",
  "Already used by pLysS and by Rosetta's tRNA plasmid, so it collides in exactly the hosts that need it.",
  (), ("CmR", "cat")),
 ("ura3", "URA3", "marker", ("yeast",),
  "Complements a ura3 auxotrophy, and counter-selectable with 5-FOA.",
  "n/a", "n/a",
  "Counter-selection is the reason to use it: 5-FOA kills URA3-positive cells, allowing marker recycling.",
  (), ()),
 ("leu2", "LEU2", "marker", ("yeast",),
  "Complements a leu2 auxotrophy.",
  "n/a", "n/a",
  "The truncated leu2d allele is deliberately weak, which forces high plasmid copy number to survive.",
  (), ()),
 ("g418", "G418 / neomycin resistance", "marker", ("mammalian", "yeast"),
  "Dominant selection needing no auxotrophy.",
  "n/a", "n/a",
  "Kill curves differ several-fold between cell lines; a concentration from a paper is a starting point, not a protocol.",
  (), ("neomycin", "geneticin")),
 ("hygro", "Hygromycin resistance", "marker", ("mammalian", "yeast", "fungal"),
  "Dominant selection, usable alongside G418.",
  "n/a", "n/a",
  "Stable in medium and effective, but slower to kill than puromycin.",
  (), ("hygromycin",)),
 ("puro", "Puromycin resistance", "marker", ("mammalian",),
  "Fast dominant selection.",
  "n/a", "n/a",
  "Kills within days, which is convenient and leaves little time for a slow-growing clone to establish.",
  (), ("puromycin",)),
 ("t7_terminator", "T7 terminator", "terminator", ("bacterial",),
  "Stops transcription from a T7 promoter.",
  "n/a", "n/a",
  "Omitting it lets read-through destabilise the plasmid.",
  (), ()),
 ("rrnb_t1", "rrnB T1T2 terminator", "terminator", ("bacterial",),
  "Strong bidirectional host terminator.",
  "n/a", "n/a", "Insulates a downstream gene from read-through.", (), ()),
 ("cyc1_term", "CYC1 terminator", "terminator", ("yeast",),
  "The standard yeast terminator.",
  "n/a", "n/a",
  "Terminator choice changes transcript stability and so expression; it is not a neutral bookend.",
  (), ()),
 ("his_tag", "His6 tag", "tag", ("bacterial", "yeast", "mammalian", "insect"),
  "Hexahistidine for immobilised metal affinity purification.",
  "n/a", "n/a",
  "Can alter folding and activity, and host proteins with histidine clusters co-purify; position and cleavability matter.",
  (), ("6xHis", "His-tag")),
 ("gst_tag", "GST tag", "tag", ("bacterial",),
  "Glutathione S-transferase fusion improving solubility.",
  "n/a", "n/a",
  "Dimerises, so it can make an otherwise monomeric protein look like a dimer.",
  (), ()),
 ("mbp_tag", "MBP tag", "tag", ("bacterial",),
  "Maltose binding protein, the strongest common solubility partner.",
  "n/a", "n/a",
  "Keeps a protein soluble without necessarily keeping it folded; solubility after cleavage is the real test.",
  (), ()),
 ("sumo_tag", "SUMO tag", "tag", ("bacterial", "yeast"),
  "Solubility fusion cleaved by SUMO protease to leave no scar.",
  "n/a", "n/a",
  "Leaves a native N-terminus, which matters when the first residue does.",
  (), ()),
 ("pelb", "pelB signal peptide", "signal", ("bacterial",),
  "Directs the product to the periplasm through Sec.",
  "n/a", "n/a",
  "The periplasm is oxidising and small, so disulphides form but capacity is limited and overexpression jams export.",
  (), ("PelB",)),
 ("alpha_factor", "alpha-factor signal", "signal", ("yeast",),
  "The standard secretion leader for yeast, especially Pichia.",
  "n/a", "n/a",
  "Processing is often incomplete, leaving an N-terminal extension on part of the product.",
  (), ("alpha factor", "MF-alpha")),
]

PARTS: dict[str, Part] = {}
for _row in _P:
    _p = Part(*_row)
    PARTS[_p.key] = _p


import re as _re

_PUNCT = _re.compile(r"[^a-z0-9]+")


def _norm(text: str) -> str:
    """Letters and digits only.

    People write BL21(DE3), BL21 DE3 and BL21-DE3 for one strain, and
    enumerating every spelling as an alias is a losing game.
    """
    return _PUNCT.sub("", str(text or "").lower())


def _without_genus(name: str) -> str:
    """'E. coli BL21(DE3)' -> 'BL21(DE3)'. Nobody types the genus."""
    return _re.sub(r"^[a-z]\.?\s*[a-z]+\s+", "", name, flags=_re.I)


def get_chassis(name: str) -> Chassis | None:
    wanted = _norm(name)
    if not wanted:
        return None
    for chassis in CHASSIS.values():
        candidates = [chassis.key, chassis.name,
                      _without_genus(chassis.name), *chassis.aliases]
        if any(_norm(c) == wanted for c in candidates):
            return chassis
    return None


def get_part(name: str) -> Part | None:
    wanted = _norm(name)
    if not wanted:
        return None
    for part in PARTS.values():
        if any(_norm(c) == wanted for c in (part.key, part.name, *part.aliases)):
            return part
    return None


def parts_of_kind(kind: str, host_type: str = "") -> list[Part]:
    found = [p for p in PARTS.values() if p.kind == kind]
    if host_type:
        found = [p for p in found if host_type in p.host_types]
    return sorted(found, key=lambda p: p.name)


def check_design(chassis: str, parts, product_is_toxic: bool = False,
                 scale: str = "shake flask") -> dict:
    """Whether a construct can work in a host, and where it usually does not.

    Returns blocks, warnings and notes separately: a block means the design
    cannot work as described, a warning means it can and often does not.
    """
    host = get_chassis(chassis)
    if host is None:
        raise ValueError(
            f"{chassis!r} is not a chassis in this catalogue. Available: "
            f"{', '.join(sorted(c.name for c in CHASSIS.values()))}")
    chosen, unknown = [], []
    for name in parts:
        part = get_part(name)
        (chosen if part else unknown).append(part if part else name)

    blocks, warnings, notes = [], [], []
    if unknown:
        warnings.append(
            f"Not in the parts catalogue, so nothing was checked about them: "
            f"{', '.join(unknown)}.")

    for part in chosen:
        if host.kind not in part.host_types:
            blocks.append(
                f"{part.name} is for a {', '.join(part.host_types)} host and "
                f"{host.name} is {host.kind}.")
        if "t7_polymerase" in part.requires and not host.t7_polymerase:
            blocks.append(
                f"{part.name} needs T7 RNA polymerase and {host.name} has "
                f"none. Use a DE3 lysogen, or supply the polymerase on a "
                f"second plasmid.")

    kinds = {p.kind for p in chosen}
    for needed, what in (("promoter", "a promoter"), ("origin", "an origin or integration"),
                         ("marker", "a selection marker")):
        if needed not in kinds:
            warnings.append(f"No {what} in the design.")

    markers = [p for p in chosen if p.kind == "marker"]
    if len(markers) > 1:
        notes.append(
            f"Two selection markers ({', '.join(m.name for m in markers)}); "
            f"check they are not already used by the host's own plasmids.")
    if host.key in ("bl21_plyss", "rosetta") and \
            any(m.key == "cam" for m in markers):
        blocks.append(
            f"{host.name} already uses chloramphenicol for its own plasmid, "
            f"so the construct cannot use it too.")
    if host.key == "origami" and any(m.key in ("kan",) for m in markers):
        warnings.append(
            "Origami carries kanamycin and tetracycline resistance already; "
            "confirm the construct's marker does not collide.")

    if any(m.key == "amp" for m in markers) and scale != "shake flask":
        warnings.append(
            "Ampicillin selection at fermenter scale: secreted beta-lactamase "
            "clears the antibiotic and plasmid-free cells take over. Use "
            "kanamycin or integrate the construct.")

    promoters = [p for p in chosen if p.kind == "promoter"]
    if product_is_toxic:
        for promoter in promoters:
            if promoter.induction == "none":
                blocks.append(
                    f"{promoter.name} is constitutive and the product is "
                    f"toxic; there is no point in the culture at which the "
                    f"cells are not making it.")
            elif promoter.key in ("t7", "tac", "trc"):
                warnings.append(
                    f"{promoter.name} is leaky. For a toxic product add "
                    f"glucose repression, use pLysS, or move to a tightly "
                    f"controlled promoter such as araBAD or rhaBAD.")
    if any(p.key == "aox1" for p in promoters):
        notes.append(
            "AOX1 means methanol induction: a two-phase feed, and at scale "
            "explosion-rated equipment.")
    if any(p.key == "gal1" for p in promoters):
        notes.append(
            "GAL1 is glucose-repressed. Grow on raffinose and induce with "
            "galactose, or the culture will not express.")

    origins = [p for p in chosen if p.kind == "origin"]
    if any(o.key == "puc_ori" for o in origins) and product_is_toxic:
        warnings.append(
            "A high-copy origin multiplies the burden of a toxic product; a "
            "medium or low-copy origin often gives more protein, not less.")
    if scale != "shake flask" and not any(
            o.key == "genome_integration" for o in origins):
        notes.append(
            "Plasmid-based expression beyond flask scale needs selection "
            "maintained throughout; integration removes that requirement.")

    if host.glycosylation.startswith("high-mannose") and \
            any(p.kind == "signal" for p in chosen):
        notes.append(
            f"{host.name} hyperglycosylates secreted protein ({host.glycosylation}), "
            f"so a therapeutic glycoprotein will not match the human form.")

    return {
        "chassis": host.as_row(),
        "parts": [p.as_row() for p in chosen],
        "unknown_parts": unknown,
        "blocks": blocks,
        "warnings": warnings,
        "notes": notes,
        "verdict": "blocked" if blocks else ("check" if warnings else "plausible"),
        "method": ("Rule-based compatibility check against the chassis and "
                   "parts catalogues. It checks the design as described; it "
                   "does not simulate expression or predict yield."),
        "limitations": [
            "A clean result means no rule fired, not that the construct will "
            "work. Codon usage, mRNA structure, folding and toxicity of the "
            "specific product are not modelled.",
            "Parts not in the catalogue are reported and not checked.",
            f"{host.caution}",
        ],
    }


# --------------------------------------------------------------------------
# biosynthetic routes
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Route:
    product: str
    precursor: str
    steps: tuple
    hosts: tuple
    bottleneck: str
    note: str
    aliases: tuple = ()


_R = [
 ("Mevalonate-derived isoprenoids", "acetyl-CoA",
  ("acetoacetyl-CoA thiolase", "HMG-CoA synthase", "HMG-CoA reductase",
   "mevalonate kinase", "phosphomevalonate kinase",
   "mevalonate diphosphate decarboxylase", "IPP isomerase",
   "prenyltransferase to GPP, FPP or GGPP", "terpene synthase"),
  ("s_cerevisiae_by4741", "cen_pk", "y_lipolytica", "bl21_de3"),
  "HMG-CoA reductase is the committed and most regulated step; a truncated, feedback-insensitive version is the usual fix.",
  "The classic heterologous route in yeast. Acetyl-CoA supply and NADPH, not the pathway enzymes, usually set the ceiling.",
  ("isoprenoid", "terpene", "MVA pathway")),
 ("MEP-derived isoprenoids", "pyruvate and glyceraldehyde-3-phosphate",
  ("DXP synthase", "DXP reductoisomerase", "MEP cytidylyltransferase",
   "CDP-ME kinase", "MEcPP synthase", "HMBPP synthase", "HMBPP reductase",
   "prenyltransferase", "terpene synthase"),
  ("k12_mg1655", "bl21_de3", "synechocystis", "c_glutamicum"),
  "DXP synthase and DXP reductoisomerase; the pathway is also tightly regulated by IPP and FPP levels.",
  "The native bacterial route. More carbon-efficient than mevalonate in theory and harder to deregulate in practice.",
  ("MEP pathway", "DXP pathway")),
 ("Fatty acid-derived chemicals", "acetyl-CoA and malonyl-CoA",
  ("acetyl-CoA carboxylase", "fatty acid synthase",
   "thioesterase for chain length control",
   "reductase or decarboxylase for the final functional group"),
  ("y_lipolytica", "k12_mg1655", "c_glutamicum", "cen_pk"),
  "Acetyl-CoA carboxylase, which is feedback-inhibited by acyl-CoA and is the committed step.",
  "Chain length is set by the thioesterase, so product spectrum is an enzyme choice rather than a process one.",
  ("fatty acid", "oleochemical")),
 ("Shikimate-derived aromatics", "phosphoenolpyruvate and erythrose-4-phosphate",
  ("DAHP synthase", "dehydroquinate synthase", "dehydroquinate dehydratase",
   "shikimate dehydrogenase", "shikimate kinase", "EPSP synthase",
   "chorismate synthase", "product-specific branch"),
  ("k12_mg1655", "c_glutamicum", "cen_pk"),
  "DAHP synthase, feedback-inhibited by the aromatic amino acids; precursor supply of PEP competes with glucose uptake through the PTS.",
  "Relieving PTS competition for PEP is as important as deregulating the first enzyme.",
  ("shikimate", "aromatic amino acid")),
 ("L-lysine", "aspartate",
  ("aspartokinase", "aspartate semialdehyde dehydrogenase",
   "dihydrodipicolinate synthase", "the DAP pathway branch",
   "diaminopimelate decarboxylase", "lysine exporter"),
  ("c_glutamicum", "k12_mg1655"),
  "Aspartokinase, feedback-inhibited by lysine plus threonine; a feedback-resistant allele is the standard first change.",
  "Industrially mature in C. glutamicum: export capacity and NADPH supply are the remaining levers.",
  ("lysine",)),
 ("L-glutamate", "2-oxoglutarate",
  ("glutamate dehydrogenase", "controlled membrane permeability for export"),
  ("c_glutamicum",),
  "Export, not synthesis: glutamate secretion is triggered by altering the membrane, classically with biotin limitation.",
  "The oldest industrial amino acid fermentation, and still the clearest case of a transport-limited pathway.",
  ("glutamate",)),
 ("Polyhydroxybutyrate (PHB)", "acetyl-CoA",
  ("beta-ketothiolase (phaA)", "acetoacetyl-CoA reductase (phaB)",
   "PHB synthase (phaC)"),
  ("k12_mg1655", "p_putida", "c_glutamicum"),
  "NADPH supply for phaB, and carbon partitioning away from growth.",
  "Only three enzymes, which makes it the standard teaching pathway, and the polymer's molecular weight depends on synthase expression level.",
  ("PHB", "polyhydroxyalkanoate", "PHA")),
 ("1,4-butanediol", "succinyl-CoA or 4-hydroxybutyrate",
  ("CoA-dependent succinate semialdehyde dehydrogenase",
   "4-hydroxybutyrate dehydrogenase", "4-hydroxybutyryl-CoA transferase",
   "aldehyde dehydrogenase", "alcohol dehydrogenase"),
  ("k12_mg1655",),
  "Redox balance: the route consumes more NADH than glycolysis supplies without altering central metabolism.",
  "A fully non-natural route built in E. coli; the classic demonstration that a pathway can be designed rather than found.",
  ("BDO", "butanediol")),
 ("n-butanol", "acetyl-CoA",
  ("thiolase", "3-hydroxybutyryl-CoA dehydrogenase", "crotonase",
   "trans-enoyl-CoA reductase", "butyraldehyde dehydrogenase",
   "butanol dehydrogenase"),
  ("k12_mg1655", "cen_pk"),
  "Product toxicity: butanol permeabilises the membrane well below the titre a process needs.",
  "Replacing the oxygen-sensitive Bcd/EtfAB with trans-enoyl-CoA reductase is what made the heterologous route work aerobically.",
  ("butanol",)),
 ("Succinate", "oxaloacetate or the reductive TCA branch",
  ("PEP carboxylase or pyruvate carboxylase", "malate dehydrogenase",
   "fumarase", "fumarate reductase", "dicarboxylate exporter"),
  ("k12_mg1655", "c_glutamicum", "a_niger"),
  "Redox and CO2 supply; the reductive branch fixes CO2 and needs more NADH than glycolysis provides.",
  "One of the few bio-based chemicals where the theoretical yield beats the petrochemical route on carbon.",
  ("succinic acid",)),
 ("Citric acid", "acetyl-CoA into the TCA cycle",
  ("citrate synthase", "limited aconitase activity",
   "manganese-limited medium", "citrate export"),
  ("a_niger", "y_lipolytica"),
  "Trace metal control: manganese at parts per billion changes morphology and yield.",
  "A mature industrial process where the medium, not the genetics, is the main lever.",
  ("citrate",)),
 ("Penicillin and beta-lactams", "L-alpha-aminoadipate, cysteine and valine",
  ("ACV synthetase", "isopenicillin N synthase",
   "acyl-CoA:isopenicillin N acyltransferase"),
  ("a_niger",),
  "Precursor amino acid supply and the non-ribosomal peptide synthetase's size.",
  "Listed as the archetype of a fungal secondary metabolite route; industrial production uses Penicillium, not the chassis here.",
  ("penicillin", "beta-lactam")),
 ("Recombinant monoclonal antibody", "host secretory pathway",
  ("heavy and light chain genes with signal peptides",
   "balanced chain ratio", "folding and assembly in the ER",
   "glycosylation in the Golgi", "secretion"),
  ("cho_k1", "cho_dg44", "expi293", "hek293f"),
  "Chain ratio and ER folding capacity, not transcription: excess heavy chain aggregates and triggers the unfolded protein response.",
  "A protein product rather than a metabolite, included because the design questions are the same: host, promoter, selection and stability.",
  ("antibody", "mAb", "monoclonal")),
]

ROUTES: dict[str, Route] = {}
for _row in _R:
    _r = Route(*_row)
    ROUTES[_r.product.lower()] = _r


def routes_to(target: str) -> list[Route]:
    """Published routes to a target. Empty when the target is not held.

    Deliberately not a retrosynthesis engine: an invented route to a
    molecule nobody has made would look exactly like a real one.
    """
    text = str(target or "").strip().lower()
    if not text:
        return []
    found = []
    for route in ROUTES.values():
        names = [route.product.lower(), *(a.lower() for a in route.aliases)]
        if any(text == n or text in n or n in text for n in names):
            found.append(route)
    return found


def design_pathway(target: str, chassis: str = "") -> dict:
    """A route to a target with the host's fit and the usual bottleneck."""
    found = routes_to(target)
    if not found:
        return {
            "target": target, "routes": [],
            "note": (f"No published route to {target!r} is held here. This "
                     f"catalogue covers {len(ROUTES)} targets and does not "
                     f"invent routes: a generated pathway to a molecule "
                     f"nobody has made would be indistinguishable from a "
                     f"real one. Targets held: "
                     f"{', '.join(sorted(r.product for r in ROUTES.values()))}."),
        }
    host = get_chassis(chassis) if chassis else None
    rows = []
    for route in found:
        suitable = host is None or host.key in route.hosts
        rows.append({
            "product": route.product,
            "precursor": route.precursor,
            "steps": list(route.steps),
            "step_count": len(route.steps),
            "reported_hosts": [CHASSIS[h].name for h in route.hosts
                               if h in CHASSIS],
            "bottleneck": route.bottleneck,
            "note": route.note,
            "chassis_reported_for_this_route": suitable if host else None,
        })
    result = {"target": target, "routes": rows,
              "method": ("Published route knowledge: precursor node, committed "
                         "steps and the bottleneck usually reported. No flux "
                         "is calculated here; run_fba in core_metabolic solves "
                         "a stoichiometric model you supply."),
              "limitations": [
                  "Enzyme steps are named, not parameterised: no kinetics, no "
                  "expression levels and no predicted titre.",
                  "A host listed as reported for a route is where the route "
                  "has been built, not a guarantee it transfers.",
                  "Bottlenecks are what the literature reports most often, "
                  "which is not the same as what will limit your strain.",
              ]}
    if host is not None:
        result["chassis"] = host.as_row()
        if not any(r["chassis_reported_for_this_route"] for r in rows):
            result["chassis_warning"] = (
                f"{host.name} is not among the hosts these routes have been "
                f"reported in. That is not a block, but precursor supply and "
                f"cofactor balance differ enough between chassis that the "
                f"bottleneck may not be the one listed.")
    return result


def statistics() -> dict:
    kinds: dict[str, int] = {}
    for part in PARTS.values():
        kinds[part.kind] = kinds.get(part.kind, 0) + 1
    hosts: dict[str, int] = {}
    for chassis in CHASSIS.values():
        hosts[chassis.kind] = hosts.get(chassis.kind, 0) + 1
    return {"chassis": len(CHASSIS), "chassis_by_type": dict(sorted(hosts.items())),
            "parts": len(PARTS), "parts_by_kind": dict(sorted(kinds.items())),
            "routes": len(ROUTES)}
