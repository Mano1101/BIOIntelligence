"""Measured expression per cell type, from the CELLxGENE Census.

The only Tier A source in this build, and it covers **human and mouse only**.
Each organism is a separate SOMAExperiment in the Census, so each is queried
on its own; there is no cross-organism query and none is simulated.

How the numbers are produced, because this is where a plausible-looking wrong
number is easiest to make:

* cells are selected by ``cell_type_ontology_term_id``, never by name, so the
  cell type is the same cell type the ontology layer resolved;
* the expression matrix is **streamed in chunks** and reduced as it goes. A
  cell-type slice can be millions of cells wide; loading it would exhaust
  memory on a desktop, and the request's storage policy forbids it anyway;
* two numbers are reported per gene — the **mean over all selected cells**
  and the **fraction of cells with any count** — because a high mean over 3%
  of cells and a moderate mean over 90% of them mean completely different
  things, and either one alone hides that;
* cells with no count contribute zeros to the mean. They are part of the
  cell type, so excluding them would turn "expressed in a few cells" into
  "highly expressed".

What the numbers are not: protein abundance, protein activity, or a count in
any individual's cells. They are mRNA, aggregated across whatever datasets the
Census holds for that cell type, each annotated by its own authors using their
own definition of the cell type.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, Iterator

from . import core_tiers as tiers

#: The Census holds these organisms and no others.
ORGANISMS = {"human": "homo_sapiens", "mouse": "mus_musculus"}
#: Which Census release to open. "stable" is the long-lived pinned release;
#: "latest" moves weekly and would make results unreproducible.
DEFAULT_VERSION = "stable"
#: Rows pulled from the matrix at a time. Large enough to be efficient,
#: small enough that one chunk is never a memory problem.
CHUNK_ROWS = 50_000


class CensusUnavailable(Exception):
    """The Census cannot be read: no package, no network, or no such slice."""


@dataclass
class GeneExpression:
    """One gene's measured expression in one cell type of one organism."""

    symbol: str
    feature_id: str = ""
    #: Mean raw count across every selected cell, zeros included.
    mean: float = 0.0
    #: Fraction of selected cells with a count above zero, 0.0-1.0.
    fraction_expressing: float = 0.0
    cells: int = 0
    cells_expressing: int = 0
    datasets: int = 0

    def tier(self, organism: str) -> tiers.Tier:
        return tiers.classify("census", organism=organism,
                              datasets=self.datasets,
                              cell_type_matched=self.cells > 0)

    def as_dict(self, organism: str = "") -> dict:
        tier = self.tier(organism)
        row = {
            "symbol": self.symbol, "feature_id": self.feature_id,
            "mean": round(self.mean, 4),
            "fraction_expressing": round(self.fraction_expressing, 4),
            "percent_expressing": round(self.fraction_expressing * 100, 1),
            "cells": self.cells, "cells_expressing": self.cells_expressing,
            "datasets": self.datasets,
            "badge": tier.badge(), "tier": tier.tier,
        }
        if self.cells and self.fraction_expressing < 0.1 and self.mean > 0:
            row["caution"] = (
                f"Detected in only {row['percent_expressing']}% of cells. A "
                f"mean over mostly-zero cells is easy to over-read.")
        return row


# ---------------------------------------------------------------------------
# the arithmetic, kept separate so it can be tested exactly
# ---------------------------------------------------------------------------

@dataclass
class _Totals:
    total: float = 0.0
    nonzero: int = 0


def summarise_counts(chunks: Iterable[Iterable[tuple[int, float]]],
                     *, genes: list[str], cells: int,
                     datasets: int = 0,
                     feature_ids: dict[str, str] | None = None
                     ) -> list[GeneExpression]:
    """Reduce streamed ``(gene index, count)`` pairs to per-gene summaries.

    Separated from everything that touches the network so the numbers can be
    checked against a hand-worked example. ``cells`` is the number of cells
    *selected*, not the number that appear in the chunks: a gene detected in
    two of a thousand cells has a mean over a thousand.
    """
    if cells < 0:
        raise ValueError("A negative cell count is not a slice.")
    totals = [_Totals() for _ in genes]
    for chunk in chunks:
        for index, value in chunk:
            if not 0 <= index < len(genes):
                raise CensusUnavailable(
                    f"The Census returned a gene index ({index}) outside the "
                    f"{len(genes)} genes asked for. This is a changed API or "
                    f"a mismatched query, not a result.")
            if value:
                totals[index].total += float(value)
                totals[index].nonzero += 1

    found = []
    for position, symbol in enumerate(genes):
        item = totals[position]
        if item.nonzero > cells:
            raise CensusUnavailable(
                f"{symbol} was counted in {item.nonzero} cells out of "
                f"{cells} selected, which cannot be right. Nothing is "
                f"reported rather than a figure above 100%.")
        found.append(GeneExpression(
            symbol=symbol,
            feature_id=(feature_ids or {}).get(symbol, ""),
            mean=(item.total / cells) if cells else 0.0,
            fraction_expressing=(item.nonzero / cells) if cells else 0.0,
            cells=cells, cells_expressing=item.nonzero, datasets=datasets))
    return found


# ---------------------------------------------------------------------------
# the Census itself
# ---------------------------------------------------------------------------

def available() -> dict:
    """Whether the Census can be read at all, and what is missing if not."""
    try:
        import cellxgene_census
    except ImportError as error:
        return {"ok": False, "reason": "missing_package",
                "detail": (f"The cellxgene-census package is not installed "
                           f"({error}). Measured expression cannot be shown "
                           f"without it; curated annotation and ortholog "
                           f"transfer still work.")}
    return {"ok": True, "version": getattr(cellxgene_census, "__version__", ""),
            "detail": ("The package is importable. Reading data also needs "
                       "network access to the Census, which this does not "
                       "check because opening it downloads an index.")}


def _default_slice(organism_name: str, term_id: str, symbols: list[str],
                   *, tissue: str = "", version: str = DEFAULT_VERSION
                   ) -> dict:
    """Read one slice from the real Census. Replaced by a fake in tests.

    Returns ``{"cells", "genes", "feature_ids", "datasets", "chunks",
    "release"}`` where ``chunks`` is an iterator, so nothing is materialised
    before :func:`summarise_counts` reduces it.
    """
    import cellxgene_census
    import tiledbsoma as soma

    conditions = [f"cell_type_ontology_term_id == '{term_id}'",
                  "is_primary_data == True"]
    if tissue:
        conditions.append(f"tissue_general == '{tissue}'")
    obs_filter = " and ".join(conditions)

    census = cellxgene_census.open_soma(census_version=version)
    try:
        experiment = census["census_data"][organism_name]
        quoted = ", ".join(f"'{name}'" for name in symbols)
        with experiment.axis_query(
                measurement_name="RNA",
                obs_query=soma.AxisQuery(value_filter=obs_filter),
                var_query=soma.AxisQuery(
                    value_filter=f"feature_name in [{quoted}]")) as query:

            var = query.var(column_names=["soma_joinid", "feature_id",
                                          "feature_name"]).concat().to_pydict()
            order = {int(joinid): position for position, joinid
                     in enumerate(var.get("soma_joinid", []))}
            genes = list(var.get("feature_name", []))
            feature_ids = dict(zip(genes, var.get("feature_id", [])))

            obs = query.obs(column_names=["dataset_id"]).concat().to_pydict()
            datasets = len(set(obs.get("dataset_id", [])))
            cells = int(query.n_obs)

            def chunks() -> Iterator[list[tuple[int, float]]]:
                for table in query.X("raw").tables():
                    columns = table.to_pydict()
                    pairs = []
                    for joinid, value in zip(columns.get("soma_dim_1", []),
                                             columns.get("soma_data", [])):
                        position = order.get(int(joinid))
                        if position is not None:
                            pairs.append((position, float(value)))
                    yield pairs

            # The chunks generator holds the query open, so it is consumed
            # here rather than handed back past the context manager.
            collected = [chunk for chunk in chunks()]

        return {"cells": cells, "genes": genes, "feature_ids": feature_ids,
                "datasets": datasets, "chunks": collected,
                "release": str(version)}
    finally:
        try:
            census.close()
        except Exception:
            pass


def expression(symbols: Iterable[str], cell_type_term_id: str, *,
               organism: str = "human", tissue: str = "",
               version: str = DEFAULT_VERSION, offline: bool = False,
               reader: Callable[..., dict] | None = None) -> dict:
    """Measured expression of some genes in one cell type.

    Returns a report. A cell type with no cells in the Census, an organism the
    Census does not hold, and a failure to reach it are three different
    answers and each is reported as itself.
    """
    from . import core_cache as cache
    from . import core_cell_ontology as onto

    wanted = [str(name).strip() for name in (symbols or []) if str(name).strip()]
    if not wanted:
        return {"ok": False, "error": "Name at least one gene.",
                "genes": []}

    key = (organism or "").strip().lower()
    if key not in ORGANISMS:
        return {
            "ok": False, "organism": key, "genes": [],
            "tier": "D",
            "error": (f"The CELLxGENE Census holds human and mouse only, so "
                      f"there is no measured expression for "
                      f"{key or 'that organism'}. Curated annotation and "
                      f"ortholog transfer are what this build can offer "
                      f"there, and they are not measurements."),
        }

    try:
        term_id = onto.normalise(cell_type_term_id)
    except onto.NotInOntology as error:
        return {"ok": False, "genes": [], "error": str(error)}

    organism_name = ORGANISMS[key]
    cache_url = (f"https://census.cellxgene.cziscience.com/{version}/"
                 f"{organism_name}/{term_id}")
    cache_query = {"genes": sorted(wanted), "tissue": tissue}

    held = cache.read(cache_url, cache_query, allow_stale=offline)
    if held is not None:
        return dict(held.data, from_cache=True,
                    note=cache.offline_note(held) if offline else "",
                    limitations=LIMITATIONS)
    if offline:
        return {"ok": False, "genes": [], "organism": key,
                "error": ("Offline, and this expression query is not in the "
                          "cache. Nothing is shown; that is not a measurement "
                          "of zero."),
                "limitations": LIMITATIONS}

    # Only the real Census reader needs the cellxgene-census package. A reader
    # passed in (the tests inject one) does not, and checking anyway made the
    # whole expression path fail on any machine without the package -- every
    # Windows runner, because tiledbsoma has no Windows wheel.
    if reader is None:
        ready = available()
        if not ready["ok"]:
            return {"ok": False, "genes": [], "organism": key,
                    "error": ready["detail"], "reason": ready["reason"],
                    "limitations": LIMITATIONS}

    read = reader or _default_slice
    try:
        sliced = read(organism_name, term_id, wanted, tissue=tissue,
                      version=version)
    except CensusUnavailable as error:
        return {"ok": False, "genes": [], "organism": key,
                "error": str(error), "limitations": LIMITATIONS}
    except Exception as error:
        return {"ok": False, "genes": [], "organism": key,
                "error": (f"The Census could not be read: "
                          f"{type(error).__name__}: {error}. This is a "
                          f"failure to fetch, not an absence of expression."),
                "limitations": LIMITATIONS}

    cells = int(sliced.get("cells", 0) or 0)
    genes = list(sliced.get("genes") or [])
    datasets = int(sliced.get("datasets", 0) or 0)

    if cells == 0:
        return {
            "ok": True, "organism": key, "cell_type": term_id,
            "cells": 0, "datasets": 0, "genes": [],
            "tier": "D",
            "nothing_measured": (
                f"The Census has no cells annotated {term_id} in "
                f"{organism_name}" + (f" ({tissue})" if tissue else "") +
                ". There is nothing measured to show, which is not the same "
                "as the genes not being expressed in that cell type."),
            "method": METHOD, "limitations": LIMITATIONS,
        }

    try:
        found = summarise_counts(sliced.get("chunks") or [], genes=genes,
                                 cells=cells, datasets=datasets,
                                 feature_ids=sliced.get("feature_ids"))
    except (CensusUnavailable, ValueError) as error:
        return {"ok": False, "genes": [], "organism": key,
                "error": str(error), "limitations": LIMITATIONS}

    missing = sorted(set(wanted) - {item.symbol for item in found})
    report = {
        "ok": True, "organism": key, "organism_name": organism_name,
        "cell_type": term_id, "tissue": tissue or "any",
        "cells": cells, "datasets": datasets,
        "release": str(sliced.get("release") or version),
        "genes": [item.as_dict(key) for item in found],
        "not_in_census": missing,
        "not_in_census_note": (
            "" if not missing else
            f"{', '.join(missing)}: not among the Census features for this "
            f"organism. The gene may exist under another symbol; this is not "
            f"evidence it is unexpressed."),
        "tier": "A",
        "method": METHOD, "limitations": LIMITATIONS,
    }
    cache.write(cache_url, report, resource="census",
                release=report["release"], query=cache_query)
    return report


def cell_type_counts(term_ids: Iterable[str], *, organism: str = "human",
                     version: str = DEFAULT_VERSION,
                     reader: Callable[..., dict] | None = None) -> dict:
    """How many cells the Census holds for each of several cell types.

    Cheap enough to run before offering a cell type at all, so a selector can
    grey out the ones with no measured cells rather than offering an empty
    table.
    """
    key = (organism or "").strip().lower()
    if key not in ORGANISMS:
        return {"ok": False, "organism": key, "counts": {},
                "error": ("The Census holds human and mouse only.")}
    read = reader or _default_slice
    counts, problems = {}, {}
    for term in term_ids:
        try:
            from . import core_cell_ontology as onto
            identifier = onto.normalise(term)
            sliced = read(ORGANISMS[key], identifier, [], version=version)
            counts[identifier] = int(sliced.get("cells", 0) or 0)
        except Exception as error:
            problems[str(term)] = f"{type(error).__name__}: {error}"
    return {"ok": True, "organism": key, "counts": counts,
            "problems": problems,
            "with_cells": sorted(k for k, v in counts.items() if v > 0),
            "without_cells": sorted(k for k, v in counts.items() if v == 0),
            "method": ("Cell counts per ontology term in the Census, used to "
                       "decide what to offer rather than to measure "
                       "anything."),
            "limitations": ("A count of zero means the Census holds no cells "
                            "annotated with that term, not that the cell "
                            "type does not exist.")}


METHOD = (
    "Cells selected by cell_type_ontology_term_id and is_primary_data, "
    "from the CELLxGENE Census; the raw count matrix streamed in chunks and "
    "reduced to a mean over all selected cells and the fraction of cells with "
    "any count. One organism per query, because the Census stores each "
    "organism separately."
)

LIMITATIONS = (
    "These are mRNA counts, not protein abundance and not protein activity: a "
    "transcript can be present with no protein made, and vice versa. The "
    "figures are aggregated across every Census dataset that annotates this "
    "cell type, and each dataset's authors applied their own definition of "
    "it, so a number is an average across somewhat different populations -- "
    "the contributing dataset count is shown for that reason. Human and mouse "
    "only. Zeros from cells with no count are included in the mean, which is "
    "correct but makes a gene detected in a few cells look low rather than "
    "absent; the fraction expressing is what distinguishes those. No "
    "statistical test is performed and no comparison between cell types is "
    "implied."
)


def status() -> dict:
    ready = available()
    return {"service": "CELLxGENE Census (CZI)",
            "organisms": sorted(ORGANISMS),
            "release": DEFAULT_VERSION,
            "package_ready": ready["ok"],
            "package_detail": ready["detail"],
            "licence": "CC BY 4.0 for the Census; per-dataset terms also apply",
            "method": METHOD, "limitations": LIMITATIONS}
