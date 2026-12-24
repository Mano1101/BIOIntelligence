"""Symbol to gene id, so a typed symbol can reach a database keyed on ids.

The fixture is NCBI gene_info as published: a header line naming the
columns, then one line per GeneID with pipe-separated synonyms and dbXrefs.
The last two rows exist to make the ambiguous cases real -- EGFR's official
symbol appears in another gene's alias list, and PAP is an alias shared by
two unrelated genes.
"""
import pytest

from biointel import core_gene_ids as ids

GENE_INFO = """\
#tax_id\tGeneID\tSymbol\tLocusTag\tSynonyms\tdbXrefs\tchromosome\tmap_location\tdescription\ttype_of_gene\tSymbol_from_nomenclature_authority\tFull_name_from_nomenclature_authority\tNomenclature_status\tOther_designations\tModification_date\tFeature_type
9606\t7157\tTP53\t-\tBCC7|BMFS5|LFS1|P53|TRP53\tMIM:191170|HGNC:HGNC:11998|Ensembl:ENSG00000141510|UniProtKB:P04637\t17\t17p13.1\ttumor protein p53\tprotein-coding\tTP53\ttumor protein p53\tO\tcellular tumor antigen p53\t20260101\t-
9606\t1956\tEGFR\t-\tERBB|ERBB1|HER1|mENA|PIG61\tMIM:131550|HGNC:HGNC:3236|UniProtKB:P00533\t7\t7p11.2\tepidermal growth factor receptor\tprotein-coding\tEGFR\tepidermal growth factor receptor\tO\tproto-oncogene c-ErbB-1\t20260101\t-
9606\t4193\tMDM2\t-\tACTFS|HDMX|hdm2\tMIM:164785|HGNC:HGNC:6973|UniProtKB:Q00987\t12\t12q15\tMDM2 proto-oncogene\tprotein-coding\tMDM2\tMDM2 proto-oncogene\tO\tE3 ubiquitin-protein ligase Mdm2\t20260101\t-
9606\t55\tACPP\t-\tACP-3|ACP3|PAP\tMIM:171790|HGNC:HGNC:125\t3\t3q22.1\tacid phosphatase 3\tprotein-coding\tACP3\tacid phosphatase 3\tO\tprostatic acid phosphatase\t20260101\t-
9606\t5069\tPAPPA\t-\tASBA|DIPLA1|IGFBP-4ase|PAP|PAPA\tMIM:176385|HGNC:HGNC:8602\t9\t9q33.1\tpappalysin 1\tprotein-coding\tPAPPA\tpappalysin 1\tO\tpappalysin-1\t20260101\t-
9606\t2066\tERBB4\t-\tALS19|HER4|p180erbB4\tMIM:600543|HGNC:HGNC:3432\t2\t2q34\terb-b2 receptor tyrosine kinase 4\tprotein-coding\tERBB4\terb-b2 receptor tyrosine kinase 4\tO\treceptor tyrosine-protein kinase erbB-4\t20260101\t-
10090\t22059\tTrp53\t-\tbfy|bhy|p44|p53\tMGI:MGI:98834\t11\t11 B2\ttransformation related protein 53\tprotein-coding\tTrp53\ttransformation related protein 53\tO\tcellular tumor antigen p53\t20260101\t-
"""


def lines(text):
    return text.splitlines()


@pytest.fixture
def index(tmp_path):
    with ids.IdentifierIndex(str(tmp_path / "ids.sqlite")) as handle:
        handle.load_gene_info(lines(GENE_INFO), taxon=9606,
                              file_name="Homo_sapiens.gene_info.gz")
        yield handle


def test_the_header_line_decides_the_columns(index):
    assert index.count(9606) == 6


def test_a_file_whose_header_is_missing_a_column_is_refused(tmp_path):
    bad = "#tax_id\tSymbol\tdescription\n9606\tTP53\ttumor protein p53\n"
    with ids.IdentifierIndex(str(tmp_path / "b.sqlite")) as handle:
        with pytest.raises(ValueError) as caught:
            handle.load_gene_info(lines(bad), taxon=9606)
    assert "GeneID" in str(caught.value)


def test_a_file_with_no_header_is_refused(tmp_path):
    with ids.IdentifierIndex(str(tmp_path / "c.sqlite")) as handle:
        with pytest.raises(ValueError) as caught:
            handle.load_gene_info(iter([]), taxon=9606)
    assert "no header" in str(caught.value)


def test_rows_for_another_species_are_not_loaded(index):
    """The mouse row in the fixture must not join the human index."""
    assert index.resolve("Trp53")["official"] == []


def test_an_official_symbol_resolves_to_its_gene_id(index):
    result = index.resolve("TP53")
    assert [e["gene_id"] for e in result["official"]] == ["7157"]
    assert result["aliases"] == []
    assert result["ambiguous"] is False
    assert "official symbol for gene 7157" in result["note"]


def test_the_uniprot_accession_is_pulled_out_of_dbxrefs(index):
    assert index.resolve("TP53")["official"][0]["uniprot"] == "P04637"


def test_an_hgnc_crossref_with_a_colon_in_its_value_is_not_mistaken_for_uniprot(index):
    """dbXrefs entries look like HGNC:HGNC:11998, so a naive split would read
    the second HGNC as the value."""
    assert index.resolve("ACPP")["official"][0]["uniprot"] == ""


def test_every_identifier_a_database_might_use_is_offered(index):
    assert index.resolve("TP53")["identifiers"] == ["7157", "TP53", "P04637"]


def test_a_gene_id_resolves_to_itself(index):
    assert index.resolve("7157")["official"][0]["symbol"] == "TP53"


def test_an_accession_resolves_to_the_gene(index):
    assert index.resolve("P04637")["official"][0]["symbol"] == "TP53"


def test_lookups_ignore_case(index):
    assert index.resolve("tp53")["official"][0]["gene_id"] == "7157"


def test_an_alias_is_a_candidate_not_a_resolution(index):
    result = index.resolve("P53")
    assert result["official"] == []
    assert [e["symbol"] for e in result["aliases"]] == ["TP53"]
    assert "not an official symbol" in result["note"]
    assert "Confirm" in result["note"]


def test_an_alias_shared_by_two_genes_is_reported_as_a_choice(index):
    """PAP is an unofficial name for both ACPP and PAPPA. Picking one would
    put the wrong gene's pathways on screen with no sign anything happened."""
    result = index.resolve("PAP")
    assert result["official"] == []
    assert {e["symbol"] for e in result["aliases"]} == {"ACPP", "PAPPA"}
    assert result["ambiguous"] is True
    assert "2 different genes" in result["note"]
    assert "the pathways differ" in result["note"]


def test_an_official_symbol_wins_over_the_same_text_as_an_alias(index):
    """HER4 is ERBB4's alias; ERBB4 is its own official symbol. A query for
    the official symbol must not come back as a candidate list."""
    result = index.resolve("ERBB4")
    assert [e["gene_id"] for e in result["official"]] == ["2066"]
    assert result["aliases"] == []


def test_an_unknown_string_is_passed_through_rather_than_corrected(index):
    result = index.resolve("NOT_A_GENE")
    assert result["official"] == [] and result["aliases"] == []
    assert "used as typed" in result["note"]
    assert result["identifiers"] == []


def test_a_blank_query_is_rejected(index):
    with pytest.raises(ValueError):
        index.resolve("  ")


def test_prefix_search_offers_suggestions(index):
    found = index.search("ERB")
    assert [e["symbol"] for e in found] == ["ERBB4"]


def test_two_species_live_side_by_side(tmp_path):
    with ids.IdentifierIndex(str(tmp_path / "two.sqlite")) as handle:
        handle.load_gene_info(lines(GENE_INFO), taxon=9606)
        handle.load_gene_info(lines(GENE_INFO), taxon=10090)
        assert handle.taxa() == [9606, 10090]
        assert handle.resolve("TP53", taxon=9606)["official"]
        assert handle.resolve("TP53", taxon=10090)["official"] == []
        assert handle.resolve("Trp53", taxon=10090)["official"][0]["gene_id"] \
            == "22059"


def test_the_source_record_names_the_file_and_its_terms(index):
    entry = index.sources()[0]
    assert entry["file"] == "Homo_sapiens.gene_info.gz"
    assert entry["n_genes"] == 6
    assert "not subject to copyright" in entry["licence"]
    assert entry["retrieved_utc"].endswith("Z")


def test_every_species_offered_elsewhere_has_a_gene_info_file():
    from biointel import services
    for _, taxon in services.COMMON_SPECIES:
        assert taxon in ids.GENE_INFO_FILES, \
            f"taxon {taxon} is offered in the species menu but has no gene_info file"
        url = ids.gene_info_url(taxon)
        assert url.startswith(ids.NCBI_GENE_INFO_BASE)
        assert url.endswith(".gene_info.gz")


def test_an_unconfigured_species_says_so_instead_of_building_a_bad_url():
    with pytest.raises(ValueError) as caught:
        ids.gene_info_url(99999)
    assert "99999" in str(caught.value)
