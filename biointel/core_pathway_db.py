"""Local pathway database: one gene in, every pathway that contains it out.

Why this exists
---------------
The STRING and Reactome panels next door run *over-representation* analysis:
you hand them a list of differentially expressed genes and they report which
pathways are enriched in that list. That is the right tool for a screen, and
the wrong tool for the commonest question at the bench -- "my gene is X, which
pathways is it in?" Enrichment on a single gene is meaningless: with one
identifier there is nothing to over-represent.

This module answers the membership question instead. It is a lookup, not a
statistical test, and nothing here produces a p-value. Membership comes
straight from the curated databases, held locally so the answer does not
depend on a web service being up.

Overlap is treated as a first-class result rather than a nuisance. Curated
pathway databases are hierarchies: in Reactome, "Signaling by EGFR" sits
inside "Signaling by Receptor Tyrosine Kinases", which sits inside "Signal
Transduction". A gene in the first is, by construction, also in the other
two. Picking several pathways and counting their genes therefore double-counts
unless you know which of your picks are ancestors of which. `overlap_report`
separates the three reasons two pathways share genes:

  * one contains the other in the curated hierarchy (structural, expected);
  * they come from different databases and describe the same biology
    (duplication across sources);
  * they are genuinely distinct pathways that share components (real
    crosstalk, the interesting case).

Identifier policy
-----------------
Gene symbols are stored upper-cased for lookup but the database's own
spelling is kept for display. Symbols are not synonyms-resolved here: if a
lookup misses, that is reported as a miss rather than guessed at, because
quietly mapping TP53BP1 onto TP53 would be worse than an empty result.

Licensing
---------
Reactome, WikiPathways and the Gene Ontology all publish bulk downloads under
open licences, so their content is imported and kept on disk. KEGG does not:
its FTP distribution requires a subscription arranged through Pathway
Solutions, and KEGG states it is not a public database. KEGG is therefore
never written into this store. The KEGG panel queries the public REST service
per gene instead, and says so.
"""
from __future__ import annotations

import os
import re
import sqlite3
import time
from dataclasses import dataclass, field

SCHEMA_VERSION = 1

# A Reactome stable identifier: R-HSA-69278, R-MMU-109581, R-ALL-1234.
REACTOME_ID = re.compile(r"^R-[A-Z]{3}-\d+(\.\d+)?$")
# A GO term: GO:0006915.
GO_ID = re.compile(r"^GO:\d{7}$")
# Reactome evidence codes are short all-caps tokens (IEA, TAS, ...).
EVIDENCE_CODE = re.compile(r"^[A-Z]{2,4}$")

#: Importers never invent a licence string; each is copied from the
#: publisher's own stated terms and shown next to every result.
LICENCES = {
    "Reactome": "Creative Commons (see reactome.org/license)",
    "WikiPathways": "CC0 1.0 Universal",
    "GO": "CC BY 4.0 (Gene Ontology Consortium)",
}


class PathwayDataError(RuntimeError):
    """A download or import could not be read as the format it claims to be."""


# --------------------------------------------------------------------------
# store
# --------------------------------------------------------------------------

DDL = """
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT
);
CREATE TABLE IF NOT EXISTS source (
    name          TEXT PRIMARY KEY,
    version       TEXT,
    retrieved_utc TEXT,
    licence       TEXT,
    url           TEXT,
    n_pathways    INTEGER DEFAULT 0,
    n_genes       INTEGER DEFAULT 0,
    n_links       INTEGER DEFAULT 0,
    note          TEXT
);
CREATE TABLE IF NOT EXISTS pathway (
    source  TEXT NOT NULL,
    pid     TEXT NOT NULL,
    name    TEXT NOT NULL,
    species TEXT DEFAULT '',
    url     TEXT DEFAULT '',
    PRIMARY KEY (source, pid)
);
CREATE TABLE IF NOT EXISTS membership (
    source   TEXT NOT NULL,
    pid      TEXT NOT NULL,
    gene     TEXT NOT NULL,          -- upper-cased, for lookup
    label    TEXT NOT NULL,          -- the database's own spelling
    id_type  TEXT DEFAULT '',
    evidence TEXT DEFAULT '',
    PRIMARY KEY (source, pid, gene)
);
CREATE TABLE IF NOT EXISTS relation (
    source TEXT NOT NULL,
    parent TEXT NOT NULL,
    child  TEXT NOT NULL,
    PRIMARY KEY (source, parent, child)
);
CREATE INDEX IF NOT EXISTS ix_membership_gene ON membership (gene);
CREATE INDEX IF NOT EXISTS ix_membership_pathway ON membership (source, pid);
CREATE INDEX IF NOT EXISTS ix_relation_child ON relation (source, child);
CREATE INDEX IF NOT EXISTS ix_relation_parent ON relation (source, parent);
CREATE INDEX IF NOT EXISTS ix_pathway_species ON pathway (species);
"""


def default_database_path() -> str:
    """Where the pathway store lives when the user has not chosen a folder."""
    docs = os.path.join(os.path.expanduser("~"), "Documents")
    base = docs if os.path.isdir(docs) else os.path.expanduser("~")
    folder = os.path.join(base, "BIOINTELLIGENCE Data", "pathways")
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, "pathways.sqlite")


@dataclass
class PathwayRecord:
    """One pathway that contains the queried gene."""
    source: str
    pid: str
    name: str
    species: str = ""
    url: str = ""
    size: int = 0               # genes in the pathway
    id_type: str = ""
    evidence: str = ""
    depth: int | None = None    # steps below the source's top level, if known
    parents: list[str] = field(default_factory=list)

    def as_row(self) -> dict:
        return {"source": self.source, "id": self.pid, "name": self.name,
                "species": self.species, "genes_in_pathway": self.size,
                "identifier_type": self.id_type, "evidence": self.evidence,
                "hierarchy_depth": self.depth, "url": self.url}


class PathwayStore:
    """A SQLite file holding pathway membership from one or more databases."""

    def __init__(self, path: str | None = None):
        self.path = path or default_database_path()
        folder = os.path.dirname(os.path.abspath(self.path))
        if folder:
            os.makedirs(folder, exist_ok=True)
        self.db = sqlite3.connect(self.path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(DDL)
        self.db.execute("INSERT OR IGNORE INTO meta (key, value) VALUES (?, ?)",
                        ("schema_version", str(SCHEMA_VERSION)))
        self.db.commit()

    # -- lifecycle ---------------------------------------------------------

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

    def size_on_disk(self) -> int:
        try:
            return os.path.getsize(self.path)
        except OSError:
            return 0

    # -- what is loaded ----------------------------------------------------

    def sources(self) -> list[dict]:
        rows = self.db.execute(
            "SELECT * FROM source ORDER BY name").fetchall()
        return [dict(r) for r in rows]

    def is_empty(self) -> bool:
        row = self.db.execute("SELECT COUNT(*) AS n FROM membership").fetchone()
        return not row or not row["n"]

    def species_available(self, source: str | None = None) -> list[str]:
        sql = ("SELECT DISTINCT species FROM pathway WHERE species <> ''"
               + (" AND source = ?" if source else "") + " ORDER BY species")
        args = (source,) if source else ()
        return [r["species"] for r in self.db.execute(sql, args).fetchall()]

    def drop_source(self, source: str):
        """Remove one database's content so it can be re-imported cleanly."""
        for table in ("membership", "relation", "pathway"):
            self.db.execute(f"DELETE FROM {table} WHERE source = ?", (source,))
        self.db.execute("DELETE FROM source WHERE name = ?", (source,))
        self.db.commit()

    def record_source(self, name: str, version: str = "", url: str = "",
                      licence: str = "", note: str = ""):
        counts = self.db.execute(
            "SELECT (SELECT COUNT(*) FROM pathway WHERE source = ?) AS p,"
            "       (SELECT COUNT(DISTINCT gene) FROM membership WHERE source = ?) AS g,"
            "       (SELECT COUNT(*) FROM membership WHERE source = ?) AS l",
            (name, name, name)).fetchone()
        self.db.execute(
            "INSERT OR REPLACE INTO source"
            " (name, version, retrieved_utc, licence, url, n_pathways, n_genes, n_links, note)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            (name, version, time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
             licence or LICENCES.get(name, ""), url,
             counts["p"], counts["g"], counts["l"], note))
        self.db.commit()

    # -- writing -----------------------------------------------------------

    def add_pathways(self, source: str, rows):
        self.db.executemany(
            "INSERT OR REPLACE INTO pathway (source, pid, name, species, url)"
            " VALUES (?,?,?,?,?)",
            [(source, str(r["pid"]), str(r["name"]), str(r.get("species", "")),
              str(r.get("url", ""))) for r in rows])

    def add_memberships(self, source: str, rows):
        self.db.executemany(
            "INSERT OR REPLACE INTO membership"
            " (source, pid, gene, label, id_type, evidence) VALUES (?,?,?,?,?,?)",
            [(source, str(r["pid"]), str(r["gene"]).strip().upper(),
              str(r.get("label", r["gene"])).strip(), str(r.get("id_type", "")),
              str(r.get("evidence", ""))) for r in rows])

    def add_relations(self, source: str, pairs):
        self.db.executemany(
            "INSERT OR REPLACE INTO relation (source, parent, child) VALUES (?,?,?)",
            [(source, str(p), str(c)) for p, c in pairs])

    def commit(self):
        self.db.commit()

    # -- reading -----------------------------------------------------------

    def _pathway_sizes(self, keys) -> dict[tuple[str, str], int]:
        """Gene count per (source, pid), in one query per source."""
        sizes: dict[tuple[str, str], int] = {}
        by_source: dict[str, list[str]] = {}
        for source, pid in keys:
            by_source.setdefault(source, []).append(pid)
        for source, pids in by_source.items():
            for chunk in _chunks(pids, 400):
                marks = ",".join("?" * len(chunk))
                rows = self.db.execute(
                    f"SELECT pid, COUNT(*) AS n FROM membership"
                    f" WHERE source = ? AND pid IN ({marks}) GROUP BY pid",
                    (source, *chunk)).fetchall()
                for row in rows:
                    sizes[(source, row["pid"])] = row["n"]
        return sizes

    def pathways_for_gene(self, gene: str, species: str = "",
                          sources: list[str] | None = None,
                          min_size: int = 0, max_size: int = 0,
                          ) -> list[PathwayRecord]:
        """Every pathway containing `gene`, largest hierarchy context last.

        `species` matches the species string the source itself uses, so it is
        compared case-insensitively against a substring: "human" finds
        "Homo sapiens" only if the source spells it that way, which is why the
        panel offers the stored values rather than free text.
        """
        key = str(gene or "").strip().upper()
        if not key:
            raise ValueError("Enter a gene symbol or identifier to look up.")
        sql = ["SELECT m.source, m.pid, m.label, m.id_type, m.evidence,",
               "       p.name, p.species, p.url",
               "  FROM membership m",
               "  JOIN pathway p ON p.source = m.source AND p.pid = m.pid",
               " WHERE m.gene = ?"]
        args: list = [key]
        if sources:
            sql.append(" AND m.source IN (%s)" % ",".join("?" * len(sources)))
            args += list(sources)
        if species:
            sql.append(" AND LOWER(p.species) LIKE ?")
            args.append(f"%{species.strip().lower()}%")
        rows = self.db.execute("\n".join(sql), args).fetchall()
        if not rows:
            return []

        sizes = self._pathway_sizes({(r["source"], r["pid"]) for r in rows})
        depths = {}
        for source in {r["source"] for r in rows}:
            depths[source] = self._depths(source)

        out = []
        for r in rows:
            size = sizes.get((r["source"], r["pid"]), 0)
            if min_size and size < min_size:
                continue
            if max_size and size > max_size:
                continue
            out.append(PathwayRecord(
                source=r["source"], pid=r["pid"], name=r["name"],
                species=r["species"] or "", url=r["url"] or "", size=size,
                id_type=r["id_type"] or "", evidence=r["evidence"] or "",
                depth=depths.get(r["source"], {}).get(r["pid"]),
                parents=self.parents(r["source"], r["pid"])))
        # Specific first: a small pathway says more about a gene than
        # "Metabolism" does, so rank by size and break ties by name.
        out.sort(key=lambda p: (p.size, p.name.lower()))
        return out

    def genes_in_pathway(self, source: str, pid: str) -> set[str]:
        rows = self.db.execute(
            "SELECT gene FROM membership WHERE source = ? AND pid = ?",
            (source, pid)).fetchall()
        return {r["gene"] for r in rows}

    def gene_labels(self, source: str, pid: str) -> dict[str, str]:
        rows = self.db.execute(
            "SELECT gene, label FROM membership WHERE source = ? AND pid = ?",
            (source, pid)).fetchall()
        return {r["gene"]: r["label"] for r in rows}

    def pathway(self, source: str, pid: str) -> PathwayRecord | None:
        row = self.db.execute(
            "SELECT * FROM pathway WHERE source = ? AND pid = ?",
            (source, pid)).fetchone()
        if row is None:
            return None
        size = self.db.execute(
            "SELECT COUNT(*) AS n FROM membership WHERE source = ? AND pid = ?",
            (source, pid)).fetchone()["n"]
        return PathwayRecord(source=source, pid=pid, name=row["name"],
                             species=row["species"] or "", url=row["url"] or "",
                             size=size,
                             depth=self._depths(source).get(pid),
                             parents=self.parents(source, pid))

    def find_pathways(self, text: str, species: str = "",
                      sources: list[str] | None = None,
                      limit: int = 200) -> list[PathwayRecord]:
        """Name search, for when the user knows the pathway but not a gene."""
        needle = str(text or "").strip()
        if not needle:
            return []
        sql = ["SELECT source, pid, name, species, url FROM pathway",
               " WHERE LOWER(name) LIKE ?"]
        args: list = [f"%{needle.lower()}%"]
        if sources:
            sql.append(" AND source IN (%s)" % ",".join("?" * len(sources)))
            args += list(sources)
        if species:
            sql.append(" AND LOWER(species) LIKE ?")
            args.append(f"%{species.strip().lower()}%")
        sql.append(" ORDER BY LENGTH(name), name LIMIT ?")
        args.append(int(limit))
        rows = self.db.execute("\n".join(sql), args).fetchall()
        sizes = self._pathway_sizes({(r["source"], r["pid"]) for r in rows})
        return [PathwayRecord(source=r["source"], pid=r["pid"], name=r["name"],
                              species=r["species"] or "", url=r["url"] or "",
                              size=sizes.get((r["source"], r["pid"]), 0))
                for r in rows]

    # -- hierarchy ---------------------------------------------------------

    def parents(self, source: str, pid: str) -> list[str]:
        rows = self.db.execute(
            "SELECT parent FROM relation WHERE source = ? AND child = ?",
            (source, pid)).fetchall()
        return [r["parent"] for r in rows]

    def children(self, source: str, pid: str) -> list[str]:
        rows = self.db.execute(
            "SELECT child FROM relation WHERE source = ? AND parent = ?",
            (source, pid)).fetchall()
        return [r["child"] for r in rows]

    def ancestors(self, source: str, pid: str) -> set[str]:
        """Every pathway above `pid`. Breadth-first with a seen-set, because a
        pathway can have more than one parent and a release can contain a
        cycle the publisher did not intend."""
        seen: set[str] = set()
        queue = list(self.parents(source, pid))
        while queue:
            node = queue.pop()
            if node in seen or node == pid:
                continue
            seen.add(node)
            queue.extend(self.parents(source, node))
        return seen

    def descendants(self, source: str, pid: str) -> set[str]:
        seen: set[str] = set()
        queue = list(self.children(source, pid))
        while queue:
            node = queue.pop()
            if node in seen or node == pid:
                continue
            seen.add(node)
            queue.extend(self.children(source, node))
        return seen

    def _depths(self, source: str) -> dict[str, int]:
        """Steps from a top-level pathway, for every pathway in `source`.

        Cached per store instance: the walk is over the whole relation table
        and the panel asks for it once per row otherwise.
        """
        cache = getattr(self, "_depth_cache", None)
        if cache is None:
            cache = self._depth_cache = {}
        if source in cache:
            return cache[source]
        children: dict[str, list[str]] = {}
        has_parent: set[str] = set()
        for row in self.db.execute(
                "SELECT parent, child FROM relation WHERE source = ?",
                (source,)).fetchall():
            children.setdefault(row["parent"], []).append(row["child"])
            has_parent.add(row["child"])
        roots = [p for p in children if p not in has_parent]
        depth: dict[str, int] = {r: 0 for r in roots}
        queue = [(r, 0) for r in roots]
        while queue:
            node, level = queue.pop(0)
            for kid in children.get(node, ()):
                if kid not in depth or depth[kid] > level + 1:
                    depth[kid] = level + 1
                    queue.append((kid, level + 1))
        cache[source] = depth
        return depth

    def path_to_top(self, source: str, pid: str) -> list[list[str]]:
        """Named routes from `pid` up to a top-level pathway, shortest first."""
        names = {}
        routes: list[list[str]] = []
        stack = [[pid]]
        while stack and len(routes) < 12:
            route = stack.pop()
            ups = [p for p in self.parents(source, route[-1]) if p not in route]
            if not ups:
                routes.append(route)
                continue
            for up in ups:
                stack.append(route + [up])
        wanted = {n for route in routes for n in route}
        for chunk in _chunks(sorted(wanted), 400):
            marks = ",".join("?" * len(chunk))
            for row in self.db.execute(
                    f"SELECT pid, name FROM pathway WHERE source = ?"
                    f" AND pid IN ({marks})", (source, *chunk)).fetchall():
                names[row["pid"]] = row["name"]
        routes.sort(key=len)
        return [[names.get(n, n) for n in route] for route in routes]


def _chunks(items, size):
    items = list(items)
    for i in range(0, len(items), size):
        yield items[i:i + size]


# --------------------------------------------------------------------------
# overlap
# --------------------------------------------------------------------------

@dataclass
class OverlapPair:
    """How two selected pathways relate. `reason` is the point of all this."""
    a_source: str
    a_pid: str
    a_name: str
    b_source: str
    b_pid: str
    b_name: str
    shared: int
    a_only: int
    b_only: int
    jaccard: float
    containment: float          # shared / size of the smaller pathway
    reason: str                 # hierarchy | cross-database | crosstalk | none
    detail: str
    shared_genes: list[str] = field(default_factory=list)

    def as_row(self) -> dict:
        return {"pathway A": f"{self.a_name} ({self.a_source})",
                "pathway B": f"{self.b_name} ({self.b_source})",
                "shared genes": self.shared, "only in A": self.a_only,
                "only in B": self.b_only, "Jaccard": round(self.jaccard, 4),
                "containment": round(self.containment, 4),
                "overlap is": self.reason, "what it means": self.detail}


def _normalise_name(name: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", str(name).lower())
    drop = {"the", "of", "and", "by", "in", "to", "a", "an", "pathway",
            "signaling", "signalling", "signal", "process", "regulation"}
    return {w for w in words if w not in drop and len(w) > 2}


def overlap_report(store: PathwayStore, selected, min_shared: int = 1,
                   list_genes_up_to: int = 60) -> dict:
    """Compare chosen pathways and say *why* each pair overlaps.

    `selected` is an iterable of (source, pid). Returns the per-pair table,
    the union and intersection across everything selected, and the redundancy
    groups -- sets of picks telling the same story, which is what makes a
    selection look bigger than it is.
    """
    picks = []
    seen = set()
    for source, pid in selected:
        key = (str(source), str(pid))
        if key in seen:
            continue
        seen.add(key)
        record = store.pathway(*key)
        if record is None:
            raise ValueError(f"{pid} is not in the {source} data that is loaded.")
        picks.append(record)
    if len(picks) < 2:
        raise ValueError("Select at least two pathways to compare.")

    members = {(p.source, p.pid): store.genes_in_pathway(p.source, p.pid)
               for p in picks}
    labels: dict[str, str] = {}
    for p in picks:
        labels.update(store.gene_labels(p.source, p.pid))

    pairs: list[OverlapPair] = []
    for i, first in enumerate(picks):
        for second in picks[i + 1:]:
            left = members[(first.source, first.pid)]
            right = members[(second.source, second.pid)]
            shared = left & right
            if len(shared) < min_shared:
                continue
            union = left | right
            smaller = min(len(left), len(right)) or 1
            reason, detail = _classify(store, first, second, shared,
                                       len(left), len(right))
            shown = sorted(labels.get(g, g) for g in shared)
            pairs.append(OverlapPair(
                a_source=first.source, a_pid=first.pid, a_name=first.name,
                b_source=second.source, b_pid=second.pid, b_name=second.name,
                shared=len(shared), a_only=len(left - right),
                b_only=len(right - left),
                jaccard=len(shared) / len(union) if union else 0.0,
                containment=len(shared) / smaller,
                reason=reason, detail=detail,
                shared_genes=shown if len(shown) <= list_genes_up_to else []))
    pairs.sort(key=lambda p: (-p.containment, -p.shared))

    all_sets = list(members.values())
    union = set().union(*all_sets)
    common = set(all_sets[0]).intersection(*all_sets[1:])
    counted = sum(len(s) for s in all_sets)

    return {
        "pathways": [p.as_row() for p in picks],
        "pairs": pairs,
        "union_size": len(union),
        "sum_of_sizes": counted,
        "double_counted": counted - len(union),
        "in_every_selected_pathway": sorted(labels.get(g, g) for g in common),
        "redundancy_groups": _redundancy_groups(picks, pairs),
        "method": ("Membership overlap between curated pathways. Counts are "
                   "set operations on the gene lists as published -- no "
                   "statistical test is applied and no p-value is produced."),
        "limitations": [
            "Overlap depends on how each database draws pathway boundaries. "
            "A large shared count between a parent and its child is how the "
            "hierarchy is built, not a biological finding.",
            "Genes are matched on the symbol or identifier each source "
            "publishes. Two sources that use different identifier types for "
            "the same protein will under-report their shared genes.",
            "Pathway membership is curation, so absence of a gene means no "
            "curator has placed it there yet, not that it has no role.",
        ],
    }


def _classify(store, first, second, shared, n_left, n_right):
    """Name the reason two pathways share genes."""
    if not shared:
        return "none", "No genes in common."
    if first.source == second.source:
        if second.pid in store.ancestors(first.source, first.pid):
            return ("hierarchy",
                    f"{second.name} contains {first.name} in the "
                    f"{first.source} hierarchy, so the shared genes are the "
                    f"same annotation counted at two levels of detail.")
        if second.pid in store.descendants(first.source, first.pid):
            return ("hierarchy",
                    f"{first.name} contains {second.name} in the "
                    f"{first.source} hierarchy, so the shared genes are the "
                    f"same annotation counted at two levels of detail.")
        shared_parents = set(store.ancestors(first.source, first.pid)) & \
            set(store.ancestors(second.source, second.pid))
        if shared_parents and len(shared) >= 0.5 * min(n_left, n_right):
            return ("hierarchy",
                    "Both sit under the same parent pathway, so much of the "
                    "overlap is inherited from that shared branch.")
    else:
        words_a = _normalise_name(first.name)
        words_b = _normalise_name(second.name)
        if words_a and words_b:
            agreement = len(words_a & words_b) / min(len(words_a), len(words_b))
            if agreement >= 0.5 and len(shared) >= 0.3 * min(n_left, n_right):
                return ("cross-database",
                        f"{first.source} and {second.source} both curate this "
                        "biology under similar names. Treat them as one "
                        "pathway with two annotations, not two findings.")
        return ("cross-database",
                f"Different databases ({first.source} and {second.source}); "
                "the shared genes may be the same curation imported twice.")
    return ("crosstalk",
            "Neither contains the other, so the shared genes are components "
            "used by both pathways -- the overlap worth looking at.")


def _redundancy_groups(picks, pairs, containment_cut: float = 0.8):
    """Group picks that are substantially the same gene set.

    Union-find over pairs whose containment clears the cut. Containment, not
    Jaccard: a 20-gene pathway fully inside a 400-gene one has a Jaccard of
    0.05 and is still completely redundant with it.
    """
    index = {(p.source, p.pid): i for i, p in enumerate(picks)}
    parent = list(range(len(picks)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for pair in pairs:
        if pair.containment < containment_cut:
            continue
        a, b = find(index[(pair.a_source, pair.a_pid)]), \
            find(index[(pair.b_source, pair.b_pid)])
        if a != b:
            parent[b] = a

    buckets: dict[int, list] = {}
    for key, i in index.items():
        buckets.setdefault(find(i), []).append(picks[i])
    groups = []
    for members in buckets.values():
        if len(members) < 2:
            continue
        members.sort(key=lambda p: -p.size)
        groups.append({
            "keep": f"{members[0].name} ({members[0].source}, {members[0].size} genes)",
            "redundant_with_it": [f"{m.name} ({m.source}, {m.size} genes)"
                                  for m in members[1:]],
            "why": ("At least 80% of the smaller pathway's genes are inside "
                    "the larger one, so these picks do not add independent "
                    "evidence."),
        })
    return groups


# --------------------------------------------------------------------------
# importers -- Reactome
# --------------------------------------------------------------------------

def sniff_reactome_mapping(lines) -> dict:
    """Work out which column is which in a Reactome mapping file.

    Reactome publishes NCBI2Reactome_All_Levels.txt and friends without a
    header row, and its download page documents neither the column order nor
    the count. Hard-coding positions would mean silently mis-parsing the day
    the layout changes, so the layout is read off the data: the Reactome
    stable identifier and the evidence code are both unambiguous by shape,
    the identifier being mapped is column 0, and of the remaining columns the
    one carrying a URL is the browser link, the pathway name is the longest
    free text and the species is what is left.

    Raises PathwayDataError if no column looks like a Reactome identifier,
    which is the honest outcome for a file that is not this format.
    """
    rows = []
    for line in lines:
        if not line or line.startswith("#"):
            continue
        parts = line.rstrip("\n").rstrip("\r").split("\t")
        if len(parts) >= 3:
            rows.append(parts)
        if len(rows) >= 50:
            break
    if not rows:
        raise PathwayDataError(
            "The Reactome mapping file has no tab-separated data rows.")
    width = max(len(r) for r in rows)

    def column(i):
        return [r[i] for r in rows if i < len(r)]

    stable = None
    for i in range(width):
        values = column(i)
        if values and sum(bool(REACTOME_ID.match(v.strip())) for v in values) \
                >= 0.8 * len(values):
            stable = i
            break
    if stable is None:
        raise PathwayDataError(
            "No column in this file holds Reactome stable identifiers such as "
            "R-HSA-69278, so it is not a Reactome mapping file.")

    url_col = None
    evidence_col = None
    for i in range(width):
        if i == stable:
            continue
        values = [v.strip() for v in column(i)]
        if values and all(v.startswith("http") for v in values if v):
            url_col = i
        elif values and sum(bool(EVIDENCE_CODE.match(v)) for v in values) \
                >= 0.8 * len([v for v in values if v]):
            evidence_col = i

    rest = [i for i in range(width)
            if i not in {0, stable, url_col, evidence_col}]
    name_col = species_col = None
    if rest:
        widths = {i: sum(len(v) for v in column(i)) / max(1, len(column(i)))
                  for i in rest}
        name_col = max(widths, key=widths.get)
        leftover = [i for i in rest if i != name_col]
        if leftover:
            species_col = min(leftover)
    return {"identifier": 0, "stable_id": stable, "url": url_col,
            "evidence": evidence_col, "name": name_col,
            "species": species_col, "width": width}


def import_reactome_mapping(store: PathwayStore, lines, id_type: str,
                            species_filter: str = "", source: str = "Reactome",
                            progress=None) -> dict:
    """Load a Reactome *2Reactome_All_Levels.txt mapping into the store."""
    lines = iter(lines)
    head = []
    for line in lines:
        head.append(line)
        if len(head) >= 60:
            break
    layout = sniff_reactome_mapping(head)
    wanted = species_filter.strip().lower()

    pathways: dict[str, dict] = {}
    links: list[dict] = []
    seen_links: set[tuple[str, str]] = set()
    skipped = 0
    kept = 0
    for n, line in enumerate(_chain(head, lines)):
        if not line or line.startswith("#"):
            continue
        parts = line.rstrip("\n").rstrip("\r").split("\t")
        if len(parts) <= layout["stable_id"]:
            skipped += 1
            continue
        pid = parts[layout["stable_id"]].strip()
        if not REACTOME_ID.match(pid):
            skipped += 1
            continue
        gene = parts[layout["identifier"]].strip()
        if not gene:
            skipped += 1
            continue
        species = (parts[layout["species"]].strip()
                   if layout["species"] is not None
                   and layout["species"] < len(parts) else "")
        if wanted and wanted not in species.lower():
            continue
        name = (parts[layout["name"]].strip()
                if layout["name"] is not None
                and layout["name"] < len(parts) else pid)
        url = (parts[layout["url"]].strip()
               if layout["url"] is not None
               and layout["url"] < len(parts) else
               f"https://reactome.org/content/detail/{pid}")
        evidence = (parts[layout["evidence"]].strip()
                    if layout["evidence"] is not None
                    and layout["evidence"] < len(parts) else "")
        pathways.setdefault(pid, {"pid": pid, "name": name,
                                  "species": species, "url": url})
        key = (pid, gene.upper())
        if key not in seen_links:
            seen_links.add(key)
            links.append({"pid": pid, "gene": gene, "label": gene,
                          "id_type": id_type, "evidence": evidence})
        kept += 1
        if progress and n % 200000 == 0:
            progress(n)
        if len(links) >= 200000:
            store.add_pathways(source, pathways.values())
            store.add_memberships(source, links)
            store.commit()
            pathways.clear()
            links.clear()
    store.add_pathways(source, pathways.values())
    store.add_memberships(source, links)
    store.commit()
    return {"layout": layout, "rows_kept": kept, "rows_skipped": skipped,
            "id_type": id_type}


def _chain(first, second):
    for item in first:
        yield item
    for item in second:
        yield item


def import_reactome_pathways(store: PathwayStore, lines,
                             species_filter: str = "",
                             source: str = "Reactome") -> int:
    """ReactomePathways.txt -- stable id, name, species. Fills in names for
    pathways the mapping file referenced but did not name."""
    rows = []
    wanted = species_filter.strip().lower()
    for line in lines:
        if not line or line.startswith("#"):
            continue
        parts = line.rstrip("\n").rstrip("\r").split("\t")
        pid = parts[0].strip() if parts else ""
        if not REACTOME_ID.match(pid):
            continue
        name = parts[1].strip() if len(parts) > 1 else pid
        species = parts[2].strip() if len(parts) > 2 else ""
        if wanted and wanted not in species.lower():
            continue
        rows.append({"pid": pid, "name": name, "species": species,
                     "url": f"https://reactome.org/content/detail/{pid}"})
    store.add_pathways(source, rows)
    store.commit()
    return len(rows)


def import_reactome_relations(store: PathwayStore, lines,
                              source: str = "Reactome") -> int:
    """ReactomePathwaysRelation.txt -- parent stable id, child stable id."""
    pairs = []
    for line in lines:
        if not line or line.startswith("#"):
            continue
        parts = line.rstrip("\n").rstrip("\r").split("\t")
        if len(parts) < 2:
            continue
        parent, child = parts[0].strip(), parts[1].strip()
        if REACTOME_ID.match(parent) and REACTOME_ID.match(child):
            pairs.append((parent, child))
    store.add_relations(source, pairs)
    store.commit()
    return len(pairs)


# --------------------------------------------------------------------------
# importers -- GMT (WikiPathways) and GAF (Gene Ontology)
# --------------------------------------------------------------------------

#: WikiPathways writes the pathway name, its id and the species into the GMT
#: description field, separated by %: "Apoptosis%WikiPathways_20261110%WP254%Homo sapiens".
GMT_DESCRIPTION = re.compile(r"%")


def import_gmt(store: PathwayStore, lines, source: str = "WikiPathways",
               species_filter: str = "", id_type: str = "gene symbol") -> dict:
    """Load a GMT file: pathway name, description, then member identifiers.

    The format is two fixed columns followed by a variable number of members,
    so a row with fewer than three fields is a pathway with no members and is
    counted as skipped rather than silently dropped.
    """
    pathways = []
    links = []
    skipped = 0
    wanted = species_filter.strip().lower()
    for line in lines:
        if not line or line.startswith("#"):
            continue
        parts = line.rstrip("\n").rstrip("\r").split("\t")
        if len(parts) < 3:
            skipped += 1
            continue
        name = parts[0].strip()
        description = parts[1].strip()
        members = [p.strip() for p in parts[2:] if p.strip()]
        if not members:
            skipped += 1
            continue
        pid = name
        species = ""
        url = ""
        if GMT_DESCRIPTION.search(description):
            fields = [f.strip() for f in description.split("%")]
            if fields and fields[0]:
                name = fields[0]
            for field_value in fields[1:]:
                if re.match(r"^WP\d+$", field_value):
                    pid = field_value
                    url = f"https://www.wikipathways.org/pathways/{pid}"
                elif " " in field_value and not field_value.startswith("Wiki"):
                    species = field_value
        elif description.startswith("http"):
            url = description
        if wanted and species and wanted not in species.lower():
            continue
        pathways.append({"pid": pid, "name": name, "species": species,
                         "url": url})
        for member in members:
            links.append({"pid": pid, "gene": member, "label": member,
                          "id_type": id_type, "evidence": ""})
    store.add_pathways(source, pathways)
    store.add_memberships(source, links)
    store.commit()
    return {"pathways": len(pathways), "links": len(links),
            "rows_skipped": skipped}


#: GAF 2.2 column positions, confirmed against the Gene Ontology Consortium's
#: format page: 3 symbol, 4 relation/qualifier, 5 GO id, 7 evidence code,
#: 9 aspect (P/F/C), 13 taxon. Header lines start with '!'.
GAF_SYMBOL, GAF_QUALIFIER, GAF_GO, GAF_EVIDENCE = 2, 3, 4, 6
GAF_ASPECT, GAF_TAXON = 8, 12

#: Evidence codes that record no experiment or curator statement about this
#: gene product. Excluded by default so a GO lookup is not dominated by
#: machine-transferred annotation; the panel can switch them back on.
WEAK_GO_EVIDENCE = {"IEA", "ND"}


def import_gaf(store: PathwayStore, lines, obo_names: dict | None = None,
               source: str = "GO", aspects: str = "P",
               include_weak_evidence: bool = False,
               taxon_filter: str = "") -> dict:
    """Load a GO annotation file as pathway-style membership.

    Only the aspects asked for are kept -- biological process by default,
    since that is what a user looking for "pathways" means. Annotations
    qualified with NOT are dropped: they record that a gene product does
    *not* have a function, and keeping them would invert the meaning.
    """
    wanted_aspects = {a.strip().upper() for a in aspects if a.strip()}
    names = obo_names or {}
    pathways: dict[str, dict] = {}
    links: list[dict] = []
    seen: set[tuple[str, str]] = set()
    skipped = 0
    dropped_not = 0
    dropped_weak = 0
    for line in lines:
        if not line or line.startswith("!"):
            continue
        parts = line.rstrip("\n").rstrip("\r").split("\t")
        if len(parts) <= GAF_TAXON:
            skipped += 1
            continue
        aspect = parts[GAF_ASPECT].strip().upper()
        if wanted_aspects and aspect not in wanted_aspects:
            continue
        qualifier = parts[GAF_QUALIFIER].strip().upper()
        if "NOT" in qualifier.split("|"):
            dropped_not += 1
            continue
        evidence = parts[GAF_EVIDENCE].strip().upper()
        if not include_weak_evidence and evidence in WEAK_GO_EVIDENCE:
            dropped_weak += 1
            continue
        taxon = parts[GAF_TAXON].strip()
        if taxon_filter and taxon_filter.strip() not in taxon:
            continue
        go_id = parts[GAF_GO].strip()
        if not GO_ID.match(go_id):
            skipped += 1
            continue
        symbol = parts[GAF_SYMBOL].strip()
        if not symbol:
            skipped += 1
            continue
        pathways.setdefault(go_id, {
            "pid": go_id, "name": names.get(go_id, go_id),
            "species": taxon,
            "url": f"https://amigo.geneontology.org/amigo/term/{go_id}"})
        key = (go_id, symbol.upper())
        if key not in seen:
            seen.add(key)
            links.append({"pid": go_id, "gene": symbol, "label": symbol,
                          "id_type": "gene symbol", "evidence": evidence})
    store.add_pathways(source, pathways.values())
    store.add_memberships(source, links)
    store.commit()
    return {"pathways": len(pathways), "links": len(links),
            "rows_skipped": skipped, "dropped_negative": dropped_not,
            "dropped_weak_evidence": dropped_weak}


def parse_obo(lines) -> dict:
    """Read go-basic.obo for term names and is_a/part_of parents.

    go-basic is the acyclic release, which is why the ancestor walk above can
    assume it terminates. Obsolete terms are skipped: they still carry a name
    but nothing should be annotated to them.
    """
    names: dict[str, str] = {}
    relations: list[tuple[str, str]] = []
    term = None
    name = ""
    parents: list[str] = []
    obsolete = False
    namespace = ""
    namespaces: dict[str, str] = {}

    def flush():
        if term and not obsolete:
            names[term] = name or term
            if namespace:
                namespaces[term] = namespace
            for parent in parents:
                relations.append((parent, term))

    for raw in lines:
        line = raw.rstrip("\n").rstrip("\r").strip()
        if line.startswith("[") and line.endswith("]"):
            flush()
            term, name, parents, obsolete, namespace = None, "", [], False, ""
            continue
        if not line or ":" not in line:
            continue
        key, _, value = line.partition(":")
        key = key.strip()
        value = value.strip()
        if key == "id" and GO_ID.match(value):
            term = value
        elif key == "name":
            name = value
        elif key == "namespace":
            namespace = value
        elif key == "is_obsolete" and value.lower() == "true":
            obsolete = True
        elif key == "is_a":
            parent = value.split("!")[0].strip()
            if GO_ID.match(parent):
                parents.append(parent)
        elif key == "relationship":
            bits = value.split()
            if len(bits) >= 2 and bits[0] == "part_of" and GO_ID.match(bits[1]):
                parents.append(bits[1])
    flush()
    return {"names": names, "relations": relations, "namespaces": namespaces}


def import_obo_relations(store: PathwayStore, parsed: dict,
                         source: str = "GO") -> int:
    store.add_relations(source, parsed.get("relations", ()))
    store.commit()
    return len(parsed.get("relations", ()))
