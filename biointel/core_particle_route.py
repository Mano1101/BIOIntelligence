"""Walk a foreign particle through a cell, as a conceptual route.

What this is: a rule-based walkthrough of the routes a cell has for taking
something in, which stages each route passes through, and which proteins are
known to act at each stage. It is a way of thinking through a scenario with
the literature's own vocabulary, and of finding the proteins worth staining
or knocking down next.

What this is not, and cannot be made into by adding more rules: a prediction
of what a particular particle will actually do. Uptake route depends on
properties this form does not capture, on the corona the particle acquires in
whatever medium it is in, on the cell type and its state, and on
concentration and time. Published work on the same material in different
cells routinely reports different routes. So every branch below is labelled a
conceptual route, the conditions that favour it are stated, and the fate is
never asserted.

The one quantitative-looking rule here is size, and even that is a
convention: the ~500 nm boundary between phagocytosis and the smaller
endocytic routes is a useful teaching line, not a threshold any cell
measures.
"""
from __future__ import annotations

from dataclasses import dataclass, field

UNSPECIFIED = "unspecified"

#: Particle kinds the form offers. "other" is kept so an unusual material is
#: described rather than forced into a category it does not fit.
PARTICLE_KINDS = (
    "bacterium", "enveloped virus", "non-enveloped virus", "nanoparticle",
    "liposome or lipid nanoparticle", "polymer particle", "protein or peptide",
    "antibody", "DNA", "RNA", "small molecule", "toxin", "mineral or dust",
    "other",
)

#: Cell contexts that change which routes are even available. Macrophages
#: phagocytose professionally; most cells do not.
CELL_CONTEXTS = (
    "generic animal cell", "macrophage", "dendritic cell", "neuron",
    "hepatocyte", "epithelial cell", "endothelial cell", "fibroblast",
    "cancer cell line",
)

#: Cell types that take up large particles as part of their job. In anything
#: else, phagocytosis of a micron-scale particle is the exception and the
#: report says so.
PHAGOCYTES = {"macrophage", "dendritic cell"}


@dataclass
class Particle:
    """What the user knows about the particle. Everything may be unknown."""
    kind: str = UNSPECIFIED
    size_nm: float | None = None
    charge: str = UNSPECIFIED            # positive | negative | neutral
    shape: str = UNSPECIFIED
    coating: str = UNSPECIFIED           # ligand, PEG, antibody, none
    corona: str = UNSPECIFIED            # assumed | stripped | unknown
    concentration: str = UNSPECIFIED
    exposure: str = UNSPECIFIED
    cell: str = "generic animal cell"

    def stated(self) -> dict:
        """Only what was actually given, so a report cannot imply more."""
        out = {}
        for name, value in self.__dict__.items():
            if value in (None, "", UNSPECIFIED):
                continue
            out[name] = value
        return out

    def unknown(self) -> list[str]:
        return [name for name, value in self.__dict__.items()
                if value in (None, "", UNSPECIFIED)]


@dataclass
class Stage:
    """One step of a route, with the machinery known to act there."""
    number: int
    name: str
    what_happens: str
    proteins: tuple[str, ...]
    compartment: str
    conditions: str = ""
    uncertainty: str = ""
    sources: tuple[str, ...] = ()


@dataclass
class Route:
    """One conceptual way in, and why it is being offered."""
    key: str
    name: str
    why: str
    favoured_when: str
    against: str
    stages: list[Stage] = field(default_factory=list)
    sources: tuple[str, ...] = ()
    confidence: str = "conceptual"


# --------------------------------------------------------------- stages

def _binding_stage(particle: Particle) -> Stage:
    proteins = ["glycocalyx glycoproteins and glycosaminoglycans"]
    note = ""
    if particle.coating not in (UNSPECIFIED, "none"):
        proteins.append(f"receptors for the {particle.coating} on the surface")
    if particle.kind == "bacterium":
        proteins += ["complement C3b and CR3 (ITGAM/ITGB2)", "Fc receptors "
                     "(FCGR1A, FCGR2A, FCGR3A) if the particle is opsonised",
                     "scavenger receptors (MSR1, CD36)", "Dectin-1 (CLEC7A)"]
    if particle.kind in ("nanoparticle", "polymer particle",
                         "mineral or dust", "liposome or lipid nanoparticle"):
        proteins += ["serum proteins forming the corona (albumin, "
                     "apolipoproteins, complement, immunoglobulins)"]
        note = ("For a synthetic particle in serum, what the cell meets is "
                "the corona rather than the bare surface, so the engineered "
                "surface chemistry is not necessarily what determines "
                "binding.")
    if particle.kind == "enveloped virus":
        proteins += ["the virus's own receptor, which is virus-specific and "
                     "not inferable from particle properties"]
    if particle.charge == "positive":
        proteins += ["sialylated and sulfated glycans (electrostatic "
                     "adsorption)"]
        note = (note + " ").strip() + ("A cationic surface adsorbs to the "
                "anionic glycocalyx readily, which raises apparent uptake "
                "without identifying a route.")
    return Stage(
        1, "Surface binding",
        "The particle reaches the glycocalyx and whatever it adsorbs or binds.",
        tuple(proteins), "Glycocalyx and plasma membrane",
        conditions="Requires contact; sedimentation and diffusion decide that "
                   "before any receptor does.",
        uncertainty=note or "Binding is not uptake.",
        sources=("Monopoli 2012", "Conner 2003"))


def _early_endosome_stage() -> Stage:
    return Stage(
        3, "Early endosome sorting",
        "The vesicle fuses with the early endosome, where cargo is either "
        "recycled back to the surface or carried on toward degradation.",
        ("RAB5A", "EEA1", "PI3K VPS34 (PIK3C3) making PI(3)P",
         "RAB4A and RAB11A for recycling", "sorting nexins (SNX1, SNX5)",
         "retromer (VPS26A, VPS29, VPS35)"),
        "Early endosome",
        conditions="Reached by every endocytic route; the split between "
                   "recycling and maturation decides most of what follows.",
        uncertainty="The proportion recycled versus retained is cell-type "
                    "and cargo dependent and is not predictable from "
                    "particle properties.",
        sources=("Huotari 2011",))


def _late_endosome_stage() -> Stage:
    return Stage(
        4, "Late endosome and lysosome",
        "Maturation: the lumen acidifies, hydrolases arrive, and the "
        "compartment fuses with lysosomes.",
        ("RAB7A", "V-ATPase (ATP6V1A, ATP6V0A1) acidifying to pH ~4.5-5",
         "LAMP1 and LAMP2", "cathepsins B, D and L",
         "HOPS complex (VPS11, VPS16, VPS18, VPS33A)",
         "NPC1 and NPC2 for lipid egress"),
        "Late endosome / lysosome",
        conditions="The default destination for cargo that is not recycled.",
        uncertainty="Degradation is the usual outcome for most material; "
                    "whether a given particle is degraded depends on its "
                    "chemistry, and a mineral or inert particle may persist.",
        sources=("Huotari 2011",))


def _escape_stage() -> Stage:
    return Stage(
        5, "Endosomal escape",
        "Some material reaches the cytosol from the endosome. For a "
        "designed delivery system this is the step that is being engineered; "
        "for most particles it does not happen measurably.",
        ("no single machinery: proposed mechanisms include proton-sponge "
         "osmotic swelling, membrane fusion by ionisable lipids, pore "
         "formation by viral or peptide fusogens, and ESCRT-dependent "
         "membrane repair (CHMP4B) opposing it",),
        "Endosome membrane",
        conditions="Requires a specific escape mechanism. It is not a "
                   "property particles have by default.",
        uncertainty="HYPOTHESIS, AND CONDITIONAL. Escape efficiency is "
                    "contested in the literature, the assays used to measure "
                    "it disagree with each other, and reported values for "
                    "the same chemistry span orders of magnitude. Treat any "
                    "number for it as method-dependent.",
        sources=())


def _sensing_stage(particle: Particle) -> Stage:
    proteins, where = [], "Endosome and cytosol"
    if particle.kind in ("bacterium", "toxin", "other"):
        proteins += ["TLR4 with MD-2 (LY96) and CD14 at the surface",
                     "TLR2/TLR1 and TLR2/TLR6 heterodimers",
                     "NOD1 and NOD2 in the cytosol"]
    if particle.kind in ("enveloped virus", "non-enveloped virus", "RNA"):
        proteins += ["TLR3 (endosomal double-stranded RNA)",
                     "TLR7 and TLR8 (endosomal single-stranded RNA)",
                     "RIG-I (DDX58) and MDA5 (IFIH1) with MAVS in the cytosol"]
    if particle.kind == "DNA" or particle.kind in ("enveloped virus",
                                                   "non-enveloped virus"):
        proteins += ["TLR9 (endosomal CpG DNA)",
                     "cGAS (CGAS) and STING (STING1) with TBK1 and IRF3 "
                     "for cytosolic DNA"]
    if particle.kind in ("nanoparticle", "mineral or dust", "polymer particle"):
        proteins += ["NLRP3 with ASC (PYCARD) and caspase-1, which crystalline "
                     "and lysosome-destabilising materials have been reported "
                     "to activate"]
    if not proteins:
        proteins = ["no sensor is implied by what was specified; innate "
                    "sensing depends on a molecular pattern the particle may "
                    "not carry"]
    return Stage(
        6, "Innate immune sensing",
        "Receptors that recognise molecular patterns, at the surface, in the "
        "endosome, or in the cytosol.",
        tuple(proteins), where,
        conditions="Requires the pattern the receptor recognises, and the "
                   "receptor to be expressed in this cell type. Most "
                   "non-immune cells express a narrower set.",
        uncertainty="Sensing is not inferable from size or charge. A "
                    "material that activates a sensor in one report may not "
                    "in another; endotoxin contamination is a common "
                    "confounder in nanoparticle work and is worth excluding "
                    "before attributing a response to the particle.",
        sources=("Kawai 2010", "Sun 2013"))


def _outcome_stage() -> Stage:
    return Stage(
        7, "Possible outcomes",
        "What the cell may do next. These are the outcomes that remain "
        "consistent with the route, not a prediction of which one happens.",
        ("degradation in the lysosome",
         "recycling or exocytosis back out (RAB11A, RAB27A)",
         "antigen processing and presentation (MHC class II, HLA-DR, in "
         "professional antigen-presenting cells)",
         "cytokine and interferon signalling (NF-kB, IRF3, type I IFN)",
         "autophagy (LC3B/MAP1LC3B, ATG5, ATG7, SQSTM1)",
         "apoptosis (CASP3, CASP9) or pyroptosis (GSDMD) if the cell is "
         "stressed enough",
         "persistence of an undegradable particle",
         "no detectable effect"),
        "Whole cell",
        conditions="Which outcome dominates depends on dose, time, cell type "
                   "and cell state.",
        uncertainty="'No detectable effect' is on this list deliberately and "
                    "is a common result. A route being available does not "
                    "mean a consequence follows.",
        sources=())


# --------------------------------------------------------------- routes

def _phagocytosis(particle: Particle) -> Route:
    professional = particle.cell in PHAGOCYTES
    route = Route(
        "phagocytosis", "Phagocytosis",
        why=("The particle is large enough that the actin-driven engulfment "
             "route is the one usually described for it."),
        favoured_when="Particles above roughly 500 nm, and especially "
                      "micron-scale particles and bacteria; strongly "
                      "favoured in macrophages and dendritic cells.",
        against=("Most non-phagocytic cells engulf a micron-scale particle "
                 "poorly or not at all, so in an epithelial or neuronal "
                 "context this route should not be assumed."
                 if not professional else
                 "Even in a phagocyte, engulfment needs a recognised surface: "
                 "opsonised and unopsonised particles behave differently."),
        sources=("Flannagan 2012", "Swanson 2008"))
    route.stages = [
        _binding_stage(particle),
        Stage(2, "Engulfment",
              "The membrane extends around the particle and closes, driven by "
              "actin polymerisation, forming a phagosome.",
              ("actin (ACTB) with the WAVE and WASP complexes",
               "RAC1 and CDC42", "ARP2/3 (ACTR2, ACTR3)",
               "myosin II (MYH9)", "PI3K (PIK3CA) and PI(3,4,5)P3",
               "Fc receptor or complement receptor signalling through SYK"),
              "Plasma membrane and cortical actin",
              conditions="Needs receptor engagement and an intact actin "
                         "cortex; blocked by cytochalasin D or latrunculin.",
              uncertainty="Engulfment of a non-opsonised synthetic particle "
                          "is less well characterised than of a bacterium.",
              sources=("Flannagan 2012",)),
        _early_endosome_stage(),
        _late_endosome_stage(),
        _sensing_stage(particle),
        _outcome_stage(),
    ]
    route.stages[2] = Stage(
        3, "Phagosome maturation",
        "The phagosome acquires endosomal markers in sequence and acidifies.",
        ("RAB5A then RAB7A", "EEA1", "V-ATPase",
         "NADPH oxidase (CYBB, NCF1) in phagocytes, producing the oxidative "
         "burst", "LAMP1"),
        "Phagosome",
        conditions="The oxidative burst is a phagocyte capability; most cells "
                   "do not have it.",
        uncertainty="Some bacteria actively arrest maturation; that is a "
                    "pathogen-specific property, not a general one.",
        sources=("Flannagan 2012", "Huotari 2011"))
    return route


def _clathrin(particle: Particle) -> Route:
    route = Route(
        "clathrin", "Clathrin-mediated endocytosis",
        why=("The particle carries a ligand, so the receptor-driven route is "
             "the one to consider first."
             if particle.coating not in (UNSPECIFIED, "none")
             else "The size range is one where this route is commonly "
                  "described."),
        favoured_when="Ligand-bearing or antibody-coated particles up to "
                      "roughly 200 nm; the classical receptor route.",
        against="Vesicle geometry limits cargo size; particles much above "
                "~200 nm are not usually taken this way. Inhibitor evidence "
                "for this route is weak on its own — chlorpromazine and "
                "dynasore have off-target effects — so a route assignment "
                "resting only on an inhibitor is not settled.",
        sources=("Conner 2003",))
    route.stages = [
        _binding_stage(particle),
        Stage(2, "Coated-pit assembly and pinching off",
              "The receptor is clustered into a clathrin-coated pit, which "
              "invaginates and is cut free.",
              ("clathrin heavy chain (CLTC) and light chains",
               "AP-2 complex (AP2A1, AP2B1, AP2M1)", "dynamin-2 (DNM2)",
               "epsin (EPN1) and AP180 (SNAP91)", "BAR-domain proteins "
               "(AMPH, BIN1)", "actin (ACTB) assisting"),
              "Clathrin-coated pit",
              conditions="Requires a receptor with a sorting motif and "
                         "dynamin GTPase activity.",
              uncertainty="",
              sources=("Conner 2003",)),
        _early_endosome_stage(), _late_endosome_stage(),
        _escape_stage(), _sensing_stage(particle), _outcome_stage(),
    ]
    return route


def _caveolae(particle: Particle) -> Route:
    route = Route(
        "caveolae", "Caveolae and raft-dependent endocytosis",
        why="A cholesterol-rich microdomain route, often reported for "
            "particles of this size range.",
        favoured_when="Particles around 50-80 nm; cells rich in caveolae "
                      "(endothelium, adipocytes, muscle).",
        against="Many cells have few caveolae, and some reported "
                "caveolae-dependent uptake rests on cholesterol depletion, "
                "which disturbs the membrane generally rather than caveolae "
                "specifically.",
        sources=("Conner 2003",))
    route.stages = [
        _binding_stage(particle),
        Stage(2, "Caveolar invagination",
              "The particle enters a flask-shaped caveola, which pinches off.",
              ("caveolin-1 (CAV1)", "cavin-1 (PTRF)", "dynamin-2 (DNM2)",
               "cholesterol and sphingolipids", "EHD2"),
              "Caveola / lipid raft",
              conditions="Needs caveolin expression and membrane cholesterol.",
              uncertainty="Where caveolar cargo goes afterwards is less "
                          "settled than for the clathrin route; a "
                          "caveosome as a distinct compartment is disputed.",
              sources=("Conner 2003",)),
        _early_endosome_stage(), _late_endosome_stage(),
        _escape_stage(), _sensing_stage(particle), _outcome_stage(),
    ]
    return route


def _macropinocytosis(particle: Particle) -> Route:
    route = Route(
        "macropinocytosis", "Macropinocytosis",
        why="Bulk fluid-phase uptake, which takes in whatever is in the "
            "medium without needing a receptor for it.",
        favoured_when="No specific ligand; growth-factor-stimulated or "
                      "constitutively ruffling cells; macrophages, "
                      "dendritic cells, and many cancer lines with activated "
                      "RAS.",
        against="Non-selective, so it carries in a lot of medium with the "
                "particle. Being receptor-independent, it cannot explain "
                "selective uptake.",
        sources=("Swanson 2008",))
    route.stages = [
        _binding_stage(particle),
        Stage(2, "Membrane ruffling and macropinosome closure",
              "The membrane ruffles and encloses a large volume of "
              "extracellular fluid along with anything in it.",
              ("actin (ACTB) and ARP2/3", "CDC42 and RAC1", "PAK1",
               "PI3K (PIK3CA)", "Na+/H+ exchanger NHE1 (SLC9A1)",
               "myosin II (MYH9)"),
              "Plasma membrane and cortical actin",
              conditions="Blocked by amiloride derivatives such as EIPA, "
                         "which is the usual, if imperfect, test for it.",
              uncertainty="",
              sources=("Swanson 2008",)),
        _early_endosome_stage(), _late_endosome_stage(),
        _sensing_stage(particle), _outcome_stage(),
    ]
    return route


def _viral_fusion(particle: Particle) -> Route:
    route = Route(
        "fusion", "Receptor binding and membrane fusion",
        why="An enveloped virus can deliver its contents by fusing with a "
            "membrane, either at the surface or after endocytosis.",
        favoured_when="Enveloped viruses with a fusion protein; the pH at "
                      "which that protein is triggered decides whether "
                      "fusion happens at the surface or in the endosome.",
        against="Entirely virus-specific. Which receptor, which compartment "
                "and which pH cannot be inferred from particle properties, "
                "and this application does not hold per-virus receptor data.",
        sources=())
    route.stages = [
        _binding_stage(particle),
        Stage(2, "Receptor engagement and priming",
              "The viral glycoprotein binds its receptor and may be cleaved "
              "by a host protease.",
              ("the virus's own receptor (virus-specific)",
               "host proteases such as furin, TMPRSS2 or cathepsin L where "
               "priming is required"),
              "Plasma membrane or endosome",
              conditions="Requires the specific receptor to be expressed.",
              uncertainty="Named proteases are examples of host factors used "
                          "by some viruses, not a general requirement.",
              sources=()),
        Stage(3, "Fusion and genome release",
              "The viral and cellular membranes fuse and the genome reaches "
              "the cytosol.",
              ("the viral fusion protein", "endosomal low pH where the "
               "fusion protein is pH-triggered", "host membrane lipids"),
              "Plasma membrane or endosome membrane",
              conditions="Surface fusion for pH-independent viruses; "
                         "endosomal fusion for pH-dependent ones.",
              uncertainty="Which of the two applies is a property of the "
                          "virus and is not determined here.",
              sources=()),
        _sensing_stage(particle), _outcome_stage(),
    ]
    return route


def _direct_small_molecule(particle: Particle) -> Route:
    route = Route(
        "direct", "Diffusion or carrier-mediated transport",
        why="A small molecule does not need a vesicle: it may cross the "
            "membrane directly or be carried by a transporter.",
        favoured_when="Molecules below roughly 1 nm; lipophilic compounds "
                      "diffuse, charged and polar ones need a transporter.",
        against="Endocytosis is not the relevant question for a small "
                "molecule, so the endosomal stages below do not apply.",
        sources=())
    route.stages = [
        Stage(1, "Crossing the membrane",
              "Passive diffusion for lipophilic molecules, or transport by a "
              "specific carrier.",
              ("SLC transporters (substrate-specific)",
               "ABC efflux transporters (ABCB1/P-glycoprotein, ABCG2) "
               "pumping the molecule back out",
               "the lipid bilayer itself for passive diffusion"),
              "Plasma membrane",
              conditions="Diffusion scales with lipophilicity; transport "
                         "needs the right carrier to be expressed.",
              uncertainty="Efflux can keep intracellular concentration far "
                          "below the medium concentration, which is a common "
                          "reason a compound appears inactive in cells.",
              sources=()),
        Stage(2, "Intracellular distribution",
              "Where the molecule accumulates depends on its chemistry.",
              ("lysosomal trapping of weak bases at pH ~5",
               "albumin and lipid droplet binding",
               "cytochrome P450 enzymes (CYP3A4) in the ER for metabolism"),
              "Cytosol and organelles",
              conditions="Weak bases concentrate in acidic compartments.",
              uncertainty="",
              sources=()),
        _outcome_stage(),
    ]
    return route


#: Full citations for the short keys the stages carry. Every key used above
#: has an entry here, and the test suite checks that.
SOURCES = {
    "Conner 2003": {
        "citation": "Conner SD, Schmid SL. Regulated portals of entry into "
                    "the cell. Nature. 2003;422(6927):37-44.",
        "doi": "10.1038/nature01451"},
    "Huotari 2011": {
        "citation": "Huotari J, Helenius A. Endosome maturation. EMBO J. "
                    "2011;30(17):3481-3500.",
        "doi": "10.1038/emboj.2011.286"},
    "Kawai 2010": {
        "citation": "Kawai T, Akira S. The role of pattern-recognition "
                    "receptors in innate immunity: update on Toll-like "
                    "receptors. Nat Immunol. 2010;11(5):373-384.",
        "doi": "10.1038/ni.1863"},
    "Sun 2013": {
        "citation": "Sun L, Wu J, Du F, Chen X, Chen ZJ. Cyclic GMP-AMP "
                    "synthase is a cytosolic DNA sensor that activates the "
                    "type I interferon pathway. Science. 2013;339(6121):"
                    "786-791.",
        "doi": "10.1126/science.1232458"},
    "Flannagan 2012": {
        "citation": "Flannagan RS, Jaumouille V, Grinstein S. The cell "
                    "biology of phagocytosis. Annu Rev Pathol. 2012;7:61-98.",
        "doi": "10.1146/annurev-pathol-011811-132445"},
    "Swanson 2008": {
        "citation": "Swanson JA. Shaping cups into phagosomes and "
                    "macropinosomes. Nat Rev Mol Cell Biol. 2008;9(8):"
                    "639-649.",
        "doi": "10.1038/nrm2447"},
    "Monopoli 2012": {
        "citation": "Monopoli MP, Aberg C, Salvati A, Dawson KA. "
                    "Biomolecular coronas provide the biological identity of "
                    "nanosized materials. Nat Nanotechnol. 2012;7(12):"
                    "779-786.",
        "doi": "10.1038/nnano.2012.207"},
}


def routes_for(particle: Particle) -> list[Route]:
    """Which conceptual routes are worth considering, most relevant first.

    More than one is returned on purpose. A particle of a given size does not
    have a route; a cell has routes, and several are usually open to it.
    Returning one would be a prediction dressed as a lookup.
    """
    size = particle.size_nm
    chosen: list[Route] = []

    if particle.kind == "small molecule" or (size is not None and size < 2):
        return [_direct_small_molecule(particle)]

    if particle.kind == "enveloped virus":
        chosen.append(_viral_fusion(particle))

    if particle.kind == "bacterium" or (size is not None and size > 500):
        chosen.append(_phagocytosis(particle))

    has_ligand = particle.coating not in (UNSPECIFIED, "none")
    if size is None or size <= 300:
        if has_ligand or particle.kind in ("antibody", "protein or peptide",
                                           "non-enveloped virus"):
            chosen.append(_clathrin(particle))
        if size is None or 20 <= size <= 120:
            chosen.append(_caveolae(particle))
        if not has_ligand:
            chosen.append(_macropinocytosis(particle))
    if not chosen:
        chosen = [_clathrin(particle), _macropinocytosis(particle)]
        if size is not None and size > 300:
            chosen.insert(0, _phagocytosis(particle))

    # No duplicates, order preserved.
    seen, unique = set(), []
    for route in chosen:
        if route.key not in seen:
            seen.add(route.key)
            unique.append(route)
    return unique


def walk(particle: Particle) -> dict:
    """The whole scenario: routes, stages, proteins, conditions, sources."""
    chosen = routes_for(particle)
    keys = {key for route in chosen for stage in route.stages
            for key in stage.sources} | {key for route in chosen
                                         for key in route.sources}
    professional = particle.cell in PHAGOCYTES

    return {
        "particle": particle.stated(),
        "unspecified": particle.unknown(),
        "cell_context": particle.cell,
        "routes": [{
            "key": route.key,
            "name": route.name,
            "why_offered": route.why,
            "favoured_when": route.favoured_when,
            "arguments_against": route.against,
            "confidence": route.confidence,
            "stages": [{
                "number": stage.number,
                "name": stage.name,
                "what_happens": stage.what_happens,
                "compartment": stage.compartment,
                "proteins": list(stage.proteins),
                "conditions": stage.conditions,
                "uncertainty": stage.uncertainty,
                "sources": [SOURCES[k]["citation"] for k in stage.sources
                            if k in SOURCES],
            } for stage in route.stages],
        } for route in chosen],
        "route_count": len(chosen),
        "cell_note": (
            "This is a professional phagocyte, so the engulfment routes are "
            "part of its normal function."
            if professional else
            f"{'An' if particle.cell[0] in 'aeiou' else 'A'} {particle.cell} is not a professional phagocyte. Routes that "
            "depend on engulfment should not be assumed for it without "
            "evidence in that cell type."),
        "label": ("CONCEPTUAL ROUTE — the actual fate depends on particle "
                  "properties, the corona acquired in the medium, the cell "
                  "type and its state, the dose and the time. Nothing here "
                  "is a prediction for this particle."),
        "sources": [SOURCES[k] for k in sorted(keys) if k in SOURCES],
        "method": (
            "Routes are selected by rules over what was specified: particle "
            "kind, size against the conventional ~500 nm engulfment line, "
            "and whether a ligand or coating was given. Every route the "
            "rules admit is returned, with the stages that route passes "
            "through and the proteins the literature places at each stage."),
        "limitations": (
            "A rule-based walkthrough, not a model. It takes no account of "
            "the corona a particle acquires in a particular medium, of "
            "receptor expression in a particular cell, or of dose and time, "
            "and published work on the same material in different cells "
            "routinely reports different routes. The ~500 nm boundary is a "
            "convention, not a threshold any cell measures. Endosomal escape "
            "is marked as a hypothesis because the assays that measure it "
            "disagree. No toxicity, pathogenicity or therapeutic conclusion "
            "follows from anything here, and none is offered."
            + (" " + str(len(particle.unknown())) + " of the form's fields "
               "were left unspecified, so the routes shown are the broad set "
               "rather than a narrowed one." if particle.unknown() else "")),
    }
