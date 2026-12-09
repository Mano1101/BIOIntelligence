"""Turning what a user types into the identifier a database is keyed on.

Reactome publishes its membership files against NCBI gene ids and UniProt
accessions. WikiPathways and the Gene Ontology publish against symbols. A
scientist types a symbol. Without a translation step the best of those
databases is unreachable from the thing people actually type, so the lookup
would report "not found" for TP53 while holding three Reactome pathways for
gene 7157.

The translation is NCBI's own gene_info table, not a guess. NCBI's
documentation is explicit that the GeneID, not the symbol, is a gene's stable
identifier, and gene_info is the table that connects the two. The file is
tab-delimited with a header line, so the columns are read from that header
rather than assumed.

Official symbols and aliases are kept apart, and that separation is the whole
point of this module:

* An **official symbol** match is a resolution. TP53 is gene 7157, and the
  lookup proceeds with it.
* An **alias** match is a candidate. "P53" is listed as an unofficial symbol
  for TP53, but aliases are not unique -- the same alias can appear against
  several genes -- so an alias hit is handed back for the user to confirm
  instead of being chosen for them.

A symbol that is current for one gene can also sit in another gene's alias
list, which is exactly the case where picking silently would put the wrong
gene's pathways on screen.
"""
from __future__ import annotations

import re
import sqlite3
import time

NCBI_GENE_INFO_BASE = "https://ftp.ncbi.nlm.nih.gov/gene/DATA/GENE_INFO"

#: NCBI groups the per-species gene_info files into taxonomic directories.
GENE_INFO_FILES = {
    9606: ("Mammalia", "Homo_sapiens.gene_info.gz"),
    10090: ("Mammalia", "Mus_musculus.gene_info.gz"),
    10116: ("Mammalia", "Rattus_norvegicus.gene_info.gz"),
    7955: ("Non-mammalian_vertebrates", "Danio_rerio.gene_info.gz"),
    7227: ("Invertebrates", "Drosophila_melanogaster.gene_info.gz"),
    6239: ("Invertebrates", "Caenorhabditis_elegans.gene_info.gz"),
    4932: ("Fungi", "Saccharomyces_cerevisiae.gene_info.gz"),
    3702: ("Plants", "Arabidopsis_thaliana.gene_info.gz"),
    511145: ("Archaea_Bacteria", "Escherichia_coli_str._K-12_substr._MG1655.gene_info.gz"),
}

LICENCE = ("NCBI Gene is a United States Government work and is not subject "
           "to copyright (ncbi.nlm.nih.gov/home/about/policies).")

DDL = """
CREATE TABLE IF NOT EXISTS gene (
    taxon    INTEGER NOT NULL,
    gene_id  TEXT NOT NULL,
    symbol   TEXT NOT NULL,
    name     TEXT DEFAULT '',
    uniprot  TEXT DEFAULT '',
    PRIMARY KEY (taxon, gene_id)
);
CREATE TABLE IF NOT EXISTS name_for (
    taxon    INTEGER NOT NULL,
    text     TEXT NOT NULL,       -- upper-cased symbol, alias or accession
    gene_id  TEXT NOT NULL,
    official INTEGER NOT NULL,    -- 1 official symbol, 0 alias
    PRIMARY KEY (taxon, text, gene_id)
);
CREATE INDEX IF NOT EXISTS ix_name_for_text ON name_for (text);
CREATE TABLE IF NOT EXISTS id_source (
    taxon        INTEGER PRIMARY KEY,
    file         TEXT,
    retrieved_utc TEXT,
    n_genes      INTEGER,
    licence      TEXT
);
"""

GENE_ID = re.compile(r"^\d+$")
UNIPROT = re.compile(
    r"^([OPQ][0-9][A-Z0-9]{3}[0-9]|[A-NR-Z][0-9]([A-Z][A-Z0-9]{2}[0-9]){1,2})$")


def gene_info_url(taxon: int) -> str:
    try:
        folder, name = GENE_INFO_FILES[int(taxon)]
    except (KeyError, TypeError, ValueError):
        raise ValueError(
            f"No NCBI gene_info file is configured for taxon {taxon}. "
            f"Configured: {sorted(GENE_INFO_FILES)}")
    return f"{NCBI_GENE_INFO_BASE}/{folder}/{name}"


class IdentifierIndex:
    """Symbols, aliases and accessions to NCBI gene ids, held on disk."""

    def __init__(self, path: str):
        self.path = path
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(DDL)
        self.db.commit()

    def close(self):
        try:
            self.db.commit()
            self.db.close()
        except sqlite3.Error:
            pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False

    def taxa(self) -> list[int]:
        return [r["taxon"] for r in
                self.db.execute("SELECT taxon FROM id_source ORDER BY taxon")]

    def sources(self) -> list[dict]:
        return [dict(r) for r in
                self.db.execute("SELECT * FROM id_source ORDER BY taxon")]

    def count(self, taxon: int) -> int:
        row = self.db.execute("SELECT COUNT(*) AS n FROM gene WHERE taxon = ?",
                              (taxon,)).fetchone()
        return row["n"] if row else 0

    # -- loading -----------------------------------------------------------

    def load_gene_info(self, lines, taxon: int, file_name: str = "") -> dict:
        """Read an NCBI gene_info file for one species.

        The header line names the columns, so nothing here depends on their
        order. A file whose header lacks GeneID or Symbol is refused rather
        than read with guessed positions.
        """
        lines = iter(lines)
        header = None
        for line in lines:
            if line.startswith("#"):
                header = line.lstrip("#").rstrip("\n").rstrip("\r").split("\t")
                break
            if "\t" in line:
                header = line.rstrip("\n").rstrip("\r").split("\t")
                break
        if not header:
            raise ValueError("The gene_info file has no header line.")
        index = {name.strip(): i for i, name in enumerate(header)}
        for needed in ("GeneID", "Symbol"):
            if needed not in index:
                raise ValueError(
                    f"The gene_info header has no {needed} column. "
                    f"It names: {', '.join(header[:10])}")
        c_id, c_symbol = index["GeneID"], index["Symbol"]
        c_syn = index.get("Synonyms")
        c_name = index.get("description")
        c_xref = index.get("dbXrefs")
        c_taxon = index.get("tax_id")

        genes = []
        names = []
        kept = 0
        for line in lines:
            if not line or line.startswith("#"):
                continue
            parts = line.rstrip("\n").rstrip("\r").split("\t")
            if len(parts) <= max(c_id, c_symbol):
                continue
            if c_taxon is not None and c_taxon < len(parts):
                try:
                    if int(parts[c_taxon]) != int(taxon):
                        continue
                except ValueError:
                    pass
            gene_id = parts[c_id].strip()
            symbol = parts[c_symbol].strip()
            if not GENE_ID.match(gene_id) or not symbol or symbol == "-":
                continue
            description = (parts[c_name].strip()
                           if c_name is not None and c_name < len(parts) else "")
            accession = ""
            if c_xref is not None and c_xref < len(parts):
                for ref in parts[c_xref].split("|"):
                    # dbXrefs are database:value, and some carry a colon in
                    # the value itself (HGNC:HGNC:1100), so split once only.
                    database, _, value = ref.partition(":")
                    if database.strip().lower() == "uniprotkb" and value:
                        accession = value.strip()
                        break
            genes.append((taxon, gene_id, symbol,
                          "-" if description == "-" else description,
                          accession))
            names.append((taxon, symbol.upper(), gene_id, 1))
            if accession:
                names.append((taxon, accession.upper(), gene_id, 1))
            names.append((taxon, gene_id, gene_id, 1))
            if c_syn is not None and c_syn < len(parts):
                raw = parts[c_syn].strip()
                if raw and raw != "-":
                    for alias in raw.split("|"):
                        alias = alias.strip()
                        if alias and alias != "-":
                            names.append((taxon, alias.upper(), gene_id, 0))
            kept += 1
            if len(genes) >= 50000:
                self._flush(genes, names)
                genes, names = [], []
        self._flush(genes, names)
        self.db.execute(
            "INSERT OR REPLACE INTO id_source"
            " (taxon, file, retrieved_utc, n_genes, licence) VALUES (?,?,?,?,?)",
            (taxon, file_name, time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
             self.count(taxon), LICENCE))
        self.db.commit()
        return {"taxon": taxon, "genes": kept, "columns": sorted(index)}

    def _flush(self, genes, names):
        if genes:
            self.db.executemany(
                "INSERT OR REPLACE INTO gene"
                " (taxon, gene_id, symbol, name, uniprot) VALUES (?,?,?,?,?)",
                genes)
        if names:
            self.db.executemany(
                "INSERT OR REPLACE INTO name_for"
                " (taxon, text, gene_id, official) VALUES (?,?,?,?)", names)
        self.db.commit()

    # -- resolving ---------------------------------------------------------

    def resolve(self, text: str, taxon: int = 9606) -> dict:
        """What the user typed, turned into identifiers a database can use.

        Returns `official` (confident) and `aliases` (candidates needing a
        choice) separately. It never merges them, because an alias hit and an
        official hit are different levels of certainty and collapsing them
        would hide which one the answer rests on.
        """
        query = str(text or "").strip()
        if not query:
            raise ValueError("Type a gene symbol, id or accession.")
        rows = self.db.execute(
            "SELECT n.gene_id, n.official, g.symbol, g.name, g.uniprot"
            "  FROM name_for n JOIN gene g"
            "    ON g.taxon = n.taxon AND g.gene_id = n.gene_id"
            " WHERE n.taxon = ? AND n.text = ?",
            (taxon, query.upper())).fetchall()
        official, aliases = [], []
        for row in rows:
            entry = {"gene_id": row["gene_id"], "symbol": row["symbol"],
                     "name": row["name"], "uniprot": row["uniprot"]}
            (official if row["official"] else aliases).append(entry)
        seen = {e["gene_id"] for e in official}
        aliases = [a for a in aliases if a["gene_id"] not in seen]
        return {
            "query": query, "taxon": taxon,
            "official": official, "aliases": aliases,
            "identifiers": _identifiers(official),
            "ambiguous": len(official) > 1 or (not official and len(aliases) > 1),
            "note": _resolution_note(query, official, aliases),
        }

    def search(self, text: str, taxon: int = 9606, limit: int = 25) -> list[dict]:
        """Symbols starting with what has been typed, for a suggestion list."""
        query = str(text or "").strip().upper()
        if not query:
            return []
        rows = self.db.execute(
            "SELECT DISTINCT g.gene_id, g.symbol, g.name FROM gene g"
            " WHERE g.taxon = ? AND UPPER(g.symbol) LIKE ?"
            " ORDER BY LENGTH(g.symbol), g.symbol LIMIT ?",
            (taxon, query + "%", int(limit))).fetchall()
        return [dict(r) for r in rows]


def _identifiers(official) -> list[str]:
    """Every string worth asking the pathway databases about."""
    out = []
    for entry in official:
        for value in (entry["gene_id"], entry["symbol"], entry["uniprot"]):
            if value and value not in out:
                out.append(value)
    return out


def _resolution_note(query, official, aliases) -> str:
    if len(official) == 1:
        entry = official[0]
        return (f"{query} is the official symbol for gene {entry['gene_id']}"
                + (f" ({entry['uniprot']})" if entry["uniprot"] else "") + ".")
    if len(official) > 1:
        return (f"{query} is an official symbol for more than one gene "
                f"({', '.join(e['gene_id'] for e in official)}). Pick the one "
                f"you mean before trusting the pathway list.")
    if len(aliases) == 1:
        entry = aliases[0]
        return (f"{query} is not an official symbol. NCBI lists it as an "
                f"unofficial name for {entry['symbol']} (gene "
                f"{entry['gene_id']}). Confirm that is the gene you mean.")
    if len(aliases) > 1:
        return (f"{query} is not an official symbol and NCBI lists it as an "
                f"unofficial name for {len(aliases)} different genes: "
                f"{', '.join(e['symbol'] for e in aliases)}. Choose one "
                f"— the pathways differ.")
    return (f"{query} is not in the NCBI gene table for this species, either "
            f"as a symbol or as a known alias. It is used as typed.")
