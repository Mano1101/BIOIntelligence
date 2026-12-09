"""Cell-culture assays, histological stains and nanomaterial synthesis.

Three areas the method library did not cover at all: nothing for cell culture,
nothing for staining, and nothing inorganic. They belong together here because
they are the steps around a conjugate rather than the conjugation itself --
make the particle, put it on cells, look at the tissue.

Same schema as the rest of the library, same rule: a method is only here if
its reference was checked against the publisher's record, and a condition is
only stated if a source states it. Steps are tagged `published` or
`general-practice` so the two never blur.
"""
from __future__ import annotations

__all__ = ["WETLAB_METHODS", "WETLAB_MATERIALS", "WETLAB_CATEGORIES"]


WETLAB_METHODS: dict[str, dict] = {

    # ---------------------------------------------------- cell culture
    "mtt_assay": {
        "name": "MTT assay (tetrazolium reduction for viability and cytotoxicity)",
        "categories": ["cell_culture", "viability", "cytotoxicity", "dye_assay"],
        "principle": (
            "Living cells reduce a soluble tetrazolium salt to an insoluble "
            "coloured formazan. The formazan is dissolved and read on a plate "
            "reader, so absorbance stands in for the number of metabolically "
            "active cells. The assay detects living but not dead cells, and "
            "the signal also depends on how active those cells are."),
        "starting_material": "Cells in a microtitre plate, treated and untreated",
        "product": "An absorbance per well, read against untreated controls",
        "reagents": ["MTT", "dimethyl sulfoxide", "cell culture medium",
                     "phosphate buffer"],
        "equipment": ["CO2 incubator", "microplate reader", "laminar flow cabinet",
                      "multichannel pipette"],
        "steps": [
            {"text": "Seed cells into a microtitre plate and let them attach, then apply the treatment across the dose range.",
             "source": "general-practice"},
            {"text": "Add MTT to the wells and return the plate to the incubator so living cells can reduce it.",
             "source": "published"},
            {"text": "Remove the MTT-containing medium before solubilising; leaving it changes the shape of the absorbance spectrum.",
             "source": "published"},
            {"text": "Dissolve the formazan and read absorbance on a plate reader.",
             "source": "published"},
            {"text": "Express each treated well against the untreated controls on the same plate, never against another plate.",
             "source": "general-practice"},
        ],
        "conditions": (
            "The source reports a quantitative colorimetric assay for "
            "mammalian cell survival and proliferation that detects living but "
            "not dead cells, read on a multiwell scanning spectrophotometer, "
            "with no washing steps and a high degree of precision. Later work "
            "on the same assay reports that removing the MTT-containing medium "
            "and using pure propanol or ethanol to solubilise the formazan "
            "improves sensitivity and reliability, that a higher MTT "
            "concentration helps, and that the pH of the extraction buffer is "
            "of the utmost importance because above pH 5 it gives false "
            "signals. A further source reports that medium reacts with MTT "
            "formazan dissolved in DMSO and changes the shape of the "
            "absorbance spectrum. Incubation time, MTT concentration and cell "
            "density are cell-line specific and are established for the line "
            "in hand rather than assumed."),
        "controls": [
            "Untreated cells on the same plate, which define 100% viability",
            "Medium with MTT and no cells, as the blank",
            "A positive cytotoxic control of known effect",
            "For a coloured or light-scattering test article, the article with MTT but no cells, to measure its own contribution to the absorbance",
        ],
        "validation": (
            "A dose-response curve rather than a single dose; the blank-"
            "corrected absorbance of untreated wells consistent across the "
            "plate; agreement with a second assay that measures a different "
            "thing, such as membrane integrity rather than metabolism."),
        "cost": "low",
        "purity": "not applicable",
        "time_hours": 28.0,
        "limitations": (
            "The assay measures tetrazolium reduction, not cell number. "
            "Conditions can change metabolic activity, and so the reduction, "
            "without changing viability at all, and reduction has been shown "
            "to occur spontaneously in lipidic cellular structures without "
            "enzyme catalysis. A compound that slows metabolism therefore "
            "reads as cell death. Coloured, absorbing or light-scattering test "
            "articles -- nanoparticles in particular -- interfere directly, "
            "which is why the article-plus-MTT-without-cells control is listed "
            "above and not optional. The formazan is insoluble, so incomplete "
            "solubilisation is a common source of scatter between wells."),
        "reference": {
            "authors": "Mosmann T",
            "title": "Rapid colorimetric assay for cellular growth and survival: application to proliferation and cytotoxicity assays",
            "journal": "Journal of Immunological Methods",
            "year": 1983, "volume": "65", "pages": "55–63",
            "doi": "10.1016/0022-1759(83)90303-4", "pmid": "6606682",
        },
        "further_reading": [
            {"authors": "Denizot F, Lang R",
             "title": "Rapid colorimetric assay for cell growth and survival. Modifications to the tetrazolium dye procedure giving improved sensitivity and reliability",
             "journal": "Journal of Immunological Methods", "year": 1986,
             "volume": "89", "pages": "271–277",
             "doi": "10.1016/0022-1759(86)90368-6"},
            {"authors": "Hansen MB, Nielsen SE, Berg K",
             "title": "Re-examination and further development of a precise and rapid dye method for measuring cell growth/cell kill",
             "journal": "Journal of Immunological Methods", "year": 1989,
             "volume": "119", "pages": "203–210",
             "doi": "10.1016/0022-1759(89)90397-9"},
            {"authors": "Twentyman PR, Luscombe M",
             "title": "A study of some variables in a tetrazolium dye (MTT) based assay for cell growth and chemosensitivity",
             "journal": "British Journal of Cancer", "year": 1987,
             "volume": "56", "pages": "279–285", "doi": "10.1038/bjc.1987.190"},
        ],
    },

    # ---------------------------------------------------- inorganic
    "citrate_gold_synthesis": {
        "name": "Citrate reduction of gold (Turkevich–Frens), with size control",
        "categories": ["nanoparticle_synthesis", "inorganic_synthesis",
                       "gold_nanoparticle", "colloid"],
        "principle": (
            "Citrate reduces tetrachloroauric acid in boiling water and then "
            "caps the particles that form, holding them apart by charge. "
            "Nucleation and growth are separate processes: how much gold there "
            "is, how many nuclei form and how growth proceeds together set the "
            "mean size and the width of the size distribution. Changing the "
            "citrate-to-gold ratio changes how many nuclei form, and so "
            "changes the final size."),
        "starting_material": "Tetrachloroauric acid in water",
        "product": "A monodisperse citrate-capped gold colloid of a chosen size",
        "reagents": ["tetrachloroauric acid", "trisodium citrate", "ultrapure water"],
        "equipment": ["scrupulously clean glassware", "heating mantle or hotplate with stirring",
                      "reflux condenser", "UV-visible spectrophotometer",
                      "dynamic light scattering instrument"],
        "steps": [
            {"text": "Clean all glassware thoroughly; the sources take due precautions over the cleanliness of the water and reagents, and contamination seeds uncontrolled nucleation.",
             "source": "published"},
            {"text": "Bring the tetrachloroauric acid solution to the boil with stirring.",
             "source": "published"},
            {"text": "Add the citrate solution in one portion; the ratio of citrate to gold is what sets the number of nuclei and so the final size.",
             "source": "published"},
            {"text": "Keep boiling until the colour change is complete, then cool with stirring.",
             "source": "published"},
            {"text": "Record a UV-visible spectrum and measure the size distribution before using the colloid.",
             "source": "general-practice"},
        ],
        "conditions": (
            "Turkevich, Stevenson and Hillier studied nucleation and growth in "
            "gold colloids by electron microscopy and report that the average "
            "size, the deviation from it and the character of the size "
            "distribution are determined by the amount of gold, the nucleation "
            "process and the law of growth; they note that due precautions "
            "were taken over the cleanliness of the distilled water and "
            "reagents. Frens showed that controlling nucleation regulates the "
            "particle size, giving monodisperse suspensions of the same "
            "composition across a range of sizes. The citrate-to-gold ratio is "
            "the handle: take the exact ratio for a target size from the "
            "source rather than interpolating."),
        "controls": [
            "A UV-visible spectrum of every batch: the plasmon band position reports the size and its width reports the spread",
            "A blank run of the solvent and glassware with no gold, to show the water and glassware are clean",
            "Size by dynamic light scattering, and by electron microscopy where the number matters",
        ],
        "validation": (
            "Plasmon band position and width against the expected values for "
            "the target size; hydrodynamic diameter and polydispersity by "
            "light scattering; zeta potential, which should be strongly "
            "negative for a citrate-capped colloid; stability on standing."),
        "cost": "low",
        "purity": "good",
        "time_hours": 4.0,
        "limitations": (
            "Everything about this preparation is sensitive to cleanliness: "
            "trace contamination nucleates particles of its own and widens the "
            "distribution, which is why the original work makes a point of it. "
            "Citrate capping is weak, so the colloid aggregates when salt is "
            "added quickly, and irreversibly once it has. The size achievable "
            "by this route has a practical upper bound beyond which the "
            "particles stop being spherical and the distribution broadens. A "
            "plasmon band alone does not establish monodispersity; it should "
            "be read alongside a sizing measurement."),
        "reference": {
            "authors": "Turkevich J, Stevenson PC, Hillier J",
            "title": "A study of the nucleation and growth processes in the synthesis of colloidal gold",
            "journal": "Discussions of the Faraday Society",
            "year": 1951, "volume": "11", "pages": "55–75",
            "doi": "10.1039/DF9511100055",
        },
        "further_reading": [
            {"authors": "Frens G",
             "title": "Controlled nucleation for the regulation of the particle size in monodisperse gold suspensions",
             "journal": "Nature Physical Science", "year": 1973,
             "volume": "241", "pages": "20–22", "doi": "10.1038/physci241020a0"},
        ],
    },

    "hummers_graphene_oxide": {
        "name": "Hummers' method (graphite to graphite oxide)",
        "categories": ["nanoparticle_synthesis", "inorganic_synthesis",
                       "carbon_material", "oxidation"],
        "principle": (
            "Potassium permanganate in concentrated sulfuric acid oxidises "
            "graphite, forcing oxygen-containing groups -- hydroxyl, epoxide, "
            "carbonyl and carboxyl -- onto and between the sheets. Those "
            "groups push the layers apart and make the material "
            "water-dispersible and, importantly for conjugation, chemically "
            "addressable: a carbon surface that had nothing to couple to "
            "acquires carboxyl groups."),
        "starting_material": "Graphite powder",
        "product": "Graphite oxide, exfoliated to graphene oxide",
        "reagents": ["graphite", "sulfuric acid", "sodium nitrate",
                     "potassium permanganate", "hydrogen peroxide", "ultrapure water"],
        "equipment": ["ice bath", "fume hood", "overhead stirrer",
                      "centrifuge", "sonicator", "dialysis tubing or filtration setup"],
        "steps": [
            {"text": "Combine graphite and sodium nitrate in concentrated sulfuric acid in an ice bath.",
             "source": "published"},
            {"text": "Add potassium permanganate slowly, keeping the mixture cold; this is the step that runs away if rushed.",
             "source": "published"},
            {"text": "Allow the oxidation to proceed, then dilute with water, controlling the exotherm.",
             "source": "published"},
            {"text": "Add hydrogen peroxide to consume the residual permanganate.",
             "source": "published"},
            {"text": "Wash and purify to remove unreacted oxidant, acid and salts, before exfoliating.",
             "source": "published"},
            {"text": "Exfoliate the graphite oxide to graphene oxide, by sonication, as the final step.",
             "source": "published"},
            {"text": "Characterise: surface charge, sheet size and the oxygen content that determines how many coupling sites there are.",
             "source": "general-practice"},
        ],
        "conditions": (
            "The source presents the method as a rapid and relatively safe "
            "alternative to the earlier chlorate routes, which it describes as "
            "time-consuming and hazardous, preparing graphitic oxide from "
            "graphite in what is essentially an anhydrous mixture of sulfuric "
            "acid, sodium nitrate and potassium permanganate. Later reviews "
            "report it is still widely used for its short reaction time and "
            "reproducibility, and that the preferred order is to oxidise "
            "without exfoliating, purify to remove unreacted oxidant, acid and "
            "salts, and exfoliate last. Temperatures, times and the "
            "permanganate-to-graphite ratio govern how far oxidation goes and "
            "are taken from a published procedure for the graphite in hand."),
        "controls": [
            "A sample of the starting graphite, carried through characterisation alongside the product",
            "A test for residual permanganate before the product is used",
        ],
        "validation": (
            "Dispersibility in water, which untreated graphite does not have; "
            "the negative surface charge the oxidised sheets acquire; sheet "
            "size and thickness; and the oxygen content, since that is what "
            "sets how many carboxyl groups are available for coupling."),
        "cost": "low",
        "purity": "requires extensive washing",
        "time_hours": 48.0,
        "limitations": (
            "The permanganate addition is strongly exothermic and the step "
            "that most often goes wrong; concentrated sulfuric acid and "
            "permanganate together are a serious hazard whatever the scale. "
            "Graphite oxide is a compound of carbon, oxygen and hydrogen in "
            "variable ratios, not a defined molecule: two batches are not "
            "interchangeable, and the carboxyl density that matters for "
            "conjugation varies with them. It decomposes partially on heating "
            "at 60–80 °C, so it is not dried hot. The classical method leaves "
            "manganese and nitrate residues that need thorough removal, and "
            "the sheets are reactive in water and acquire a small negative "
            "charge, which affects every later colloidal step."),
        "reference": {
            "authors": "Hummers WS Jr, Offeman RE",
            "title": "Preparation of graphitic oxide",
            "journal": "Journal of the American Chemical Society",
            "year": 1958, "volume": "80", "pages": "1339",
            "doi": "10.1021/ja01539a017",
        },
    },

    "stober_silica": {
        "name": "Stöber process (monodisperse silica spheres)",
        "categories": ["nanoparticle_synthesis", "inorganic_synthesis", "colloid"],
        "principle": (
            "An alkyl silicate is hydrolysed in alcohol with water and "
            "ammonia, and the silicic acid formed condenses into spherical "
            "silica particles. It is a sol-gel process: nucleation and growth "
            "are controlled by the reagent concentrations, which is what makes "
            "the size uniform and tunable."),
        "starting_material": "Tetraethyl orthosilicate in alcohol",
        "product": "Monodisperse spherical silica particles of a chosen size",
        "reagents": ["tetraethyl orthosilicate", "ethanol", "ammonia solution",
                     "ultrapure water"],
        "equipment": ["magnetic stirrer", "sealed reaction vessel", "centrifuge",
                      "dynamic light scattering instrument", "fume hood"],
        "steps": [
            {"text": "Mix alcohol, water and ammonia in a sealed vessel and bring to the reaction temperature.",
             "source": "published"},
            {"text": "Add the alkyl silicate with stirring; hydrolysis begins at once.",
             "source": "published"},
            {"text": "Let the silicic acid condense until growth is complete; the mixture turns turbid as particles form.",
             "source": "published"},
            {"text": "Collect by centrifugation and wash out ammonia and unreacted silicate with alcohol, then water.",
             "source": "general-practice"},
            {"text": "Measure the size distribution before use.", "source": "general-practice"},
        ],
        "conditions": (
            "The source describes a system of reactions that permits the "
            "controlled growth of spherical silica particles of uniform size "
            "by hydrolysis of alkyl silicates followed by condensation of "
            "silicic acid in alcoholic solutions. Size is set by the "
            "concentrations of water, ammonia and silicate and by the alcohol "
            "used; take the combination for a target size from a published "
            "procedure rather than interpolating. The reaction is sealed "
            "because ammonia and alcohol both evaporate, and losing either "
            "shifts the size."),
        "controls": [
            "Size and polydispersity measured on every batch, not assumed from the recipe",
            "A blank with the silicate omitted, to confirm the turbidity is silica",
        ],
        "validation": (
            "Hydrodynamic diameter and polydispersity by light scattering; "
            "electron microscopy where the number matters, since light "
            "scattering reports a hydrodynamic size and not a diameter; the "
            "monodispersity that makes these particles useful as a colloid "
            "model is the thing to check."),
        "cost": "low",
        "purity": "good",
        "time_hours": 8.0,
        "limitations": (
            "The product is bare silica: it carries silanol groups and needs "
            "silanisation before anything can be coupled to it, so it is a "
            "starting point for a conjugate rather than one. Size is sensitive "
            "to water and ammonia concentration, to temperature and to "
            "stirring, so a recipe transferred between laboratories often "
            "gives a different size. Particles below roughly 20 nm are "
            "difficult by this route and the distribution broadens there. "
            "Tetraethyl orthosilicate hydrolyses on storage, and an old bottle "
            "gives poor results."),
        "reference": {
            "authors": "Stöber W, Fink A, Bohn E",
            "title": "Controlled growth of monodisperse silica spheres in the micron size range",
            "journal": "Journal of Colloid and Interface Science",
            "year": 1968, "volume": "26", "pages": "62–69",
            "doi": "10.1016/0021-9797(68)90272-5",
        },
    },

    # ---------------------------------------------------- staining
    "luxol_fast_blue": {
        "name": "Klüver–Barrera stain (luxol fast blue with cresyl violet)",
        "categories": ["staining", "histology", "dye_assay", "neuroscience"],
        "principle": (
            "Luxol fast blue is a copper phthalocyanine dye, soluble in "
            "alcohol, that is attracted to the bases in the lipoproteins of "
            "the myelin sheath. Cresyl violet counterstains the cell bodies, "
            "so one section shows both fibres and cells. The result is set by "
            "differentiation: the section is overstained and then selectively "
            "destained until grey matter clears and white matter stands out."),
        "starting_material": "Formalin-fixed, paraffin-embedded nervous tissue sections",
        "product": "Sections with myelin and neuronal cell bodies distinguishable in one field",
        "reagents": ["luxol fast blue", "cresyl violet acetate", "lithium carbonate",
                     "ethanol", "xylene", "acetic acid"],
        "equipment": ["56 °C oven", "microtome", "staining racks and dishes",
                      "light microscope"],
        "steps": [
            {"text": "Deparaffinise the sections and hydrate to 95% alcohol.",
             "source": "published"},
            {"text": "Leave in luxol fast blue solution in a 56 °C oven overnight.",
             "source": "published"},
            {"text": "Rinse off excess stain with 95% alcohol, then rinse in distilled water.",
             "source": "published"},
            {"text": "Differentiate each slide individually in lithium carbonate solution for about 30 seconds.",
             "source": "published"},
            {"text": "Continue differentiating in 70% alcohol until the grey matter is clear and the white matter sharply defined, checking under the microscope and repeating if needed.",
             "source": "published"},
            {"text": "Counterstain in cresyl violet acetate working solution, then dehydrate through alcohol and xylene and mount.",
             "source": "published"},
        ],
        "conditions": (
            "Published protocols for the method use neutral buffered formalin "
            "fixation and paraffin sections of 15–20 µm, overnight staining at "
            "56 °C, differentiation in 0.05% lithium carbonate for about 30 "
            "seconds followed by 70% alcohol, and a cresyl violet counterstain "
            "of around 6 minutes. Differentiation is the step that decides the "
            "result and is judged under the microscope, not by the clock: it "
            "is repeated until grey and white matter separate. Myelinated "
            "fibres come up blue, neuropil pink and nerve cells purple."),
        "controls": [
            "A section of tissue with known normal myelination, stained in the same run",
            "Where demyelination is being scored, a section from a known affected case in the same run",
            "All sections for one comparison differentiated in the same session by the same person",
        ],
        "validation": (
            "Grey and white matter clearly separated in the control section; "
            "cell bodies visible as well as fibres; where loss is being "
            "quantified, scoring done blind to the group, because "
            "differentiation is a judgement."),
        "cost": "low",
        "purity": "not applicable",
        "time_hours": 20.0,
        "limitations": (
            "The method detects demyelination in the central nervous system "
            "but cannot discern myelination in the peripheral nervous system. "
            "Differentiation is subjective and operator-dependent, so "
            "intensity is not comparable between runs and quantification "
            "requires sections stained together and scored blind. The dye "
            "binds lipoprotein rather than any one molecule, so it reports "
            "myelin as a structure, not myelin basic protein or any specific "
            "component; immunostaining is needed for that."),
        "reference": {
            "authors": "Klüver H, Barrera E",
            "title": "A method for the combined staining of cells and fibers in the nervous system",
            "journal": "Journal of Neuropathology and Experimental Neurology",
            "year": 1953, "volume": "12", "pages": "400–403",
            "doi": "10.1097/00005072-195312040-00008",
        },
    },
}


WETLAB_MATERIALS: dict[str, dict] = {
    "MTT": {
        "role": "Tetrazolium salt reduced by living cells to an insoluble coloured formazan.",
        "hazard": "Harmful if swallowed. Suspected mutagen; handle as a potential hazard.",
        "handling": "Gloves and eye protection; weigh in a fume hood or safety cabinet. Protect solutions from light.",
        "incompatible_with": ["strong reducing agents", "light on prolonged storage"],
        "storage": "Refrigerated or frozen, protected from light; solutions filtered and used fresh.",
        "waste": "Collect as chemical waste together with the cell culture waste it is mixed with.",
        "alternatives": [],
    },
    "cell culture medium": {
        "role": "Supports the cells through the assay.",
        "hazard": "Low hazard as supplied; once used it is biological waste.",
        "handling": "Aseptic technique in a laminar flow cabinet.",
        "incompatible_with": [],
        "storage": "Refrigerated; warm to 37 °C before use.",
        "waste": "Decontaminate used medium before disposal, as local rules require.",
        "alternatives": [],
    },
    "tetrachloroauric acid": {
        "role": "Soluble gold(III) source, reduced to gold(0) by citrate.",
        "hazard": "Corrosive; causes burns. Harmful if swallowed. Hygroscopic.",
        "handling": "Fume hood, gloves and eye protection. Weigh quickly; it takes up water.",
        "incompatible_with": ["reducing agents outside the reaction", "organic matter", "bases"],
        "storage": "Tightly closed, dark, dry; refrigerated.",
        "waste": "Collect gold-containing waste for recovery; do not pour down the drain.",
        "alternatives": [],
    },
    "trisodium citrate": {
        "role": "Reduces gold(III) and then caps the particles formed, stabilising them by charge.",
        "hazard": "Low hazard.",
        "handling": "Ordinary laboratory practice; prepare solutions in ultrapure water.",
        "incompatible_with": ["strong oxidising agents"],
        "storage": "Room temperature, dry.",
        "alternatives": [],
    },
    "ultrapure water": {
        "role": "Reaction solvent. Cleanliness governs the outcome of a colloid synthesis.",
        "hazard": "None.",
        "handling": "Use freshly drawn; store in glassware cleaned for the purpose.",
        "incompatible_with": [],
        "storage": "Draw fresh rather than storing.",
        "alternatives": [],
    },
    "graphite": {
        "role": "Starting carbon material oxidised to graphite oxide.",
        "hazard": "Dust is a respiratory irritant; combustible as a fine powder.",
        "handling": "Avoid raising dust; gloves and eye protection.",
        "incompatible_with": ["strong oxidising agents outside the reaction"],
        "storage": "Room temperature, dry.",
        "alternatives": [],
    },
    "sulfuric acid": {
        "role": "Reaction medium for the oxidation; concentrated and essentially anhydrous.",
        "hazard": "Severely corrosive; causes severe burns. Reacts violently with water, releasing a great deal of heat.",
        "handling": "Fume hood, acid-resistant gloves, face shield and apron. Always add acid to water, never water to acid. Dilution of the reaction mixture is done cold and slowly.",
        "incompatible_with": ["water added quickly", "bases", "organic matter",
                              "potassium permanganate except under controlled addition",
                              "chlorates"],
        "storage": "Acid cabinet, away from bases and organics.",
        "waste": "Neutralise carefully as acid waste; never pour down the drain.",
        "alternatives": [],
    },
    "sodium nitrate": {
        "role": "Component of the oxidising mixture in Hummers' method.",
        "hazard": "Oxidiser; intensifies fire. Harmful if swallowed.",
        "handling": "Keep away from combustibles; gloves and eye protection.",
        "incompatible_with": ["organic matter", "reducing agents", "combustibles"],
        "storage": "Cool, dry, away from combustibles and acids.",
        "alternatives": [],
    },
    "potassium permanganate": {
        "role": "Oxidant that introduces the oxygen-containing groups onto the graphite sheets.",
        "hazard": "Strong oxidiser; intensifies fire and can cause it. Corrosive. With concentrated sulfuric acid it forms manganese heptoxide, which is explosive.",
        "handling": "Add slowly and in portions to the cold mixture, never in bulk. Fume hood, face shield, acid-resistant gloves. Keep the temperature down throughout.",
        "incompatible_with": ["concentrated sulfuric acid in bulk", "organic matter",
                              "glycerol", "reducing agents", "combustibles"],
        "storage": "Cool, dry, away from acids and all combustibles.",
        "waste": "Reduce residual permanganate before disposal; collect manganese waste separately.",
        "alternatives": [],
    },
    "hydrogen peroxide": {
        "role": "Consumes residual permanganate at the end of the oxidation.",
        "hazard": "Oxidiser; corrosive at high concentration. Decomposes, building pressure in a closed container.",
        "handling": "Gloves and eye protection; add slowly, as the quench is exothermic and gas-evolving. Never cap a container of it tightly.",
        "incompatible_with": ["organic matter", "metals", "reducing agents"],
        "storage": "Cool, dark, vented cap.",
        "alternatives": [],
    },
    "tetraethyl orthosilicate": {
        "role": "Alkyl silicate hydrolysed to silicic acid, which condenses into silica.",
        "hazard": "Flammable. Harmful if inhaled; damages the eyes.",
        "handling": "Fume hood, gloves and eye protection; keep away from ignition sources and from moisture.",
        "incompatible_with": ["water on storage", "strong oxidising agents", "strong bases"],
        "storage": "Cool, dry, tightly closed; it hydrolyses on storage and an old bottle gives poor results.",
        "waste": "Collect as flammable organic waste.",
        "alternatives": [],
    },
    "ammonia solution": {
        "role": "Base catalyst for the hydrolysis and condensation in the Stöber process.",
        "hazard": "Corrosive; the vapour severely irritates the eyes and airway.",
        "handling": "Fume hood always; gloves and eye protection. Open cold, as pressure builds in a warm bottle.",
        "incompatible_with": ["acids", "hypochlorite", "halogens"],
        "storage": "Cool, ventilated, tightly closed, away from acids.",
        "alternatives": [],
    },
    "luxol fast blue": {
        "role": "Copper phthalocyanine dye, alcohol-soluble, attracted to the bases in myelin lipoproteins.",
        "hazard": "Irritant. Solutions are alcoholic and so flammable.",
        "handling": "Gloves and eye protection; keep alcoholic solutions away from ignition sources.",
        "incompatible_with": ["strong oxidising agents"],
        "storage": "Room temperature, tightly closed, away from ignition sources.",
        "waste": "Collect as flammable, dye-containing chemical waste.",
        "alternatives": [],
    },
    "cresyl violet acetate": {
        "role": "Counterstain for neuronal cell bodies, used after the myelin stain.",
        "hazard": "Irritant.",
        "handling": "Gloves and eye protection.",
        "incompatible_with": ["strong oxidising agents"],
        "storage": "Room temperature, protected from light.",
        "alternatives": [],
    },
    "lithium carbonate": {
        "role": "Differentiating solution: selectively removes luxol fast blue from grey matter.",
        "hazard": "Harmful if swallowed; irritant.",
        "handling": "Gloves and eye protection.",
        "incompatible_with": ["strong acids"],
        "storage": "Room temperature, dry.",
        "alternatives": [],
    },
    "ethanol": {
        "role": "Dehydrating and rinsing agent through the staining series; also the solvent for alcohol-soluble dyes.",
        "hazard": "Highly flammable.",
        "handling": "Keep away from ignition sources; gloves and eye protection.",
        "incompatible_with": ["strong oxidising agents"],
        "storage": "Flammables cabinet.",
        "waste": "Collect as flammable organic waste.",
        "alternatives": [],
    },
    "xylene": {
        "role": "Clearing agent before mounting, and for deparaffinising sections.",
        "hazard": "Flammable. Harmful by inhalation and skin contact; a central nervous system depressant.",
        "handling": "Fume hood always; gloves rated for aromatic solvents; keep away from ignition sources.",
        "incompatible_with": ["strong oxidising agents"],
        "storage": "Flammables cabinet, away from ignition sources.",
        "waste": "Collect as halogen-free flammable solvent waste; never to the drain.",
        "alternatives": [],
    },
    "acetic acid": {
        "role": "Acidifies the cresyl violet working solution.",
        "hazard": "Corrosive; causes burns. Flammable when concentrated. Pungent vapour.",
        "handling": "Fume hood when concentrated; gloves and eye protection. Add acid to water, never the reverse.",
        "incompatible_with": ["bases", "strong oxidising agents", "sodium azide"],
        "storage": "Cool, ventilated, away from bases and ignition sources.",
        "alternatives": [],
    },
}


WETLAB_CATEGORIES: dict[str, list[str]] = {
    "cell_culture": ["cell culture", "cultured cells", "cell line", "in vitro",
                     "seed cells", "treat cells", "incubate cells", "passage"],
    "viability": ["viability", "cell viability", "how many cells survived",
                  "proliferation", "live cells", "cell survival", "growth assay"],
    "cytotoxicity": ["cytotoxic", "cytotoxicity", "toxicity", "kill the cells",
                     "ic50", "dose response", "is it toxic", "cell death",
                     "nanoparticle toxicity", "toxic to cells", "toxic to the cells",
                     "harm the cells", "safe for cells", "biocompatib"],
    "dye_assay": ["dye", "colorimetric", "absorbance assay", "stain the cells",
                  "colour change"],
    "staining": ["stain", "staining", "histological stain", "histology stain",
                 "counterstain", "section staining", "luxol", "cresyl violet",
                 "myelin stain"],
    "histology": ["histology", "histological", "tissue section", "paraffin section",
                  "microtome", "fixed tissue", "demyelination"],
    "neuroscience": ["myelin", "white matter", "grey matter", "gray matter",
                     "neuron", "brain section", "nervous system"],
    "carbon_material": ["graphene", "graphite oxide", "hummers", "graphite",
                        "carbon nanotube", "carbon dot", "oxidise the carbon",
                        "oxidize the carbon", "oxidise graphite", "oxidize graphite",
                        "carboxyl group", "carboxyl on", "surface groups on carbon",
                        "functionalise carbon", "functionalize carbon"],
    "nanoparticle_synthesis": ["synthesise nanoparticles", "synthesize nanoparticles",
                               "make nanoparticles", "prepare nanoparticles",
                               "nanoparticle synthesis", "colloid synthesis",
                               "citrate reduction", "turkevich", "seed growth",
                               "stober", "stöber", "silica sphere",
                               "silica particle", "silica nanoparticle",
                               "synthesise silica", "synthesize silica",
                               "make silica", "prepare silica",
                               "synthesise gold", "synthesize gold",
                               "make gold nanoparticle",
                               "make graphene oxide", "prepare graphene oxide"],
    "inorganic_synthesis": ["inorganic synthesis", "metal salt", "reduction of a metal",
                            "colloidal", "sol"],
    "colloid": ["colloid", "colloidal", "suspension stability", "monodisperse"],
}
