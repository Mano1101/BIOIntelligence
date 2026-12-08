"""Turn the supplied skills collection into the registry the application reads.

Reads ``bioskill_index_v3.csv`` and the SKILL.md files beside it, and writes
``biointel/data/skills_catalog.json``.

Two things it deliberately does not do:

It does not mark any skill runnable. The collection documents how tasks are
done with tools this application does not ship; a row in a catalogue is not a
working feature, and writing ``runnable: true`` here would be the quickest way
to make the interface lie. Wiring one up later means setting that flag for
that skill, with a test that executes it.

It does not copy the SKILL.md bodies. 1,677 documents are ~100 MB of text,
most of it instructions for software that is not installed. The registry keeps
each skill's description and its path inside the collection, so the text can
be read from the collection when it is present and the application still runs
when it is not.

    python tools/build_skills_registry.py <path to Biomni_Skills_Collection>
"""

from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from biointel.core_skills import DATA, LICENCE, SOURCE, _words  # noqa: E402

INDEX = "bioskill_index_v3.csv"
NEEDED = {"skill_name", "folder_name", "source_repo", "category",
          "description", "file_count", "archive_path"}


class BuildError(Exception):
    pass


def read_index(collection: Path) -> list[dict]:
    path = collection / INDEX
    if not path.exists():
        raise BuildError(f"No {INDEX} in {collection}.")
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        raise BuildError(f"{path} has no rows.")
    missing = NEEDED - set(rows[0])
    if missing:
        raise BuildError(
            f"{path} is missing columns: {', '.join(sorted(missing))}.")
    return rows


def check_licence(collection: Path) -> str:
    """Confirm the collection says what we are about to claim it says.

    The registry tells every viewer these skills are CC0. That claim is read
    from the collection's own LICENSE file here rather than assumed, so a
    collection that arrives under different terms stops the build instead of
    being redistributed under the wrong licence.
    """
    path = collection / "LICENSE"
    if not path.exists():
        raise BuildError(
            f"No LICENSE in {collection}. The registry states a licence for "
            f"every skill, and that statement has to come from somewhere.")
    text = path.read_text(encoding="utf-8", errors="replace")
    if "CC0 1.0 Universal" not in text:
        raise BuildError(
            f"{path} does not state CC0 1.0 Universal. core_skills.LICENCE "
            f"says it does. Fix one of them before building.")
    return LICENCE


def build(collection: Path) -> dict:
    check_licence(collection)
    rows = read_index(collection)
    skills_dir = collection / "skills"

    seen: set[str] = set()
    out = []
    for row in rows:
        name = row["skill_name"].strip()
        if not name or name in seen:
            continue
        seen.add(name)
        path = row["archive_path"].strip()
        description = re.sub(r"\s+", " ", row["description"].strip())
        # Keywords are computed once here so a search at runtime does not have
        # to re-tokenise 1,677 descriptions on every keystroke.
        keywords = sorted(_words(f"{name} {row['category']} {description}"))
        try:
            files = int(row["file_count"] or 0)
        except ValueError:
            files = 0
        out.append({
            "name": name,
            "folder": row["folder_name"].strip(),
            "repo": row["source_repo"].strip(),
            "category": row["category"].strip(),
            "description": description[:400],
            "files": files,
            "path": path,
            "runnable": False,
            "keywords": keywords[:40],
        })

    present = sum(1 for s in out
                  if (skills_dir / s["path"] / "SKILL.md").exists())
    return {
        "licence": LICENCE,
        "source": SOURCE,
        "skills": out,
        "documents_present": present,
        "note": ("Every skill is reference documentation. None is executed by "
                 "this application; runnable is false throughout and the "
                 "interface shows that."),
    }


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    collection = Path(argv[1]).expanduser().resolve()
    if not collection.is_dir():
        print(f"Not a directory: {collection}")
        return 2
    try:
        registry = build(collection)
    except BuildError as error:
        print(f"Cannot build the registry: {error}")
        return 1
    DATA.parent.mkdir(parents=True, exist_ok=True)
    DATA.write_text(json.dumps(registry, separators=(",", ":")),
                    encoding="utf-8")
    size = DATA.stat().st_size / 1024
    print(f"skills written : {len(registry['skills'])}")
    print(f"SKILL.md found : {registry['documents_present']}")
    print(f"runnable here  : {sum(1 for s in registry['skills'] if s['runnable'])}")
    print(f"registry       : {DATA} ({size:.0f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
