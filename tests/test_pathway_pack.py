"""Building the databases offline, and carrying them between machines.

The point of these two features is that the data must not depend on a
server being reachable at the moment it is wanted. So the detection tests
rename every fixture to something meaningless: if recognition leaned on the
file name, a browser download saved as `download.txt` would not import, and
that is exactly the case this has to survive.
"""
import gzip
import json
import os
import zipfile

import pytest

from biointel import core_gene_ids as gene_ids
from biointel import core_pathway_db as pdb
from biointel import core_pathway_pack as pack
from tests.test_pathway_db import (
    GAF, OBO, REACTOME_MAPPING, REACTOME_PATHWAYS, REACTOME_RELATIONS,
    WIKIPATHWAYS_GMT, lines)
from tests.test_gene_ids import GENE_INFO


def write(folder, name, text, gz=False):
    path = os.path.join(str(folder), name)
    if gz:
        with gzip.open(path, "wt", encoding="utf-8") as handle:
            handle.write(text)
    else:
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
    return path


# --------------------------------------------------------------------------
# recognising a file by content
# --------------------------------------------------------------------------

@pytest.mark.parametrize("text,expected", [
    (REACTOME_MAPPING, "reactome_mapping"),
    (REACTOME_PATHWAYS, "reactome_pathways"),
    (REACTOME_RELATIONS, "reactome_relations"),
    (WIKIPATHWAYS_GMT, "gmt"),
    (GAF, "gaf"),
    (OBO, "obo"),
    (GENE_INFO, "gene_info"),
])
def test_each_format_is_recognised_from_its_content(tmp_path, text, expected):
    """Deliberately meaningless names: a browser may have saved the file as
    anything at all."""
    path = write(tmp_path, "download.txt", text)
    assert pack.identify(path) == expected


@pytest.mark.parametrize("text,expected", [
    (REACTOME_MAPPING, "reactome_mapping"),
    (GAF, "gaf"),
    (GENE_INFO, "gene_info"),
])
def test_recognition_sees_through_gzip(tmp_path, text, expected):
    path = write(tmp_path, "thing.bin", text, gz=True)
    assert pack.identify(path) == expected


def test_an_unrelated_file_is_not_forced_into_a_format(tmp_path):
    path = write(tmp_path, "notes.txt", "shopping list\nmilk\nbread\n")
    assert pack.identify(path) is None


def test_an_empty_file_is_not_a_format(tmp_path):
    assert pack.identify(write(tmp_path, "empty.txt", "")) is None


def test_a_mapping_file_is_not_mistaken_for_a_gene_set(tmp_path):
    """Both are tab-separated with several fields; the Reactome identifier
    is what tells them apart."""
    assert pack.identify(write(tmp_path, "a", REACTOME_MAPPING)) \
        == "reactome_mapping"
    assert pack.identify(write(tmp_path, "b", WIKIPATHWAYS_GMT)) == "gmt"


def test_a_gaf_with_its_header_stripped_is_still_a_gaf(tmp_path):
    body = "\n".join(r for r in GAF.splitlines() if not r.startswith("!"))
    assert pack.identify(write(tmp_path, "c", body + "\n")) == "gaf"


def test_the_identifier_type_is_read_from_the_column_not_the_name(tmp_path):
    numeric = write(tmp_path, "whatever.txt", REACTOME_MAPPING)
    assert pack._reactome_identifier_type(numeric) == "NCBI Gene ID"
    accessions = REACTOME_MAPPING.replace("7157\t", "P04637\t") \
        .replace("4193\t", "Q00987\t").replace("1026\t", "P38936\t") \
        .replace("581\t", "Q07812\t").replace("836\t", "P42574\t") \
        .replace("842\t", "P55211\t")
    assert pack._reactome_identifier_type(
        write(tmp_path, "other.txt", accessions)) == "UniProt accession"


def test_a_survey_lists_what_it_could_not_place(tmp_path):
    write(tmp_path, "one.txt", REACTOME_MAPPING)
    write(tmp_path, "two.txt", "nothing useful here\n")
    found = {f["name"]: f for f in pack.survey(str(tmp_path))}
    assert found["one.txt"]["format"] == "reactome_mapping"
    assert found["two.txt"]["format"] is None
    assert found["two.txt"]["description"] == "not recognised"
    assert found["one.txt"]["bytes"] > 0


def test_a_missing_folder_is_an_error_not_an_empty_survey():
    with pytest.raises(pack.PackError):
        pack.survey("/no/such/folder/anywhere")


# --------------------------------------------------------------------------
# building from a folder, with no network
# --------------------------------------------------------------------------

@pytest.fixture
def downloads(tmp_path):
    """A folder as it looks after downloading everything by hand."""
    folder = tmp_path / "downloads"
    folder.mkdir()
    write(folder, "NCBI2Reactome_All_Levels.txt", REACTOME_MAPPING)
    write(folder, "ReactomePathways.txt", REACTOME_PATHWAYS)
    write(folder, "ReactomePathwaysRelation.txt", REACTOME_RELATIONS)
    write(folder, "wikipathways-20261110-gmt-Homo_sapiens.gmt",
          WIKIPATHWAYS_GMT)
    write(folder, "go-basic.obo", OBO)
    write(folder, "HUMAN-uniprot.gaf.gz", GAF, gz=True)
    write(folder, "Homo_sapiens.gene_info.gz", GENE_INFO, gz=True)
    return folder


def test_a_folder_of_files_builds_the_whole_database(tmp_path, downloads):
    store_path = str(tmp_path / "p.sqlite")
    ids_path = str(tmp_path / "i.sqlite")
    result = pack.import_folder(str(downloads), store_path, ids_path)
    assert result["errors"] == []
    with pdb.PathwayStore(store_path) as store:
        assert {s["name"] for s in store.sources()} == {"Reactome",
                                                        "WikiPathways", "GO"}
        assert store.pathways_for_gene("7157")
        assert store.pathways_for_gene("TP53")
    with gene_ids.IdentifierIndex(ids_path) as index:
        assert index.resolve("TP53")["official"][0]["gene_id"] == "7157"


def test_renamed_files_import_just_as_well(tmp_path):
    """The case this feature exists for: files obtained any way at all."""
    folder = tmp_path / "from_a_usb_stick"
    folder.mkdir()
    write(folder, "file1", REACTOME_MAPPING)
    write(folder, "file2", REACTOME_PATHWAYS)
    write(folder, "file3", REACTOME_RELATIONS)
    store_path = str(tmp_path / "p.sqlite")
    result = pack.import_folder(str(folder), store_path)
    assert result["errors"] == []
    with pdb.PathwayStore(store_path) as store:
        hits = store.pathways_for_gene("7157", species="Homo sapiens")
        assert {h.pid for h in hits} == {"R-HSA-69563", "R-HSA-69481",
                                         "R-HSA-1640170"}
        assert store.pathway("Reactome", "R-HSA-1640170").name == "Cell Cycle"
        assert store.ancestors("Reactome", "R-HSA-69563")


def test_go_terms_are_named_because_the_ontology_is_read_first(tmp_path,
                                                               downloads):
    store_path = str(tmp_path / "p.sqlite")
    pack.import_folder(str(downloads), store_path)
    with pdb.PathwayStore(store_path) as store:
        assert store.pathway("GO", "GO:0006915").name == "apoptotic process"


def test_the_membership_rows_record_which_identifier_they_came_from(
        tmp_path, downloads):
    store_path = str(tmp_path / "p.sqlite")
    pack.import_folder(str(downloads), store_path)
    with pdb.PathwayStore(store_path) as store:
        hit = store.pathways_for_gene("7157", species="Homo sapiens")[0]
        assert hit.id_type == "NCBI Gene ID"


def test_a_folder_with_nothing_usable_says_what_was_expected(tmp_path):
    folder = tmp_path / "wrong"
    folder.mkdir()
    write(folder, "readme.txt", "hello\n")
    with pytest.raises(pack.PackError) as caught:
        pack.import_folder(str(folder), str(tmp_path / "p.sqlite"))
    message = str(caught.value)
    assert "go-basic.obo" in message and "gene_info" in message
    assert "in any name, plain or gzipped" in message


def test_one_bad_file_does_not_discard_the_good_ones(tmp_path, downloads):
    broken = downloads / "broken.gmt"
    broken.write_text("Name\tDesc\tA\tB\tC\tD\tE\n", encoding="utf-8")
    store_path = str(tmp_path / "p.sqlite")
    result = pack.import_folder(str(downloads), store_path)
    with pdb.PathwayStore(store_path) as store:
        assert store.pathways_for_gene("7157")


def test_importing_twice_replaces_rather_than_doubling(tmp_path, downloads):
    store_path = str(tmp_path / "p.sqlite")
    for _ in range(2):
        pack.import_folder(str(downloads), store_path)
    with pdb.PathwayStore(store_path) as store:
        assert store.pathway("WikiPathways", "WP254").size == 6
        hits = store.pathways_for_gene("7157", species="Homo sapiens")
        assert len(hits) == 3


def test_import_needs_no_network_at_all(tmp_path, downloads, monkeypatch):
    """If anything here reached out, this would raise instead of importing."""
    import requests

    def forbidden(*a, **k):
        raise AssertionError("import_folder must not touch the network")

    monkeypatch.setattr(requests, "get", forbidden)
    monkeypatch.setattr(requests.Session, "get", forbidden)
    result = pack.import_folder(str(downloads), str(tmp_path / "p.sqlite"))
    assert result["errors"] == []


# --------------------------------------------------------------------------
# packs
# --------------------------------------------------------------------------

@pytest.fixture
def built(tmp_path, downloads):
    store_path = str(tmp_path / "built" / "pathways.sqlite")
    ids_path = str(tmp_path / "built" / "gene_identifiers.sqlite")
    pack.import_folder(str(downloads), store_path, ids_path)
    return store_path, ids_path


def test_a_pack_holds_both_databases_and_a_manifest(tmp_path, built):
    store_path, ids_path = built
    target = str(tmp_path / "pathways_pack.zip")
    result = pack.export_pack(target, store_path, ids_path)
    with zipfile.ZipFile(target) as archive:
        assert set(archive.namelist()) == {"pathways.sqlite",
                                           "gene_identifiers.sqlite",
                                           "manifest.json"}
    assert result["bytes"] > 0


def test_the_manifest_says_what_is_inside_and_under_what_terms(tmp_path, built):
    store_path, ids_path = built
    target = str(tmp_path / "p.zip")
    pack.export_pack(target, store_path, ids_path)
    manifest = pack.read_manifest(target)
    names = {s["name"] for s in manifest["sources"]}
    assert {"Reactome", "WikiPathways", "GO"} <= names
    assert any(n.startswith("NCBI Gene") for n in names)
    assert "Creative Commons" in manifest["licences"]["Reactome"]
    assert "not subject to copyright" in manifest["licences"]["NCBI Gene"]
    assert manifest["written_utc"].endswith("Z")


def test_the_manifest_states_that_no_kegg_content_is_inside(tmp_path, built):
    store_path, ids_path = built
    target = str(tmp_path / "p.zip")
    pack.export_pack(target, store_path, ids_path)
    manifest = pack.read_manifest(target)
    assert "KEGG" in manifest["note"]
    assert "Pathway Solutions" in manifest["note"]
    assert not any("KEGG" in s["name"] for s in manifest["sources"])


def test_every_file_in_a_pack_carries_a_checksum(tmp_path, built):
    store_path, ids_path = built
    target = str(tmp_path / "p.zip")
    manifest = pack.export_pack(target, store_path, ids_path)["manifest"]
    assert len(manifest["contents"]) == 2
    for entry in manifest["contents"]:
        assert len(entry["sha256"]) == 64
        assert entry["bytes"] > 0


def test_a_pack_restores_onto_a_machine_that_has_nothing(tmp_path, built):
    store_path, ids_path = built
    target = str(tmp_path / "p.zip")
    pack.export_pack(target, store_path, ids_path)

    fresh = tmp_path / "other_machine"
    new_store = str(fresh / "pathways.sqlite")
    new_ids = str(fresh / "gene_identifiers.sqlite")
    result = pack.import_pack(target, new_store, new_ids)
    assert len(result["restored"]) == 2

    with pdb.PathwayStore(new_store) as store:
        hits = store.pathways_for_gene("7157", species="Homo sapiens")
        assert {h.pid for h in hits} == {"R-HSA-69563", "R-HSA-69481",
                                         "R-HSA-1640170"}
    with gene_ids.IdentifierIndex(new_ids) as index:
        assert index.resolve("TP53")["official"][0]["gene_id"] == "7157"


def test_a_damaged_pack_replaces_nothing(tmp_path, built):
    """A half-restored database is worse than none, so the checksums are
    checked before anything is swapped in."""
    store_path, ids_path = built
    target = str(tmp_path / "p.zip")
    pack.export_pack(target, store_path, ids_path)

    # Rewrite one member with different bytes, keeping the manifest.
    manifest = pack.read_manifest(target)
    tampered = str(tmp_path / "tampered.zip")
    with zipfile.ZipFile(target) as source, \
            zipfile.ZipFile(tampered, "w") as out:
        for name in source.namelist():
            data = source.read(name)
            if name == "pathways.sqlite":
                data = data + b"junk"
            out.writestr(name, data)

    fresh = tmp_path / "victim"
    new_store = str(fresh / "pathways.sqlite")
    with pytest.raises(pack.PackError) as caught:
        pack.import_pack(tampered, new_store)
    assert "checksum" in str(caught.value)
    assert "nothing has been replaced" in str(caught.value)
    assert not os.path.exists(new_store)
    assert not os.path.exists(new_store + ".incoming")


def test_a_pack_cannot_write_outside_the_chosen_paths(tmp_path, built):
    """Entry names come from the zip; the paths written to do not."""
    store_path, _ = built
    nasty = str(tmp_path / "nasty.zip")
    with zipfile.ZipFile(nasty, "w") as out:
        out.writestr("manifest.json", json.dumps({"contents": []}))
        out.writestr("../../escaped.txt", "should never be written")
        out.writestr("/etc/passwd", "nor this")
        with open(store_path, "rb") as handle:
            out.writestr("pathways.sqlite", handle.read())
    destination = str(tmp_path / "safe" / "pathways.sqlite")
    result = pack.import_pack(nasty, destination)
    assert result["restored"] == [destination]
    assert not os.path.exists(str(tmp_path / "escaped.txt"))
    assert not os.path.exists(str(tmp_path.parent / "escaped.txt"))


def test_a_zip_that_is_not_a_pack_says_so(tmp_path):
    plain = str(tmp_path / "holiday.zip")
    with zipfile.ZipFile(plain, "w") as out:
        out.writestr("photo.jpg", "not really a photo")
    with pytest.raises(pack.PackError) as caught:
        pack.read_manifest(plain)
    assert "not a BIOINTELLIGENCE pathway pack" in str(caught.value)


def test_a_file_that_is_not_a_zip_says_so(tmp_path):
    path = str(tmp_path / "text.zip")
    open(path, "w").write("hello")
    with pytest.raises(pack.PackError):
        pack.read_manifest(path)


def test_exporting_with_no_database_explains_what_to_do_first(tmp_path):
    with pytest.raises(pack.PackError) as caught:
        pack.export_pack(str(tmp_path / "x.zip"),
                         str(tmp_path / "missing.sqlite"))
    assert "Download or import one first" in str(caught.value)


def test_a_failed_export_leaves_no_half_file(tmp_path, built):
    store_path, _ = built
    target = str(tmp_path / "blocked" / "p.zip")
    os.makedirs(os.path.dirname(target))
    os.makedirs(target)          # a directory where the file should go
    with pytest.raises(pack.PackError):
        pack.export_pack(target, store_path)
    assert not os.path.exists(target + ".part")


def test_a_pack_can_be_described_before_it_is_restored(tmp_path, built):
    store_path, ids_path = built
    target = str(tmp_path / "p.zip")
    pack.export_pack(target, store_path, ids_path)
    text = pack.describe_pack(pack.read_manifest(target))
    assert "Reactome" in text
    assert "memberships" in text
    assert "KEGG" in text


def test_the_pack_round_trip_needs_no_network(tmp_path, built, monkeypatch):
    import requests

    def forbidden(*a, **k):
        raise AssertionError("packing must not touch the network")

    monkeypatch.setattr(requests, "get", forbidden)
    monkeypatch.setattr(requests.Session, "get", forbidden)
    store_path, ids_path = built
    target = str(tmp_path / "p.zip")
    pack.export_pack(target, store_path, ids_path)
    pack.import_pack(target, str(tmp_path / "back" / "pathways.sqlite"))
