"""Staining methods, and a catalogue of the stains that have no protocol yet.

Asking about staining should not return one stain. It cannot return a full
protocol for every stain either -- there are hundreds, and each one only
enters this library once its primary reference has been checked. So staining
is covered at two levels.

STAINING_METHODS holds full working methods: principle, reagents, steps,
conditions, controls, validation and limitations, each with a verified
reference, exactly like the rest of the library.

STAIN_CATALOGUE holds the rest: what the stain targets, what colour the result
is, and which primary source it comes from where that is known. Entries with
no protocol say so. A catalogue entry is enough to answer "what should I use
to show iron?" or "what colour is amyloid in Congo red?", which is most of
what a stain lookup is for -- and it is honest about the difference between
knowing what a stain does and having a checked recipe for it.
"""
from __future__ import annotations

__all__ = ["STAINING_METHODS", "STAINING_MATERIALS", "STAINING_CATEGORIES",
           "STAIN_CATALOGUE", "find_stain", "stains_for"]


STAINING_METHODS: dict[str, dict] = {

    "haematoxylin_eosin": {
        "name": "Haematoxylin and eosin (H&E)",
        "categories": ["staining", "histology", "dye_assay", "general_stain"],
        "principle": (
            "Two dyes applied in sequence. Haematoxylin is deep blue-purple "
            "and stains nucleic acids by a reaction that is complex and still "
            "incompletely understood; eosin is pink and stains proteins "
            "non-specifically. Together they separate nucleus from cytoplasm "
            "across almost any tissue, which is why one stain serves as the "
            "general survey of a section."),
        "starting_material": "Fixed tissue sections or cell preparations",
        "product": "Sections showing nuclear and cytoplasmic morphology",
        "reagents": ["haematoxylin", "eosin", "ethanol", "xylene",
                     "bluing solution"],
        "equipment": ["staining racks and dishes", "light microscope", "fume hood"],
        "steps": [
            {"text": "Deparaffinise and rehydrate the sections through xylene and graded alcohols.",
             "source": "published"},
            {"text": "Stain in haematoxylin, then rinse.", "source": "published"},
            {"text": "Differentiate and blue the haematoxylin.", "source": "published"},
            {"text": "Counterstain in eosin.", "source": "published"},
            {"text": "Dehydrate, clear and mount.", "source": "published"},
        ],
        "conditions": (
            "The source describes H&E staining of tissue and cell sections and "
            "notes the stain has been in use for at least a century, remaining "
            "essential for recognising tissue types and the morphological "
            "changes that underlie contemporary cancer diagnosis. Nuclei show "
            "cell-type and cancer-type specific patterns of heterochromatin "
            "condensation that are diagnostically important; nucleoli take up "
            "eosin. Exact times depend on the haematoxylin formulation and how "
            "recently it was made, and are set against a control section "
            "rather than taken from a table."),
        "controls": [
            "A section of known normal tissue stained in the same run",
            "A section from the same block stained previously, when batch-to-batch comparison matters",
        ],
        "validation": (
            "Nuclei crisply blue with visible chromatin detail rather than a "
            "uniform blot; cytoplasm pink and distinguishable from nucleus; no "
            "haematoxylin precipitate on the section."),
        "cost": "low",
        "purity": "not applicable",
        "time_hours": 1.0,
        "limitations": (
            "Haematoxylin staining is incompatible with immunofluorescence, so "
            "a section intended for fluorescent work is not counterstained "
            "this way; haematoxylin without eosin is, however, a useful "
            "counterstain for immunohistochemistry and hybridisation methods "
            "that use colorimetric substrates. Eosin stains proteins "
            "non-specifically, so it reports where protein is, not which "
            "protein. H&E shows morphology and nothing molecular: identifying "
            "a cell type or a specific component needs a special stain or "
            "immunostaining. Overstaining and poor differentiation are the "
            "usual faults and are judged by eye, so intensity is not "
            "quantitative between runs."),
        "reference": {
            "authors": "Fischer AH, Jacobson KA, Rose J, Zeller R",
            "title": "Hematoxylin and eosin staining of tissue and cell sections",
            "journal": "Cold Spring Harbor Protocols",
            "year": 2008, "volume": "2008", "pages": "pdb.prot4986",
            "doi": "10.1101/pdb.prot4986",
        },
    },

    "congo_red": {
        "name": "Congo red for amyloid (Puchtler, Sweat and Levine)",
        "categories": ["staining", "histology", "dye_assay", "amyloid"],
        "principle": (
            "Congo red binds amyloid and, aligned along its fibrils, becomes "
            "dichroic: between crossed polarisers the deposit shows green "
            "birefringence. It is that optical behaviour, not the colour in "
            "ordinary light, that identifies amyloid, because other structures "
            "take up the dye without becoming dichroic."),
        "starting_material": "Fixed tissue sections suspected of amyloid deposition",
        "product": "Sections in which amyloid is red in brightfield and green under crossed polarisers",
        "reagents": ["Congo red", "sodium chloride", "sodium hydroxide", "ethanol",
                     "Mayer's haemalum", "xylene"],
        "equipment": ["staining racks and dishes", "polarising light microscope",
                      "fume hood"],
        "steps": [
            {"text": "Counterstain nuclei with haemalum and rinse well in distilled water.",
             "source": "published"},
            {"text": "Place in working alkaline alcohol for 20 minutes; the working solutions are made with sodium hydroxide and used within 15 minutes.",
             "source": "published"},
            {"text": "Place in working Congo red for 20 minutes.", "source": "published"},
            {"text": "Dehydrate rapidly with absolute ethanol.", "source": "published"},
            {"text": "Clear with xylene and mount with a resinous medium.",
             "source": "published"},
            {"text": "Examine in brightfield and then between crossed polarisers.",
             "source": "published"},
        ],
        "conditions": (
            "The published method uses stock solutions of 80% ethanol "
            "saturated with sodium chloride, and with Congo red and sodium "
            "chloride, the latter left to stand 24 hours. Working solutions "
            "are made by adding 1% sodium hydroxide immediately before use and "
            "must be used within 15 minutes. Each bath runs 20 minutes. "
            "Dehydration is rapid, because the dye washes out of the section "
            "in alcohol. Amyloid comes up deep pink to red, nuclei blue and "
            "background colourless. The source reports that in sections "
            "stained with Congo red without differentiation, only amyloid is "
            "dichroic."),
        "controls": [
            "A section of tissue with confirmed amyloid, stained in the same run",
            "A known amyloid-free section, to show the dye is not staining everything",
            "Every section examined under crossed polarisers, not brightfield alone",
        ],
        "validation": (
            "Green birefringence of the deposit under crossed polarisers, "
            "which is the diagnostic feature; red colour alone is not "
            "sufficient. The positive control must show it in the same run."),
        "cost": "low",
        "purity": "not applicable",
        "time_hours": 2.0,
        "limitations": (
            "Red colour in brightfield does not establish amyloid: the "
            "identification rests on green birefringence under crossed "
            "polarisers. Comparative work found that birefringence with Congo "
            "red is specific but not completely sensitive, so a negative "
            "result does not exclude amyloid, while Congo red fluorescence and "
            "thioflavine-T are more sensitive but not specific. The working "
            "solutions are alkaline and short-lived, and a stale working "
            "solution is a common cause of weak staining. Prolonged alcohol "
            "contact removes the dye, so dehydration is deliberately rapid."),
        "reference": {
            "authors": "Puchtler H, Sweat F, Levine M",
            "title": "On the binding of Congo red by amyloid",
            "journal": "Journal of Histochemistry and Cytochemistry",
            "year": 1962, "volume": "10", "pages": "355–364",
            "doi": "10.1177/10.3.355",
        },
        "further_reading": [
            {"authors": "Cooper JH",
             "title": "An evaluation of current methods for the diagnostic histochemistry of amyloid",
             "journal": "Journal of Clinical Pathology", "year": 1969,
             "volume": "22", "pages": "410–413", "doi": "10.1136/jcp.22.4.410"},
        ],
    },

    "gram_stain": {
        "name": "Gram stain (differential stain for bacteria)",
        "categories": ["staining", "microbiology", "dye_assay", "differential_stain"],
        "principle": (
            "Crystal violet and iodine form a complex inside the cell. "
            "Decolourising with alcohol or acetone washes that complex out of "
            "cells with a thin peptidoglycan layer and an outer "
            "lipopolysaccharide membrane, but not out of cells with a thick "
            "peptidoglycan mesh, which retain it. A counterstain then colours "
            "the decolourised cells. The division the stain draws is between "
            "those two wall architectures."),
        "starting_material": "A heat-fixed smear of a bacterial culture or specimen",
        "product": "A smear in which Gram-positive and Gram-negative cells are different colours",
        "reagents": ["crystal violet", "Gram's iodine", "acetone-alcohol decolouriser",
                     "safranin"],
        "equipment": ["microscope slides", "bunsen burner or slide warmer",
                      "light microscope with oil immersion", "staining rack"],
        "steps": [
            {"text": "Prepare a thin smear and heat-fix it; a thick smear decolourises unevenly.",
             "source": "general-practice"},
            {"text": "Flood with crystal violet, then rinse.", "source": "published"},
            {"text": "Apply iodine to form the crystal violet–iodine complex, then rinse.",
             "source": "published"},
            {"text": "Decolourise briefly with acetone-alcohol and rinse at once; this is the step that decides the result.",
             "source": "published"},
            {"text": "Counterstain with safranin, rinse, blot dry and examine under oil immersion.",
             "source": "published"},
        ],
        "conditions": (
            "Gram-positive cells, which usually have a thicker peptidoglycan "
            "mesh, retain the crystal violet and appear blue to purple-black; "
            "Gram-negative cells, which have a lipopolysaccharide outer layer, "
            "lose it and take the counterstain, appearing red to pink. The "
            "decolourising step has no fixed duration that transfers between "
            "laboratories: it is timed against a control smear, because "
            "over-decolourising turns Gram-positive cells Gram-negative and "
            "under-decolourising does the reverse."),
        "controls": [
            "A known Gram-positive and a known Gram-negative organism smeared on the same slide or stained in the same run",
            "A culture of known age: old cultures of Gram-positive organisms decolourise as if Gram-negative",
        ],
        "validation": (
            "Both control organisms give their expected colours in the same "
            "run; cells are separate enough to judge individually; morphology "
            "is reported alongside the Gram reaction, since the two together "
            "are what identifies the organism."),
        "cost": "low",
        "purity": "not applicable",
        "time_hours": 0.5,
        "limitations": (
            "The result depends almost entirely on the decolourising step, "
            "which is judged rather than timed, so it is operator-dependent. "
            "Ageing or damaged Gram-positive cells lose the complex and read "
            "as Gram-negative. Some organisms are Gram-variable, and others -- "
            "mycobacteria, mycoplasmas, and organisms without a conventional "
            "cell wall -- are not usefully classified by it at all; "
            "mycobacteria need an acid-fast stain instead. The stain reports a "
            "wall architecture, not a species."),
        "reference": {
            "authors": "Gram HC",
            "title": "Über die isolirte Färbung der Schizomyceten in Schnitt- und Trockenpräparaten",
            "journal": "Fortschritte der Medicin",
            "year": 1884, "volume": "2", "pages": "185–189",
            "note": "The original description; no DOI exists for this 1884 article.",
        },
        "further_reading": [
            {"authors": "Brown JH, Brenn L",
             "title": "A method for the differential staining of Gram-positive and Gram-negative bacteria in tissue sections",
             "journal": "Bulletin of the Johns Hopkins Hospital", "year": 1931,
             "volume": "48", "pages": "69–73"},
            {"authors": "Brown RC, Hopps HC",
             "title": "Staining of bacteria in tissue sections: a reliable Gram stain method",
             "journal": "American Journal of Clinical Pathology", "year": 1973,
             "volume": "60", "pages": "234–240",
             "doi": "10.1093/ajcp/60.2.234"},
        ],
    },
}


# ---------------------------------------------------------------------------
# The catalogue.
#
# What each stain is for and what the result looks like. `method` names a full
# protocol in this library where one exists, and is None where the stain is
# recorded but no checked recipe is held -- which is stated rather than
# glossed over. `source` names the primary description where it is known.
# ---------------------------------------------------------------------------
STAIN_CATALOGUE: list[dict] = [
    # -- general histology
    {"stain": "Haematoxylin and eosin (H&E)", "target": "general morphology: nuclei and cytoplasm",
     "result": "nuclei blue; cytoplasm, collagen, elastic and reticular fibres pink; red cells orange-red",
     "field": "histology", "method": "haematoxylin_eosin",
     "source": "Fischer, Jacobson, Rose & Zeller, Cold Spring Harb Protoc 2008"},
    {"stain": "Masson's trichrome", "target": "collagen and connective tissue against muscle",
     "result": "collagen blue or green; muscle and cytoplasm red; nuclei dark",
     "field": "histology", "method": None, "source": "Masson, 1929"},
    {"stain": "Periodic acid–Schiff (PAS)", "target": "carbohydrate: glycogen, mucin, basement membrane, brush border",
     "result": "red to magenta; diastase-resistant material stays magenta after digestion",
     "field": "histology", "method": None,
     "source": "Periodic acid oxidises adjacent sugar hydroxyls to aldehydes, which Schiff reagent then colours"},
    {"stain": "Sirius red", "target": "collagen", "result": "deep red; birefringent under polarised light",
     "field": "histology", "method": None, "source": None},
    {"stain": "Reticulin (Gordon and Sweet)", "target": "reticular fibres",
     "result": "black", "field": "histology", "method": None, "source": None},
    {"stain": "Van Gieson", "target": "collagen against muscle",
     "result": "collagen red; muscle and cytoplasm yellow", "field": "histology",
     "method": None, "source": None},

    # -- specific substances
    {"stain": "Congo red", "target": "amyloid",
     "result": "deep pink to red in brightfield; green birefringence under crossed polarisers, which is the diagnostic feature",
     "field": "histology", "method": "congo_red",
     "source": "Puchtler, Sweat & Levine, J Histochem Cytochem 1962"},
    {"stain": "Thioflavine-T", "target": "amyloid",
     "result": "fluorescent; more sensitive than Congo red but not specific",
     "field": "histology", "method": None,
     "source": "Cooper, J Clin Pathol 1969 (comparative evaluation)"},
    {"stain": "Perls' Prussian blue", "target": "ferric iron",
     "result": "deep blue", "field": "histology", "method": None, "source": None},
    {"stain": "Oil Red O", "target": "neutral lipid (frozen sections only; solvents remove lipid)",
     "result": "orange to bright red", "field": "histology", "method": None, "source": None},
    {"stain": "Sudan Black B", "target": "lipid", "result": "black",
     "field": "histology", "method": None, "source": None},
    {"stain": "Alizarin red S", "target": "calcium deposits",
     "result": "orange-red", "field": "histology", "method": None, "source": None},
    {"stain": "Von Kossa", "target": "phosphate and carbonate in mineralised deposits",
     "result": "black", "field": "histology", "method": None, "source": None},
    {"stain": "Alcian blue", "target": "sialomucins, hyaluronic acid, sulfated mucosubstances",
     "result": "blue", "field": "histology", "method": None, "source": None},
    {"stain": "Mayer's mucicarmine", "target": "mucin, hyaluronic acid, chondroitin sulfate",
     "result": "rose to red", "field": "histology", "method": None, "source": None},
    {"stain": "Best's carmine", "target": "glycogen", "result": "deep red",
     "field": "histology", "method": None, "source": None},
    {"stain": "Fontana-Masson", "target": "melanin", "result": "black",
     "field": "histology", "method": None, "source": None},
    {"stain": "Rubeanic acid", "target": "copper", "result": "green",
     "field": "histology", "method": None, "source": None},
    {"stain": "Rhodanine", "target": "copper", "result": "orange-brown",
     "field": "histology", "method": None, "source": None},
    {"stain": "Schmorl's reaction", "target": "melanin and lipofuscin",
     "result": "dark blue to blue-green", "field": "histology", "method": None, "source": None},
    {"stain": "Feulgen", "target": "DNA", "result": "red-purple",
     "field": "histology", "method": None, "source": None},
    {"stain": "Methyl green pyronin", "target": "DNA and RNA together",
     "result": "DNA green-blue; RNA red", "field": "histology", "method": None, "source": None},
    {"stain": "Mallory's PTAH", "target": "muscle, fibrin and glial processes",
     "result": "dark blue", "field": "histology", "method": None, "source": None},
    {"stain": "Dunn-Thompson", "target": "haemoglobin", "result": "emerald green",
     "field": "histology", "method": None, "source": None},

    # -- nervous system
    {"stain": "Luxol fast blue with cresyl violet (Klüver–Barrera)",
     "target": "myelin together with neuronal cell bodies",
     "result": "myelin blue; neuropil pink; nerve cells purple",
     "field": "neurohistology", "method": "luxol_fast_blue",
     "source": "Klüver & Barrera, J Neuropathol Exp Neurol 1953"},
    {"stain": "Cresyl violet (Nissl)", "target": "Nissl substance in neuronal cell bodies",
     "result": "violet", "field": "neurohistology", "method": None, "source": None},
    {"stain": "Bielschowsky silver", "target": "axons and neurofibrillary tangles",
     "result": "black", "field": "neurohistology", "method": None,
     "source": "Bielschowsky, Neurol Zentralbl 1902"},
    {"stain": "Bodian", "target": "nerve fibres and nerve endings in paraffin sections",
     "result": "black", "field": "neurohistology", "method": None,
     "source": "Bodian, Anat Rec 1936"},
    {"stain": "Golgi impregnation", "target": "whole neuronal morphology, a sparse subset of cells",
     "result": "black against a clear background", "field": "neurohistology",
     "method": None, "source": None},

    # -- microbiology
    {"stain": "Gram stain", "target": "bacterial cell wall architecture",
     "result": "Gram-positive blue to purple-black; Gram-negative red to pink",
     "field": "microbiology", "method": "gram_stain", "source": "Gram, 1884"},
    {"stain": "Gram stain for tissue sections (Brown–Brenn, Brown–Hopps)",
     "target": "bacteria within tissue sections",
     "result": "as the Gram stain, adapted to sections",
     "field": "microbiology", "method": None,
     "source": "Brown & Brenn, Bull Johns Hopkins Hosp 1931; Brown & Hopps, Am J Clin Pathol 1973"},
    {"stain": "Ziehl–Neelsen (acid-fast)", "target": "mycobacteria and other acid-fast organisms, which the Gram stain does not classify",
     "result": "acid-fast organisms red against a blue background",
     "field": "microbiology", "method": None, "source": None},
    {"stain": "Grocott's methenamine silver (GMS)", "target": "fungi in tissue sections and smears",
     "result": "black against a green background", "field": "microbiology",
     "method": None, "source": "Grocott, Am J Clin Pathol 1955"},
    {"stain": "Endospore stain (Schaeffer–Fulton)", "target": "bacterial endospores",
     "result": "spores green; vegetative cells red", "field": "microbiology",
     "method": None, "source": None},
    {"stain": "India ink negative stain", "target": "bacterial and yeast capsules",
     "result": "capsule a clear halo against a dark background",
     "field": "microbiology", "method": None, "source": None},

    # -- cells and fluorescence
    {"stain": "Trypan blue exclusion", "target": "cells with a broken plasma membrane",
     "result": "dead cells blue; live cells unstained", "field": "cell biology",
     "method": None, "source": None},
    {"stain": "Crystal violet", "target": "adherent cell biomass remaining after treatment",
     "result": "purple, eluted and read by absorbance", "field": "cell biology",
     "method": None, "source": None},
    {"stain": "DAPI", "target": "DNA, nuclei", "result": "blue fluorescence",
     "field": "fluorescence", "method": None, "source": None},
    {"stain": "Hoechst 33342", "target": "DNA in live cells", "result": "blue fluorescence",
     "field": "fluorescence", "method": None, "source": None},
    {"stain": "Propidium iodide", "target": "DNA in cells with a broken membrane",
     "result": "red fluorescence; excluded by live cells", "field": "fluorescence",
     "method": None, "source": None},
    {"stain": "Annexin V with propidium iodide", "target": "phosphatidylserine exposure, distinguishing apoptosis from necrosis",
     "result": "annexin-positive, PI-negative is early apoptotic", "field": "fluorescence",
     "method": None, "source": None},
    {"stain": "Calcein-AM with ethidium homodimer", "target": "live and dead cells together",
     "result": "live cells green; dead cells red", "field": "fluorescence",
     "method": None, "source": None},
    {"stain": "Phalloidin conjugate", "target": "filamentous actin",
     "result": "fluorescent, following the cytoskeleton", "field": "fluorescence",
     "method": None, "source": None},
    {"stain": "Giemsa", "target": "blood films, chromosomes, some parasites",
     "result": "nuclei purple; cytoplasm blue; granules differentiated",
     "field": "cell biology", "method": None, "source": None},
    {"stain": "Wright's stain", "target": "blood films",
     "result": "as Giemsa, with a different balance", "field": "cell biology",
     "method": None, "source": None},
    {"stain": "Immunohistochemistry / immunofluorescence",
     "target": "one named protein, by antibody",
     "result": "depends on the label; the only way to show a specific molecule rather than a class",
     "field": "immunostaining", "method": None, "source": None},

    # -- gels and membranes
    {"stain": "Coomassie Brilliant Blue", "target": "protein in a polyacrylamide gel",
     "result": "blue bands", "field": "gel", "method": None, "source": None},
    {"stain": "Silver stain", "target": "protein in a gel, at lower amounts than Coomassie",
     "result": "brown to black bands", "field": "gel", "method": None, "source": None},
    {"stain": "Ponceau S", "target": "total protein on a blotting membrane, reversibly",
     "result": "red bands, washed off before antibody incubation", "field": "gel",
     "method": None, "source": None},
    {"stain": "Ethidium bromide", "target": "DNA in an agarose gel",
     "result": "orange fluorescence under UV; a mutagen and intercalator",
     "field": "gel", "method": None, "source": None},
    {"stain": "SYBR Safe and similar", "target": "DNA in an agarose gel",
     "result": "green fluorescence; used in place of ethidium bromide",
     "field": "gel", "method": None, "source": None},
]


STAINING_MATERIALS: dict[str, dict] = {
    "haematoxylin": {
        "role": "Basic dye that colours nucleic acids blue-purple; the nuclear half of H&E.",
        "hazard": "Irritant. Formulations may contain mercuric or aluminium mordants; check which.",
        "handling": "Gloves and eye protection. Filter before use; it oxidises and throws a precipitate.",
        "incompatible_with": ["strong oxidising agents"],
        "storage": "Room temperature, closed; ripened solutions have a working life.",
        "alternatives": [],
    },
    "eosin": {
        "role": "Acidic dye that colours proteins pink; the cytoplasmic half of H&E.",
        "hazard": "Irritant.",
        "handling": "Gloves and eye protection.",
        "incompatible_with": ["strong bases"],
        "storage": "Room temperature, protected from light.",
        "alternatives": [],
    },
    "bluing solution": {
        "role": "Raises the pH after haematoxylin so the dye-metal complex turns blue.",
        "hazard": "Mildly alkaline; irritant.",
        "handling": "Gloves and eye protection.",
        "incompatible_with": ["strong acids"],
        "storage": "Room temperature.",
        "alternatives": [],
    },
    "Congo red": {
        "role": "Diazo dye that binds amyloid and becomes dichroic when aligned on its fibrils.",
        "hazard": "Suspected carcinogen; it is metabolised to benzidine. Handle with care.",
        "handling": "Gloves and eye protection; weigh in a fume hood and avoid raising dust.",
        "incompatible_with": ["strong oxidising agents"],
        "storage": "Room temperature, closed, protected from light.",
        "waste": "Collect as hazardous dye waste; do not pour down the drain.",
        "alternatives": [],
    },
    "Mayer's haemalum": {
        "role": "Nuclear counterstain used before Congo red.",
        "hazard": "Irritant.",
        "handling": "Gloves and eye protection; filter before use.",
        "incompatible_with": [],
        "storage": "Room temperature, closed.",
        "alternatives": [],
    },
    "crystal violet": {
        "role": "Primary dye of the Gram stain; forms the retained complex with iodine.",
        "hazard": "Harmful if swallowed; irritant. Stains skin and clothing persistently.",
        "handling": "Gloves and eye protection; it marks everything it touches.",
        "incompatible_with": ["strong oxidising agents"],
        "storage": "Room temperature, protected from light.",
        "waste": "Collect as dye waste.",
        "alternatives": [],
    },
    "Gram's iodine": {
        "role": "Mordant: traps crystal violet inside the cell as an insoluble complex.",
        "hazard": "Irritant; iodine stains and is harmful if swallowed.",
        "handling": "Gloves and eye protection.",
        "incompatible_with": ["strong reducing agents", "ammonia"],
        "storage": "Dark bottle, closed; it loses strength and is replaced regularly.",
        "alternatives": [],
    },
    "acetone-alcohol decolouriser": {
        "role": "Removes the crystal violet–iodine complex from Gram-negative cells. The step that decides the result.",
        "hazard": "Highly flammable. Harmful by inhalation.",
        "handling": "Keep away from ignition sources; gloves and eye protection.",
        "incompatible_with": ["strong oxidising agents"],
        "storage": "Flammables cabinet.",
        "waste": "Collect as flammable organic waste.",
        "alternatives": [],
    },
    "safranin": {
        "role": "Counterstain of the Gram stain; colours the decolourised cells.",
        "hazard": "Irritant.",
        "handling": "Gloves and eye protection.",
        "incompatible_with": ["strong oxidising agents"],
        "storage": "Room temperature, protected from light.",
        "alternatives": [],
    },
}


STAINING_CATEGORIES: dict[str, list[str]] = {
    "staining": ["which stain", "what stain", "stain for", "how to stain",
                 "special stain", "histochemical stain"],
    "general_stain": ["h&e", "h and e", "haematoxylin", "hematoxylin", "eosin",
                      "general morphology", "survey stain", "routine stain"],
    "amyloid": ["amyloid", "congo red", "birefringence", "amyloidosis",
                "thioflavin", "misfolded protein deposit"],
    "microbiology": ["gram stain", "gram positive", "gram negative", "bacteria",
                     "bacterial smear", "acid fast", "ziehl", "endospore",
                     "microbiology"],
    "differential_stain": ["differential stain", "distinguish two cell types"],
}


def _text(value) -> str:
    return str(value or "").strip().lower()


def find_stain(name: str) -> list[dict]:
    """Catalogue entries whose stain name contains *name*."""
    needle = _text(name)
    if not needle:
        raise ValueError("Give the name of a stain to look up.")
    return [entry for entry in STAIN_CATALOGUE if needle in _text(entry["stain"])]


def stains_for(target: str) -> list[dict]:
    """Catalogue entries for stains that show *target*.

    Answers "what do I use to show iron?" without needing a full protocol for
    every stain in the catalogue.
    """
    needle = _text(target)
    if not needle:
        raise ValueError("Give what you want to show, such as 'iron' or 'collagen'.")
    return [entry for entry in STAIN_CATALOGUE
            if needle in _text(entry["target"]) or needle in _text(entry["stain"])]
