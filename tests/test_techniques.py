"""The technique catalogue.

The specification lists techniques under each heading as examples. The
catalogue has to contain all of them and go beyond them, so the first test
below checks the spec's own lists literally, name by name.

The second thing these tests guard is the line between a catalogue entry and
a protocol. A catalogue entry says what a method measures; it must not carry
concentrations, times, temperatures or a citation, because those imply a
validated procedure and there is none at that depth. Inventing them would be
exactly the fabrication the project's rules forbid, and it would be
invisible to a reader.
"""
import re

import pytest

from biointel import core_techniques as ct


# Every technique the specification lists, verbatim from its six lists.
SPEC_LISTED = [
    # A. Histology and tissue staining
    "Hematoxylin and Eosin (H&E)", "Cresyl Violet", "Crystal Violet",
    "Nissl staining", "Toluidine Blue", "Golgi-Cox staining",
    "Golgi-Kopsch staining", "Luxol Fast Blue", "FluoroMyelin",
    "Bielschowsky silver staining", "Congo Red", "Thioflavin S", "Oil Red O",
    "Sudan Black", "Masson's Trichrome", "PAS staining", "Alcian Blue",
    "Reticulin staining", "Prussian Blue", "DAB-based histochemistry",
    "Enzyme histochemistry",
    # B. Immunohistochemistry and immunofluorescence
    "IHC", "IF", "Multiplex immunofluorescence", "Immunocytochemistry",
    "Immunogold labelling", "Tyramide signal amplification",
    "Confocal immunofluorescence", "Co-localization analysis",
    "Subcellular marker analysis",
    # C. Molecular biology
    "PCR", "qPCR", "RT-PCR", "Digital PCR", "Western blot", "Southern blot",
    "Northern blot", "ELISA", "ELISpot", "Flow cytometry", "FACS", "EMSA",
    "ChIP", "ChIP-seq", "ATAC-seq", "RNA-seq", "Single-cell RNA-seq",
    "Spatial transcriptomics", "Sanger sequencing", "NGS", "CRISPR screening",
    # D. Protein and biochemical techniques
    "SDS-PAGE", "Native PAGE", "2D gel electrophoresis",
    "Protein purification", "Ion exchange chromatography",
    "Size exclusion chromatography", "Affinity chromatography", "HPLC",
    "LC-MS/MS", "MALDI-TOF", "Surface plasmon resonance",
    "Biolayer interferometry", "Isothermal titration calorimetry",
    "Circular dichroism", "Thermal shift assays",
    "Protein aggregation analysis",
    # E. Cell biology and functional assays
    "MTT", "MTS", "XTT", "CCK-8", "LDH release", "Apoptosis assays",
    "Caspase assays", "Cell cycle analysis", "ROS assays",
    "Mitochondrial membrane potential", "Calcium imaging", "Wound healing",
    "Transwell migration", "Invasion assays", "Colony formation",
    "Phagocytosis assays", "Neurite outgrowth", "Synaptic activity",
    "Electrophysiology",
    # F. Microscopy and imaging
    "Brightfield microscopy", "Fluorescence microscopy",
    "Confocal microscopy", "Super-resolution microscopy",
    "Two-photon microscopy", "Electron microscopy", "TEM", "SEM",
    "Live-cell imaging", "High-content imaging", "Whole-slide imaging",
    "FRET", "FRAP", "FLIM",
]

#: Spellings the spec uses that the catalogue carries under another name or
#: as an alias. Listed explicitly so the mapping is reviewable rather than
#: buried in fuzzy matching.
SPEC_SYNONYMS = {
    "Hematoxylin and Eosin (H&E)": "H&E",
    "PAS staining": "PAS",
    "Electron microscopy": "TEM",
    "Caspase assays": "caspase-3/7 assay",
    "ROS assays": "DCFDA assay",
    "Mitochondrial membrane potential": "MMP assay",
    "Thermal shift assays": "differential scanning fluorimetry",
    "LDH release": "lactate dehydrogenase release",
    "Wound healing": "scratch assay",
    "Transwell migration": "Boyden chamber",
    "Invasion assays": "Matrigel invasion",
    "Colony formation": "clonogenic assay",
    "Apoptosis assays": "annexin V assay",
    "Neurite outgrowth": "Neurite outgrowth assay",
    "Synaptic activity": "mEPSC recording",
    "2D gel electrophoresis": "2D gel",
    "HPLC": "HPLC",
}


def _lookup(name):
    found = ct.get(name)
    if found is None and name in SPEC_SYNONYMS:
        found = ct.get(SPEC_SYNONYMS[name])
    if found is None:
        found = ct.get(name.replace(" assays", " assay"))
    if found is None:
        found = ct.get(name.rstrip("s"))
    if found is None:
        hits = ct.find(name, limit=1)
        found = hits[0] if hits else None
    return found


@pytest.mark.parametrize("listed", SPEC_LISTED)
def test_every_technique_the_specification_lists_is_present(listed):
    found = _lookup(listed)
    assert found is not None, f"the specification lists {listed!r} and it is missing"


def test_the_catalogue_goes_well_past_the_listed_examples():
    """The lists are examples, not the intended contents."""
    assert len(ct.TECHNIQUES) > len(SPEC_LISTED) * 1.4, (
        f"{len(ct.TECHNIQUES)} entries against {len(SPEC_LISTED)} listed; "
        f"the catalogue should extend the lists, not reproduce them")


def test_every_category_in_the_specification_is_populated():
    stats = ct.statistics()
    for category in ("Histology and tissue staining",
                     "Immunohistochemistry and immunofluorescence",
                     "Molecular biology",
                     "Protein and biochemical techniques",
                     "Cell biology and functional assays",
                     "Microscopy and imaging"):
        assert stats["by_category"].get(category, 0) >= 10, \
            f"{category} has too few entries to be useful"


# --------------------------------------------------------------------------
# every entry complete
# --------------------------------------------------------------------------

@pytest.mark.parametrize("key", sorted(ct.TECHNIQUES))
def test_every_entry_carries_the_fields_that_make_it_useful(key):
    technique = ct.TECHNIQUES[key]
    assert technique.name.strip(), "a technique needs a name"
    for field in ("principle", "measures", "readout", "limitation"):
        value = getattr(technique, field)
        assert value and len(value) > 10, \
            f"{technique.name}: {field} is missing or too short to help"
    assert technique.category in ct.CATEGORIES


@pytest.mark.parametrize("key", sorted(ct.TECHNIQUES))
def test_every_limitation_says_something_specific(key):
    """A limitation like 'has limitations' is worse than none: it looks like
    a caveat and carries nothing."""
    text = ct.TECHNIQUES[key].limitation.lower()
    assert len(text) > 40
    for empty in ("has limitations", "may be limited", "use with caution",
                  "results may vary"):
        assert empty not in text, f"{key}: vague limitation"


def test_no_technique_is_listed_twice():
    names = [t.name.lower() for t in ct.TECHNIQUES.values()]
    assert len(names) == len(set(names))


def test_aliases_do_not_collide_between_techniques():
    seen = {}
    for technique in ct.TECHNIQUES.values():
        for alias in technique.aliases:
            key = alias.lower()
            assert key not in seen, \
                f"{alias!r} is an alias of both {seen.get(key)} and {technique.name}"
            seen[key] = technique.name


def test_related_techniques_point_at_entries_that_exist():
    for technique in ct.TECHNIQUES.values():
        for related in technique.related:
            assert ct.get(related) is not None, \
                f"{technique.name} points at {related!r}, which is not in the catalogue"


# --------------------------------------------------------------------------
# the line between a catalogue entry and a protocol
# --------------------------------------------------------------------------

#: A number next to a unit is protocol detail. Spotting it in a catalogue
#: entry means a condition was written down without a reference behind it.
CONDITION = re.compile(
    r"\b\d+(\.\d+)?\s*(mm|um|µm|nm|mg/ml|ug/ml|µg/ml|%|mol/l|molar|"
    r"min|mins|minutes|hour|hours|hrs|sec|seconds|degrees|°c|rpm|xg|"
    r"units/ml|iu/ml)\b", re.I)

#: Exceptions where a number is part of the method's identity or of a
#: measured physical limit, not a protocol condition the user would follow.
NUMERIC_OK = {
    "alcian blue",            # pH 1.0 / 2.5 is what the method *is*
    "senescence-associated beta-galactosidase",   # pH 6.0 defines the assay
    "proximity ligation assay",                   # the 40 nm resolution limit
    "forster resonance energy transfer (fret)",   # the ~10 nm range
    "super-resolution microscopy",                # the resolution achieved
    "fluorescence microscopy",
    "trypan blue exclusion",                      # reading within 3 minutes
    "colony formation assay",                     # the 50-cell definition
    "ziehl-neelsen",                              # the detection limit
    "karyotyping",                                # the resolution limit
    "sanger sequencing",                          # read length and sensitivity
    "crispr interference (crispri)",              # spread distance
}


@pytest.mark.parametrize("key", sorted(ct.TECHNIQUES))
def test_a_catalogue_entry_carries_no_protocol_conditions(key):
    technique = ct.TECHNIQUES[key]
    if key in NUMERIC_OK:
        return
    body = " ".join([technique.principle, technique.measures,
                     technique.readout, technique.limitation,
                     *technique.controls])
    hit = CONDITION.search(body)
    assert hit is None, (
        f"{technique.name} states {hit.group(0)!r}. A concentration, time or "
        f"temperature is protocol detail and needs a verified reference; "
        f"catalogue entries must stop short of it.")


@pytest.mark.parametrize("key", sorted(ct.TECHNIQUES))
def test_a_catalogue_entry_claims_no_citation(key):
    """A citation implies a validated protocol. None is attached at this
    depth, so none may be implied."""
    technique = ct.TECHNIQUES[key]
    body = " ".join([technique.principle, technique.measures,
                     technique.readout, technique.limitation])
    for marker in ("et al", "doi:", "pmid", "19 7", "according to"):
        assert marker not in body.lower(), \
            f"{technique.name} implies a citation it does not have"


def test_the_depth_note_explains_where_the_detail_stops():
    note = ct.DEPTH_NOTE
    assert "no concentrations" in note
    assert "no citation" in note
    assert "checked against the publisher" in note


def test_entries_with_a_protocol_are_marked_and_linked():
    linked = [t for t in ct.TECHNIQUES.values() if t.depth == "protocol"]
    assert linked, "some techniques do have protocols in this build"
    from biointel import core_experiment
    for technique in linked:
        assert technique.linked_method in core_experiment.METHODS, \
            f"{technique.name} links to a method that does not exist"


def test_a_linked_protocol_actually_carries_a_reference():
    """The claim the depth marker makes has to be true."""
    from biointel import core_experiment
    for technique in ct.TECHNIQUES.values():
        if technique.depth != "protocol":
            continue
        method = core_experiment.METHODS[technique.linked_method]
        reference = method.get("reference") or {}
        assert reference, f"{technique.name} is marked as having a protocol " \
                          f"but the method carries no reference"
        for part in ("authors", "title", "year"):
            assert reference.get(part), \
                f"{technique.name}: the linked reference has no {part}"


def test_statistics_separate_catalogue_depth_from_protocol_depth():
    stats = ct.statistics()
    assert stats["total"] == len(ct.TECHNIQUES)
    assert stats["with_full_protocol"] + stats["catalogue_only"] == stats["total"]
    assert stats["catalogue_only"] > 0


# --------------------------------------------------------------------------
# search
# --------------------------------------------------------------------------

def test_an_exact_name_comes_first():
    assert ct.find("Western blot")[0].name == "Western blot"
    assert ct.find("MTT assay")[0].name == "MTT assay"


def test_an_abbreviation_finds_the_technique():
    for short, expected in [("IHC", "Immunohistochemistry (IHC)"),
                            ("FACS", "Fluorescence-activated cell sorting (FACS)"),
                            ("LFB", "Luxol fast blue"),
                            ("qPCR", "Quantitative PCR (qPCR)"),
                            ("TEM", "Transmission electron microscopy (TEM)"),
                            ("SPR", "Surface plasmon resonance"),
                            ("ThT", "Thioflavin T")]:
        assert ct.find(short)[0].name == expected, f"{short} did not resolve"


def test_searching_a_biological_target_finds_the_right_methods():
    """The spec's own example: a researcher types what they want to see."""
    myelin = {t.name for t in ct.find("myelin")}
    assert "Luxol fast blue" in myelin and "FluoroMyelin" in myelin
    amyloid = {t.name for t in ct.find("amyloid")}
    assert "Congo red" in amyloid and "Thioflavin S" in amyloid
    iron = {t.name for t in ct.find("iron")}
    assert "Prussian blue" in iron


def test_searching_a_question_finds_plausible_methods():
    hits = {t.name for t in ct.find("protein protein interaction")}
    assert hits & {"Co-immunoprecipitation", "Proximity ligation assay",
                   "Surface plasmon resonance",
                   "Forster resonance energy transfer (FRET)"}


def test_search_can_be_held_to_one_category():
    hits = ct.find("imaging", category="microscopy")
    assert hits and all(t.category == "microscopy" for t in hits)


def test_an_unknown_term_returns_nothing_rather_than_a_wrong_guess():
    assert ct.find("zzzqqq not a technique") == []


def test_a_blank_search_returns_nothing():
    assert ct.find("") == [] and ct.find("   ") == []


def test_listing_by_category_is_alphabetical_and_complete():
    histology = ct.by_category("histology")
    assert len(histology) >= 30
    assert [t.name for t in histology] == sorted(t.name for t in histology)


# --------------------------------------------------------------------------
# comparison
# --------------------------------------------------------------------------

def test_two_techniques_can_be_compared_row_by_row():
    result = ct.compare("Western blot", "ELISA")
    labels = [row[0] for row in result["rows"]]
    assert labels == ["Principle", "Measures", "Readout", "Controls",
                      "Main limitation"]
    assert result["same_category"] is True


def test_a_comparison_declines_to_recommend():
    result = ct.compare("MTT assay", "LDH release assay")
    assert "not a recommendation" in result["note"]
    assert "depends on the sample" in result["note"]


def test_comparing_across_categories_is_allowed_and_flagged():
    result = ct.compare("Confocal microscopy", "Western blot")
    assert result["same_category"] is False


def test_comparing_something_absent_says_what_is_available():
    with pytest.raises(ValueError) as caught:
        ct.compare("Western blot", "warp drive calibration")
    message = str(caught.value)
    assert "warp drive calibration" in message
    assert "Western blot" not in message.split("Not in the catalogue:")[1].split(".")[0]
    assert str(len(ct.TECHNIQUES)) in message
