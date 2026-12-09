"""KEGG gene-to-pathway lookup.

KEGG is reached over the network, which this build environment cannot do, so
the responses below are the tab-delimited text the KEGG REST documentation
describes for `find`, `link` and `list`. The parsing is what is tested here;
that the live service answers is not, and the panel reports a reachability
failure rather than an empty result.
"""
import pytest

from biointel import core_kegg as kegg


class _Reply:
    def __init__(self, text="", status=200):
        self.text = text
        self.status_code = status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


@pytest.fixture
def kegg_service(monkeypatch):
    """Serve canned KEGG responses and record the paths that were requested."""
    calls = []
    replies = {}

    def fake_get(url, **kw):
        path = url.replace(kegg.BASE + "/", "")
        calls.append(path)
        return _Reply(replies.get(path, ""), 200 if path in replies else 404)

    monkeypatch.setattr(kegg.requests, "get", fake_get)
    kegg._NAME_CACHE.clear()
    return {"calls": calls, "replies": replies}


FIND_TP53 = (
    "hsa:7157\tTP53, BCC7, BMFS5, LFS1, P53, TRP53; tumor protein p53\n"
    "hsa:7158\tTP53BP1, 53BP1; TP53 binding protein 1\n")

LINK_PATHWAY = (
    "hsa:7157\tpath:hsa04115\n"
    "hsa:7157\tpath:hsa04110\n"
    "hsa:7157\tpath:hsa05200\n")

LIST_PATHWAY = (
    "hsa04115\tp53 signaling pathway - Homo sapiens (human)\n"
    "hsa04110\tCell cycle - Homo sapiens (human)\n"
    "hsa05200\tPathways in cancer - Homo sapiens (human)\n")


def test_a_symbol_resolves_to_its_kegg_entry(kegg_service):
    kegg_service["replies"]["find/hsa/TP53"] = FIND_TP53
    hits = kegg.resolve_gene("TP53")
    assert hits[0]["entry"] == "hsa:7157"
    assert "TP53" in hits[0]["symbols"]
    assert hits[0]["exact"] is True


def test_an_exact_symbol_match_outranks_a_text_match(kegg_service):
    kegg_service["replies"]["find/hsa/TP53"] = (
        "hsa:7158\tTP53BP1, 53BP1; TP53 binding protein 1\n"
        "hsa:7157\tTP53, P53; tumor protein p53\n")
    hits = kegg.resolve_gene("TP53")
    assert hits[0]["entry"] == "hsa:7157", \
        "the gene the user typed must not be buried under keyword matches"


def test_entries_from_other_organisms_are_dropped(kegg_service):
    kegg_service["replies"]["find/hsa/TP53"] = (
        "mmu:22059\tTrp53; transformation related protein 53\n"
        "hsa:7157\tTP53; tumor protein p53\n")
    assert [h["entry"] for h in kegg.resolve_gene("TP53")] == ["hsa:7157"]


def test_the_organism_search_falls_back_to_the_documented_one(kegg_service):
    """find/<org>/<query> is inferred from the documented pattern, so a miss
    must retry the form KEGG documents with an example."""
    kegg_service["replies"]["find/genes/TP53"] = FIND_TP53
    hits = kegg.resolve_gene("TP53")
    assert hits[0]["entry"] == "hsa:7157"
    assert "find/hsa/TP53" in kegg_service["calls"]
    assert "find/genes/TP53" in kegg_service["calls"]


def test_pathways_for_an_entry_are_named_not_just_numbered(kegg_service):
    kegg_service["replies"]["link/pathway/hsa:7157"] = LINK_PATHWAY
    kegg_service["replies"]["list/pathway/hsa"] = LIST_PATHWAY
    found = kegg.pathways_for_entry("hsa:7157")
    assert {p["id"] for p in found} == {"hsa04115", "hsa04110", "hsa05200"}
    names = {p["id"]: p["name"] for p in found}
    assert names["hsa04115"] == "p53 signaling pathway"
    assert " - Homo sapiens" not in names["hsa04110"]


def test_every_kegg_result_carries_the_licence_note(kegg_service):
    kegg_service["replies"]["link/pathway/hsa:7157"] = LINK_PATHWAY
    kegg_service["replies"]["list/pathway/hsa"] = LIST_PATHWAY
    for record in kegg.pathways_for_entry("hsa:7157"):
        assert "not a public database" in record["licence"]


def test_a_malformed_entry_is_rejected_before_any_request(kegg_service):
    with pytest.raises(ValueError) as caught:
        kegg.pathways_for_entry("TP53")
    assert "hsa:7157" in str(caught.value)
    assert kegg_service["calls"] == []


def test_a_malformed_pathway_id_is_rejected(kegg_service):
    with pytest.raises(ValueError):
        kegg.genes_in_pathway("p53 signaling")


def test_a_gene_with_no_kegg_entry_says_so_plainly(kegg_service):
    result = kegg.lookup("NOT_A_GENE")
    assert result["pathways"] == []
    assert "no hsa gene matching" in result["note"]


def test_an_inexact_match_is_flagged_in_the_result(kegg_service):
    kegg_service["replies"]["find/hsa/P53"] = (
        "hsa:7157\tTP53, BCC7; tumor protein p53\n")
    kegg_service["replies"]["link/pathway/hsa:7157"] = LINK_PATHWAY
    kegg_service["replies"]["list/pathway/hsa"] = LIST_PATHWAY
    result = kegg.lookup("P53")
    assert result["exact_symbol_match"] is False
    assert "closest keyword match" in result["note"]


def test_a_network_failure_explains_that_only_kegg_needs_the_internet(monkeypatch):
    def boom(url, **kw):
        raise kegg.requests.RequestException("no route to host")

    monkeypatch.setattr(kegg.requests, "get", boom)
    with pytest.raises(RuntimeError) as caught:
        kegg.resolve_gene("TP53")
    message = str(caught.value)
    assert "could not be reached" in message
    assert "local databases still work" in message


def test_genes_in_a_pathway_come_back_as_symbols(kegg_service):
    kegg_service["replies"]["link/hsa/hsa04115"] = (
        "path:hsa04115\thsa:7157\npath:hsa04115\thsa:1026\n")
    kegg_service["replies"]["list/hsa:7157+hsa:1026"] = (
        "hsa:7157\tTP53, P53; tumor protein p53\n"
        "hsa:1026\tCDKN1A, CAP20, P21; cyclin dependent kinase inhibitor 1A\n")
    assert kegg.genes_in_pathway("hsa04115") == ["CDKN1A", "TP53"]


def test_the_species_map_covers_the_applications_own_species_list():
    from biointel import services
    for _, taxon in services.COMMON_SPECIES:
        assert taxon in kegg.ORGANISM_BY_TAXON, \
            f"taxon {taxon} is offered elsewhere but has no KEGG organism code"


def test_pathway_names_are_held_in_memory_only(kegg_service):
    """A per-process dict is a convenience; a file on disk would be a copy of
    KEGG content, which its licence does not allow."""
    kegg_service["replies"]["list/pathway/hsa"] = LIST_PATHWAY
    kegg.pathway_names("hsa")
    kegg.pathway_names("hsa")
    assert kegg_service["calls"].count("list/pathway/hsa") == 1
    source = open(kegg.__file__, encoding="utf-8").read()
    for writer in ("open(", "sqlite3", "pickle", "to_csv", "json.dump"):
        assert writer not in source, \
            f"{writer} in the KEGG module would mean storing KEGG content"
