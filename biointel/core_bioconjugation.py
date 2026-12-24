"""Attaching a probe to a nanoparticle, keyed on chemistry rather than material.

The question "how do I put an aptamer on my nanoparticle?" cannot be answered
from the particle's material. Gold, carbon, liposome, PLGA, silica and iron
oxide are coupled by whatever functional group sits on their surface, and the
same group is handled the same way whatever it is attached to. So this module
is keyed on the pair (surface group, probe modification), which makes it apply
to any particle whose surface chemistry is known -- including materials nobody
has written an entry for.

It also answers the question that is easiest to get wrong: some pairs cannot
be joined directly at all. An amine-terminated particle and an amine-modified
aptamer are both nucleophiles and will not form a bond with each other; that
pair needs a homobifunctional crosslinker, or one side has to be changed.
Saying so is the point of the planner -- silently ranking a method that cannot
work would be worse than saying nothing.

Routes with no protocol in this library are still listed, marked so, rather
than left out: knowing a route exists is useful even when the recipe is not
here, and inventing the recipe is not acceptable.
"""
from __future__ import annotations

__all__ = ["SURFACE_GROUPS", "PROBE_MODIFICATIONS", "COUPLING_ROUTES",
           "CONJUGATION_METHODS", "CONJUGATION_MATERIALS", "CONJUGATION_CATEGORIES",
           "plan_conjugation", "describe_route"]


# What can sit on a particle surface. The material is deliberately not part of
# the key: these behave the same on carbon, gold, silica or a liposome.
SURFACE_GROUPS: dict[str, str] = {
    "amine": "Primary amine (-NH2) on the particle surface.",
    "carboxyl": "Carboxylic acid (-COOH) on the particle surface.",
    "thiol": "Free thiol (-SH) on the particle surface.",
    "maleimide": "Maleimide, usually introduced on a PEG spacer.",
    "nhs_ester": "Pre-activated NHS ester, ready to react with an amine.",
    "azide": "Azide for strain-promoted or copper-catalysed click chemistry.",
    "alkyne": "Terminal alkyne for copper-catalysed click chemistry.",
    "streptavidin": "Streptavidin or avidin coating.",
    "biotin": "Biotin on the particle surface.",
    "bare_gold": "Unfunctionalised gold, which binds thiols directly.",
    "hydroxyl": "Hydroxyl (-OH), usually requiring activation first.",
    "none": "No functional group identified yet.",
}

# What can be ordered on the 5' or 3' end of an aptamer or oligonucleotide.
PROBE_MODIFICATIONS: dict[str, str] = {
    "amine": "5'- or 3'-amino modifier (-NH2).",
    "thiol": "5'- or 3'-thiol modifier (-SH), often supplied as a disulfide.",
    "carboxyl": "Carboxyl-terminated probe (-COOH).",
    "biotin": "Biotin-TEG or similar biotin modifier.",
    "azide": "Azide modifier for click chemistry.",
    "alkyne": "Alkyne modifier for click chemistry.",
    "maleimide": "Maleimide-modified probe.",
    "none": "Unmodified oligonucleotide.",
}


CONJUGATION_METHODS: dict[str, dict] = {

    "edc_nhs_amide": {
        "name": "EDC/sulfo-NHS amide coupling (carboxyl surface + amine probe)",
        "categories": ["nanoparticle_conjugation", "amide_coupling"],
        "principle": (
            "A water-soluble carbodiimide activates a surface carboxyl to an "
            "unstable O-acylisourea. Sulfo-NHS converts that into a "
            "semi-stable NHS ester, which then reacts with a primary amine to "
            "give an amide bond. Adding sulfo-NHS is what makes the two-step "
            "form possible, because the activated ester survives long enough "
            "to be isolated from the carbodiimide."),
        "starting_material": "A carboxyl-bearing nanoparticle and an amine-modified aptamer",
        "product": "Aptamer covalently amide-linked to the particle surface",
        "reagents": ["EDC", "sulfo-NHS", "MES buffer", "amine-modified aptamer",
                     "carboxyl nanoparticle"],
        "equipment": ["microcentrifuge or ultrafiltration device", "rotator or shaker",
                      "spectrophotometer or plate reader"],
        "steps": [
            {"text": "Suspend the carboxyl particles in a non-amine, non-carboxylate buffer; MES is the usual choice.",
             "source": "published"},
            {"text": "Add EDC and sulfo-NHS to activate the surface carboxyl groups.",
             "source": "published"},
            {"text": "Remove excess carbodiimide, then add the amine-modified aptamer and let the amide bond form.",
             "source": "published"},
            {"text": "Quench unreacted ester, then wash away free aptamer by centrifugation or ultrafiltration.",
             "source": "general-practice"},
            {"text": "Quantify how much aptamer is bound, and confirm the particles are still dispersed.",
             "source": "general-practice"},
        ],
        "conditions": (
            "The source reports that sulfo-NHS is not required for a "
            "carbodiimide reaction but greatly enhances coupling efficiency, "
            "and that using it makes a two-step reaction possible. For the "
            "two-step form the activation is run in MES buffer, or another "
            "buffer containing neither amine nor carboxylate, because either "
            "would compete for the activated ester. Hydrolysis is the main "
            "reaction competing with aminolysis of the NHS ester, so the "
            "activated particles are carried to the coupling step without "
            "delay. Exact molar ratios, pH and times depend on the particle "
            "and its carboxyl density and should be taken from a procedure "
            "for that particle rather than assumed."),
        "controls": [
            "Particles carried through the whole procedure with the aptamer omitted",
            "Particles mixed with the aptamer but with EDC omitted, to measure how much simply adsorbs",
            "A scrambled-sequence oligonucleotide of the same length and modification",
        ],
        "validation": (
            "Aptamer loading per particle measured against a standard curve of "
            "the free aptamer; hydrodynamic diameter and zeta potential before "
            "and after coupling; target binding compared with the "
            "scrambled-sequence control."),
        "cost": "low",
        "purity": "requires washing",
        "time_hours": 6.0,
        "limitations": (
            "The non-covalent control matters: oligonucleotides adsorb to many "
            "nanoparticle surfaces without any chemistry, so a loading number "
            "with no EDC-omitted control does not show covalent attachment. "
            "EDC chemistry cannot distinguish between carboxyls, so a particle "
            "carrying several kinds will be modified at all of them, and an "
            "aptamer that itself carries a carboxyl can be crosslinked to "
            "other aptamers. Particles often aggregate when their surface "
            "charge is neutralised during coupling."),
        "reference": {
            "authors": "Staros JV, Wright RW, Swingle DM",
            "title": "Enhancement by N-hydroxysulfosuccinimide of water-soluble carbodiimide-mediated coupling reactions",
            "journal": "Analytical Biochemistry",
            "year": 1986, "volume": "156", "pages": "220–222",
            "doi": "10.1016/0003-2697(86)90176-4",
        },
    },

    "thiol_gold": {
        "name": "Thiol–gold conjugation with salt ageing (bare gold + thiol probe)",
        "categories": ["nanoparticle_conjugation", "gold_nanoparticle"],
        "principle": (
            "A thiol-modified oligonucleotide chemisorbs onto gold through the "
            "well established adsorption of alkyl thiols on gold, with no "
            "coupling reagent. Both the DNA and a citrate-capped gold particle "
            "carry negative charge, so the difficulty is not forming the bond "
            "but overcoming the repulsion long enough to pack the surface."),
        "starting_material": "Citrate-capped gold nanoparticles and a thiol-modified aptamer",
        "product": "Gold particles carrying a dense, upright oligonucleotide shell",
        "reagents": ["citrate-capped gold nanoparticles", "thiol-modified aptamer",
                     "sodium chloride", "phosphate buffer",
                     "tris(2-carboxyethyl)phosphine"],
        "equipment": ["microcentrifuge", "sonicator", "UV-visible spectrophotometer",
                      "rotator or shaker"],
        "steps": [
            {"text": "Reduce the supplied disulphide to a free thiol and remove the reducing agent; thiol-modified oligonucleotides are usually shipped as a protected disulphide.",
             "source": "general-practice"},
            {"text": "Add the thiol-modified oligonucleotide to the citrate-capped particles in a very low-salt buffer.",
             "source": "published"},
            {"text": "Raise the sodium chloride concentration in small steps over one to two days, letting the particles equilibrate at each step.",
             "source": "published"},
            {"text": "Sonicate during the salt steps; the source evaluates sonication as one of the variables that raises coverage.",
             "source": "published"},
            {"text": "Wash away unbound oligonucleotide by repeated centrifugation and resuspension.",
             "source": "general-practice"},
            {"text": "Quantify loading per particle and check the plasmon band for aggregation.",
             "source": "general-practice"},
        ],
        "conditions": (
            "The source reports maximum loading when the particles are salt "
            "aged to about 0.7 M sodium chloride in the presence of DNA "
            "carrying a poly(ethylene glycol) spacer, and evaluates salt "
            "concentration, spacer composition, particle size and degree of "
            "sonication as the variables that govern coverage. Citrate-capped "
            "particles start in a very low-salt buffer, around 10 mM sodium or "
            "less; salt is then added gradually over one to two days, because "
            "at each concentration a certain DNA density is reached that lets "
            "the particles survive the next small increment. Adding the salt "
            "at once aggregates them irreversibly. The oligonucleotide also "
            "changes from lying parallel to the gold to standing upright as "
            "coverage rises."),
        "controls": [
            "Particles carried through the salt steps with no oligonucleotide, which should aggregate",
            "A UV-visible spectrum before and after, to show the plasmon band has not broadened or red-shifted",
            "A scrambled-sequence oligonucleotide with the same modification and spacer",
            "An unmodified oligonucleotide with no thiol, carried through the same steps: it adsorbs but does not chemisorb, so it measures the non-specific background",
        ],
        "validation": (
            "Loading per particle against a standard curve of the released "
            "oligonucleotide; the plasmon band position and width; "
            "hydrodynamic diameter before and after; salt stability of the "
            "finished conjugate compared with bare particles."),
        "cost": "medium",
        "purity": "good",
        "time_hours": 48.0,
        "limitations": (
            "Salt ageing takes one to two days and cannot be hurried: the "
            "whole method is a race between adding enough salt to screen the "
            "charge and adding so much that the particles aggregate. The "
            "linkage is chemisorption, not a covalent bond in the ordinary "
            "sense, and it is displaced by other thiols, including "
            "dithiothreitol and cellular glutathione. Coverage depends on "
            "particle size and on the spacer, so a loading figure for one "
            "particle size does not transfer to another. A dense upright shell "
            "may stop an aptamer folding into the structure it needs to bind. "
            "Oligonucleotides also adsorb to gold without their thiol, so a "
            "loading figure measured without an unmodified-oligonucleotide "
            "control does not show that the thiol did the work."),
        "reference": {
            "authors": "Hurst SJ, Lytton-Jean AKR, Mirkin CA",
            "title": "Maximizing DNA loading on a range of gold nanoparticle sizes",
            "journal": "Analytical Chemistry",
            "year": 2006, "volume": "78", "pages": "8313–8318",
            "doi": "10.1021/ac0613582", "pmid": "17165821",
        },
        "further_reading": [
            {"authors": "Mirkin CA, Letsinger RL, Mucic RC, Storhoff JJ",
             "title": "A DNA-based method for rationally assembling nanoparticles into macroscopic materials",
             "journal": "Nature", "year": 1996, "volume": "382",
             "pages": "607–609", "doi": "10.1038/382607a0"},
        ],
    },

    "spdp_thiolation": {
        "name": "SPDP thiolation and disulphide conjugation (amine + amine, heterobifunctional)",
        "categories": ["nanoparticle_conjugation", "crosslinking", "thiolation"],
        "principle": (
            "SPDP carries two different reactive groups. Its "
            "N-hydroxysuccinimide ester reacts with an amine; its 2-pyridyl "
            "disulphide reacts with an aliphatic thiol. So one amine is "
            "converted into a 2-pyridyl disulphide and the other is converted "
            "into a free thiol by reducing its own SPDP adduct; the two are "
            "then joined by thiol-disulphide exchange. Because the two ends of "
            "the reagent are chemically distinct, neither partner crosslinks "
            "to itself."),
        "starting_material": "An amine-bearing nanoparticle and an amine-modified aptamer",
        "product": "Aptamer joined to the particle through a cleavable disulphide bridge",
        "reagents": ["SPDP", "dithiothreitol", "amine nanoparticle",
                     "amine-modified aptamer", "phosphate buffer"],
        "equipment": ["microcentrifuge or ultrafiltration device",
                      "desalting column", "UV-visible spectrophotometer",
                      "rotator or shaker"],
        "steps": [
            {"text": "React the particle amines with SPDP so the surface carries 2-pyridyl disulphide groups.",
             "source": "published"},
            {"text": "Separately react the aptamer amine with SPDP, then reduce that adduct with dithiothreitol to leave a free thiol on the aptamer.",
             "source": "published"},
            {"text": "Remove the reducing agent and the released pyridine-2-thione from the aptamer at once, before the thiol oxidises.",
             "source": "general-practice"},
            {"text": "Mix the thiolated aptamer with the pyridyl-disulphide particles; thiol-disulphide exchange forms the link.",
             "source": "published"},
            {"text": "Follow the reaction by the pyridine-2-thione released at 343 nm, which counts the links formed.",
             "source": "published"},
            {"text": "Wash away unreacted aptamer and quantify loading.", "source": "general-practice"},
        ],
        "conditions": (
            "The source describes a two-step thiolation: amino groups are "
            "first reacted with the N-hydroxysuccinimide ester side of the "
            "reagent to introduce 2-pyridyl disulphide structures, which are "
            "then reduced with dithiothreitol — and reports that this "
            "reduction can be carried out without also reducing the native "
            "disulphide bonds of a protein. Protein-2-pyridyl disulphide "
            "derivatives react with thiol-containing partners to form "
            "disulphide-linked conjugates, and the resulting bridges are "
            "easily split by reduction or thiol-disulphide exchange, so the "
            "conjugation is reversible. The reagent is stable on storage at "
            "room temperature in crystalline form if protected from humidity. "
            "SPDP is also used to thiolate oligonucleotides, which is what "
            "makes this route available for an aptamer."),
        "controls": [
            "Particles and aptamer mixed with SPDP omitted, to measure adsorption",
            "Pyridine-2-thione release measured on each half separately, to count the groups introduced before coupling",
            "A scrambled-sequence oligonucleotide with the same modification",
        ],
        "validation": (
            "The number of reactive groups introduced counted from the "
            "pyridine-2-thione released on reduction; loading per particle; "
            "release of the aptamer on reduction, which shows it was linked "
            "through the disulphide rather than adsorbed."),
        "cost": "medium",
        "purity": "requires washing",
        "time_hours": 8.0,
        "limitations": (
            "The bridge is a disulphide, so it is reduced by glutathione "
            "inside cells and by any reducing agent in the buffer. That is an "
            "advantage where release is wanted and a defect where it is not; "
            "for a stable bond, a maleimide surface is the alternative. The "
            "free thiol on the thiolated half oxidises in air, so it is "
            "coupled without delay. Aptamers adsorb to many particle surfaces "
            "with no chemistry at all, so loading measured without the "
            "SPDP-omitted control does not show covalent attachment. The "
            "reagent hydrolyses in water and is moisture-sensitive on storage."),
        "reference": {
            "authors": "Carlsson J, Drevin H, Axén R",
            "title": "Protein thiolation and reversible protein-protein conjugation. N-Succinimidyl 3-(2-pyridyldithio)propionate, a new heterobifunctional reagent",
            "journal": "Biochemical Journal",
            "year": 1978, "volume": "173", "pages": "723–737",
            "doi": "10.1042/bj1730723", "pmid": "708370",
        },
    },

    "bs3_amine_amine": {
        "name": "Homobifunctional NHS-ester crosslinking (amine surface + amine probe)",
        "categories": ["nanoparticle_conjugation", "crosslinking",
                       "amide_coupling"],
        "principle": (
            "Two primary amines cannot be joined to each other directly: both "
            "are nucleophiles and neither is electrophilic. A homobifunctional "
            "reagent carrying an NHS ester at each end bridges them, forming "
            "an amide bond to the particle at one end and to the probe at the "
            "other."),
        "starting_material": "An amine-bearing nanoparticle and an amine-modified aptamer",
        "product": "Aptamer linked to the particle through a fixed-length spacer",
        "reagents": ["BS3 (bis(sulfosuccinimidyl) suberate)", "amine nanoparticle",
                     "amine-modified aptamer", "phosphate buffer"],
        "equipment": ["microcentrifuge or ultrafiltration device", "rotator or shaker",
                      "spectrophotometer or plate reader"],
        "steps": [
            {"text": "Suspend the particles in a buffer containing no primary amine; Tris and glycine would consume the reagent.",
             "source": "published"},
            {"text": "React the particles with an excess of the crosslinker so that one NHS ester binds the surface and the other is left free.",
             "source": "published"},
            {"text": "Remove unreacted crosslinker at once, before the free ester hydrolyses.",
             "source": "published"},
            {"text": "Add the amine-modified aptamer to the activated particles.",
             "source": "published"},
            {"text": "Quench, wash, and quantify bound aptamer.", "source": "general-practice"},
        ],
        "conditions": (
            "The source describes bis(sulfosuccinimidyl) suberate and "
            "3,3'-dithiobis(sulfosuccinimidyl propionate) as highly efficient "
            "crosslinkers at physiological pH, and reports that the latter is "
            "quantitatively cleavable by reduction under mild conditions, "
            "which is useful when the linkage has to be reversed to check what "
            "was attached. Both are hydrophilic and membrane-impermeant. "
            "Hydrolysis competes with aminolysis throughout, so the activated "
            "particles are not stored. Buffers must contain no primary amine."),
        "controls": [
            "Particles and aptamer mixed with the crosslinker omitted, to measure adsorption",
            "Particles carried through with the aptamer omitted",
            "A scrambled-sequence oligonucleotide with the same modification",
        ],
        "validation": (
            "Aptamer loading per particle; hydrodynamic diameter and zeta "
            "potential before and after; with the cleavable reagent, release "
            "of the aptamer on reduction confirms it was linked rather than "
            "adsorbed."),
        "cost": "low",
        "purity": "requires washing",
        "time_hours": 6.0,
        "limitations": (
            "A homobifunctional reagent cannot tell the two amines apart, so "
            "it crosslinks particle to particle and aptamer to aptamer as "
            "readily as particle to aptamer -- the SPDP source notes that "
            "intermolecular crosslinking is very difficult to achieve with "
            "homobifunctional reagents, whose two reactive groups are "
            "identical. Working in two steps with a large "
            "excess of reagent over particles limits this but does not remove "
            "it, and aggregation is the usual failure. Aptamers also adsorb to "
            "many particle surfaces with no chemistry at all, so a loading "
            "number measured without a crosslinker-omitted control does not "
            "show covalent attachment. Where one side can be "
            "changed instead -- a thiol-modified aptamer onto a maleimide "
            "surface, or an amine aptamer onto a carboxyl surface -- that "
            "route is cleaner, because the two ends are then chemically "
            "distinct. The spacer length is fixed by the reagent and sets how "
            "far the aptamer sits from the surface, which affects whether it "
            "can fold and bind."),
        "reference": {
            "authors": "Staros JV",
            "title": "N-hydroxysulfosuccinimide active esters: bis(N-hydroxysulfosuccinimide) esters of two dicarboxylic acids are hydrophilic, membrane-impermeant, protein cross-linkers",
            "journal": "Biochemistry",
            "year": 1982, "volume": "21", "pages": "3950–3955",
            "doi": "10.1021/bi00260a008",
        },
        "further_reading": [
            {"authors": "Staros JV, Wright RW, Swingle DM",
             "title": "Enhancement by N-hydroxysulfosuccinimide of water-soluble carbodiimide-mediated coupling reactions",
             "journal": "Analytical Biochemistry", "year": 1986,
             "volume": "156", "pages": "220–222",
             "doi": "10.1016/0003-2697(86)90176-4"},
        ],
    },
}


# Every pair worth considering, whether or not a protocol is recorded for it.
# `method` is None where this library has no protocol: the route is still
# reported, marked, rather than hidden or invented.
COUPLING_ROUTES: list[dict] = [
    {"surface": "carboxyl", "probe": "amine", "method": "edc_nhs_amide",
     "direct": True,
     "summary": "Activate the surface carboxyl with EDC/sulfo-NHS and couple the amine probe."},
    {"surface": "amine", "probe": "carboxyl", "method": "edc_nhs_amide",
     "direct": True,
     "summary": "Same chemistry with the roles reversed: activate the probe's carboxyl and couple it to the surface amine."},
    {"surface": "nhs_ester", "probe": "amine", "method": None,
     "direct": True,
     "summary": "The surface is already activated; add the amine probe in an amine-free buffer and use it promptly, as the ester hydrolyses."},
    {"surface": "amine", "probe": "amine", "method": "spdp_thiolation",
     "direct": False,
     "summary": "Two amines cannot be joined directly. SPDP converts one amine to a 2-pyridyl disulphide and the other to a free thiol, then joins them -- its two ends are chemically different, so neither side crosslinks to itself."},
    {"surface": "amine", "probe": "amine", "method": "bs3_amine_amine",
     "direct": False,
     "summary": "The simpler bridge: one homobifunctional NHS-ester reagent reaching from amine to amine. Fewer steps, but it cannot tell the two amines apart, so self-crosslinking and aggregation are the usual failure."},
    {"surface": "maleimide", "probe": "thiol", "method": None,
     "direct": True,
     "summary": "Thiol adds across the maleimide double bond. Widely used and chemically distinct at both ends, so it avoids the self-crosslinking of a homobifunctional reagent."},
    {"surface": "thiol", "probe": "maleimide", "method": None,
     "direct": True,
     "summary": "The same addition with the roles reversed."},
    {"surface": "bare_gold", "probe": "thiol", "method": "thiol_gold",
     "direct": True,
     "summary": "A thiol-modified oligonucleotide chemisorbs onto bare gold without any coupling reagent; the work is in salt ageing it on without aggregating the particles."},
    {"surface": "streptavidin", "probe": "biotin", "method": None,
     "direct": True,
     "summary": "Non-covalent but very tight. Simple to do; the linkage is not covalent and the coating is a large protein."},
    {"surface": "biotin", "probe": "biotin", "method": None,
     "direct": False,
     "summary": "Two biotins are bridged by tetravalent streptavidin rather than joined to each other."},
    {"surface": "azide", "probe": "alkyne", "method": "cuaac_click",
     "direct": True,
     "summary": "Copper-catalysed azide-alkyne cycloaddition. Residual copper matters for anything going into cells."},
    {"surface": "alkyne", "probe": "azide", "method": "cuaac_click",
     "direct": True,
     "summary": "The same cycloaddition with the roles reversed."},
    {"surface": "thiol", "probe": "thiol", "method": None,
     "direct": False,
     "summary": "Two thiols form a disulfide, which is reversible and reduced inside cells. Use a maleimide surface instead for a stable bond."},
    {"surface": "hydroxyl", "probe": "amine", "method": None,
     "direct": False,
     "summary": "A hydroxyl surface is activated first (for example by silanisation to an amine or carboxyl), then coupled by one of the routes above."},
]

# Pairs that are both nucleophiles, or otherwise cannot react with each other.
_NUCLEOPHILES = {"amine", "thiol", "hydroxyl", "carboxyl"}


CONJUGATION_MATERIALS: dict[str, dict] = {
    "EDC": {
        "role": "Water-soluble carbodiimide; activates a carboxyl to an unstable O-acylisourea.",
        "hazard": "Irritant; harmful if inhaled. Moisture-sensitive.",
        "handling": "Weigh quickly in a fume hood; gloves and eye protection. Make solutions immediately before use.",
        "incompatible_with": ["water on storage", "amine buffers", "carboxylate buffers"],
        "storage": "Freezer, desiccated. Let the bottle reach room temperature before opening or it collects moisture.",
        "waste": "Collect as chemical waste; do not pour down the drain.",
        "alternatives": [],
    },
    "sulfo-NHS": {
        "role": "Converts the carbodiimide intermediate into a semi-stable NHS ester, which raises coupling efficiency and allows a two-step reaction.",
        "hazard": "Irritant.",
        "handling": "Gloves and eye protection; prepare solutions fresh.",
        "incompatible_with": ["amine buffers", "strong bases"],
        "storage": "Freezer, desiccated.",
        "alternatives": [],
    },
    "MES buffer": {
        "role": "Activation buffer for EDC/sulfo-NHS: it contains neither amine nor carboxylate, so it does not compete for the activated ester.",
        "hazard": "Low hazard.",
        "handling": "Ordinary laboratory practice.",
        "incompatible_with": [],
        "storage": "Room temperature as a solid; refrigerate solutions.",
        "alternatives": [],
    },
    "BS3 (bis(sulfosuccinimidyl) suberate)": {
        "role": "Homobifunctional NHS-ester crosslinker; bridges two primary amines that cannot be joined directly.",
        "hazard": "Irritant. Moisture-sensitive.",
        "handling": "Gloves and eye protection; dissolve immediately before use, as the esters hydrolyse in water.",
        "incompatible_with": ["amine buffers such as Tris and glycine", "water on storage"],
        "storage": "Freezer, desiccated; equilibrate to room temperature before opening.",
        "waste": "Collect as chemical waste.",
        "alternatives": [],
    },
    "amine-modified aptamer": {
        "role": "The targeting probe, carrying a primary amine for coupling.",
        "hazard": "Low hazard as supplied. Handle as a biological reagent.",
        "handling": "Nuclease-free technique; avoid repeated freeze-thaw.",
        "incompatible_with": ["nucleases", "amine-free coupling steps where it would be consumed early"],
        "storage": "Frozen in nuclease-free buffer, in aliquots.",
        "alternatives": [],
    },
    "carboxyl nanoparticle": {
        "role": "The particle, carrying surface carboxyl groups for activation.",
        "hazard": "Depends on the material and the size. Consult the supplier's data sheet; engineered nanomaterials are handled as a respiratory hazard in powder form.",
        "handling": "Handle powders in a fume hood or glove box; avoid generating aerosols. Gloves and eye protection.",
        "incompatible_with": [],
        "storage": "As the supplier directs; many suspensions must not be frozen.",
        "waste": "Collect nanomaterial waste separately; do not pour suspensions down the drain.",
        "alternatives": [],
    },
    "amine nanoparticle": {
        "role": "The particle, carrying surface primary amines.",
        "hazard": "Depends on the material and the size. Consult the supplier's data sheet; engineered nanomaterials are handled as a respiratory hazard in powder form.",
        "handling": "Handle powders in a fume hood or glove box; avoid generating aerosols. Gloves and eye protection.",
        "incompatible_with": [],
        "storage": "As the supplier directs; many suspensions must not be frozen.",
        "waste": "Collect nanomaterial waste separately; do not pour suspensions down the drain.",
        "alternatives": [],
    },
    "SPDP": {
        "role": "Heterobifunctional reagent: its NHS ester reacts with an amine, its 2-pyridyl disulphide with a thiol, so the two ends cannot react with the same group.",
        "hazard": "Irritant. Moisture-sensitive.",
        "handling": "Gloves and eye protection. Dissolve in a dry water-miscible solvent immediately before use.",
        "incompatible_with": ["amine buffers such as Tris and glycine", "water on storage",
                              "reducing agents during the amine step"],
        "storage": "Stable at room temperature in crystalline form if protected from humidity; keep desiccated.",
        "waste": "Collect as chemical waste.",
        "alternatives": [],
    },
    "dithiothreitol": {
        "role": "Reduces the 2-pyridyl disulphide adduct to a free thiol, releasing pyridine-2-thione, which can be counted at 343 nm.",
        "hazard": "Irritant; strong unpleasant odour.",
        "handling": "Fume hood when weighing; gloves and eye protection. Prepare solutions fresh.",
        "incompatible_with": ["oxidising agents", "maleimide and thiol-reactive surfaces, which it consumes"],
        "storage": "Freezer as a solid or in aliquots; it oxidises in solution.",
        "alternatives": [],
    },
    "citrate-capped gold nanoparticles": {
        "role": "Gold particles stabilised by adsorbed citrate; the citrate is displaced by thiols.",
        "hazard": "Depends on size and surface. Consult the supplier's data sheet; engineered nanomaterials are handled as a respiratory hazard in powder form.",
        "handling": "Avoid aerosols. Gloves and eye protection. Do not freeze suspensions.",
        "incompatible_with": ["high salt without gradual addition, which aggregates them irreversibly",
                              "thiol-containing buffers"],
        "storage": "Refrigerated, in the dark, never frozen.",
        "waste": "Collect nanomaterial waste separately; do not pour suspensions down the drain.",
        "alternatives": [],
    },
    "thiol-modified aptamer": {
        "role": "The targeting probe, carrying a thiol for gold chemisorption or maleimide addition. Usually supplied as a protected disulphide.",
        "hazard": "Low hazard as supplied. Handle as a biological reagent.",
        "handling": "Reduce and desalt immediately before use; the free thiol oxidises to a disulphide in air.",
        "incompatible_with": ["oxidising conditions", "other thiols competing for the same surface"],
        "storage": "Frozen in aliquots as the protected disulphide.",
        "alternatives": [],
    },
    "tris(2-carboxyethyl)phosphine": {
        "role": "Reduces the protected disulphide on a thiol-modified oligonucleotide without adding a competing thiol.",
        "hazard": "Irritant; acidic in solution.",
        "handling": "Gloves and eye protection. Prepare fresh; buffer it before adding to pH-sensitive material.",
        "incompatible_with": ["oxidising agents", "maleimide chemistry if not removed first"],
        "storage": "Freezer; solutions are not stable at room temperature.",
        "alternatives": [],
    },
    "sodium chloride": {
        "role": "Screens the charge repulsion between DNA and a citrate-capped gold surface so the shell can pack; added gradually in salt ageing.",
        "hazard": "Low hazard.",
        "handling": "Ordinary laboratory practice.",
        "incompatible_with": [],
        "storage": "Room temperature, dry.",
        "alternatives": [],
    },
    "phosphate buffer": {
        "role": "Coupling buffer containing no primary amine, so it does not consume NHS esters.",
        "hazard": "Low hazard.",
        "handling": "Ordinary laboratory practice.",
        "incompatible_with": [],
        "storage": "Refrigerate solutions; discard if cloudy.",
        "alternatives": [],
    },
}


CONJUGATION_CATEGORIES: dict[str, list[str]] = {
    "gold_nanoparticle": ["gold nanoparticle", "aunp", "colloidal gold",
                          "citrate gold", "salt ageing", "salt aging"],
    "thiolation": ["thiolate", "thiolation", "introduce a thiol", "spdp",
                   "pyridyl disulphide", "pyridyl disulfide"],
    # "nanoparticle" on its own is not a conjugation request: "is my
    # nanoparticle toxic to cells" was ranking a coupling method above the
    # cytotoxicity assay. The keywords below all carry the intent to attach
    # something.
    # Verbs, not nouns. A noun names what the user has -- "my aptamer
    # conjugate" appears just as readily in "is it safe for cells", which is a
    # cytotoxicity question. A verb names what they want done. Bare
    # "nanoparticle", "aptamer" and "conjugat" each sent the wrong requests
    # here before.
    "nanoparticle_conjugation": [
        "attach", "conjugate to", "conjugate with", "conjugate it",
        "conjugate a", "conjugate an", "conjugate the", "conjugate my",
        "conjugation to", "conjugation of", "bioconjugation",
        "couple to the", "couple it to", "link to the", "link it to",
        "immobilise", "immobilize", "graft", "decorate the",
        "functionalise", "functionalize", "surface modification",
        "coat the particle", "targeting ligand", "nanoparticle surface",
        "liposome surface",
    ],
    "amide_coupling": ["amide coupling", "edc", "nhs", "carbodiimide", "edc/nhs",
                       "peptide coupling"],
    "crosslinking": ["crosslink", "cross-link", "crosslinker", "bs3", "linker"],
}


def _normalise(value: str) -> str:
    text = str(value or "").strip().lower().replace("-", "_").replace(" ", "_")
    aliases = {
        "nh2": "amine", "_nh2": "amine", "primary_amine": "amine", "amino": "amine",
        "cooh": "carboxyl", "_cooh": "carboxyl", "carboxylic_acid": "carboxyl",
        "carboxylate": "carboxyl",
        "sh": "thiol", "_sh": "thiol", "sulfhydryl": "thiol", "mercapto": "thiol",
        "oh": "hydroxyl", "_oh": "hydroxyl",
        "gold": "bare_gold", "au": "bare_gold", "bare_au": "bare_gold",
        "nhs": "nhs_ester", "activated_ester": "nhs_ester",
        "avidin": "streptavidin", "neutravidin": "streptavidin",
        "unmodified": "none", "": "none",
    }
    return aliases.get(text, text)


def describe_route(route: dict) -> str:
    """One line naming the route and whether a protocol is recorded for it."""
    tail = ("" if route["method"] else
            "  (route recorded; no protocol for it in this library yet)")
    return f"{route['surface']} + {route['probe']}: {route['summary']}{tail}"


def plan_conjugation(surface_group: str, probe_modification: str) -> dict:
    """Which chemistries join this surface to this probe, and which cannot.

    Keyed on the two functional groups, not on what the particle is made of,
    so it applies to any material whose surface chemistry is known.
    """
    surface = _normalise(surface_group)
    probe = _normalise(probe_modification)

    unknown = [name for name, value in (("surface group", surface),
                                        ("probe modification", probe))
               if value not in (SURFACE_GROUPS if name == "surface group"
                                else PROBE_MODIFICATIONS)]
    if unknown:
        raise ValueError(
            "Unrecognised " + " and ".join(unknown) + ". Surface groups: "
            + ", ".join(sorted(SURFACE_GROUPS)) + ". Probe modifications: "
            + ", ".join(sorted(PROBE_MODIFICATIONS)) + ".")

    if surface == "none" or probe == "none":
        return {
            "surface_group": surface, "probe_modification": probe,
            "direct_routes": [], "indirect_routes": [], "alternatives": [],
            "blocked": True,
            "explanation": (
                "A covalent route needs a functional group on both sides. "
                "Identify the particle's surface chemistry, and order the "
                "aptamer with a 5'- or 3'- modifier, before a protocol can be "
                "chosen."),
            "method": "Lookup of the (surface group, probe modification) pair "
                      "against recorded coupling routes.",
            "limitations": LIMITATIONS,
        }

    matching = [r for r in COUPLING_ROUTES
                if r["surface"] == surface and r["probe"] == probe]
    direct = [r for r in matching if r["direct"]]
    indirect = [r for r in matching if not r["direct"]]

    # What else this probe could reach, and what else this surface could take:
    # the cleanest fix for an awkward pair is usually to change one side.
    alternatives = [r for r in COUPLING_ROUTES
                    if r["direct"] and r not in matching
                    and (r["surface"] == surface or r["probe"] == probe)]

    if direct:
        explanation = "These groups react with each other directly."
    elif indirect:
        why = ("Both groups are nucleophiles, so they cannot form a bond with "
               "each other." if surface in _NUCLEOPHILES and probe in _NUCLEOPHILES
               else "These groups do not react with each other directly.")
        explanation = why + " A bridging route is recorded instead."
    else:
        explanation = ("No route is recorded for this pair. Changing one side "
                       "is usually easier than finding a reagent for it.")

    return {
        "surface_group": surface,
        "probe_modification": probe,
        "direct_routes": direct,
        "indirect_routes": indirect,
        "alternatives": alternatives,
        "blocked": not (direct or indirect),
        "explanation": explanation,
        "method": ("Lookup of the (surface group, probe modification) pair "
                   "against recorded coupling routes. Keyed on functional "
                   "group, so it applies to any particle material."),
        "limitations": LIMITATIONS,
    }


LIMITATIONS = (
    "This chooses a chemistry; it does not predict whether the conjugate will "
    "work. Aptamer folding, how far the spacer holds it from the surface, how "
    "densely it is packed and the particle's colloidal stability all decide "
    "whether binding survives conjugation, and none of them follow from the "
    "coupling chemistry. Oligonucleotides also adsorb to many surfaces without "
    "any chemistry, so covalent attachment is only shown by a control with the "
    "coupling reagent omitted. Molar ratios, pH and times are particle-specific "
    "and are not supplied here.")
