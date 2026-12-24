"""EXPERIMENT AI: method discovery, comparison and protocol assembly.

What this is
------------
A curated library of established laboratory methods, each tied to the paper it
comes from, plus a transparent way of comparing them against what is on the
bench. Given a partial idea and a list of materials, it names the methods that
could do the job, what each needs that is missing, and what it cannot tell you.

What this is not
----------------
It does not understand language. Objectives are matched by vocabulary, and the
module says so in every result rather than calling it comprehension. It does not
invent conditions: every numeric condition in a protocol is either taken from the
cited source or labelled as general bench practice. It does not search the
literature live — `biointel.core_literature` does that, and its PubMed hits sit
alongside these records rather than being merged into them.

Scores are heuristic compatibility, not probabilities of success. No arrangement
of these numbers tells you an experiment will work.
"""
from __future__ import annotations

import re

# ---------------------------------------------------------------------------
# Materials
#
# No CAS numbers are stored. A wrong identifier is more dangerous than a missing
# one, and these records are hand-entered, so the field is left out entirely
# rather than filled from memory. Hazards and incompatibilities below are
# long-established laboratory facts, not inferences from structure.
# ---------------------------------------------------------------------------
MATERIALS: dict[str, dict] = {
    "guanidinium thiocyanate": {
        "role": "Chaotropic denaturant; inactivates RNases and dissolves cell "
                "components so RNA survives extraction.",
        "hazard": "Harmful if swallowed. Releases hydrogen cyanide on contact "
                  "with acids or hypochlorite (bleach).",
        "handling": "Fume hood, nitrile gloves, eye protection. Never put "
                    "guanidinium waste in a bleach-containing container.",
        "incompatible_with": ["sodium hypochlorite", "strong acids"],
        "storage": "Room temperature, tightly closed, away from acids.",
        "alternatives": [],
    },
    "phenol": {
        "role": "Protein denaturant and phase-forming solvent; partitions "
                "protein away from nucleic acid.",
        "hazard": "Severe skin burns, readily absorbed through skin, toxic.",
        "handling": "Fume hood, double nitrile gloves, face protection. Keep "
                    "polyethylene glycol on hand for skin exposure.",
        "incompatible_with": ["strong oxidisers", "sodium hypochlorite"],
        "storage": "4 °C, dark, under its buffer layer; discard if pink.",
        "alternatives": [],
    },
    "chloroform": {
        "role": "Dense solvent that drives phase separation and strips residual "
                "phenol from the aqueous phase.",
        "hazard": "Harmful if inhaled; suspected carcinogen; halogenated waste.",
        "handling": "Fume hood, nitrile gloves. Collect halogenated waste "
                    "separately from other organic solvent.",
        "incompatible_with": ["strong bases", "sodium hypochlorite"],
        "storage": "Room temperature, dark, vented cabinet.",
        "alternatives": [
            {"material": "bromochloropropane",
             "evidence": "Chomczynski & Sacchi (2006, Nat Protoc 1:581-585) "
                         "describe 1-bromo-3-chloropropane as a substitute for "
                         "chloroform in the single-step method.",
             "changes_to_method": "Phase separation is reported to be cleaner, "
                                  "but volumes and spin conditions must be "
                                  "re-checked against that protocol rather than "
                                  "carried over unchanged."},
        ],
    },
    "isopropanol": {
        "role": "Precipitates nucleic acid from the aqueous phase.",
        "hazard": "Flammable.",
        "handling": "Keep away from ignition sources.",
        "incompatible_with": ["strong oxidisers"],
        "storage": "Flammables cabinet; chilled aliquot for precipitation.",
        "alternatives": [
            {"material": "ethanol",
             "evidence": "Ethanol precipitation of nucleic acids is standard "
                         "practice described in Sambrook & Russell, Molecular "
                         "Cloning (3rd ed., CSHL Press, 2001).",
             "changes_to_method": "Needs 2-2.5 volumes rather than 0.5-1, and "
                                  "salt must be present; recovery of short RNA "
                                  "differs, so yields are not comparable."},
        ],
    },
    "sodium hydroxide": {
        # One material, two uses in this library: the role covers both, since
        # a reagent record is shared by every method that names it.
        "role": "Strong base. In plasmid preparation it is the alkaline "
                "denaturant that separates plasmid from chromosomal DNA by "
                "denaturing the chromosome selectively; in staining it makes "
                "working solutions alkaline immediately before use.",
        "hazard": "Corrosive; causes severe burns and eye damage. Dissolving it releases heat.",
        "handling": "Gloves and eye protection, and a face shield for concentrated "
                    "solutions; add to water, never water to it.",
        "incompatible_with": ["strong acids", "chloroform", "aluminium", "zinc"],
        "storage": "Room temperature, tightly closed.",
        "alternatives": [],
    },
    "sodium dodecyl sulfate": {
        "role": "Anionic detergent; lyses membranes and, in electrophoresis, "
                "coats proteins with uniform negative charge.",
        "hazard": "Irritant; the powder is a respiratory irritant.",
        "handling": "Weigh in a hood or use a stock solution.",
        "incompatible_with": ["potassium salts"],
        "storage": "Room temperature; do not refrigerate stock solutions.",
        "alternatives": [],
    },
    "potassium acetate": {
        "role": "Neutralising salt; precipitates SDS together with chromosomal "
                "DNA and protein, leaving plasmid in solution.",
        "hazard": "Low hazard.",
        "handling": "Standard handling.",
        "incompatible_with": [],
        "storage": "Room temperature; chilled for the neutralisation step.",
        "alternatives": [],
    },
    "EDTA": {
        "role": "Chelates divalent cations, inhibiting nucleases that need them.",
        "hazard": "Low hazard.",
        "handling": "Standard handling.",
        "incompatible_with": ["magnesium-dependent enzyme reactions"],
        "storage": "Room temperature.",
        "alternatives": [],
    },
    "Tris buffer": {
        "role": "Buffers near neutral to slightly alkaline pH.",
        "hazard": "Low hazard.",
        "handling": "Standard handling.",
        "incompatible_with": [],
        "storage": "Room temperature; pH is temperature-dependent, so set it at "
                   "the working temperature.",
        "alternatives": [],
    },
    "Coomassie G-250": {
        "role": "Dye whose absorbance maximum shifts from 465 to 595 nm on "
                "binding protein; the basis of the Bradford assay.",
        "hazard": "Irritant; the reagent is acidic.",
        "handling": "Gloves and eye protection.",
        "incompatible_with": ["sodium dodecyl sulfate"],
        "storage": "4 °C, dark.",
        "alternatives": [
            {"material": "bicinchoninic acid reagent",
             "evidence": "Smith et al. (1985, Anal Biochem 150:76-85) report the "
                         "BCA assay tolerates non-ionic detergents and buffer "
                         "salts better than the Lowry method.",
             "changes_to_method": "A different chemistry altogether: needs "
                                  "37-60 °C incubation, reads at 562 nm, and is "
                                  "interfered with by reducing agents rather "
                                  "than by detergent. Standard curves are not "
                                  "interchangeable."},
        ],
    },
    "bicinchoninic acid reagent": {
        "role": "Forms a purple Cu(I) complex in proportion to protein; the "
                "basis of the BCA assay.",
        "hazard": "Irritant; alkaline.",
        "handling": "Gloves and eye protection.",
        "incompatible_with": ["dithiothreitol", "reducing sugars"],
        "storage": "Room temperature; mix working reagent fresh.",
        "alternatives": [],
    },
    "acrylamide": {
        "role": "Forms the sieving gel matrix for electrophoresis.",
        "hazard": "Neurotoxin and suspected carcinogen as the unpolymerised "
                  "monomer, including as dust.",
        "handling": "Buy pre-made solutions where possible; never weigh powder "
                    "on the open bench; gloves at all times.",
        "incompatible_with": [],
        "storage": "4 °C, dark.",
        "alternatives": [],
    },
    "methanol": {
        "role": "Transfer-buffer component; helps protein bind nitrocellulose.",
        "hazard": "Toxic, flammable; causes optic nerve damage.",
        "handling": "Fume hood, gloves, no ignition sources.",
        "incompatible_with": ["strong oxidisers"],
        "storage": "Flammables cabinet.",
        "alternatives": [],
    },
    "nitrocellulose membrane": {
        "role": "Binds transferred protein for immunodetection.",
        "hazard": "Flammable when dry.",
        "handling": "Handle with forceps; keep away from flame.",
        "incompatible_with": [],
        "storage": "Dry, room temperature.",
        "alternatives": [
            {"material": "PVDF membrane",
             "evidence": "PVDF is an established alternative support for "
                         "immunoblotting; Towbin et al. (1979, PNAS 76:4350-4354) "
                         "describe the transfer principle on nitrocellulose, and "
                         "PVDF is used in the same configuration.",
             "changes_to_method": "PVDF must be wetted in methanol before use "
                                  "and binds more protein per area, so blocking "
                                  "and antibody dilutions need re-optimising."},
        ],
    },
    "Taq polymerase": {
        "role": "Thermostable DNA polymerase; extends primers at high "
                "temperature so the enzyme survives cycling.",
        "hazard": "Low hazard.",
        "handling": "Keep on ice or in a cooling block.",
        "incompatible_with": ["EDTA"],
        "storage": "-20 °C.",
        "alternatives": [
            {"material": "high-fidelity polymerase",
             "evidence": "Saiki et al. (1988, Science 239:487-491) report Taq's "
                         "nucleotide substitution rate; proofreading polymerases "
                         "are chosen where that error rate matters.",
             "changes_to_method": "Different buffer, extension rate and "
                                  "temperature optimum; many leave blunt ends "
                                  "rather than the A overhang that TA cloning "
                                  "depends on."},
        ],
    },
    "magnesium chloride": {
        "role": "Supplies the Mg2+ that DNA polymerase requires.",
        "hazard": "Low hazard.",
        "handling": "Standard handling.",
        "incompatible_with": ["EDTA"],
        "storage": "Room temperature.",
        "alternatives": [],
    },
    "dNTPs": {
        "role": "Nucleotide substrates for polymerase extension.",
        "hazard": "Low hazard.",
        "handling": "Keep frozen in aliquots; avoid freeze-thaw.",
        "incompatible_with": [],
        "storage": "-20 °C.",
        "alternatives": [],
    },
    "T5 exonuclease": {
        "role": "Chews back 5' ends to expose the single-stranded overhangs that "
                "anneal in isothermal assembly.",
        "hazard": "Low hazard.",
        "handling": "Keep cold; the assembly master mix is single-use.",
        "incompatible_with": [],
        "storage": "-20 °C.",
        "alternatives": [],
    },
    "DNA ligase": {
        "role": "Seals the remaining nicks after annealing.",
        "hazard": "Low hazard.",
        "handling": "Keep cold.",
        "incompatible_with": [],
        "storage": "-20 °C.",
        "alternatives": [],
    },
    "phosphatidylcholine": {
        "role": "Bilayer-forming phospholipid; the structural basis of a "
                "liposome.",
        "hazard": "Low hazard; the chloroform it is dissolved in is not.",
        "handling": "Handle lipid stocks in a hood because of the solvent.",
        "incompatible_with": ["strong oxidisers"],
        "storage": "-20 °C under inert gas; lipids oxidise.",
        "alternatives": [],
    },
    "cholesterol": {
        "role": "Modulates bilayer fluidity and reduces leakage from liposomes.",
        "hazard": "Low hazard.",
        "handling": "Standard handling.",
        "incompatible_with": [],
        "storage": "-20 °C, dark.",
        "alternatives": [],
    },
    "alkaline phosphatase conjugate": {
        "role": "Enzyme label whose product is measured in an immunoassay.",
        "hazard": "Low hazard.",
        "handling": "Keep cold; avoid phosphate buffers in the substrate step.",
        "incompatible_with": ["phosphate buffer in the substrate step"],
        "storage": "4 °C; do not freeze.",
        "alternatives": [
            {"material": "horseradish peroxidase conjugate",
             "evidence": "Both enzyme labels are used in the assay format "
                         "introduced by Engvall & Perlmann (1971, "
                         "Immunochemistry 8:871-874), which demonstrated the "
                         "assay with alkaline phosphatase.",
             "changes_to_method": "Different substrate, different stop "
                                  "solution, different read wavelength, and "
                                  "sodium azide inhibits it; the standard curve "
                                  "must be rebuilt."},
        ],
    },
    "sodium hypochlorite": {
        "role": "Disinfectant; listed here because of what it reacts with.",
        "hazard": "Corrosive. Releases chlorine gas with acid and hydrogen "
                  "cyanide with guanidinium salts.",
        "handling": "Never mix with guanidinium waste, acids or ammonia.",
        "incompatible_with": ["guanidinium thiocyanate", "strong acids",
                              "phenol", "chloroform"],
        "storage": "Cool, dark, vented; degrades over time.",
        "alternatives": [],
    },
}

# Combinations that are refused outright rather than warned about.
HARD_BLOCKS: list[dict] = [
    {"pair": ("guanidinium thiocyanate", "sodium hypochlorite"),
     "reason": "Guanidinium salts react with hypochlorite (bleach) to release "
               "hydrogen cyanide. This combination is refused, not warned "
               "about: guanidinium waste must never be decontaminated with "
               "bleach."},
    {"pair": ("sodium hypochlorite", "strong acids"),
     "reason": "Hypochlorite and acid release chlorine gas."},
]

# ---------------------------------------------------------------------------
# Methods
#
# Each record names the publication it comes from. Every citation here was
# checked against the publication record before it was written down; a step
# whose numbers are not in that source is marked "general-practice" instead of
# "published", so a reader can see which is which.
# ---------------------------------------------------------------------------


def _step(text: str, source: str = "published") -> dict:
    return {"text": text, "source": source}


METHODS: dict[str, dict] = {
    "rna_trizol": {
        "name": "Single-step RNA isolation (acid guanidinium-phenol-chloroform)",
        "categories": ["rna_extraction"],
        "principle": "Under acidic conditions RNA stays in the aqueous phase "
                     "while DNA and protein move to the interphase and organic "
                     "phase, so a single extraction separates them.",
        "starting_material": "Cells or tissue",
        "product": "Total RNA",
        "reagents": ["guanidinium thiocyanate", "phenol", "chloroform",
                     "isopropanol"],
        "equipment": ["microcentrifuge", "fume hood", "spectrophotometer"],
        "steps": [
            _step("Homogenise the sample directly in the acid "
                  "guanidinium-phenol solution."),
            _step("Add chloroform, shake, and centrifuge to separate the phases."),
            _step("Take the upper aqueous phase, avoiding the interphase."),
            _step("Precipitate the RNA with isopropanol."),
            _step("Wash the pellet with 75% ethanol and redissolve.",
                  "general-practice"),
            _step("Check A260/A280 and run a denaturing gel or Bioanalyzer "
                  "trace before use.", "general-practice"),
        ],
        "conditions": "The source reports the whole procedure completes within "
                      "4 h. Exact volumes, centrifuge speeds and times depend on "
                      "sample mass and the formulation in use, so take them from "
                      "the paper or the reagent's own insert rather than from "
                      "this summary.",
        "controls": ["A no-sample extraction carried through to check for "
                     "reagent contamination",
                     "An RNA integrity readout on every preparation"],
        "validation": "A260/A280 near 2.0 with intact ribosomal bands, or an RNA "
                      "integrity number from a capillary trace.",
        "cost": "low",
        "purity": "medium",
        "time_hours": 4.0,
        "limitations": "Yields total RNA, not mRNA; carry-over of genomic DNA is "
                       "common, so a DNase step is usually needed before "
                       "RT-qPCR. Phenol carry-over inflates A260 and inhibits "
                       "downstream enzymes. Very small inputs and RNA shorter "
                       "than roughly 200 nt are recovered inefficiently. Phenol "
                       "and chloroform are hazardous and the work must be done "
                       "in a fume hood.",
        "reference": {
            "authors": "Chomczynski P, Sacchi N",
            "title": "Single-step method of RNA isolation by acid guanidinium "
                     "thiocyanate-phenol-chloroform extraction",
            "journal": "Analytical Biochemistry",
            "year": 1987, "volume": "162", "pages": "156–159",
            "pmid": "2440339",
        },
    },
    "plasmid_alkaline_lysis": {
        "name": "Alkaline lysis plasmid preparation",
        "categories": ["plasmid_extraction"],
        "principle": "Alkali denatures chromosomal DNA irreversibly while "
                     "covalently closed circular plasmid renatures on "
                     "neutralisation, so the chromosome precipitates and the "
                     "plasmid stays in solution.",
        "starting_material": "Bacterial culture",
        "product": "Plasmid DNA",
        "reagents": ["sodium hydroxide", "sodium dodecyl sulfate",
                     "potassium acetate", "EDTA", "Tris buffer", "isopropanol"],
        "equipment": ["microcentrifuge", "water bath or incubator"],
        "steps": [
            _step("Pellet the culture and resuspend in Tris/EDTA."),
            _step("Lyse with sodium hydroxide and SDS; mix gently and do not "
                  "vortex, which shears the chromosome."),
            _step("Neutralise with chilled potassium acetate; the chromosomal "
                  "DNA, protein and SDS form an insoluble clot."),
            _step("Clear by centrifugation and recover the supernatant."),
            _step("Precipitate the plasmid with isopropanol, wash and "
                  "redissolve.", "general-practice"),
            _step("Confirm identity by restriction digest or sequencing.",
                  "general-practice"),
        ],
        "conditions": "The source notes that adequate pH control is achieved "
                      "without a pH meter, and that the method is simple enough "
                      "to screen 100 or more clones a day. Lysis is kept short; "
                      "prolonged alkali exposure nicks the plasmid.",
        "controls": ["An uncut plasmid lane alongside the digest",
                     "A known-good plasmid processed in parallel when "
                     "troubleshooting"],
        "validation": "Restriction digest giving the expected fragment sizes; "
                      "sequencing for any construct that will be used.",
        "cost": "low",
        "purity": "medium",
        "time_hours": 1.5,
        "limitations": "The source itself frames the product as pure enough for "
                       "restriction digestion, not as high-purity DNA: RNA and "
                       "endotoxin carry over, and transfection or injection "
                       "needs a further clean-up. Yield falls for low-copy "
                       "plasmids and for inserts over about 10 kb. Vigorous "
                       "mixing during lysis contaminates the preparation with "
                       "chromosomal DNA.",
        "reference": {
            "authors": "Birnboim HC, Doly J",
            "title": "A rapid alkaline extraction procedure for screening "
                     "recombinant plasmid DNA",
            "journal": "Nucleic Acids Research",
            "year": 1979, "volume": "7", "pages": "1513–1523",
            "pmid": "388356", "doi": "10.1093/nar/7.6.1513",
        },
    },
    "bradford_assay": {
        "name": "Bradford protein assay (Coomassie dye binding)",
        "categories": ["protein_quantification"],
        "principle": "Coomassie Brilliant Blue G-250 binds protein, shifting its "
                     "absorbance maximum from 465 to 595 nm; the rise at 595 nm "
                     "is proportional to protein over a working range.",
        "starting_material": "Protein solution or lysate",
        "product": "Protein concentration",
        "reagents": ["Coomassie G-250"],
        "equipment": ["spectrophotometer or plate reader"],
        "steps": [
            _step("Prepare a standard series of a protein of known "
                  "concentration."),
            _step("Add dye reagent to standards and samples."),
            _step("Read the absorbance at 595 nm."),
            _step("Fit the standard curve and interpolate the samples.",
                  "general-practice"),
        ],
        "conditions": "The source reports that dye binding is essentially "
                      "complete in about 2 min and that the colour is stable for "
                      "about 1 h, with little or no interference from cations "
                      "such as sodium or potassium.",
        "controls": ["A reagent blank with no protein",
                     "A standard curve run on the same plate as the samples"],
        "validation": "Samples falling inside the linear part of the standard "
                      "curve; a spiked recovery check when the buffer is unusual.",
        "cost": "low",
        "purity": "n/a",
        "time_hours": 0.5,
        "limitations": "Response differs between proteins, so a concentration is "
                       "only meaningful relative to the standard used; bovine "
                       "serum albumin and IgG give different slopes. Detergents, "
                       "especially SDS, interfere. The relationship is not "
                       "strictly linear across the whole range, so wide "
                       "extrapolation is unsound.",
        "reference": {
            "authors": "Bradford MM",
            "title": "A rapid and sensitive method for the quantitation of "
                     "microgram quantities of protein utilizing the principle of "
                     "protein-dye binding",
            "journal": "Analytical Biochemistry",
            "year": 1976, "volume": "72", "pages": "248–254",
            "pmid": "942051", "doi": "10.1016/0003-2697(76)90527-3",
        },
    },
    "bca_assay": {
        "name": "Bicinchoninic acid (BCA) protein assay",
        "categories": ["protein_quantification"],
        "principle": "Protein reduces Cu(II) to Cu(I) in alkali, and "
                     "bicinchoninic acid forms an intense purple complex with "
                     "Cu(I) that is measured colorimetrically.",
        "starting_material": "Protein solution or lysate",
        "product": "Protein concentration",
        "reagents": ["bicinchoninic acid reagent"],
        "equipment": ["spectrophotometer or plate reader", "incubator"],
        "steps": [
            _step("Prepare a standard series of a protein of known "
                  "concentration."),
            _step("Add the working reagent and incubate warm."),
            _step("Read the absorbance and interpolate from the standard curve.",
                  "general-practice"),
        ],
        "conditions": "The source reports that the colour is stable and rises "
                      "proportionally over a broad protein range, and that the "
                      "reagent tolerates non-ionic detergents and simple buffer "
                      "salts better than the Lowry method. Incubation "
                      "temperature changes the sensitivity, so standards and "
                      "samples must be incubated together.",
        "controls": ["A reagent blank", "A standard curve on the same plate"],
        "validation": "Samples inside the linear range; a detergent-matched "
                      "blank where the lysis buffer contains one.",
        "cost": "low",
        "purity": "n/a",
        "time_hours": 1.0,
        "limitations": "Reducing agents such as dithiothreitol and "
                       "2-mercaptoethanol, and reducing sugars, give false "
                       "high readings. The colour continues to develop, so "
                       "timing must match across the plate. Protein-to-protein "
                       "variation is lower than the Bradford assay's but is not "
                       "zero.",
        "reference": {
            "authors": "Smith PK, Krohn RI, Hermanson GT, Mallia AK, Gartner FH, "
                       "Provenzano MD, Fujimoto EK, Goeke NM, Olson BJ, Klenk DC",
            "title": "Measurement of protein using bicinchoninic acid",
            "journal": "Analytical Biochemistry",
            "year": 1985, "volume": "150", "pages": "76–85",
            "pmid": "3843705", "doi": "10.1016/0003-2697(85)90442-7",
        },
    },
    "sds_page": {
        "name": "SDS-polyacrylamide gel electrophoresis",
        "categories": ["electrophoresis"],
        "principle": "SDS coats polypeptides with roughly uniform negative "
                     "charge per unit mass, so a polyacrylamide sieve separates "
                     "them by size rather than by native charge or shape.",
        "starting_material": "Protein sample",
        "product": "Proteins separated by apparent molecular weight",
        "reagents": ["acrylamide", "sodium dodecyl sulfate", "Tris buffer"],
        "equipment": ["electrophoresis tank", "power supply", "fume hood"],
        "steps": [
            _step("Cast a resolving gel and a stacking gel of lower "
                  "concentration."),
            _step("Denature samples in SDS sample buffer with heat."),
            _step("Run until the dye front reaches the bottom."),
            _step("Stain, or transfer for immunoblotting.", "general-practice"),
        ],
        "conditions": "Gel percentage is chosen for the size range of interest; "
                      "the discontinuous buffer system concentrates the sample "
                      "at the stacking-resolving boundary before separation.",
        "controls": ["A molecular-weight ladder in an outer lane",
                     "Equal protein loaded per lane, measured rather than "
                     "assumed"],
        "validation": "A ladder resolving across the expected range and bands at "
                      "the expected apparent sizes.",
        "cost": "low",
        "purity": "n/a",
        "time_hours": 3.0,
        "limitations": "Reports apparent molecular weight, which glycosylation, "
                       "unusual charge or incomplete denaturation can shift "
                       "substantially. Band intensity is not a quantitative "
                       "measure of abundance without a calibration series. "
                       "Unpolymerised acrylamide is a neurotoxin.",
        "reference": {
            "authors": "Laemmli UK",
            "title": "Cleavage of structural proteins during the assembly of the "
                     "head of bacteriophage T4",
            "journal": "Nature",
            "year": 1970, "volume": "227", "pages": "680–685",
            "pmid": "5432063", "doi": "10.1038/227680a0",
        },
    },
    "western_blot": {
        "name": "Immunoblot (electrophoretic transfer and antibody detection)",
        "categories": ["immunoblot"],
        "principle": "Proteins are transferred electrophoretically from the gel "
                     "onto a membrane, where they are accessible to antibodies; "
                     "a labelled second antibody reports where the first one "
                     "bound.",
        "starting_material": "An SDS-PAGE gel",
        "product": "Detection of a specific protein",
        "reagents": ["methanol", "Tris buffer", "nitrocellulose membrane"],
        "equipment": ["transfer apparatus", "power supply", "shaker", "imager"],
        "steps": [
            _step("Assemble gel and membrane in the transfer stack and apply "
                  "the field."),
            _step("Block the remaining binding capacity of the membrane with "
                  "excess protein."),
            _step("Bind the specific antibody, then a labelled second antibody "
                  "directed against the first."),
            _step("Detect, and image alongside a total-protein stain for "
                  "normalisation.", "general-practice"),
        ],
        "conditions": "The source reports that transfer from SDS gels preserves "
                      "the band pattern without loss of resolution but is not "
                      "quantitative, and that as little as 100 pg of protein was "
                      "detectable in their hands.",
        "controls": ["A lysate known to contain the target, and one known not to",
                     "A secondary-antibody-only membrane to show which bands are "
                     "the second antibody's",
                     "A loading control measured on the same membrane"],
        "validation": "A band at the expected size that disappears in a knockout, "
                      "knockdown or peptide-competition lane.",
        "cost": "medium",
        "purity": "n/a",
        "time_hours": 24.0,
        "limitations": "The source states transfer from SDS gels is not "
                       "quantitative, so band intensity across membranes is not "
                       "comparable without careful internal normalisation. "
                       "Antibody specificity is the main failure mode and is not "
                       "established by a band of the right size. Large proteins "
                       "transfer poorly, small ones blow through the membrane.",
        "reference": {
            "authors": "Towbin H, Staehelin T, Gordon J",
            "title": "Electrophoretic transfer of proteins from polyacrylamide "
                     "gels to nitrocellulose sheets: procedure and some "
                     "applications",
            "journal": "Proceedings of the National Academy of Sciences USA",
            "year": 1979, "volume": "76", "pages": "4350–4354",
            "pmid": "388439", "doi": "10.1073/pnas.76.9.4350",
        },
    },
    "pcr_taq": {
        "name": "PCR with a thermostable polymerase",
        "categories": ["pcr"],
        "principle": "Two primers flank the target; repeated cycles of "
                     "denaturation, annealing and extension double the sequence "
                     "between them. A thermostable polymerase survives the "
                     "denaturation step, so enzyme need not be added each cycle.",
        "starting_material": "DNA template",
        "product": "Amplified DNA fragment",
        "reagents": ["Taq polymerase", "dNTPs", "magnesium chloride",
                     "Tris buffer"],
        "equipment": ["thermal cycler", "electrophoresis tank"],
        "steps": [
            _step("Assemble template, primers, dNTPs, magnesium and polymerase "
                  "in buffer."),
            _step("Cycle: denature, anneal the primers, extend."),
            _step("Check the product size on a gel.", "general-practice"),
        ],
        "conditions": "Annealing temperature follows the primers' melting "
                      "temperatures and extension time the product length; the "
                      "source reports that running the reaction at higher "
                      "temperature with a thermostable enzyme improves "
                      "specificity, yield, sensitivity and product length.",
        "controls": ["A no-template control in every run",
                     "A positive control template",
                     "A no-primer control when non-specific product appears"],
        "validation": "A single product of the expected size; sequencing for any "
                      "product that will be used further.",
        "cost": "low",
        "purity": "n/a",
        "time_hours": 3.0,
        "limitations": "Taq has no proofreading: the source measures its "
                       "substitution rate, and errors accumulate in long or "
                       "heavily cycled amplifications, so cloned products need "
                       "sequencing. Contamination with previous product is the "
                       "commonest cause of a false positive. EDTA carried over "
                       "from the template preparation chelates the magnesium the "
                       "enzyme needs. GC-rich and repetitive templates often "
                       "fail without additives.",
        "reference": {
            "authors": "Saiki RK, Gelfand DH, Stoffel S, Scharf SJ, Higuchi R, "
                       "Horn GT, Mullis KB, Erlich HA",
            "title": "Primer-directed enzymatic amplification of DNA with a "
                     "thermostable DNA polymerase",
            "journal": "Science",
            "year": 1988, "volume": "239", "pages": "487–491",
            "pmid": "2448875", "doi": "10.1126/science.2448875",
        },
    },
    "gibson_assembly": {
        "name": "Isothermal assembly of overlapping DNA fragments",
        "categories": ["cloning"],
        "principle": "A 5' exonuclease recesses fragment ends to expose "
                     "complementary single-stranded overhangs that anneal; a "
                     "polymerase fills the gaps and a ligase seals the nicks, "
                     "all in one isothermal reaction.",
        "starting_material": "Overlapping DNA fragments",
        "product": "Assembled construct",
        "reagents": ["T5 exonuclease", "DNA ligase", "dNTPs", "Tris buffer"],
        "equipment": ["water bath or thermal cycler", "transformation setup"],
        "steps": [
            _step("Design fragments that overlap one another."),
            _step("Combine fragments with the exonuclease, polymerase and ligase "
                  "and hold at a single temperature."),
            _step("Transform and screen colonies for the expected insert."),
            _step("Sequence the assembled junctions.", "general-practice"),
        ],
        "conditions": "The source reports assembly at 50 °C, with a 6 kb circle "
                      "forming from two fragments overlapping by about 450 bp "
                      "within 6-8 min, and describes reactions as short as "
                      "15 min. Overlap length and incubation depend on the "
                      "construct, so take them from the paper or the kit insert.",
        "controls": ["A vector-only assembly to measure background colonies",
                     "Colony PCR or restriction screening before sequencing"],
        "validation": "Correct insert size in screened colonies and sequencing "
                      "across every junction.",
        "cost": "medium",
        "purity": "n/a",
        "time_hours": 2.0,
        "limitations": "Repetitive or highly similar overlaps misassemble. "
                       "Fragment purity and accurate equimolar ratios matter "
                       "more than in ligation-based cloning. Junction errors are "
                       "silent until sequenced, so sequencing is not optional. "
                       "Very short fragments are recessed away entirely.",
        "reference": {
            "authors": "Gibson DG, Young L, Chuang RY, Venter JC, Hutchison CA, "
                       "Smith HO",
            "title": "Enzymatic assembly of DNA molecules up to several hundred "
                     "kilobases",
            "journal": "Nature Methods",
            "year": 2009, "volume": "6", "pages": "343–345",
            "pmid": "19363495", "doi": "10.1038/nmeth.1318",
        },
    },
    "qpcr_ddct": {
        "name": "Relative quantification by real-time PCR (2^-ΔΔCt)",
        "categories": ["qpcr"],
        "principle": "The cycle at which fluorescence crosses a threshold scales "
                     "with starting template; differences between a target and a "
                     "reference gene, and between treated and control samples, "
                     "give a fold change without a standard curve.",
        "starting_material": "cDNA",
        "product": "Relative expression (fold change)",
        "reagents": ["Taq polymerase", "dNTPs", "magnesium chloride"],
        "equipment": ["real-time PCR instrument"],
        "steps": [
            _step("Amplify target and reference genes from each sample."),
            _step("Take ΔCt as target minus reference within each sample."),
            _step("Take ΔΔCt as treated ΔCt minus control ΔCt, and report "
                  "2^-ΔΔCt."),
            _step("Verify amplification efficiency from a dilution series before "
                  "relying on the result.", "general-practice"),
        ],
        "conditions": "The source derives the method and states its assumptions "
                      "explicitly; the central one is that target and reference "
                      "amplify with near-equal and near-perfect efficiency.",
        "controls": ["A no-template control per primer pair",
                     "A no-reverse-transcriptase control per RNA sample",
                     "A validated reference gene, checked for stability under "
                     "the treatment"],
        "validation": "A dilution series giving a slope near -3.32, a single "
                      "melt peak, and a reference gene whose Ct does not move "
                      "with treatment.",
        "cost": "medium",
        "purity": "n/a",
        "time_hours": 4.0,
        "limitations": "The derivation assumes equal and near-100% efficiency "
                       "for target and reference; where that fails the fold "
                       "change is wrong, and the Pfaffl formulation should be "
                       "used instead. A reference gene that changes with "
                       "treatment invalidates the whole comparison. Technical "
                       "replicate wells are not biological replicates, so "
                       "statistics must be run on biological units.",
        "reference": {
            "authors": "Livak KJ, Schmittgen TD",
            "title": "Analysis of relative gene expression data using real-time "
                     "quantitative PCR and the 2(-ΔΔC(T)) method",
            "journal": "Methods",
            "year": 2001, "volume": "25", "pages": "402–408",
            "pmid": "11846609", "doi": "10.1006/meth.2001.1262",
        },
    },
    "sanger_sequencing": {
        "name": "Chain-termination (Sanger) sequencing",
        "categories": ["sequencing"],
        "principle": "Dideoxynucleotides lack the 3' hydroxyl needed for chain "
                     "extension, so incorporating one stops synthesis at a known "
                     "base; the set of terminated fragments read by length gives "
                     "the sequence.",
        "starting_material": "Purified DNA template and a primer",
        "product": "Nucleotide sequence",
        "reagents": ["dNTPs", "Tris buffer"],
        "equipment": ["thermal cycler", "capillary sequencer"],
        "steps": [
            _step("Extend a primer in the presence of chain-terminating "
                  "dideoxynucleoside triphosphates."),
            _step("Separate the terminated products by length and read the "
                  "terminating base at each position."),
            _step("Inspect the trace rather than trusting the base calls alone.",
                  "general-practice"),
        ],
        "conditions": "The source applied the method to bacteriophage φX174 DNA "
                      "and reports it as more rapid and more accurate than the "
                      "earlier plus-and-minus method.",
        "controls": ["A known control template in the same run",
                     "Sequencing both strands for any base that matters"],
        "validation": "Clean, unambiguous peaks over the region of interest, "
                      "confirmed on the opposite strand.",
        "cost": "medium",
        "purity": "n/a",
        "time_hours": 24.0,
        "limitations": "Reads roughly 500-1000 bases per reaction, with the "
                       "first and last tens of bases unreliable. It reads a "
                       "population average, so it detects a minor variant only "
                       "above roughly 15-20%. Homopolymers and secondary "
                       "structure cause compressions. It is not a substitute for "
                       "sequencing depth when heterogeneity matters.",
        "reference": {
            "authors": "Sanger F, Nicklen S, Coulson AR",
            "title": "DNA sequencing with chain-terminating inhibitors",
            "journal": "Proceedings of the National Academy of Sciences USA",
            "year": 1977, "volume": "74", "pages": "5463–5467",
            "pmid": "271968", "doi": "10.1073/pnas.74.12.5463",
        },
    },
    "liposome_thin_film": {
        "name": "Liposome preparation by lipid-film hydration",
        "categories": ["liposome", "drug_delivery"],
        "principle": "Phospholipids dried to a thin film and then hydrated form "
                     "concentric bilayer lamellae enclosing aqueous "
                     "compartments, which retain solutes much as a membrane does.",
        "starting_material": "Phospholipid, with the solute to encapsulate",
        "product": "Lipid vesicles with an aqueous interior",
        "reagents": ["phosphatidylcholine", "cholesterol", "chloroform"],
        "equipment": ["rotary evaporator", "fume hood", "bath sonicator or "
                      "extruder", "dynamic light scattering instrument"],
        "steps": [
            _step("Dissolve the lipids in organic solvent and dry to a thin "
                  "film."),
            _step("Hydrate the film in the aqueous phase containing the solute "
                  "to be enclosed."),
            _step("Reduce and narrow the size distribution by sonication or "
                  "extrusion.", "general-practice"),
            _step("Separate unencapsulated solute, then measure size, "
                  "polydispersity and encapsulation efficiency.",
                  "general-practice"),
        ],
        "conditions": "The source characterises the swollen phospholipid "
                      "lamellae and their cation permeability; it establishes "
                      "the model system rather than prescribing a pharmaceutical "
                      "formulation, so lipid ratios, hydration temperature and "
                      "extrusion conditions must come from a formulation paper "
                      "for the specific application.",
        "controls": ["Empty vesicles made in parallel",
                     "A free-solute sample carried through the separation step "
                     "to measure how well it is removed"],
        "validation": "Size and polydispersity by dynamic light scattering, plus "
                      "a measured encapsulation efficiency and a leakage "
                      "time-course.",
        "cost": "medium",
        "purity": "medium",
        "time_hours": 6.0,
        "limitations": "Film hydration alone gives large multilamellar vesicles "
                       "with a wide size distribution; extrusion or sonication "
                       "is needed for anything uniform. Encapsulation efficiency "
                       "for small water-soluble molecules is low. Lipids oxidise "
                       "and vesicles aggregate and leak on storage, so stability "
                       "must be measured rather than assumed. Nothing here "
                       "addresses sterility, endotoxin or in vivo behaviour.",
        "reference": {
            "authors": "Bangham AD, Standish MM, Watkins JC",
            "title": "Diffusion of univalent ions across the lamellae of swollen "
                     "phospholipids",
            "journal": "Journal of Molecular Biology",
            "year": 1965, "volume": "13", "pages": "238–252",
            "doi": "10.1016/s0022-2836(65)80093-6",
        },
    },
    "elisa": {
        "name": "Enzyme-linked immunosorbent assay (ELISA)",
        "categories": ["immunoassay"],
        "principle": "Antigen or antibody is immobilised on a solid phase; an "
                     "enzyme-linked antibody binds it, and the enzyme's product "
                     "is measured, so signal reports how much was bound.",
        "starting_material": "Serum, supernatant or purified antigen",
        "product": "Quantitative measurement of an antigen or antibody",
        "reagents": ["alkaline phosphatase conjugate", "Tris buffer"],
        "equipment": ["microplate reader", "plate washer or multichannel pipette",
                      "incubator"],
        "steps": [
            _step("Immobilise antigen or capture antibody on the solid phase."),
            _step("Block, then bind the sample and the enzyme-linked antibody "
                  "with washes between steps."),
            _step("Add substrate and measure the enzyme product."),
            _step("Interpolate from a standard curve of known concentrations.",
                  "general-practice"),
        ],
        "conditions": "The source demonstrated quantitative measurement of "
                      "immunoglobulin G using an alkaline phosphatase label. "
                      "Coating concentration, incubation times and dilutions are "
                      "assay-specific and must be titrated rather than copied.",
        "controls": ["A blank and a standard curve on every plate",
                     "A conjugate-only well to measure non-specific binding",
                     "A known positive and negative sample"],
        "validation": "Standards within the linear range, acceptable intra- and "
                      "inter-plate coefficients of variation, and a measured "
                      "spike recovery in the real sample matrix.",
        "cost": "medium",
        "purity": "n/a",
        "time_hours": 6.0,
        "limitations": "Antibody pairs must be validated for the species and "
                       "matrix; cross-reactivity is the main source of a false "
                       "signal. The dose-response is sigmoidal, so values "
                       "outside the linear range are not quantitative. Matrix "
                       "effects mean a serum result cannot be read off a buffer "
                       "standard curve without a recovery check. Edge wells "
                       "drift on long incubations.",
        "reference": {
            "authors": "Engvall E, Perlmann P",
            "title": "Enzyme-linked immunosorbent assay (ELISA). Quantitative "
                     "assay of immunoglobulin G",
            "journal": "Immunochemistry",
            "year": 1971, "volume": "8", "pages": "871–874",
            "doi": "10.1016/0019-2791(71)90454-x",
        },
    },
}

# ---------------------------------------------------------------------------
# Objective vocabulary. This is a keyword map, not language understanding, and
# every result says so.
# ---------------------------------------------------------------------------
CATEGORY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "rna_extraction": ("rna extraction", "extract rna", "isolate rna", "total rna",
                       "rna isolation", "rna purification", "trizol"),
    "plasmid_extraction": ("plasmid", "miniprep", "midiprep", "alkaline lysis"),
    "protein_quantification": ("protein concentration", "quantify protein",
                               "protein quantification", "bradford", "bca",
                               "measure protein", "total protein"),
    "immunoblot": ("western blot", "immunoblot", "western"),
    "electrophoresis": ("sds-page", "sds page", "polyacrylamide", "gel "
                        "electrophoresis", "separate proteins by size",
                        "run a gel"),
    "pcr": ("pcr", "amplify", "amplification", "primer"),
    "qpcr": ("qpcr", "real-time pcr", "rt-qpcr", "gene expression", "ddct",
             "ΔΔct", "relative quantification"),
    "cloning": ("clone", "cloning", "assembly", "assemble", "gibson", "ligation",
                "restriction digest", "construct"),
    "sequencing": ("sequencing", "sequence my", "sanger", "ab1"),
    "liposome": ("liposome", "lipid nanoparticle", "vesicle", "encapsulat"),
    "drug_delivery": ("drug delivery", "encapsulat", "nanoparticle"),
    "immunoassay": ("elisa", "immunoassay", "antibody titre", "antibody titer"),
}


# ---------------------------------------------------------------------------
# The rest of the library.
#
# The core library above is molecular biology. These modules add synthetic
# chemistry, nanoparticle bioconjugation, and the cell-culture, staining and
# inorganic-synthesis methods around them. They use the same schema and are
# merged into the same tables, so ranking, missing-material detection, safety
# review and protocol building work on all of them with no special cases.
#
# Merging is done in one loop rather than block by block: every new library
# only has to name its three dictionaries. A duplicate key is raised rather
# than merged, because a later entry would silently shadow an earlier one and
# make one method unreachable.
from . import core_bioconjugation, core_chemistry, core_staining, core_wetlab

_LIBRARIES = (
    ("chemistry", core_chemistry.CHEMISTRY_METHODS,
     core_chemistry.CHEMISTRY_MATERIALS, core_chemistry.CHEMISTRY_CATEGORIES),
    ("bioconjugation", core_bioconjugation.CONJUGATION_METHODS,
     core_bioconjugation.CONJUGATION_MATERIALS,
     core_bioconjugation.CONJUGATION_CATEGORIES),
    ("wet lab", core_wetlab.WETLAB_METHODS, core_wetlab.WETLAB_MATERIALS,
     core_wetlab.WETLAB_CATEGORIES),
    ("staining", core_staining.STAINING_METHODS, core_staining.STAINING_MATERIALS,
     core_staining.STAINING_CATEGORIES),
)

for _name, _methods, _materials, _categories in _LIBRARIES:
    _clash = set(METHODS) & set(_methods)
    if _clash:
        raise RuntimeError(f"{_name}: duplicate method keys {sorted(_clash)}")
    METHODS.update(_methods)
    _clash = set(MATERIALS) & set(_materials)
    if _clash:
        raise RuntimeError(f"{_name}: duplicate material keys {sorted(_clash)}")
    MATERIALS.update(_materials)
    for _category, _words in _categories.items():
        CATEGORY_KEYWORDS[_category] = (tuple(CATEGORY_KEYWORDS.get(_category, ()))
                                        + tuple(_words))

HARD_BLOCKS.extend(core_chemistry.CHEMISTRY_HARD_BLOCKS)

# Material names are matched case-insensitively. _normalise lowercases every
# name it is given, but the library spells reagents as a chemist writes them
# -- EDTA, Taq polymerase, Coomassie G-250, copper(II) sulfate pentahydrate --
# so a plain dictionary lookup missed all of those and their hazards, handling
# notes and waste routes never reached the safety review.
_MATERIAL_INDEX: dict[str, str] = {}


def _rebuild_material_index() -> None:
    _MATERIAL_INDEX.clear()
    for key in MATERIALS:
        _MATERIAL_INDEX[key.lower()] = key


def material_record(name: str) -> dict | None:
    """The MATERIALS entry for *name*, however it is capitalised."""
    key = _MATERIAL_INDEX.get(str(name).strip().lower())
    return MATERIALS[key] if key else None


def material_key(name: str) -> str | None:
    """The library's own spelling of *name*, or None if it is not a material."""
    return _MATERIAL_INDEX.get(str(name).strip().lower())


_SCORE_LABEL = ("heuristic compatibility score (0-100), not a measured "
                "probability of experimental success")


def _normalise(items) -> set[str]:
    return {str(x).strip().lower() for x in (items or []) if str(x).strip()}


# ---------------------------------------------------------------------------
# 1-2. Flexible input and objective matching
# ---------------------------------------------------------------------------
def read_request(objective: str, materials=None, equipment=None,
                 sample: str = "", constraints: str = "") -> dict:
    """Turn a partial description into the fields the rest of the engine uses.

    Incomplete input is the normal case: whatever is absent is listed under
    `missing_information` rather than filled in with a plausible default.
    """
    text = str(objective or "").strip()
    lowered = text.lower()
    categories = sorted({
        category for category, words in CATEGORY_KEYWORDS.items()
        if any(word in lowered for word in words)
    })

    missing: list[str] = []
    if not text:
        missing.append("the experimental objective")
    if not _normalise(materials):
        missing.append("available materials and reagents")
    if not _normalise(equipment):
        missing.append("available laboratory equipment")
    if not str(sample or "").strip():
        missing.append("the biological sample or source organism")
    if not categories and text:
        missing.append("a recognisable method category — rephrase using the "
                       "technique or material you have in mind")

    return {
        "objective": text,
        "categories": categories,
        "unrecognised": bool(text) and not categories,
        "materials": sorted(_normalise(materials)),
        "equipment": sorted(_normalise(equipment)),
        "sample": str(sample or "").strip(),
        "constraints": str(constraints or "").strip(),
        "missing_information": missing,
        "interpretation_method": (
            "keyword match of the objective text against a fixed vocabulary of "
            "method categories"),
        "method": ("keyword vocabulary match over the stated objective; no "
                   "inference from the materials or equipment lists"),
        "limitations": (
            "This is a keyword match, not language understanding. It does not "
            "understand the objective, cannot infer an unstated goal, and will "
            "miss any phrasing outside its fixed vocabulary. Anything it did "
            "not recognise is reported as unrecognised rather than guessed at."),
        "provenance": "local vocabulary match; nothing is sent anywhere",
    }


# ---------------------------------------------------------------------------
# 6. Comparison and ranking
# ---------------------------------------------------------------------------
_COST_POINTS = {"low": 10.0, "medium": 6.0, "high": 2.0}
_PURITY_POINTS = {"high": 15.0, "medium": 9.0, "low": 4.0, "n/a": 7.0}


# Categories split into two kinds, and they must not be weighed equally.
#
# An OBJECTIVE category names what the user wants done -- measure toxicity,
# purify, stain, synthesise, couple. The rest name a subject area, and a
# single noun drags one in: "is my nanoparticle toxic to cells" matched
# `drug_delivery` purely on the word nanoparticle, and ranked liposome
# preparation above the cytotoxicity assay. "Test the cytotoxicity of my
# conjugate" matched `nanoparticle_conjugation` on the noun "conjugate" and
# ranked a coupling chemistry first.
#
# So when the request names an objective at all, fit is judged on the
# objective categories alone: a method that does not do the thing being asked
# for scores nothing for fit, however much of the subject area it shares.
# "staining" is deliberately NOT here: every stain carries it, so making it
# the objective made all of them tie and the specific category -- amyloid,
# myelin, bacteria -- was then ignored entirely. What a stain is *for* is the
# target it shows, and those categories are listed instead.
OBJECTIVE_CATEGORIES = frozenset({
    "viability", "cytotoxicity", "purification", "chromatography",
    "general_stain", "amyloid", "microbiology", "differential_stain",
    "neuroscience", "histology",
    "oxidation", "reduction", "nanoparticle_synthesis", "inorganic_synthesis",
    "nanoparticle_conjugation", "crosslinking", "thiolation", "amide_coupling",
    "cross_coupling", "suzuki_coupling", "sonogashira_coupling",
    "click_chemistry", "cycloaddition", "functional_group_interconversion",
})


# Words too common to identify a method when they appear in a request.
_GENERIC_NAME_WORDS = frozenset({
    "assay", "method", "analysis", "preparation", "reaction", "protein",
    "cell", "cells", "dna", "rna", "gel", "stain", "staining", "coupling",
    "oxidation", "reduction", "synthesis", "chromatography", "and", "with",
    "for", "the", "by", "of", "a", "an", "in", "on", "to", "from",
    "real", "time", "relative", "single", "step", "combined", "rapid",
})


def _named_in(text: str, key: str, method: dict) -> bool:
    """Did the user name this method rather than just describe the job?

    "Quantify protein with Bradford" ranked the BCA assay first: both are
    protein quantification and nothing noticed that one of them had been
    asked for by name.
    """
    words = set(re.findall(r"[a-z0-9]+", text.lower()))
    if not words:
        return False
    if key.lower() in text.lower().replace(" ", "_"):
        return True
    distinctive = {w for w in re.findall(r"[a-z0-9]+", method["name"].lower())
                   if len(w) > 2 and w not in _GENERIC_NAME_WORDS}
    return bool(distinctive & words)


def _candidate(key: str, method: dict, materials: set[str],
               equipment: set[str], wanted: set[str] | None = None,
               objective: str = "") -> dict:
    """Score one method, keeping every contribution visible."""
    explanation: list[dict] = []

    # How much of the request this method is actually for. Without this every
    # method that matched any one category scored the same, so "test the
    # cytotoxicity of my conjugate on cells" ranked a coupling chemistry above
    # the cytotoxicity assay: both matched one category, and the coupling
    # method had more of its reagents named.
    wanted = set(wanted or ())
    mine = set(method["categories"])
    objectives = wanted & OBJECTIVE_CATEGORIES

    # Scored in two parts so a shared family category cannot flatten the
    # ranking. The objective is what the user wants done and carries most of
    # the weight; the breadth term then separates methods that tie on it,
    # which is what happened when every stain matched "staining" alone.
    objective_fit = (30.0 * len(objectives & mine) / len(objectives)) if objectives else 30.0
    breadth_fit = (10.0 * len(wanted & mine) / len(wanted)) if wanted else 10.0
    fit_points = objective_fit + breadth_fit
    explanation.append({
        "criterion": "Fit to the objective",
        "detail": (f"{len(objectives & mine)} of {len(objectives)} objectives and "
                   f"{len(wanted & mine)} of {len(wanted)} topics matched"
                   + (f" ({', '.join(sorted(wanted & mine)).replace('_', ' ')})"
                      if wanted & mine else "")
                   if wanted else "no topic recognised in the objective"),
        "points": round(fit_points, 2)})

    named = _named_in(objective, key, method)
    explanation.append({
        "criterion": "Named in the request",
        "detail": ("this method was asked for by name" if named
                   else "not named; matched on the objective alone"),
        "points": 20.0 if named else 0.0})

    needed_reagents = _normalise(method["reagents"])
    have_reagents = needed_reagents & materials
    reagent_points = 25.0 * (len(have_reagents) / len(needed_reagents)) \
        if needed_reagents else 25.0
    explanation.append({
        "criterion": "Reagents on hand",
        "detail": f"{len(have_reagents)} of {len(needed_reagents)} named reagents "
                  f"available"
                  + (f" (missing: {', '.join(sorted(needed_reagents - materials))})"
                     if needed_reagents - materials else ""),
        "points": round(reagent_points, 2)})

    needed_equipment = _normalise(method["equipment"])
    have_equipment = {item for item in needed_equipment
                      if any(word in item or item in word for word in equipment)}
    equipment_points = 15.0 * (len(have_equipment) / len(needed_equipment)) \
        if needed_equipment else 15.0
    explanation.append({
        "criterion": "Equipment available",
        "detail": f"{len(have_equipment)} of {len(needed_equipment)} items matched"
                  + (f" (missing: {', '.join(sorted(needed_equipment - have_equipment))})"
                     if needed_equipment - have_equipment else ""),
        "points": round(equipment_points, 2)})

    explanation.append({
        "criterion": "Cost",
        "detail": f"recorded as {method['cost']} cost",
        "points": _COST_POINTS.get(method["cost"], 5.0)})

    explanation.append({
        "criterion": "Expected purity",
        "detail": (f"recorded as {method['purity']} purity"
                   if method["purity"] != "n/a" else
                   "purity does not apply to this kind of method"),
        "points": _PURITY_POINTS.get(method["purity"], 7.0)})

    hours = float(method["time_hours"])
    time_points = 15.0 if hours <= 2 else 11.0 if hours <= 6 else 6.0
    explanation.append({
        "criterion": "Time",
        "detail": f"about {hours:g} h of bench and instrument time",
        "points": time_points})

    score = round(sum(part["points"] for part in explanation), 2)
    return {
        "method_key": key,
        "name": method["name"],
        "score": score,
        "score_label": _SCORE_LABEL,
        "explanation": explanation,
        "missing_reagents": sorted(needed_reagents - materials),
        "missing_equipment": sorted(needed_equipment - have_equipment),
        "cost": method["cost"],
        "purity": method["purity"],
        "time_hours": hours,
        "reference": method["reference"],
    }


def rank_methods(intent: dict, materials=None, equipment=None) -> dict:
    """Compare the library against one objective and what is on the bench.

    Methods for a different purpose are listed as not recommended, with the
    reason, rather than being dropped silently.
    """
    materials = _normalise(materials) | _normalise(intent.get("materials"))
    equipment = _normalise(equipment) | _normalise(intent.get("equipment"))
    wanted = set(intent.get("categories") or [])

    ranked, rejected = [], []
    for key, method in METHODS.items():
        if wanted & set(method["categories"]):
            ranked.append(_candidate(key, method, materials, equipment,
                                     wanted, intent.get("objective", "")))
        else:
            rejected.append({
                "method_key": key,
                "name": method["name"],
                "reason": ("This method is for "
                           + ", ".join(method["categories"]).replace("_", " ")
                           + ", which does not match the stated objective."
                           if wanted else
                           "No method category was recognised in the objective, "
                           "so nothing can be matched against it.")})
    ranked.sort(key=lambda c: (-c["score"], c["name"]))

    def _pick(items, key_fn):
        return max(items, key=key_fn) if items else None

    runnable = [c for c in ranked if not c["missing_reagents"]
                and not c["missing_equipment"]]
    best_overall = ranked[0] if ranked else None
    best_low_cost = _pick([c for c in ranked if c["cost"] == "low"],
                          lambda c: c["score"])
    best_high_purity = _pick([c for c in ranked if c["purity"] in ("high", "medium")],
                             lambda c: (_PURITY_POINTS.get(c["purity"], 0), c["score"]))
    # An alternative has to do the same job. An objective can mention several
    # techniques at once ("extract RNA ... for RT-qPCR"), and without this the
    # next-highest method overall gets offered as an alternative to a method it
    # does not replace.
    best_alternative = None
    if best_overall is not None:
        same_purpose = set(METHODS[best_overall["method_key"]]["categories"])
        best_alternative = next(
            (c for c in ranked
             if c["method_key"] != best_overall["method_key"]
             and same_purpose & set(METHODS[c["method_key"]]["categories"])),
            None)

    for candidate in ranked:
        candidate["serves"] = sorted(
            set(METHODS[candidate["method_key"]]["categories"]) & wanted)

    return {
        "objective": intent.get("objective", ""),
        "categories": sorted(wanted),
        "ranked": ranked,
        "runnable_today": [c["method_key"] for c in runnable],
        "best_overall": best_overall,
        "best_low_cost": best_low_cost,
        "best_high_purity": best_high_purity,
        "best_alternative": best_alternative,
        "not_recommended": rejected,
        "score_label": _SCORE_LABEL,
        "method": ("weighted sum over reagents on hand (35), equipment (25), "
                   "expected purity (15), time (15) and cost (10); every "
                   "contribution is reported with the score"),
        "limitations": (
            "These are heuristic compatibility scores over a small hand-curated "
            "library, not measured probabilities of success and not a complete "
            "survey of the literature. The weights are a judgement about "
            "convenience, not evidence about outcome. A method absent from the "
            "library is not thereby unsuitable."
            + ("" if wanted else
               " No method category was recognised in the objective, so nothing "
               "could be ranked.")),
        "provenance": "local curated method library",
    }


# ---------------------------------------------------------------------------
# 8. Missing materials and substitutions
# ---------------------------------------------------------------------------
def missing_materials(method_key: str, available=None) -> dict:
    """What the method needs that is not on the bench, and what may replace it.

    A substitution appears only where one is recorded with its evidence. Where
    nothing is recorded the gap says so rather than offering a guess.
    """
    method = METHODS[method_key]
    have = _normalise(available)
    gaps = []
    for reagent in method["reagents"]:
        if reagent.lower() in have:
            continue
        record = material_record(reagent) or {}
        alternatives = [dict(alt) for alt in record.get("alternatives", [])
                        if alt["material"].lower() not in have or True]
        gaps.append({
            "material": reagent,
            "role": record.get("role", "Role not recorded in this library."),
            "alternatives": alternatives,
            "no_alternative_reason": (
                "" if alternatives else
                "No validated substitute is recorded for this reagent in this "
                "library. Chemical similarity alone is not a reason to "
                "substitute, so none is suggested."),
        })
    return {
        "method_key": method_key,
        "method_name": method["name"],
        "missing": gaps,
        "missing_count": len(gaps),
        "method": ("set difference between the method's named reagents and the "
                   "supplied inventory; substitutions come only from recorded, "
                   "referenced entries"),
        "limitations": (
            "Reagent names are matched literally, so a different name for the "
            "same thing reads as missing. The list covers the reagents this "
            "library names for the method, not everything a bench protocol "
            "needs. A recorded substitution changes the method, and the change "
            "stated with it has to be worked through before use."),
        "provenance": "local curated material library",
    }


# ---------------------------------------------------------------------------
# 11. Safety
# ---------------------------------------------------------------------------
def safety_review(method_key: str, available=None) -> dict:
    """Hazards, blocked combinations, protective equipment and waste routes."""
    method = METHODS[method_key]
    have = _normalise(available)
    considered = sorted(_normalise(method["reagents"]) | have)

    hazards, ppe, waste = [], set(), set()
    for name in considered:
        record = material_record(name)
        if not record:
            continue
        hazard = record.get("hazard", "")
        if hazard and hazard.lower() != "low hazard.":
            hazards.append({"material": name, "hazard": hazard,
                            "handling": record.get("handling", ""),
                            "storage": record.get("storage", "")})
        handling = record.get("handling", "").lower()
        if "fume hood" in handling:
            ppe.add("Work in a fume hood")
        if "glove" in handling:
            ppe.add("Nitrile gloves, changed when contaminated")
        if "eye" in handling or "face" in handling:
            ppe.add("Eye or face protection")
        # A material can state its own waste route. The named cases below
        # predate that field and are kept so their wording does not change.
        declared = record.get("waste", "")
        if declared:
            waste.add(declared)
        if name in ("chloroform", "bromochloropropane"):
            waste.add("Collect halogenated solvent waste separately from other "
                      "organic solvent.")
        if name in ("phenol", "guanidinium thiocyanate"):
            waste.add("Phenol and guanidinium waste go to chemical waste, never "
                      "to the drain and never into a bleach-containing "
                      "container.")
        if name == "acrylamide":
            waste.add("Polymerised gels and unpolymerised acrylamide solutions "
                      "are collected as hazardous waste.")
        if name == "ethidium bromide":
            waste.add("Nucleic-acid stain waste is collected separately.")

    blocking = []
    for block in HARD_BLOCKS:
        first, second = block["pair"]
        present = {first, second} <= set(considered)
        if present:
            blocking.append(block["reason"])

    return {
        "method_key": method_key,
        "method_name": method["name"],
        "materials_considered": considered,
        "hazards": hazards,
        "ppe": sorted(ppe),
        "waste": sorted(waste),
        "blocked": bool(blocking),
        "blocking_reasons": blocking,
        "containment": ("Biological material needs the containment level its own "
                        "risk assessment sets; this library holds no biological "
                        "risk data and cannot set it."),
        "method": ("lookup of recorded hazards for every reagent named by the "
                   "method or supplied by the user, plus a fixed list of "
                   "combinations that are refused outright"),
        "limitations": (
            "This is not a risk assessment and not a substitute for the safety "
            "data sheet, which is the authoritative document for every reagent "
            "here. The hazard records are brief and hand-entered, the list of "
            "blocked combinations is short and certainly incomplete, and no "
            "biological, radiological or institutional requirement is modelled. "
            "An absence of warnings here does not mean a procedure is safe."),
        "provenance": "local curated hazard notes; consult the SDS",
    }


# ---------------------------------------------------------------------------
# 9. Protocol builder
# ---------------------------------------------------------------------------
def build_protocol(method_key: str, intent: dict, available=None) -> dict:
    """Assemble a protocol record for one method and one objective."""
    method = METHODS[method_key]
    gaps = missing_materials(method_key, available)
    safety = safety_review(method_key, available)
    reference = method["reference"]

    return {
        "title": f"{method['name']} — working protocol",
        "objective": intent.get("objective", "") or method["product"],
        "principle": method["principle"],
        "materials": list(method["reagents"]),
        "equipment": list(method["equipment"]),
        "reagent_preparation": [
            f"{name}: {(material_record(name) or {}).get('role', 'role not recorded')}"
            for name in method["reagents"]],
        "steps": [dict(step) for step in method["steps"]],
        "conditions": method["conditions"],
        "controls": list(method["controls"]),
        "expected_results": f"{method['product']} from {method['starting_material']}.",
        "quality_control": method["validation"],
        "troubleshooting": method["limitations"],
        "safety": safety,
        "waste": safety["waste"],
        "missing_materials": gaps["missing"],
        "references": [reference],
        "review_requirement": (
            "Have this reviewed by someone who has run the method before, and "
            "read the cited paper, before any of it is carried out. Conditions "
            "marked general-practice are not from the cited source."),
        "method": ("assembled from one curated method record; steps are labelled "
                   "published where they come from the cited paper and "
                   "general-practice otherwise"),
        "limitations": (
            "A protocol assembled from a library record, not a validated "
            "standard operating procedure for your sample, scale or "
            "instruments. It carries no volumes, masses or spin speeds, because "
            "those belong to the cited source and the specific apparatus rather "
            "than to a summary. Nothing here has been tested in a laboratory by "
            "this software."),
        "provenance": f"curated record for {method_key}; primary source cited",
    }


def protocol_markdown(protocol: dict) -> str:
    """The protocol as markdown, citations intact."""
    out = [f"# {protocol['title']}", "",
           f"**Objective.** {protocol['objective']}", "",
           "## Principle", protocol["principle"], "",
           "## Materials"]
    out += [f"- {item}" for item in protocol["reagent_preparation"]]
    out += ["", "## Equipment"] + [f"- {item}" for item in protocol["equipment"]]
    if protocol["missing_materials"]:
        out += ["", "## Not available on your bench"]
        for gap in protocol["missing_materials"]:
            out.append(f"- **{gap['material']}** — {gap['role']}")
            for alt in gap["alternatives"]:
                out.append(f"    - Possible substitute: {alt['material']}. "
                           f"{alt['evidence']} Changes: {alt['changes_to_method']}")
            if gap["no_alternative_reason"]:
                out.append(f"    - {gap['no_alternative_reason']}")
    out += ["", "## Procedure"]
    for number, step in enumerate(protocol["steps"], start=1):
        marker = "" if step["source"] == "published" else " *(general practice, "\
                                                          "not from the cited source)*"
        out.append(f"{number}. {step['text']}{marker}")
    out += ["", "## Conditions", protocol["conditions"],
            "", "## Controls"] + [f"- {item}" for item in protocol["controls"]]
    out += ["", "## Expected results", protocol["expected_results"],
            "", "## Quality control", protocol["quality_control"],
            "", "## Troubleshooting and known limits", protocol["troubleshooting"],
            "", "## Safety"]
    if protocol["safety"]["blocked"]:
        out += ["> **Refused.** " + " ".join(protocol["safety"]["blocking_reasons"])]
    for hazard in protocol["safety"]["hazards"]:
        out.append(f"- **{hazard['material']}** — {hazard['hazard']} "
                   f"{hazard['handling']}")
    if protocol["safety"]["ppe"]:
        out += ["", "**Protective equipment.** "
                + "; ".join(protocol["safety"]["ppe"]) + "."]
    if protocol["waste"]:
        out += ["", "## Waste"] + [f"- {item}" for item in protocol["waste"]]
    out += ["", "## References"]
    for ref in protocol["references"]:
        locator = (f"PMID {ref['pmid']}" if ref.get("pmid")
                   else f"doi:{ref['doi']}" if ref.get("doi") else "")
        out.append(f"- {ref['authors']}. {ref['title']}. *{ref['journal']}* "
                   f"{ref['year']};{ref['volume']}:{ref['pages']}."
                   + (f" {locator}." if locator else ""))
    out += ["", "---", protocol["review_requirement"], "",
            f"*Limitations.* {protocol['limitations']}"]
    return "\n".join(out)


# Built last, when MATERIALS holds both libraries.
_rebuild_material_index()


# Stain lookup. A full protocol exists for only a few stains; the catalogue
# answers "what shows iron?" or "what colour is amyloid in Congo red?" for the
# rest, and says plainly which of them have no checked recipe here.
from .core_staining import STAIN_CATALOGUE, find_stain, stains_for  # noqa: E402


def stain_advice(target: str) -> dict:
    """Which stains show *target*, and which of them have a protocol here."""
    matches = stains_for(target)
    with_protocol = [e for e in matches if e["method"]]
    return {
        "target": target,
        "matches": matches,
        "with_protocol": [e["method"] for e in with_protocol],
        "method": "Lookup against a catalogue of stains by what they show.",
        "limitations": (
            "The catalogue records what a stain targets and what the result "
            "looks like. Only the entries naming a method carry a checked "
            "protocol in this library; for the others, follow a published "
            "protocol for your tissue and fixation. A stain reports a class of "
            "material, not a specific molecule -- immunostaining is what "
            "identifies one named protein."),
    }


#: Which technique each protocol is a protocol *for*.
#:
#: The catalogue links a protocol to a technique by matching their names, and
#: that silently misses every protocol whose title is not the technique's
#: name -- "PCR with a thermostable polymerase" is the protocol for
#: "Polymerase chain reaction", and nothing in the two strings says so. The
#: result was twenty-one verified protocols sitting in this module while the
#: catalogue told people there was no protocol for those methods. This table
#: is read by core_techniques._link_protocols; a name here that matches no
#: technique is ignored rather than inventing one.
PROTOCOL_FOR: dict[str, tuple[str, ...]] = {
    "pcr_taq": ("Polymerase chain reaction (PCR)",),
    "qpcr_ddct": ("Quantitative PCR (qPCR)",),
    "sds_page": ("SDS-PAGE",),
    "gram_stain": ("Gram staining",),
    "haematoxylin_eosin": ("Haematoxylin and eosin (H&E)",),
    "rna_trizol": ("RNA extraction (acid guanidinium-phenol-chloroform)",),
    "plasmid_alkaline_lysis": ("Plasmid preparation (alkaline lysis)",),
    "gibson_assembly": ("Gibson assembly",),
    "liposome_thin_film": ("Liposome preparation (lipid-film hydration)",),
    "citrate_gold_synthesis": ("Gold nanoparticle synthesis (citrate reduction)",),
    "stober_silica": ("Silica nanoparticle synthesis (Stober process)",),
    "hummers_graphene_oxide": ("Graphene oxide synthesis (Hummers' method)",),
    "cuaac_click": ("Click chemistry (CuAAC)",),
    "edc_nhs_amide": ("EDC/NHS amide coupling",),
    "bs3_amine_amine": ("Amine-amine crosslinking (NHS ester)",),
    "spdp_thiolation": ("SPDP thiolation and disulphide conjugation",),
    "thiol_gold": ("Thiol-gold conjugation",),
    "flash_chromatography": ("Flash column chromatography",),
    "swern_oxidation": ("Swern oxidation",),
    "suzuki_miyaura": ("Suzuki-Miyaura cross-coupling",),
    "sonogashira": ("Sonogashira coupling",),
}
