"""Synthetic-chemistry methods for EXPERIMENT AI.

The method library started as molecular biology: nucleic acids, proteins and
immunoassays. This module adds synthetic organic chemistry -- carbon-carbon
and carbon-heteroatom bond formation, oxidation, and the purification step
every one of them ends in -- so a request like "couple this aryl bromide to a
boronic acid" is answered from a published method rather than not at all.

Every method here carries a primary reference that was checked against the
publisher's record before it was written down, and the entries under
``conditions`` report what those sources state. Where a condition is ordinary
bench practice rather than something the paper specifies, the step is marked
``general-practice`` so the two are never confused. Nothing in this file is
inferred, interpolated, or filled in to look complete: a method with no
verified reference is not in the library.

The records use the same schema as ``core_experiment.METHODS`` and are merged
into it, so ranking, missing-material detection, safety review and protocol
building all work on them without special cases.
"""
from __future__ import annotations

__all__ = ["CHEMISTRY_METHODS", "CHEMISTRY_MATERIALS", "CHEMISTRY_CATEGORIES",
           "CHEMISTRY_HARD_BLOCKS"]


CHEMISTRY_METHODS: dict[str, dict] = {

    # ------------------------------------------------------------------
    "suzuki_miyaura": {
        "name": "Suzuki–Miyaura cross-coupling (organoboron + organohalide)",
        "categories": ["suzuki_coupling", "cross_coupling", "carbon_carbon_bond"],
        "principle": (
            "A palladium(0) catalyst adds oxidatively into the carbon–halogen "
            "bond; a base activates the organoboron partner so it can "
            "transmetalate to palladium(II); reductive elimination forms the "
            "new carbon–carbon bond and returns the catalyst to palladium(0)."),
        "starting_material": "An organoboron reagent (boronic acid, ester or borane) and an organohalide or triflate",
        "product": "The cross-coupled product with a new C(sp2)–C bond",
        "reagents": ["tetrakis(triphenylphosphine)palladium(0)", "boronic acid",
                     "aryl halide", "sodium carbonate", "tetrahydrofuran"],
        "equipment": ["inert-atmosphere line or glovebox", "reflux condenser",
                      "magnetic stirrer hotplate", "TLC setup"],
        "steps": [
            {"text": "Charge the flask with the organohalide, the organoboron reagent and the base, then purge with inert gas.",
             "source": "published"},
            {"text": "Add the palladium catalyst under inert atmosphere.",
             "source": "published"},
            {"text": "Stir at the reaction temperature and follow conversion by TLC.",
             "source": "general-practice"},
            {"text": "Work up, then purify the product by flash column chromatography.",
             "source": "general-practice"},
        ],
        "conditions": (
            "Miyaura, Yamada and Suzuki report the palladium-catalysed coupling "
            "of 1-alkenylboranes with 1-alkenyl or 1-alkynyl halides as "
            "stereospecific, using a catalytic amount of "
            "tetrakis(triphenylphosphine)palladium. The companion work extends "
            "it to phenylboronic acid with haloarenes in the presence of bases, "
            "and bases such as sodium ethoxide are reported for the arylation of "
            "alk-1-enylboranes. A base is not optional: transmetalation of the "
            "organoboron reagent to palladium does not proceed without it. "
            "Specific solvent, base, loading and temperature should be taken "
            "from a published procedure for the substrate class in hand."),
        "controls": [
            "A run with the palladium catalyst omitted, to show the coupling is catalysed",
            "A sample of the starting halide carried alongside on TLC",
        ],
        "validation": (
            "Identity confirmed by NMR and by mass spectrometry; for a "
            "stereodefined alkene, the coupling partner's geometry checked in "
            "the product."),
        "cost": "high",
        "purity": "requires chromatography",
        "time_hours": 18.0,
        "limitations": (
            "Palladium catalysis is sensitive to oxygen and to the ligand used, "
            "and residual palladium in the product matters for anything "
            "destined for biological work. Boronic acids vary in stability and "
            "can protodeboronate; the choice of boron reagent is part of the "
            "method, not a detail. Conditions reported for one substrate class "
            "do not transfer automatically to another."),
        "reference": {
            "authors": "Miyaura N, Yamada K, Suzuki A",
            "title": "A new stereospecific cross-coupling by the palladium-catalyzed reaction of 1-alkenylboranes with 1-alkenyl or 1-alkynyl halides",
            "journal": "Tetrahedron Letters",
            "year": 1979, "volume": "20", "pages": "3437–3440",
            "doi": "10.1016/S0040-4039(01)95429-2",
        },
        "further_reading": [
            {"authors": "Miyaura N, Yanagi T, Suzuki A",
             "title": "The palladium-catalyzed cross-coupling reaction of phenylboronic acid with haloarenes in the presence of bases",
             "journal": "Synthetic Communications", "year": 1981,
             "volume": "11", "pages": "513–519",
             "doi": "10.1080/00397918108063618"},
            {"authors": "Miyaura N, Suzuki A",
             "title": "Palladium-catalyzed cross-coupling reactions of organoboron compounds",
             "journal": "Chemical Reviews", "year": 1995,
             "volume": "95", "pages": "2457–2483",
             "doi": "10.1021/cr00039a007"},
        ],
    },

    # ------------------------------------------------------------------
    "sonogashira": {
        "name": "Sonogashira coupling (terminal alkyne + aryl or vinyl halide)",
        "categories": ["sonogashira_coupling", "cross_coupling", "carbon_carbon_bond", "alkyne"],
        "principle": (
            "Palladium adds oxidatively into the carbon–halogen bond while "
            "copper(I) and an amine base generate a copper acetylide from the "
            "terminal alkyne in situ; the acetylide transfers to palladium and "
            "reductive elimination gives the internal alkyne."),
        "starting_material": "A terminal alkyne and an aryl, heteroaryl or vinyl halide",
        "product": "An internal alkyne (arylalkyne or conjugated enyne)",
        "reagents": ["bis(triphenylphosphine)palladium(II) dichloride",
                     "copper(I) iodide", "terminal alkyne", "aryl halide",
                     "diethylamine"],
        "equipment": ["inert-atmosphere line or glovebox", "magnetic stirrer",
                      "TLC setup"],
        "steps": [
            {"text": "Dissolve the halide and the terminal alkyne in the amine solvent or base under inert atmosphere.",
             "source": "published"},
            {"text": "Add the palladium catalyst and copper(I) iodide.",
             "source": "published"},
            {"text": "Stir and follow conversion by TLC.", "source": "general-practice"},
            {"text": "Work up and purify by flash column chromatography.",
             "source": "general-practice"},
        ],
        "conditions": (
            "The source reports catalytic substitution of the acetylenic "
            "hydrogen of acetylene, phenylacetylene and propargyl alcohol with "
            "bromoalkenes, iodoarenes and bromopyridines. The copper acetylide "
            "is generated in situ from the terminal alkyne, copper iodide and "
            "diethylamine; adding the copper co-catalyst to the palladium "
            "system is what allows the reaction to run under mild conditions. "
            "Oxygen promotes Glaser homocoupling of the alkyne, so the reaction "
            "is run under inert atmosphere."),
        "controls": [
            "A run without copper(I) iodide, if homocoupling is suspected",
            "The terminal alkyne carried alongside on TLC",
        ],
        "validation": "Product identity by NMR and mass spectrometry; alkyne homocoupling checked for in the crude mixture.",
        "cost": "high",
        "purity": "requires chromatography",
        "time_hours": 16.0,
        "limitations": (
            "The copper co-catalyst promotes oxidative homocoupling of the "
            "terminal alkyne (Glaser coupling), which is the usual side "
            "product; copper-free variants exist for that reason. Aryl "
            "chlorides are much less reactive than iodides and bromides. The "
            "mechanism is not fully settled, so conditions are chosen "
            "empirically from a published procedure for the substrate class."),
        "reference": {
            "authors": "Sonogashira K, Tohda Y, Hagihara N",
            "title": "A convenient synthesis of acetylenes: catalytic substitutions of acetylenic hydrogen with bromoalkenes, iodoarenes, and bromopyridines",
            "journal": "Tetrahedron Letters",
            "year": 1975, "volume": "16", "pages": "4467–4470",
            "doi": "10.1016/S0040-4039(00)91094-3",
        },
    },

    # ------------------------------------------------------------------
    "cuaac_click": {
        "name": "Copper-catalysed azide–alkyne cycloaddition (CuAAC, \"click\")",
        "categories": ["click_chemistry", "bioconjugation", "cycloaddition",
                       "carbon_heteroatom_bond"],
        "principle": (
            "Copper(I) forms an acetylide with the terminal alkyne and "
            "activates the azide towards it, joining the two into a "
            "1,4-disubstituted 1,2,3-triazole. The copper-catalysed reaction is "
            "regioselective, unlike the thermal Huisgen cycloaddition it "
            "derives from."),
        "starting_material": "An organic azide and a terminal alkyne",
        "product": "A 1,4-disubstituted 1,2,3-triazole",
        "reagents": ["copper(II) sulfate pentahydrate", "sodium ascorbate",
                     "organic azide", "terminal alkyne"],
        "equipment": ["magnetic stirrer", "TLC or HPLC setup"],
        "steps": [
            {"text": "Dissolve the azide and the terminal alkyne in the reaction solvent.",
             "source": "published"},
            {"text": "Add copper(II) sulfate and reduce it in situ with ascorbate to generate copper(I).",
             "source": "published"},
            {"text": "Stir until the azide is consumed, following the reaction by TLC or HPLC.",
             "source": "general-practice"},
            {"text": "Remove copper from the product; for a bioconjugate this matters for downstream use.",
             "source": "general-practice"},
        ],
        "conditions": (
            "The copper-catalysed variant was reported independently in 2002 by "
            "Meldal's group, who used it to make peptidotriazoles from "
            "alkynylated amino acids on solid support in organic solvent, and "
            "by Fokin and Sharpless, who ran it in solution. In the standard "
            "procedure copper(II) sulfate pentahydrate is reduced in situ by "
            "ascorbate to the active copper(I). The transformation converts "
            "organic azides and terminal alkynes exclusively into the "
            "corresponding triazoles."),
        "controls": [
            "A reaction with copper omitted, which should give little or no triazole at room temperature",
            "The azide and the alkyne each run alone, to identify their own decomposition products",
        ],
        "validation": "Triazole formation confirmed by NMR and mass spectrometry; for a conjugate, by the mass shift of the labelled species.",
        "cost": "medium",
        "purity": "good",
        "time_hours": 6.0,
        "limitations": (
            "Copper(I) is cytotoxic and catalyses oxidative damage, so residual "
            "copper is a problem for live-cell and in vivo work; copper-free "
            "strained-alkyne variants exist for those. Organic azides, and low "
            "molecular weight azides in particular, can be shock- and "
            "heat-sensitive. Strictly, the copper-catalysed reaction is not a "
            "1,3-dipolar cycloaddition and should not be called a Huisgen "
            "cycloaddition."),
        "reference": {
            "authors": "Tornøe CW, Christensen C, Meldal M",
            "title": "Peptidotriazoles on solid phase: [1,2,3]-triazoles by regiospecific copper(I)-catalyzed 1,3-dipolar cycloadditions of terminal alkynes to azides",
            "journal": "The Journal of Organic Chemistry",
            "year": 2002, "volume": "67", "pages": "3057–3064",
            "doi": "10.1021/jo011148j",
        },
        "further_reading": [
            {"authors": "Rostovtsev VV, Green LG, Fokin VV, Sharpless KB",
             "title": "A stepwise Huisgen cycloaddition process: copper(I)-catalyzed regioselective ligation of azides and terminal alkynes",
             "journal": "Angewandte Chemie International Edition", "year": 2002,
             "volume": "41", "pages": "2596–2599",
             "doi": "10.1002/1521-3773(20020715)41:14<2596::AID-ANIE2596>3.0.CO;2-4"},
        ],
    },

    # ------------------------------------------------------------------
    "swern_oxidation": {
        "name": "Swern oxidation (alcohol to aldehyde or ketone)",
        "categories": ["oxidation", "functional_group_interconversion"],
        "principle": (
            "Oxalyl chloride activates dimethyl sulfoxide to a "
            "chlorosulfonium salt; the alcohol adds to it to give an "
            "alkoxysulfonium ion, which a base deprotonates so that it "
            "collapses to the carbonyl compound and dimethyl sulfide."),
        "starting_material": "A primary or secondary alcohol",
        "product": "The corresponding aldehyde or ketone",
        "reagents": ["oxalyl chloride", "dimethyl sulfoxide", "triethylamine",
                     "dichloromethane"],
        "equipment": ["low-temperature bath (dry ice/acetone)",
                      "inert-atmosphere line", "fume hood", "magnetic stirrer"],
        "steps": [
            {"text": "Cool a solution of oxalyl chloride in dichloromethane under inert atmosphere.",
             "source": "published"},
            {"text": "Add dimethyl sulfoxide to form the activated species, keeping the temperature low.",
             "source": "published"},
            {"text": "Add the alcohol and stir at low temperature.", "source": "published"},
            {"text": "Add the amine base, then allow the mixture to warm.",
             "source": "published"},
            {"text": "Work up and purify; treating the crude mixture with oxone converts the dimethyl sulfide by-product to odourless dimethyl sulfoxide.",
             "source": "published"},
        ],
        "conditions": (
            "The sources report that with oxalyl chloride as the activator the "
            "reaction must be kept below about −60 °C, because the active "
            "chlorosulfonium species is unstable towards water and decomposes "
            "quickly above that temperature. They state that an "
            "organic base such as triethylamine completes the oxidation. The "
            "conditions are mild enough for acid-sensitive compounds that would "
            "decompose under an acidic oxidation such as the Jones oxidation."),
        "controls": [
            "A sample of the starting alcohol carried alongside on TLC",
            "A blank run of the reagents without substrate when a new batch of DMSO is used",
        ],
        "validation": "Disappearance of the carbinol proton and appearance of the aldehyde or ketone signal by NMR; TLC against the starting alcohol.",
        "cost": "medium",
        "purity": "requires chromatography",
        "time_hours": 5.0,
        "limitations": (
            "The temperature window is narrow and failure to hold it is the "
            "usual cause of poor yields. Dimethyl sulfide is released and has a "
            "strong unpleasant odour at very low concentrations. Tertiary "
            "alcohols are not oxidised. Oxalyl chloride reacts violently with "
            "water and releases carbon monoxide during the activation step, so "
            "the reaction belongs in a fume hood. Other DMSO activators -- "
            "including trifluoroacetic anhydride and sulfur trioxide–pyridine "
            "-- allow higher operating temperatures."),
        "reference": {
            "authors": "Mancuso AJ, Huang S-L, Swern D",
            "title": "Oxidation of long-chain and related alcohols to carbonyls by dimethyl sulfoxide \"activated\" by oxalyl chloride",
            "journal": "The Journal of Organic Chemistry",
            "year": 1978, "volume": "43", "pages": "2480–2482",
            "doi": "10.1021/jo00406a041",
        },
        "further_reading": [
            {"authors": "Omura K, Swern D",
             "title": "Oxidation of alcohols by \"activated\" dimethyl sulfoxide. A preparative, steric and mechanistic study",
             "journal": "Tetrahedron", "year": 1978, "volume": "34",
             "pages": "1651–1660", "doi": "10.1016/0040-4020(78)80197-5"},
        ],
    },

    # ------------------------------------------------------------------
    "flash_chromatography": {
        "name": "Flash column chromatography (preparative purification)",
        "categories": ["purification", "chromatography"],
        "principle": (
            "A sample is adsorbed onto a silica gel column and eluted with a "
            "solvent driven by air pressure, so components separate by their "
            "differing affinity for the stationary phase far faster than under "
            "gravity."),
        "starting_material": "A crude reaction mixture",
        "product": "Purified fractions of the separated components",
        "reagents": ["silica gel 60", "hexanes", "ethyl acetate"],
        "equipment": ["glass chromatography column", "air or nitrogen line with flow controller",
                      "fraction collection tubes", "TLC setup"],
        "steps": [
            {"text": "Find a solvent system on TLC that separates the target from its neighbours.",
             "source": "published"},
            {"text": "Pack the column with silica gel and equilibrate it with the eluent.",
             "source": "published"},
            {"text": "Load the sample dissolved in a small volume of solvent.",
             "source": "published"},
            {"text": "Elute under air pressure, collecting fractions.", "source": "published"},
            {"text": "Check fractions by TLC and combine those containing the pure target.",
             "source": "general-practice"},
            {"text": "Remove the solvent and dry the product.", "source": "general-practice"},
        ],
        "conditions": (
            "The source describes an air-pressure driven technique for the "
            "routine purification of reaction products, reporting separations "
            "of samples of 0.01–10.0 g in 10–15 minutes. Its resolution is "
            "stated as only moderate, requiring a separation of about ΔRf ≥ "
            "0.15 between the components on analytical TLC; the paper selects "
            "an eluent that places the desired component near Rf 0.25. Column "
            "diameter is matched to the sample size and to the difficulty of "
            "the separation."),
        "controls": [
            "The crude mixture spotted alongside the fractions on every TLC plate",
            "A final TLC of the pooled product in a second solvent system",
        ],
        "validation": "A single spot by TLC in two different solvent systems, and a clean NMR of the pooled fractions.",
        "cost": "low",
        "purity": "high",
        "time_hours": 2.0,
        "limitations": (
            "Resolution is moderate by design: components closer than about "
            "ΔRf 0.15 on TLC will not be separated cleanly, and a harder "
            "separation needs a different technique rather than a longer "
            "column. Acid- or base-sensitive compounds can decompose on silica. "
            "Recovery is not quantitative, and strongly retained material may "
            "not elute at all."),
        "reference": {
            "authors": "Still WC, Kahn M, Mitra A",
            "title": "Rapid chromatographic technique for preparative separations with moderate resolution",
            "journal": "The Journal of Organic Chemistry",
            "year": 1978, "volume": "43", "pages": "2923–2925",
            "doi": "10.1021/jo00408a041",
        },
    },
}


# Reagents introduced by the methods above. Hazard and incompatibility lines
# describe the properties the sources and the methods themselves state; they
# do not replace reading the supplier's safety data sheet for the actual
# material in hand.
CHEMISTRY_MATERIALS: dict[str, dict] = {
    "oxalyl chloride": {
        "waste": "Quench residues carefully in a fume hood before disposal; collect as halogenated chemical waste, never to the drain.",
        "role": "Activates dimethyl sulfoxide for the Swern oxidation.",
        "hazard": "Reacts violently with water. Corrosive. Carbon monoxide and carbon dioxide are released when it activates DMSO.",
        "handling": "Fume hood with the sash low, dry glassware, inert atmosphere. Keep away from water and alcohols other than the substrate.",
        "incompatible_with": ["water", "dimethyl sulfoxide above -60 C", "alcohols", "amines"],
        "storage": "Cool, dry, tightly closed, under inert gas; away from moisture.",
        "alternatives": [],
    },
    "dimethyl sulfoxide": {
        "waste": "Collect as organic solvent waste. Oxidise dimethyl sulfide residues with oxone before disposal to control the odour.",
        "role": "Oxidant in activated-DMSO oxidations; also a common polar aprotic solvent.",
        "hazard": "Readily crosses skin and carries dissolved solutes through with it. The dimethyl sulfide by-product of oxidation has a strong unpleasant odour.",
        "handling": "Gloves checked for DMSO permeation, fume hood when it is being activated.",
        "incompatible_with": ["oxalyl chloride above -60 C", "strong oxidising agents"],
        "storage": "Room temperature, dry; it is hygroscopic and freezes near 19 C.",
        "alternatives": [],
    },
    "copper(II) sulfate pentahydrate": {
        "waste": "Collect copper-containing aqueous waste separately; it is toxic to aquatic life and must not go to the drain.",
        "role": "Copper source for CuAAC, reduced in situ to the active copper(I).",
        "hazard": "Harmful if swallowed; irritant. Toxic to aquatic life.",
        "handling": "Gloves and eye protection; collect copper-containing waste separately.",
        "incompatible_with": ["strong reducing agents in bulk"],
        "storage": "Room temperature, dry.",
        "alternatives": [],
    },
    "sodium ascorbate": {
        "role": "Reduces copper(II) to the catalytically active copper(I) in CuAAC.",
        "hazard": "Low hazard.",
        "handling": "Ordinary laboratory practice; prepare solutions fresh, as ascorbate oxidises in air.",
        "incompatible_with": ["strong oxidising agents"],
        "storage": "Cool, dry, protected from light.",
        "alternatives": [],
    },
    "copper(I) iodide": {
        "waste": "Collect copper-containing waste separately; it is toxic to aquatic life and must not go to the drain.",
        "role": "Copper co-catalyst in the Sonogashira coupling; forms the copper acetylide in situ.",
        "hazard": "Harmful if swallowed; irritant. Toxic to aquatic life.",
        "handling": "Gloves and eye protection; weigh in a fume hood. Collect copper waste separately.",
        "incompatible_with": ["strong oxidising agents"],
        "storage": "Dry, protected from light; it darkens on exposure.",
        "alternatives": [],
    },
    "tetrakis(triphenylphosphine)palladium(0)": {
        "waste": "Collect palladium residues for metal recovery rather than discarding them.",
        "role": "Palladium(0) catalyst for Suzuki-Miyaura and related cross-couplings.",
        "hazard": "Irritant. Air-sensitive.",
        "handling": "Weigh under inert atmosphere; the solid degrades in air and light.",
        "incompatible_with": ["oxygen", "strong oxidising agents"],
        "storage": "Freezer under inert gas, protected from light.",
        "alternatives": [],
    },
    "silica gel 60": {
        "waste": "Used silica carries whatever was loaded onto it: dispose of it as the waste class of the compounds it was used to purify.",
        "role": "Stationary phase for flash column chromatography and TLC.",
        "hazard": "Dust is a respiratory irritant.",
        "handling": "Pack columns in a fume hood; avoid raising dust.",
        "incompatible_with": ["strong bases", "hydrofluoric acid"],
        "storage": "Room temperature, dry.",
        "alternatives": [],
    },
    "sodium azide": {
        "waste": "Azide waste is collected separately and never acidified, never put down a drain with lead or copper pipework, and never mixed with halogenated solvent.",
        "role": "Source of azide for preparing organic azides used in CuAAC.",
        "hazard": "Acutely toxic. Releases hydrazoic acid on contact with acid. Forms shock-sensitive heavy-metal azides with lead and copper plumbing, and explosive diazidomethane with dichloromethane.",
        "handling": "Fume hood, gloves, eye protection. Never acidify. Never pour down a drain with lead or copper pipework. Never use dichloromethane as the solvent or for extraction.",
        "incompatible_with": ["strong acids", "dichloromethane", "lead", "copper metal",
                              "heavy metal salts"],
        "storage": "Cool, dry, away from acids and metals.",
        "alternatives": [],
    },
    "dichloromethane": {
        "role": "Reaction solvent for the Swern oxidation and a common extraction solvent.",
        "hazard": "Suspected carcinogen; central nervous system depressant; volatile. Forms explosive diazidomethane with azide salts.",
        "handling": "Fume hood, gloves rated for chlorinated solvents, eye protection. Never use it with an azide salt.",
        "incompatible_with": ["sodium azide", "strong bases", "alkali metals"],
        "storage": "Cool, well ventilated, away from heat and light.",
        "waste": "Collect as halogenated solvent waste, separately from other organic solvent.",
        "alternatives": [],
    },
    "triethylamine": {
        "role": "Non-nucleophilic base; completes the Swern oxidation and neutralises acid in couplings.",
        "hazard": "Flammable. Corrosive. Strong fishy odour; vapour harms the eyes and airway.",
        "handling": "Fume hood, gloves, eye protection; keep away from ignition sources.",
        "incompatible_with": ["strong acids", "strong oxidising agents"],
        "storage": "Cool, well ventilated, away from acids and ignition sources.",
        "waste": "Collect as flammable organic waste; neutralise acidic aqueous washes before disposal.",
        "alternatives": [],
    },
    "diethylamine": {
        "role": "Base and solvent in the Sonogashira coupling; deprotonates the terminal alkyne so the copper acetylide can form.",
        "hazard": "Highly flammable. Corrosive. Harmful by inhalation.",
        "handling": "Fume hood, gloves, eye protection; keep away from ignition sources.",
        "incompatible_with": ["strong acids", "strong oxidising agents"],
        "storage": "Cool, well ventilated, away from acids and ignition sources.",
        "waste": "Collect as flammable organic waste.",
        "alternatives": [],
    },
    "tetrahydrofuran": {
        "role": "Ether solvent for cross-coupling and organometallic chemistry.",
        "hazard": "Highly flammable. Forms explosive peroxides on storage, especially once opened or after the stabiliser is removed.",
        "handling": "Test for peroxides before distilling or concentrating. Never distil to dryness. Keep away from ignition sources.",
        "incompatible_with": ["strong oxidising agents", "alkali metals in air"],
        "storage": "Cool, dark, stabilised; date the bottle when opened and discard by the stated interval.",
        "waste": "Collect as flammable organic waste; peroxide-forming solvent, do not let containers age.",
        "alternatives": [],
    },
    "sodium carbonate": {
        "role": "Base that activates the organoboron reagent for transmetalation in Suzuki-Miyaura coupling.",
        "hazard": "Irritant to eyes and airway as a dust.",
        "handling": "Gloves and eye protection; avoid raising dust.",
        "incompatible_with": ["strong acids"],
        "storage": "Room temperature, dry.",
        "alternatives": [],
    },
    "hexanes": {
        "role": "Non-polar component of the eluent in normal-phase chromatography.",
        "hazard": "Highly flammable. Harmful; repeated exposure to n-hexane is associated with peripheral nerve damage.",
        "handling": "Fume hood, gloves, eye protection; keep away from ignition sources.",
        "incompatible_with": ["strong oxidising agents"],
        "storage": "Flammables cabinet, away from ignition sources.",
        "waste": "Collect as flammable organic waste.",
        "alternatives": [],
    },
    "ethyl acetate": {
        "role": "Polar component of the eluent in normal-phase chromatography; common extraction solvent.",
        "hazard": "Highly flammable. Irritating to eyes.",
        "handling": "Fume hood, gloves, eye protection; keep away from ignition sources.",
        "incompatible_with": ["strong oxidising agents", "strong bases"],
        "storage": "Flammables cabinet, away from ignition sources.",
        "waste": "Collect as flammable organic waste.",
        "alternatives": [],
    },
    # Substrate classes, not specific compounds. The hazards of the actual
    # material depend on the compound in hand, so these records say what is
    # true of the class and send the user to the safety data sheet rather than
    # implying the library knows their substrate.
    "boronic acid": {
        "role": "Organoboron coupling partner; transfers its organic group to palladium once a base activates it.",
        "hazard": "Depends on the individual compound. Many boronic acids are irritants; some are harmful if swallowed. Consult the safety data sheet for the specific one.",
        "handling": "Gloves and eye protection; read the data sheet for the compound in hand before use.",
        "incompatible_with": ["strong oxidising agents"],
        "storage": "Cool and dry; many are hygroscopic and slowly dehydrate to the boroxine.",
        "alternatives": [],
    },
    "aryl halide": {
        "role": "Electrophilic coupling partner; palladium adds oxidatively into its carbon-halogen bond.",
        "hazard": "Depends on the individual compound. Many aryl halides are irritants or harmful; some are lachrymators. Consult the safety data sheet for the specific one.",
        "handling": "Fume hood, gloves and eye protection; read the data sheet for the compound in hand.",
        "incompatible_with": ["strong oxidising agents", "strong bases with reactive substrates"],
        "storage": "As the data sheet for the compound directs; many are light-sensitive.",
        "waste": "Collect as halogenated organic waste.",
        "alternatives": [],
    },
    "terminal alkyne": {
        "role": "Nucleophilic coupling partner in Sonogashira coupling and the alkyne component in CuAAC.",
        "hazard": "Depends on the individual compound. Low molecular weight alkynes are flammable gases or volatile liquids. Consult the safety data sheet for the specific one.",
        "handling": "Fume hood, gloves and eye protection; keep volatile alkynes away from ignition sources.",
        "incompatible_with": ["strong oxidising agents", "copper and copper alloys in plumbing"],
        "storage": "As the data sheet for the compound directs.",
        "alternatives": [],
    },
    "organic azide": {
        "role": "Azide coupling partner in CuAAC; becomes N1 of the triazole.",
        "hazard": "Organic azides can be shock-, friction- and heat-sensitive, and the risk rises as the carbon-to-nitrogen ratio falls. Low molecular weight azides are the most dangerous. Consult the safety data sheet, and assess the specific compound before preparing or concentrating it.",
        "handling": "Prepare and handle behind a blast shield in a fume hood where the compound is low molecular weight. Do not concentrate to dryness, do not heat, and do not expose to shock or friction. Never use dichloromethane as the solvent or for extraction.",
        "incompatible_with": ["dichloromethane", "strong acids", "heavy metal salts", "strong oxidising agents"],
        "storage": "In solution where possible rather than neat; cool, dark, away from acids and metals.",
        "waste": "Azide waste is collected separately, never acidified and never sent to a drain with lead or copper pipework.",
        "alternatives": [],
    },
    "bis(triphenylphosphine)palladium(II) dichloride": {
        "role": "Palladium precatalyst for the Sonogashira coupling.",
        "hazard": "Irritant.",
        "handling": "Gloves and eye protection; weigh in a fume hood.",
        "incompatible_with": ["strong oxidising agents"],
        "storage": "Cool, dry, protected from light.",
        "waste": "Collect palladium residues for metal recovery rather than discarding them.",
        "alternatives": [],
    },
}


# Keywords that route a free-text request to these methods.
CHEMISTRY_CATEGORIES: dict[str, list[str]] = {
    # The shared category catches a general request; the two specific ones
    # carry the words that belong to one reaction and not the other, so
    # "couple an aryl bromide with a boronic acid" does not rank the alkyne
    # coupling first.
    "cross_coupling": ["cross coupling", "cross-coupling", "biaryl",
                       "couple aryl", "aryl halide", "palladium coupling",
                       "c-c coupling", "carbon carbon bond"],
    "suzuki_coupling": ["suzuki", "miyaura", "boronic acid", "boronic ester",
                        "boronate", "pinacol boronate", "organoboron",
                        "arylboronic"],
    "sonogashira_coupling": ["sonogashira", "terminal alkyne coupling",
                             "couple an alkyne", "alkynylation", "arylalkyne",
                             "internal alkyne from"],
    "click_chemistry": ["click chemistry", "click reaction", "cuaac", "azide alkyne",
                        "azide-alkyne", "triazole", "huisgen", "bioorthogonal",
                        "bioconjugation", "conjugate a dye", "label with azide"],
    "oxidation": ["oxidation", "oxidise", "oxidize", "alcohol to aldehyde",
                  "alcohol to ketone", "swern", "oxidising agent"],
    "purification": ["purify", "purification", "column chromatography",
                     "flash chromatography", "silica column", "separate the product",
                     "isolate the product"],
    "cycloaddition": ["cycloaddition", "triazole formation"],
    "carbon_carbon_bond": ["form a c-c bond", "carbon-carbon bond"],
    "carbon_heteroatom_bond": ["carbon-heteroatom bond", "c-n bond"],
    # Bare "conjugate" is a noun as often as a verb; it sent
    # "conjugate my aptamer to the particle" here instead of to the
    # nanoparticle coupling methods.
    "bioconjugation": ["bioconjugation", "label a protein", "label the protein",
                       "attach a dye", "attach a fluorophore", "payload attachment"],
    "alkyne": ["alkyne", "acetylene", "internal alkyne", "enyne"],
    "functional_group_interconversion": ["functional group interconversion",
                                         "convert the alcohol", "fgi"],
    "chromatography": ["chromatography", "tlc", "rf value"],
}


# Combinations refused outright rather than warned about, for the same reason
# as the guanidinium/hypochlorite block already in the library: the hazard is
# severe, immediate, and not something a warning line makes safe.
CHEMISTRY_HARD_BLOCKS: list[dict] = [
    {"pair": ["sodium azide", "dichloromethane"],
     "reason": ("Azide salts react with dichloromethane to form diazidomethane, "
                "which is explosive and has caused laboratory accidents. This "
                "combination is refused: use another solvent for any step that "
                "involves an azide salt, including extraction and clean-up.")},
    {"pair": ["sodium azide", "strong acids"],
     "reason": ("Acidifying an azide salt releases hydrazoic acid, which is "
                "volatile, acutely toxic and explosive. Azide waste is never "
                "acidified.")},
    {"pair": ["oxalyl chloride", "water"],
     "reason": ("Oxalyl chloride reacts violently with water, releasing carbon "
                "monoxide, carbon dioxide and hydrogen chloride. Glassware and "
                "solvent for a Swern oxidation must be dry.")},
]
