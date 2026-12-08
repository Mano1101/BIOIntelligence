"""Staining: full protocols where the source was checked, a catalogue for the rest.

Asking about staining returned one stain. It cannot return a full protocol for
every stain -- there are hundreds and each enters the library only once its
reference has been verified -- so staining is covered at two levels, and the
difference between them has to stay visible: a catalogue entry says what a
stain shows, a method says how to do it.
"""
import pytest

from biointel import core_experiment as exp
from biointel import core_staining as st

METHOD_IDS = sorted(st.STAINING_METHODS)
MATERIAL_IDS = sorted(st.STAINING_MATERIALS)
CATALOGUE_IDS = [e["stain"] for e in st.STAIN_CATALOGUE]


# -- the full methods -------------------------------------------------------

@pytest.mark.parametrize("key", METHOD_IDS)
def test_method_is_complete(key):
    method = st.STAINING_METHODS[key]
    for field in ("name", "categories", "principle", "starting_material", "product",
                  "reagents", "equipment", "steps", "conditions", "controls",
                  "validation", "cost", "purity", "time_hours", "limitations",
                  "reference"):
        assert method[field] not in ("", [], None), f"{key}.{field} is empty"
    for step in method["steps"]:
        assert step["source"] in {"published", "general-practice"}


@pytest.mark.parametrize("key", METHOD_IDS)
def test_reference_is_checkable_or_says_why_not(key):
    """A pre-DOI paper still needs enough to find it, and a note saying so."""
    reference = st.STAINING_METHODS[key]["reference"]
    for field in ("authors", "title", "journal", "year"):
        assert reference.get(field), f"{key}: reference has no {field}"
    if not (reference.get("doi") or reference.get("pmid")):
        assert reference.get("note"), (
            f"{key}: reference has no DOI or PMID and no note explaining why")
        assert reference["year"] < 1950, \
            f"{key}: a modern reference must carry a DOI or PMID"


@pytest.mark.parametrize("key", METHOD_IDS)
def test_every_stain_requires_a_control_stained_in_the_same_run(key):
    """Stain intensity is not comparable between runs; a control is the only anchor."""
    controls = " ".join(st.STAINING_METHODS[key]["controls"]).lower()
    assert "same run" in controls or "same slide" in controls, \
        f"{key} does not require a control stained alongside"


def test_congo_red_rests_on_birefringence_not_colour():
    """Red in brightfield is not amyloid; green under crossed polarisers is."""
    method = st.STAINING_METHODS["congo_red"]
    assert "birefringence" in method["validation"].lower()
    assert "not sufficient" in method["validation"].lower()
    assert "not completely sensitive" in method["limitations"].lower()


def test_h_and_e_states_it_is_incompatible_with_immunofluorescence():
    assert "immunofluorescence" in st.STAINING_METHODS["haematoxylin_eosin"]["limitations"]


def test_h_and_e_does_not_claim_molecular_specificity():
    limitations = st.STAINING_METHODS["haematoxylin_eosin"]["limitations"].lower()
    assert "non-specifically" in limitations
    assert "immunostaining" in limitations


def test_the_gram_stain_names_what_it_cannot_classify():
    limitations = st.STAINING_METHODS["gram_stain"]["limitations"].lower()
    assert "mycobacteria" in limitations
    assert "acid-fast" in limitations
    assert "not a species" in limitations


def test_the_gram_stain_flags_the_step_that_decides_the_result():
    method = st.STAINING_METHODS["gram_stain"]
    assert "decides the result" in " ".join(s["text"] for s in method["steps"])
    assert "operator-dependent" in method["limitations"]


# -- the catalogue ----------------------------------------------------------

def test_the_catalogue_is_broad_enough_to_be_worth_having():
    assert len(st.STAIN_CATALOGUE) >= 40
    fields = {e["field"] for e in st.STAIN_CATALOGUE}
    assert {"histology", "neurohistology", "microbiology", "cell biology",
            "fluorescence", "gel"} <= fields


@pytest.mark.parametrize("entry", st.STAIN_CATALOGUE, ids=CATALOGUE_IDS)
def test_every_catalogue_entry_says_what_it_shows_and_what_it_looks_like(entry):
    assert entry["stain"] and entry["target"] and entry["result"]
    assert entry["field"]


@pytest.mark.parametrize("entry", st.STAIN_CATALOGUE, ids=CATALOGUE_IDS)
def test_a_named_method_actually_exists(entry):
    if entry["method"] is not None:
        assert entry["method"] in exp.METHODS, \
            f"{entry['stain']} points at {entry['method']}, which is not a method"


def test_no_catalogue_entry_is_duplicated():
    names = [e["stain"] for e in st.STAIN_CATALOGUE]
    assert len(names) == len(set(names))


@pytest.mark.parametrize("target,expected", [
    ("iron", "Perls' Prussian blue"),
    ("collagen", "Masson's trichrome"),
    ("amyloid", "Congo red"),
    ("glycogen", "Periodic acid–Schiff (PAS)"),
    ("myelin", "Luxol fast blue with cresyl violet (Klüver–Barrera)"),
    ("calcium", "Alizarin red S"),
    ("melanin", "Fontana-Masson"),
    ("fungi", "Grocott's methenamine silver (GMS)"),
    ("endospores", "Endospore stain (Schaeffer–Fulton)"),
    ("actin", "Phalloidin conjugate"),
])
def test_looking_up_what_to_use_finds_the_right_stain(target, expected):
    found = [e["stain"] for e in st.stains_for(target)]
    assert expected in found, f"{target!r} gave {found}"


def test_looking_up_a_stain_by_name_works():
    assert st.find_stain("congo")[0]["stain"] == "Congo red"
    assert st.find_stain("prussian")[0]["target"] == "ferric iron"


@pytest.mark.parametrize("empty", ["", "   "])
def test_an_empty_lookup_is_refused(empty):
    with pytest.raises(ValueError):
        st.stains_for(empty)
    with pytest.raises(ValueError):
        st.find_stain(empty)


def test_a_target_with_no_stain_returns_nothing_rather_than_a_guess():
    assert st.stains_for("unobtainium deposits") == []


# -- the advice wrapper -----------------------------------------------------

def test_stain_advice_separates_what_has_a_protocol_from_what_does_not():
    advice = exp.stain_advice("amyloid")
    assert [e["stain"] for e in advice["matches"]]
    assert "congo_red" in advice["with_protocol"]
    thioflavine = [e for e in advice["matches"] if "Thioflavine" in e["stain"]][0]
    assert thioflavine["method"] is None


def test_stain_advice_states_what_a_stain_cannot_tell_you():
    advice = exp.stain_advice("collagen")
    assert "not a specific molecule" in advice["limitations"]
    assert "immunostaining" in advice["limitations"]


# -- routing ----------------------------------------------------------------

ROUTING = [
    ("H and E stain a section", "haematoxylin_eosin"),
    ("which stain for amyloid", "congo_red"),
    ("gram stain a bacterial smear", "gram_stain"),
    ("stain myelin in brain sections", "luxol_fast_blue"),
]


@pytest.mark.parametrize("request_text,expected", ROUTING,
                         ids=[r for r, _ in ROUTING])
def test_a_staining_request_reaches_the_right_stain(request_text, expected):
    ranked = exp.rank_methods(exp.read_request(request_text, []))["ranked"]
    assert ranked[0]["method_key"] == expected, \
        f"ranked {[r['method_key'] for r in ranked[:3]]}"


def test_a_shared_family_category_does_not_flatten_the_ranking():
    """Every stain carries `staining`; the specific target must still decide."""
    scores = {}
    for text in ("which stain for amyloid", "gram stain a bacterial smear"):
        ranked = exp.rank_methods(exp.read_request(text, []))["ranked"]
        scores[text] = [r["score"] for r in ranked[:3]]
        assert scores[text][0] > scores[text][1], \
            f"{text!r} left the top two tied at {scores[text]}"


@pytest.mark.parametrize("key", METHOD_IDS)
def test_a_protocol_can_be_built_and_rendered(key):
    intent = exp.read_request("stain a section", [])
    markdown = exp.protocol_markdown(exp.build_protocol(key, intent))
    assert st.STAINING_METHODS[key]["name"] in markdown
    assert "role not recorded" not in markdown


@pytest.mark.parametrize("key", METHOD_IDS)
def test_safety_review_finds_the_hazards(key):
    review = exp.safety_review(key)
    assert review["hazards"], f"{key}: no hazard reached the safety review"
