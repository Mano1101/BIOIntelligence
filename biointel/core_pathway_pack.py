"""Keeping the pathway databases: build them from files you already have,
and carry the result between machines.

Two things this module exists for.

**The data may not be downloadable where you are.** A publisher's server can
be down, a release can be withdrawn, an institutional firewall can block the
host, and a file that was there last year may not be there next year. So the
importers must not be reachable only through the downloader. `identify` reads
a file and says what format it is from its *content*, so a folder of files
obtained any way at all -- a browser, a colleague's USB stick, an
institutional mirror -- can be imported with the network switched off.
Detection is by content rather than by name because a file that has been
renamed, or saved by a browser as `download.txt`, is still the same file.

**A database built once should never need building again.** `export_pack`
writes the finished SQLite databases into a single zip with a manifest: what
is inside, which release, when it was built, under which licence, and a
SHA-256 for each file. `import_pack` puts them back. Download once on a
machine that has the internet, keep the pack, restore it on any machine
afterwards, for as long as you like.

The manifest carries each source's licence text with it, because a pack that
travels separately from the application still has to say what its contents
are and under what terms they may be used. Reactome, WikiPathways, the Gene
Ontology and NCBI Gene all permit redistribution; a pack never contains KEGG
content, because the store it is made from never does.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import time
import zipfile

from . import core_gene_ids as gene_ids
from . import core_pathway_db as pdb
from . import core_pathway_download as pdl

MANIFEST = "manifest.json"
PACK_FORMAT = 1

#: What a pack may hold. Nothing else is written, and nothing else is read
#: back out -- a zip is untrusted input and an entry outside this set is
#: ignored rather than extracted.
PACK_MEMBERS = {"pathways.sqlite": "pathway", "gene_identifiers.sqlite": "identifiers"}


class PackError(RuntimeError):
    """A pack could not be written, or is not a pack."""


# --------------------------------------------------------------------------
# recognising a file by what is in it
# --------------------------------------------------------------------------

#: Ordered because the checks are not mutually exclusive: a Reactome mapping
#: row and a GMT row are both "tab-separated with three or more fields".
FORMATS = ("gene_info", "gaf", "obo", "reactome_relations", "reactome_pathways",
           "reactome_mapping", "gmt")

DESCRIPTIONS = {
    "reactome_mapping": "Reactome gene-to-pathway membership",
    "reactome_pathways": "Reactome pathway names",
    "reactome_relations": "Reactome pathway hierarchy",
    "gmt": "GMT pathway gene sets (WikiPathways and others)",
    "gaf": "Gene Ontology annotations",
    "obo": "Gene Ontology terms and hierarchy",
    "gene_info": "NCBI gene symbols, aliases and identifiers",
}


def _sample(path, limit=40):
    """The first data lines of a file, gzipped or not."""
    rows = []
    try:
        with pdl.open_maybe_gzip(path) as handle:
            for line in handle:
                rows.append(line.rstrip("\n").rstrip("\r"))
                if len(rows) >= limit:
                    break
    except (OSError, EOFError, UnicodeError) as exc:
        raise PackError(f"{os.path.basename(path)} could not be read: {exc}")
    return rows


def identify(path: str) -> str | None:
    """What format a file is, read from its content. None if unrecognised."""
    rows = _sample(path)
    if not rows:
        return None
    joined = "\n".join(rows[:20])

    if joined.lstrip().startswith("format-version:") or "[Term]" in joined:
        return "obo"
    if rows[0].startswith("!gaf-version") or any(
            r.startswith("!gaf-version") for r in rows[:5]):
        return "gaf"

    header = next((r for r in rows if r.startswith("#")), "")
    if "GeneID" in header and "Symbol" in header and "\t" in header:
        return "gene_info"

    data = [r for r in rows if r and not r.startswith(("#", "!"))]
    if not data:
        return None
    split = [r.split("\t") for r in data]

    def column_is_reactome(i):
        """Every value present in column i is a Reactome stable id.

        An all-empty column must not qualify: `all()` over nothing is true,
        and a GAF's empty "With (or) From" column would otherwise make the
        file look like a Reactome mapping.
        """
        values = [p[i].strip() for p in split if i < len(p)]
        filled = [v for v in values if v]
        return bool(filled) and all(pdb.REACTOME_ID.match(v) for v in filled)

    widths = {len(p) for p in split}
    if column_is_reactome(0):
        if all(len(p) >= 2 for p in split) and column_is_reactome(1):
            return "reactome_relations"
        if max(widths) <= 4:
            return "reactome_pathways"
    if any(column_is_reactome(i) for i in range(1, min(8, max(widths)))):
        return "reactome_mapping"

    # A GAF whose header has been stripped is still fixed-width with a GO id
    # in column 5. Checked before GMT, which a 17-column file also matches.
    if max(widths) >= 15 and any(
            pdb.GO_ID.match(p[pdb.GAF_GO].strip())
            for p in split if len(p) > pdb.GAF_GO):
        return "gaf"

    # GMT: name, description, then members. Ragged by design, and a pathway
    # with no members left in the release gives a two-field row, so the test
    # is on the shape of most rows rather than the narrowest one.
    with_members = sum(1 for p in split if len(p) >= 3)
    if max(widths) > 4 and with_members >= 0.5 * len(split):
        return "gmt"
    return None


def survey(folder: str) -> list[dict]:
    """Every importable file in a folder, with what each one is.

    Unreadable and unrecognised files are listed with `format: None` rather
    than skipped silently, so a folder that looks right but imports nothing
    can be explained instead of just failing.
    """
    if not os.path.isdir(folder):
        raise PackError(f"{folder} is not a folder.")
    found = []
    for name in sorted(os.listdir(folder)):
        path = os.path.join(folder, name)
        if not os.path.isfile(path) or name.endswith((".part", ".sqlite")):
            continue
        try:
            kind = identify(path)
            problem = ""
        except PackError as exc:
            kind, problem = None, str(exc)
        found.append({
            "name": name, "path": path, "format": kind,
            "description": DESCRIPTIONS.get(kind, "not recognised"),
            "bytes": os.path.getsize(path), "problem": problem,
        })
    return found


def _reactome_identifier_type(path) -> str:
    """Whether a mapping file is keyed on gene ids or accessions.

    Read from the first column's content, not the file name, so a renamed
    download still lands with the right label on every membership row.
    """
    rows = [r for r in _sample(path) if r and not r.startswith("#")]
    first = [r.split("\t")[0].strip() for r in rows if "\t" in r]
    if not first:
        return "unknown"
    if all(v.isdigit() for v in first if v):
        return "NCBI Gene ID"
    if sum(bool(gene_ids.UNIPROT.match(v)) for v in first) >= 0.6 * len(first):
        return "UniProt accession"
    return "gene symbol"


def import_folder(folder: str, store_path: str, ids_path: str = "",
                  taxon: int = 9606, include_weak_evidence: bool = False,
                  replace: bool = True, progress=None) -> dict:
    """Build the databases from files already on disk. No network at all.

    Order matters: the ontology is read before the annotations so GO terms
    get their names, and Reactome's pathway names are read before its
    mapping file so a pathway keeps its curated name.
    """
    files = survey(folder)
    usable = [f for f in files if f["format"]]
    if not usable:
        raise PackError(
            f"Nothing in {folder} was recognised as a pathway data file. "
            f"Looked at {len(files)} file(s). Expected Reactome mapping or "
            f"hierarchy files, a GMT, a GAF, go-basic.obo or an NCBI "
            f"gene_info file, in any name, plain or gzipped.")

    by_format: dict[str, list] = {}
    for item in usable:
        by_format.setdefault(item["format"], []).append(item)

    log = []
    errors = []
    sources_touched = set()

    with pdb.PathwayStore(store_path) as store:
        if replace:
            for kind, source in (("reactome_mapping", "Reactome"),
                                 ("reactome_pathways", "Reactome"),
                                 ("reactome_relations", "Reactome"),
                                 ("gmt", "WikiPathways"),
                                 ("gaf", "GO"), ("obo", "GO")):
                if kind in by_format and source not in sources_touched:
                    store.drop_source(source)
                    sources_touched.add(source)

        obo_names: dict[str, str] = {}
        for item in by_format.get("obo", []):
            try:
                if progress:
                    progress(f"Reading {item['name']}")
                with pdl.open_maybe_gzip(item["path"]) as handle:
                    parsed = pdb.parse_obo(handle)
                obo_names.update(parsed["names"])
                pdb.import_obo_relations(store, parsed)
                log.append(f"{item['name']}: {len(parsed['names']):,} GO "
                           f"terms, {len(parsed['relations']):,} hierarchy links")
            except Exception as exc:
                errors.append(f"{item['name']}: {exc}")

        for item in by_format.get("reactome_pathways", []):
            try:
                if progress:
                    progress(f"Reading {item['name']}")
                with pdl.open_maybe_gzip(item["path"]) as handle:
                    n = pdb.import_reactome_pathways(store, handle)
                log.append(f"{item['name']}: {n:,} pathway names")
            except Exception as exc:
                errors.append(f"{item['name']}: {exc}")

        for item in by_format.get("reactome_relations", []):
            try:
                if progress:
                    progress(f"Reading {item['name']}")
                with pdl.open_maybe_gzip(item["path"]) as handle:
                    n = pdb.import_reactome_relations(store, handle)
                log.append(f"{item['name']}: {n:,} parent/child links")
            except Exception as exc:
                errors.append(f"{item['name']}: {exc}")

        for item in by_format.get("reactome_mapping", []):
            try:
                if progress:
                    progress(f"Reading {item['name']}")
                id_type = _reactome_identifier_type(item["path"])
                with pdl.open_maybe_gzip(item["path"]) as handle:
                    result = pdb.import_reactome_mapping(store, handle,
                                                         id_type=id_type)
                log.append(f"{item['name']}: {result['rows_kept']:,} "
                           f"memberships keyed on {id_type}")
            except Exception as exc:
                errors.append(f"{item['name']}: {exc}")

        for item in by_format.get("gmt", []):
            try:
                if progress:
                    progress(f"Reading {item['name']}")
                with pdl.open_maybe_gzip(item["path"]) as handle:
                    result = pdb.import_gmt(store, handle)
                log.append(f"{item['name']}: {result['pathways']:,} pathways, "
                           f"{result['links']:,} memberships")
            except Exception as exc:
                errors.append(f"{item['name']}: {exc}")

        for item in by_format.get("gaf", []):
            try:
                if progress:
                    progress(f"Reading {item['name']}")
                with pdl.open_maybe_gzip(item["path"]) as handle:
                    result = pdb.import_gaf(
                        store, handle, obo_names=obo_names,
                        include_weak_evidence=include_weak_evidence)
                log.append(
                    f"{item['name']}: {result['pathways']:,} biological "
                    f"process terms, {result['links']:,} memberships "
                    f"({result['dropped_negative']:,} NOT-qualified and "
                    f"{result['dropped_weak_evidence']:,} machine-inferred "
                    f"annotations left out)")
            except Exception as exc:
                errors.append(f"{item['name']}: {exc}")

        for source, version in (("Reactome", "from local files"),
                                ("WikiPathways", "from local files"),
                                ("GO", "from local files")):
            if not store.is_empty():
                counts = store.db.execute(
                    "SELECT COUNT(*) AS n FROM membership WHERE source = ?",
                    (source,)).fetchone()
                if counts and counts["n"]:
                    store.record_source(source, version=version,
                                        url=f"imported from {folder}")
        database_bytes = store.size_on_disk()

    if ids_path and by_format.get("gene_info"):
        for item in by_format["gene_info"]:
            try:
                if progress:
                    progress(f"Reading {item['name']}")
                with gene_ids.IdentifierIndex(ids_path) as index:
                    with pdl.open_maybe_gzip(item["path"]) as handle:
                        result = index.load_gene_info(handle, taxon,
                                                      file_name=item["name"])
                log.append(f"{item['name']}: {result['genes']:,} genes for "
                           f"taxon {taxon}")
            except Exception as exc:
                errors.append(f"{item['name']}: {exc}")

    unrecognised = [f["name"] for f in files if not f["format"]]
    return {"log": log, "errors": errors, "files": files,
            "unrecognised": unrecognised, "database_bytes": database_bytes}


# --------------------------------------------------------------------------
# carrying the built databases between machines
# --------------------------------------------------------------------------

def _digest(path) -> str:
    sha = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            sha.update(block)
    return sha.hexdigest()


def build_manifest(store_path: str, ids_path: str = "") -> dict:
    """What a pack contains, in terms that survive without this application."""
    entry = {"pack_format": PACK_FORMAT,
             "written_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
             "application": "BIOINTELLIGENCE",
             "contents": [], "sources": [], "licences": {},
             "note": ("Built from the publishers' open bulk downloads. "
                      "Contains no KEGG content: KEGG states it is not a "
                      "public database and its bulk distribution requires a "
                      "licence arranged through Pathway Solutions.")}
    if os.path.exists(store_path):
        with pdb.PathwayStore(store_path) as store:
            for row in store.sources():
                entry["sources"].append({
                    "name": row["name"], "version": row["version"],
                    "loaded": row["retrieved_utc"],
                    "pathways": row["n_pathways"], "memberships": row["n_links"],
                })
                if row["licence"]:
                    entry["licences"][row["name"]] = row["licence"]
    if ids_path and os.path.exists(ids_path):
        with gene_ids.IdentifierIndex(ids_path) as index:
            for row in index.sources():
                entry["sources"].append({
                    "name": f"NCBI Gene (taxon {row['taxon']})",
                    "version": row["file"], "loaded": row["retrieved_utc"],
                    "genes": row["n_genes"],
                })
                entry["licences"]["NCBI Gene"] = row["licence"]
    return entry


def export_pack(target: str, store_path: str, ids_path: str = "",
                progress=None) -> dict:
    """Write the built databases and a manifest into one zip.

    Deflate, not store: a SQLite file is mostly text and compresses well, and
    the point of a pack is that it is easy to copy.
    """
    if not os.path.exists(store_path):
        raise PackError(
            f"There is no pathway database at {store_path} to save. "
            f"Download or import one first.")
    manifest = build_manifest(store_path, ids_path)
    members = [("pathways.sqlite", store_path)]
    if ids_path and os.path.exists(ids_path):
        members.append(("gene_identifiers.sqlite", ids_path))

    folder = os.path.dirname(os.path.abspath(target))
    if folder:
        os.makedirs(folder, exist_ok=True)
    part = target + ".part"
    try:
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED,
                             compresslevel=6) as pack:
            for name, path in members:
                if progress:
                    progress(f"Packing {name}")
                pack.write(path, name)
                manifest["contents"].append({
                    "name": name, "bytes": os.path.getsize(path),
                    "sha256": _digest(path),
                })
            pack.writestr(MANIFEST, json.dumps(manifest, indent=2))
        os.replace(part, target)
    except (OSError, zipfile.BadZipFile) as exc:
        _remove(part)
        raise PackError(f"The pack could not be written: {exc}") from exc
    return {"path": target, "bytes": os.path.getsize(target),
            "manifest": manifest}


def read_manifest(pack_path: str) -> dict:
    try:
        with zipfile.ZipFile(pack_path) as pack:
            with pack.open(MANIFEST) as handle:
                return json.loads(handle.read().decode("utf-8"))
    except KeyError:
        raise PackError(
            f"{os.path.basename(pack_path)} has no {MANIFEST}, so it is not "
            f"a BIOINTELLIGENCE pathway pack.")
    except (OSError, zipfile.BadZipFile, ValueError) as exc:
        raise PackError(
            f"{os.path.basename(pack_path)} could not be read as a pack: "
            f"{exc}") from exc


def import_pack(pack_path: str, store_path: str, ids_path: str = "",
                progress=None) -> dict:
    """Restore databases from a pack, replacing what is there.

    Only the two known member names are extracted, and each is written to
    the path this application chose rather than to a path taken from the
    zip, so a crafted archive cannot place a file anywhere else. Each file's
    SHA-256 is checked against the manifest; a mismatch stops the restore
    with nothing replaced, because a half-restored database is worse than
    none.
    """
    manifest = read_manifest(pack_path)
    expected = {entry["name"]: entry.get("sha256")
                for entry in manifest.get("contents", [])}
    targets = {"pathways.sqlite": store_path,
               "gene_identifiers.sqlite": ids_path}

    staged = []
    restored = []
    try:
        with zipfile.ZipFile(pack_path) as pack:
            names = [n for n in pack.namelist() if n in PACK_MEMBERS]
            if not names:
                raise PackError(
                    f"{os.path.basename(pack_path)} holds no database files. "
                    f"It contains: {', '.join(pack.namelist()[:10])}")
            for name in names:
                destination = targets.get(name)
                if not destination:
                    continue
                if progress:
                    progress(f"Restoring {name}")
                folder = os.path.dirname(os.path.abspath(destination))
                if folder:
                    os.makedirs(folder, exist_ok=True)
                temporary = destination + ".incoming"
                with pack.open(name) as source, \
                        open(temporary, "wb") as handle:
                    for block in iter(lambda: source.read(1 << 20), b""):
                        handle.write(block)
                want = expected.get(name)
                if want and _digest(temporary) != want:
                    _remove(temporary)
                    raise PackError(
                        f"{name} in this pack does not match the checksum in "
                        f"its manifest. The pack is damaged or was changed "
                        f"after it was written; nothing has been replaced.")
                staged.append((temporary, destination))
    except zipfile.BadZipFile as exc:
        for temporary, _ in staged:
            _remove(temporary)
        raise PackError(f"{os.path.basename(pack_path)} is not a readable "
                        f"zip: {exc}") from exc
    except PackError:
        for temporary, _ in staged:
            _remove(temporary)
        raise

    # Every file verified: now swap them in.
    for temporary, destination in staged:
        os.replace(temporary, destination)
        restored.append(destination)
    return {"manifest": manifest, "restored": restored,
            "sources": manifest.get("sources", [])}


def _remove(path):
    try:
        os.remove(path)
    except OSError:
        pass


def describe_pack(manifest: dict) -> str:
    """A plain-text summary of a pack, for showing before a restore."""
    lines = [f"Written {manifest.get('written_utc', 'at an unknown time')}"]
    for source in manifest.get("sources", []):
        bits = [source.get("name", "?")]
        if source.get("version"):
            bits.append(f"release {source['version']}")
        if source.get("pathways"):
            bits.append(f"{source['pathways']:,} pathways")
        if source.get("memberships"):
            bits.append(f"{source['memberships']:,} memberships")
        if source.get("genes"):
            bits.append(f"{source['genes']:,} genes")
        lines.append("  " + ", ".join(bits))
    for name, licence in manifest.get("licences", {}).items():
        lines.append(f"  {name}: {licence}")
    if manifest.get("note"):
        lines.append(manifest["note"])
    return "\n".join(lines)
