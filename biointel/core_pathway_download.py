"""Fetching the pathway databases that may legally be held on disk.

Every entry here points at a bulk download the publisher offers openly. Two
things are deliberately absent:

* **KEGG.** Its FTP distribution is a subscription arranged through Pathway
  Solutions and KEGG states it is not a public database, so no KEGG content
  is downloaded or stored. The KEGG lookup stays an on-demand REST query.
* **File sizes.** Nothing here claims how large a download is. The size is
  read from the server's Content-Length when the transfer starts and shown
  to the user then, because a hard-coded figure goes stale at every release
  and a wrong one is worse than no figure.

WikiPathways names its GMT files after the release date, so the current name
is read from the directory listing rather than guessed.
"""
from __future__ import annotations

import gzip
import io
import os
import re
import time

import requests

from .version import APP_VERSION as _APP_VERSION

#: Sent to public services so they can see which build is calling.
#: Built from the application version rather than written out, so a
#: release does not quietly keep announcing an old one.
USER_AGENT = f"BIOINTELLIGENCE/{_APP_VERSION} (research desktop application)"

REACTOME_BASE = "https://reactome.org/download/current"
WIKIPATHWAYS_GMT_INDEX = "https://data.wikipathways.org/current/gmt/"
GO_OBO = "https://purl.obolibrary.org/obo/go/go-basic.obo"
GO_GAF_INDEX = "https://current.geneontology.org/annotations/"


class DownloadError(RuntimeError):
    """A download could not be completed or did not look like what was asked for."""


#: The Reactome files the pathway store needs. `kind` routes each to its
#: importer; `identifier` is what the mapping file's first column holds.
REACTOME_FILES = [
    {"name": "ReactomePathways.txt", "kind": "pathways",
     "note": "Pathway names and species for every Reactome pathway."},
    {"name": "ReactomePathwaysRelation.txt", "kind": "relations",
     "note": "Parent/child hierarchy, needed to tell a containing pathway "
             "from a genuinely separate one."},
    {"name": "NCBI2Reactome_All_Levels.txt", "kind": "mapping",
     "identifier": "NCBI Gene ID",
     "note": "Gene-to-pathway membership at every level of the hierarchy."},
    {"name": "UniProt2Reactome_All_Levels.txt", "kind": "mapping",
     "identifier": "UniProt accession",
     "note": "Protein-to-pathway membership, for work keyed on accessions."},
]

#: Species whose WikiPathways GMT the panel offers, spelled as the directory
#: listing spells them.
WIKIPATHWAYS_SPECIES = [
    "Homo_sapiens", "Mus_musculus", "Rattus_norvegicus", "Danio_rerio",
    "Drosophila_melanogaster", "Caenorhabditis_elegans",
    "Saccharomyces_cerevisiae", "Arabidopsis_thaliana", "Bos_taurus",
    "Gallus_gallus", "Sus_scrofa", "Canis_familiaris", "Equus_caballus",
    "Pan_troglodytes", "Anopheles_gambiae", "Populus_trichocarpa",
    "Solanum_lycopersicum", "Zea_mays",
]


def _session(timeout=120):
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})
    session.request_timeout = timeout
    return session


def fetch_text(url: str, session=None, timeout=120) -> str:
    session = session or _session()
    try:
        response = session.get(url, timeout=timeout)
        response.raise_for_status()
    except requests.RequestException as exc:
        raise DownloadError(f"Could not read {url}: {exc}") from exc
    return response.text


def wikipathways_gmt_names(listing_html: str) -> list[str]:
    """Pull the GMT file names out of the WikiPathways directory listing.

    The names carry the release date (wikipathways-20261110-gmt-Homo_sapiens.gmt),
    so they cannot be constructed -- they have to be read.
    """
    found = re.findall(r"wikipathways-(\d{8})-gmt-([A-Za-z_]+)\.gmt",
                       listing_html or "")
    if not found:
        raise DownloadError(
            "The WikiPathways GMT listing held no file names matching "
            "wikipathways-<date>-gmt-<Species>.gmt. The layout of that page "
            "may have changed.")
    latest = max(date for date, _ in found)
    return sorted(f"wikipathways-{latest}-gmt-{species}.gmt"
                  for date, species in found if date == latest)


def wikipathways_release(names) -> str:
    for name in names:
        hit = re.search(r"-(\d{8})-", name)
        if hit:
            return hit.group(1)
    return ""


def go_gaf_names(listing_html: str) -> list[str]:
    """GAF file names from the GO annotations directory listing."""
    found = sorted(set(re.findall(r"([A-Za-z0-9_\-]+\.gaf\.gz)",
                                  listing_html or "")))
    if not found:
        raise DownloadError(
            "The Gene Ontology annotations listing held no .gaf.gz file names.")
    return found


def download(url: str, destination: str, session=None, progress=None,
             timeout=300, chunk: int = 1 << 20) -> dict:
    """Stream `url` to `destination`, reporting bytes as they arrive.

    Writes to a .part file and renames on success, so an interrupted download
    never leaves a half file that the importer would read as truncated data.
    """
    session = session or _session()
    folder = os.path.dirname(os.path.abspath(destination))
    if folder:
        os.makedirs(folder, exist_ok=True)
    part = destination + ".part"
    started = time.time()
    written = 0
    try:
        with session.get(url, stream=True, timeout=timeout) as response:
            response.raise_for_status()
            total = response.headers.get("Content-Length")
            total = int(total) if total and total.isdigit() else 0
            if progress:
                progress(0, total)
            with open(part, "wb") as handle:
                for block in response.iter_content(chunk_size=chunk):
                    if not block:
                        continue
                    handle.write(block)
                    written += len(block)
                    if progress:
                        progress(written, total)
    except requests.RequestException as exc:
        _remove(part)
        raise DownloadError(f"Download of {url} failed: {exc}") from exc
    except OSError as exc:
        _remove(part)
        raise DownloadError(f"Could not write {destination}: {exc}") from exc
    if written == 0:
        _remove(part)
        raise DownloadError(f"{url} returned an empty file.")
    os.replace(part, destination)
    return {"url": url, "path": destination, "bytes": written,
            "seconds": round(time.time() - started, 1)}


def _remove(path):
    try:
        os.remove(path)
    except OSError:
        pass


def open_maybe_gzip(path: str):
    """Open a text file whether or not it is gzipped, by looking at the bytes.

    The magic number is checked rather than the extension: a .gaf.gz served
    through a proxy that decompresses it arrives with the old name and would
    otherwise fail as "not a gzipped file".
    """
    with open(path, "rb") as probe:
        magic = probe.read(2)
    if magic == b"\x1f\x8b":
        return io.TextIOWrapper(gzip.open(path, "rb"), encoding="utf-8",
                                errors="replace")
    return open(path, "r", encoding="utf-8", errors="replace")


def reactome_plan() -> list[dict]:
    """The Reactome downloads, with their URLs filled in."""
    plan = []
    for entry in REACTOME_FILES:
        item = dict(entry)
        item["url"] = f"{REACTOME_BASE}/{entry['name']}"
        item["source"] = "Reactome"
        plan.append(item)
    return plan


def wikipathways_plan(species: str = "Homo_sapiens", session=None) -> dict:
    """Resolve the current GMT file for one species."""
    listing = fetch_text(WIKIPATHWAYS_GMT_INDEX, session=session)
    names = wikipathways_gmt_names(listing)
    wanted = [n for n in names if n.endswith(f"-{species}.gmt")]
    if not wanted:
        raise DownloadError(
            f"The current WikiPathways release has no GMT for {species}. "
            f"It lists: {', '.join(sorted(n.split('-gmt-')[-1][:-4] for n in names))}")
    name = wanted[0]
    return {"name": name, "url": WIKIPATHWAYS_GMT_INDEX + name,
            "source": "WikiPathways", "kind": "gmt", "species": species,
            "version": wikipathways_release([name]),
            "identifier": "gene symbol"}


def go_plan(gaf_name: str = "HUMAN-uniprot.gaf.gz", session=None) -> list[dict]:
    """The Gene Ontology downloads: the acyclic ontology plus one GAF.

    The GAF name is checked against the live listing instead of being
    trusted, because the human file has been published under more than one
    name and a 404 three minutes into a download is a poor way to find out.
    """
    listing = fetch_text(GO_GAF_INDEX, session=session)
    available = go_gaf_names(listing)
    if gaf_name not in available:
        alternatives = [n for n in available if "human" in n.lower()]
        raise DownloadError(
            f"{gaf_name} is not in the current Gene Ontology release. "
            f"Available human files: {', '.join(alternatives) or 'none found'}. "
            f"All files: {', '.join(available[:20])}")
    return [
        {"name": "go-basic.obo", "url": GO_OBO, "source": "GO", "kind": "obo",
         "note": "Term names and the acyclic is_a/part_of hierarchy."},
        {"name": gaf_name, "url": GO_GAF_INDEX + gaf_name, "source": "GO",
         "kind": "gaf", "identifier": "gene symbol",
         "note": "Gene-to-term annotation with evidence codes."},
    ]


def gene_info_plan(taxon: int = 9606) -> dict:
    """NCBI gene_info for one species, so a typed symbol can reach a
    database keyed on gene ids."""
    from . import core_gene_ids

    url = core_gene_ids.gene_info_url(taxon)
    return {"name": url.rsplit("/", 1)[-1], "url": url, "source": "NCBI Gene",
            "kind": "gene_info", "taxon": int(taxon),
            "note": "Official symbols, aliases and accessions for gene ids."}


def human_bytes(count) -> str:
    try:
        value = float(count)
    except (TypeError, ValueError):
        return "unknown size"
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} TB"


def free_space(path: str) -> int:
    """Bytes free on the volume holding `path`, or 0 if it cannot be read."""
    target = path
    while target and not os.path.isdir(target):
        parent = os.path.dirname(target)
        if parent == target:
            break
        target = parent
    try:
        usage = os.statvfs(target) if hasattr(os, "statvfs") else None
        if usage is not None:
            return usage.f_bavail * usage.f_frsize
        import shutil
        return shutil.disk_usage(target).free
    except (OSError, ValueError):
        return 0
