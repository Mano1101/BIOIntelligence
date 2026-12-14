"""Call every online database the application uses, once, and say which answer.

Nothing in the build environment can reach these databases, so this is the
check that has to run somewhere with a network: on a user's machine, or on
GitHub Actions through the "Online databases" workflow.

    python tools/check_online_links.py

For each source it prints whether it answered, and if not, the plain message
the application shows and the technical error behind it. A source that
answers with no records is reported as answering: "no records" is a fact
about the query, not about the link. The exit status is 1 when any source
could not be used, so the workflow shows a failure that someone will see.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from biointel import core_resources                       # noqa: E402
from biointel import core_universal_research as research  # noqa: E402
from biointel import core_cross_dataset as datasets       # noqa: E402
from biointel import core_gene_intelligence as gene       # noqa: E402

QUERY, ORGANISM = "TP53", "Homo sapiens"


def main() -> int:
    work = Path(tempfile.mkdtemp(prefix="biointel-links-"))
    rows: list[tuple[str, str, bool, str, str]] = []

    report = core_resources.health_report(timeout=20)
    for check in report["resources"]:
        if check.get("kind") == "python package":
            continue   # a package, not a link; health() only imports it
        rows.append(("Resource registry", check["name"], bool(check["ok"]),
                     check.get("detail", ""), check.get("release", "")))

    def collect(page: str, statuses: dict) -> None:
        for name, status in sorted(statuses.items()):
            state = status.get("status", "")
            ok = state in {"success", "no_results", "cached"}
            rows.append((page, name, ok,
                         "" if ok else status.get("detail", state),
                         status.get("technical", "")
                         or f"{status.get('record_count', '')} records"))

    collect("Research search", research.run_research(
        QUERY, ORGANISM, online=True,
        cache_path=work / "research.sqlite")["source_status"])
    collect("Dataset search", datasets.search_cross_datasets(
        QUERY, ORGANISM, online=True, include_portals=False,
        cache_path=work / "datasets.sqlite").get("source_status", {}))
    collect("Gene page", gene.build_gene_intelligence(
        QUERY, ORGANISM, online=True,
        cache_path=work / "gene.sqlite").get("source_status", {}))

    width = max(len(name) for _, name, *_ in rows)
    failed = 0
    for page, name, ok, message, extra in rows:
        mark = "OK  " if ok else "FAIL"
        failed += not ok
        line = f"{mark} {page:18} {name:{width}}"
        if ok:
            print(f"{line}  {extra}".rstrip())
        else:
            print(f"{line}  {message}")
            if extra:
                print(f"{'':5}{'':18} {'':{width}}  ({extra})")
    print(f"\n{len(rows) - failed} of {len(rows)} sources answered for "
          f"{QUERY} ({ORGANISM}).")
    return 1 if failed else 0


if __name__ == "__main__":
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    sys.exit(main())
