"""Place a protein in the cell, and say how well that placement is known.

Two problems sit between a database record and a point on a cell diagram.

The first is vocabulary. UniProt says "Cell membrane", the Gene Ontology says
"plasma membrane", the Human Protein Atlas says "Plasma membrane", and this
application's cell atlas calls it `plasma_membrane`. The table below is the
one place those are reconciled, with the GO Cellular Component identifier so
a reader can check the mapping against the ontology rather than against our
opinion.

The second is evidence. "Nucleus" asserted from a published experiment and
"Nucleus" guessed by a sequence model are the same word and not the same
claim. Every placement this module returns carries the evidence code it came
from, what kind of evidence that code is, and whether it should be shown with
a "predicted" badge. Nothing is merged: if two sources disagree about where a
protein lives, both placements come back and the disagreement is named.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

#: Evidence ontology codes UniProt uses, and what each one actually means.
#:
#: The distinction that matters on screen is the last column: an automatic
#: assertion from a sequence model is a prediction, however confidently the
#: entry reads, and it has to be badged as one. Codes are from the Evidence
#: and Conclusion Ontology (https://evidenceontology.org).
EVIDENCE_CODES = {
    "ECO:0000269": ("experimental", "Experimental evidence, manually asserted", False),
    "ECO:0000314": ("experimental", "Direct assay, manually asserted", False),
    "ECO:0000353": ("experimental", "Physical interaction evidence, manually asserted", False),
    "ECO:0007744": ("experimental", "Combinatorial experimental and curated evidence", False),
    "ECO:0000244": ("experimental", "Combinatorial evidence, manually asserted", False),
    "ECO:0000250": ("curated", "Sequence similarity, manually asserted by a curator", True),
    "ECO:0000266": ("curated", "Sequence orthology, manually asserted", True),
    "ECO:0000303": ("curated", "Non-traceable author statement", False),
    "ECO:0000305": ("curated", "Curator inference", False),
    "ECO:0000312": ("curated", "Imported information", False),
    "ECO:0000213": ("curated", "Combinatorial evidence used in manual assertion", False),
    "ECO:0000255": ("computational", "Sequence model match, manually asserted", True),
    "ECO:0000256": ("ml-predicted", "Automatic assertion by a sequence model", True),
    "ECO:0000259": ("ml-predicted", "Automatic match to a sequence model", True),
    "ECO:0000213t": ("curated", "Author statement", False),
    "ECO:0007829": ("ml-predicted", "Automatic combinatorial assertion", True),
    "ECO:0008006": ("ml-predicted", "Automatic assertion by a machine-learning method", True),
}

#: Shown when an entry carries a code this table does not know. Saying so is
#: the honest option: calling an unrecognised code experimental would promote
#: a prediction, and calling it predicted would demote a measurement.
UNKNOWN_EVIDENCE = ("unknown", "Evidence code not recognised by this build", True)


@dataclass(frozen=True)
class CellSite:
    """One place in the cell, named the way each source names it."""
    key: str                      # the atlas compartment this belongs to
    name: str                     # what to show
    go_id: str                    # GO Cellular Component
    layer: str                    # surface | membrane | cytoplasm | organelle | nucleus
    parent: str = ""              # a sub-compartment's container
    synonyms: tuple[str, ...] = ()
    note: str = ""


#: The cell, from the outside in. `key` points at a compartment in
#: `core_cell_atlas` where one exists, so a placement can be drawn; the
#: sub-compartments that the atlas draws as one shape share its key and are
#: distinguished by `name`, because losing "inner mitochondrial membrane" to
#: "mitochondrion" would throw away the part of the answer that matters.
SITES: tuple[CellSite, ...] = (
    # --- outside the cell
    CellSite("ecm", "Extracellular matrix", "GO:0031012", "surface",
             synonyms=("extracellular matrix", "secreted", "extracellular region",
                       "extracellular space", "extracellular")),
    CellSite("ecm", "Glycocalyx", "GO:0030112", "surface",
             parent="Extracellular matrix",
             synonyms=("glycocalyx", "cell surface glycoprotein layer"),
             note="The sugar layer a particle meets before any receptor."),
    CellSite("plasma_membrane", "Cell surface", "GO:0009986", "surface",
             synonyms=("cell surface", "external side of plasma membrane")),

    # --- the membrane and its domains
    CellSite("plasma_membrane", "Plasma membrane", "GO:0005886", "membrane",
             synonyms=("cell membrane", "plasma membrane", "membrane",
                       "cell membrane; single-pass membrane protein",
                       "apical cell membrane", "basolateral cell membrane",
                       "lateral cell membrane", "apical plasma membrane",
                       "basolateral plasma membrane")),
    CellSite("plasma_membrane", "Lipid raft", "GO:0045121", "membrane",
             parent="Plasma membrane",
             synonyms=("membrane raft", "lipid raft", "caveola", "caveolae"),
             note="Cholesterol-rich microdomain; a raft-dependent uptake route."),
    CellSite("plasma_membrane", "Clathrin-coated pit", "GO:0005905", "membrane",
             parent="Plasma membrane",
             synonyms=("clathrin-coated pit", "coated pit")),
    CellSite("cell_junction", "Cell junction", "GO:0030054", "membrane",
             synonyms=("cell junction", "tight junction", "adherens junction",
                       "desmosome", "gap junction", "focal adhesion")),

    # --- cytoplasm and cytoskeleton
    CellSite("cytoplasm", "Cytosol", "GO:0005829", "cytoplasm",
             synonyms=("cytosol", "cytoplasm", "cytoplasmic")),
    CellSite("cytoskeleton", "Cytoskeleton", "GO:0005856", "cytoplasm",
             synonyms=("cytoskeleton", "actin cytoskeleton", "microtubule",
                       "intermediate filament", "actin filament",
                       "cortical actin cytoskeleton", "stress fiber")),
    CellSite("centrosome", "Centrosome", "GO:0005813", "cytoplasm",
             synonyms=("centrosome", "centriole", "spindle pole")),
    CellSite("cytoplasm", "Stress granule", "GO:0010494", "cytoplasm",
             parent="Cytosol",
             synonyms=("cytoplasmic stress granule", "stress granule")),
    CellSite("cytoplasm", "Proteasome", "GO:0000502", "cytoplasm",
             parent="Cytosol", synonyms=("proteasome", "proteasome complex")),
    CellSite("ribosome", "Ribosome", "GO:0005840", "cytoplasm",
             synonyms=("ribosome", "cytosolic ribosome", "polysome")),

    # --- the endomembrane system
    CellSite("endosome", "Early endosome", "GO:0005769", "organelle",
             synonyms=("early endosome", "early endosome membrane",
                       "sorting endosome")),
    CellSite("endosome", "Recycling endosome", "GO:0055037", "organelle",
             synonyms=("recycling endosome", "recycling endosome membrane")),
    CellSite("endosome", "Late endosome", "GO:0005770", "organelle",
             synonyms=("late endosome", "late endosome membrane",
                       "endosome", "endosome membrane", "endosomal")),
    CellSite("endosome", "Multivesicular body", "GO:0005771", "organelle",
             parent="Late endosome",
             synonyms=("multivesicular body", "mvb", "prevacuolar compartment")),
    CellSite("lysosome", "Lysosome", "GO:0005764", "organelle",
             synonyms=("lysosome", "lysosome membrane", "lysosomal lumen",
                       "lysosomal membrane", "vacuole")),
    CellSite("autophagosome", "Autophagosome", "GO:0005776", "organelle",
             synonyms=("autophagosome", "autophagosome membrane",
                       "autolysosome", "phagophore")),
    CellSite("vesicle", "Secretory vesicle", "GO:0099503", "organelle",
             synonyms=("cytoplasmic vesicle", "secretory vesicle", "vesicle",
                       "transport vesicle", "coated vesicle")),
    CellSite("vesicle", "Extracellular vesicle", "GO:1903561", "surface",
             synonyms=("extracellular exosome", "exosome",
                       "extracellular vesicle", "microvesicle")),
    CellSite("vesicle", "Phagosome", "GO:0045335", "organelle",
             synonyms=("phagosome", "phagocytic vesicle",
                       "phagocytic vesicle membrane", "phagolysosome")),

    # --- ER and Golgi
    CellSite("endoplasmic_reticulum", "Endoplasmic reticulum", "GO:0005783",
             "organelle",
             synonyms=("endoplasmic reticulum", "endoplasmic reticulum membrane",
                       "endoplasmic reticulum lumen", "rough endoplasmic reticulum",
                       "smooth endoplasmic reticulum", "er", "microsome",
                       "sarcoplasmic reticulum")),
    CellSite("endoplasmic_reticulum", "ER exit site", "GO:0070971", "organelle",
             parent="Endoplasmic reticulum",
             synonyms=("endoplasmic reticulum exit site",
                       "er-golgi intermediate compartment",
                       "endoplasmic reticulum-golgi intermediate compartment")),
    CellSite("endoplasmic_reticulum", "ER-mitochondrion contact", "GO:0044233",
             "organelle", parent="Endoplasmic reticulum",
             synonyms=("er-mitochondrion membrane contact site",
                       "mitochondria-associated er membrane", "mam")),
    CellSite("golgi", "Golgi apparatus", "GO:0005794", "organelle",
             synonyms=("golgi apparatus", "golgi apparatus membrane",
                       "golgi", "golgi stack", "golgi lumen",
                       "cis-golgi network", "medial golgi")),
    CellSite("golgi", "trans-Golgi network", "GO:0005802", "organelle",
             parent="Golgi apparatus",
             synonyms=("trans-golgi network", "tgn", "trans-golgi")),

    # --- mitochondrion and the rest
    CellSite("mitochondrion", "Mitochondrion", "GO:0005739", "organelle",
             synonyms=("mitochondrion", "mitochondria", "mitochondrial")),
    CellSite("mitochondrion", "Mitochondrial outer membrane", "GO:0005741",
             "organelle", parent="Mitochondrion",
             synonyms=("mitochondrion outer membrane",
                       "mitochondrial outer membrane")),
    CellSite("mitochondrion", "Mitochondrial intermembrane space", "GO:0005758",
             "organelle", parent="Mitochondrion",
             synonyms=("mitochondrion intermembrane space",
                       "mitochondrial intermembrane space")),
    CellSite("mitochondrion", "Mitochondrial inner membrane", "GO:0005743",
             "organelle", parent="Mitochondrion",
             synonyms=("mitochondrion inner membrane",
                       "mitochondrial inner membrane", "cristae",
                       "mitochondrial crista")),
    CellSite("mitochondrion", "Mitochondrial matrix", "GO:0005759", "organelle",
             parent="Mitochondrion",
             synonyms=("mitochondrion matrix", "mitochondrial matrix",
                       "mitochondrial nucleoid")),
    CellSite("peroxisome", "Peroxisome", "GO:0005777", "organelle",
             synonyms=("peroxisome", "peroxisome membrane", "peroxisomal matrix")),
    CellSite("cytoplasm", "Lipid droplet", "GO:0005811", "organelle",
             parent="Cytosol", synonyms=("lipid droplet", "lipid particle")),

    # --- nucleus
    CellSite("nuclear_envelope", "Nuclear envelope", "GO:0005635", "nucleus",
             synonyms=("nucleus envelope", "nuclear envelope",
                       "nuclear membrane", "nucleus membrane",
                       "nuclear outer membrane", "nuclear inner membrane")),
    CellSite("nuclear_envelope", "Nuclear pore complex", "GO:0005643", "nucleus",
             parent="Nuclear envelope",
             synonyms=("nuclear pore complex", "nuclear pore", "npc")),
    CellSite("nuclear_envelope", "Nuclear lamina", "GO:0005652", "nucleus",
             parent="Nuclear envelope",
             synonyms=("nuclear lamina", "nuclear matrix")),
    CellSite("nucleus", "Nucleus", "GO:0005634", "nucleus",
             synonyms=("nucleus", "nuclear", "nucleoplasm", "nuclear speck",
                       "nuclear body", "pml body")),
    CellSite("nucleus", "Chromatin", "GO:0000785", "nucleus", parent="Nucleus",
             synonyms=("chromatin", "chromosome", "nucleosome",
                       "heterochromatin", "euchromatin")),
    CellSite("nucleolus", "Nucleolus", "GO:0005730", "nucleus", parent="Nucleus",
             synonyms=("nucleolus", "nucleolar")),
)

#: Outermost first, which is the order the layer navigator walks.
LAYERS = ("surface", "membrane", "cytoplasm", "organelle", "nucleus")

_BY_SYNONYM: dict[str, CellSite] = {}
for _site in SITES:
    _BY_SYNONYM.setdefault(_site.name.lower(), _site)
    for _word in _site.synonyms:
        _BY_SYNONYM.setdefault(_word.lower(), _site)

_BY_GO = {site.go_id: site for site in SITES}


def sites_in_layer(layer: str) -> list[CellSite]:
    return [site for site in SITES if site.layer == layer]


def by_go(go_id: str) -> CellSite | None:
    return _BY_GO.get((go_id or "").upper().replace("_", ":"))


def _strip_qualifier(text: str) -> str:
    """Drop the topology clause UniProt appends to a location.

    "Cell membrane; Single-pass type I membrane protein" names one place and
    one topology. The topology is read separately; keeping it in the location
    string would mean every topology variant needed its own synonym.
    """
    head = re.split(r"[;{]", str(text))[0]
    head = re.sub(r"\s*\{.*?\}\s*", " ", head)
    return head.strip().strip(".").strip()


def match_location(text: str) -> CellSite | None:
    """Find the site a source's words name, or None if nothing matches.

    None is a real answer and is reported as one. Guessing a compartment from
    an unrecognised phrase would put a protein somewhere it may not be, and on
    a cell diagram that reads as a finding.
    """
    cleaned = _strip_qualifier(text).lower()
    if not cleaned:
        return None
    if cleaned in _BY_SYNONYM:
        return _BY_SYNONYM[cleaned]
    # "Mitochondrion inner membrane" before "Mitochondrion": the longest
    # synonym contained in the phrase is the most specific one that fits.
    best: CellSite | None = None
    best_length = 0
    for word, site in _BY_SYNONYM.items():
        if len(word) > best_length and re.search(
                r"(?:^|\b)" + re.escape(word) + r"(?:\b|$)", cleaned):
            best, best_length = site, len(word)
    return best


def classify_evidence(codes) -> dict:
    """Describe the evidence behind a placement from its ECO codes.

    Several codes can sit on one location. The strongest decides the kind --
    one experiment outranks any number of predictions -- but every code is
    kept, and the placement is badged as predicted unless at least one code
    is something other than a prediction.
    """
    found = []
    for code in (codes or ()):
        value = str(code).strip().upper().replace("ECO_", "ECO:")
        kind, description, predicted = EVIDENCE_CODES.get(value, UNKNOWN_EVIDENCE)
        found.append({"code": value, "kind": kind, "description": description,
                      "predicted": predicted})
    if not found:
        return {"kind": "unstated", "predicted": True, "codes": [],
                "summary": "The source gave no evidence code for this location, "
                           "so it is shown as unconfirmed."}
    rank = {"experimental": 0, "curated": 1, "computational": 2,
            "ml-predicted": 3, "unknown": 4}
    strongest = min(found, key=lambda entry: rank.get(entry["kind"], 9))
    predicted = all(entry["predicted"] for entry in found)
    return {"kind": strongest["kind"], "predicted": predicted, "codes": found,
            "summary": strongest["description"]
                       + (" — shown as predicted." if predicted else "")}


@dataclass
class Placement:
    """One statement that a protein is in one place, with its evidence."""
    site: CellSite
    stated_as: str
    source: str
    source_url: str
    evidence: dict
    topology: str = ""
    retrieved: str = ""
    extra: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {
            "compartment": self.site.key,
            "site": self.site.name,
            "go_id": self.site.go_id,
            "layer": self.site.layer,
            "parent": self.site.parent,
            "stated_as": self.stated_as,
            "source": self.source,
            "source_url": self.source_url,
            "evidence_kind": self.evidence.get("kind"),
            "predicted": bool(self.evidence.get("predicted")),
            "evidence": self.evidence,
            "topology": self.topology,
            "retrieved": self.retrieved,
            **self.extra,
        }


def disagreements(placements: list[Placement]) -> list[dict]:
    """Where sources put the same protein in different places.

    Reported rather than resolved. A protein genuinely at the plasma membrane
    and in the nucleus is ordinary biology; a protein one source calls
    mitochondrial and another nuclear is a question for the reader, and
    merging the two would hide it.
    """
    by_source: dict[str, set[str]] = {}
    for placement in placements:
        by_source.setdefault(placement.source, set()).add(placement.site.name)
    if len(by_source) < 2:
        return []
    shared = set.intersection(*by_source.values())
    rows = []
    for source, sites in sorted(by_source.items()):
        only_here = sorted(sites - shared)
        if only_here:
            rows.append({"source": source, "sites_only_this_source_reports":
                         only_here})
    return rows


def summarise(placements: list[Placement]) -> dict:
    """Group placements by layer and say what kind of evidence each rests on."""
    rows = [placement.as_dict() for placement in placements]
    by_layer: dict[str, list[dict]] = {}
    for row in rows:
        by_layer.setdefault(row["layer"], []).append(row)
    experimental = [r for r in rows if r["evidence_kind"] == "experimental"]
    predicted = [r for r in rows if r["predicted"]]
    return {
        "placements": rows,
        "placement_count": len(rows),
        "by_layer": {layer: by_layer.get(layer, []) for layer in LAYERS
                     if by_layer.get(layer)},
        "compartments": sorted({row["compartment"] for row in rows}),
        "sites": sorted({row["site"] for row in rows}),
        "experimental_count": len(experimental),
        "predicted_count": len(predicted),
        "disagreements": disagreements(placements),
        "method": (
            "Each source's own words for a location are matched against the "
            "synonym table in core_cell_locations, which carries the GO "
            "Cellular Component identifier for every site so the mapping can "
            "be checked against the ontology. Evidence codes are read from "
            "the source and classified; the strongest code decides the kind "
            "and a placement is badged predicted unless at least one code is "
            "not a prediction."),
        "limitations": (
            "A location this build's synonym table does not recognise is "
            "reported as unmatched rather than placed somewhere plausible. "
            "Placements are not merged across sources: a protein in several "
            "compartments is ordinary, and two sources disagreeing is a "
            "question for the reader, not something to average. None of this "
            "is a measurement in the user's own cells — it is what the "
            "databases record, for the organism and cell types they studied."),
    }


def reference() -> list[dict]:
    """Where the vocabulary and the evidence classes come from."""
    return [
        {"what": "compartment identifiers",
         "citation": "Gene Ontology Consortium. The Gene Ontology knowledgebase "
                     "in 2023. Cellular Component identifiers are used as given.",
         "doi": "10.1093/genetics/iyad031"},
        {"what": "evidence code meanings",
         "citation": "Evidence and Conclusion Ontology (ECO), "
                     "https://evidenceontology.org. Codes are classified as "
                     "experimental, curated, computational or machine "
                     "predicted as recorded in that ontology.",
         "doi": "10.1093/nar/gky1036"},
        {"what": "subcellular location vocabulary",
         "citation": "UniProt Consortium. UniProt: the Universal Protein "
                     "Knowledgebase in 2023. Subcellular location terms and "
                     "their evidence attributions are read from the entry.",
         "doi": "10.1093/nar/gkac1052"},
    ]
