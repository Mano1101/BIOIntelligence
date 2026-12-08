"""The bio-agent skills registry: what each skill is and which method it serves.

A skill here is a document describing how to carry out one bioinformatics
task -- running AlphaFold, calling variants with GATK, QC-ing a single-cell
matrix. The collection the owner supplied holds 1,677 of them, gathered from
20 public repositories and released under CC0, which is why they can be
redistributed inside this application at all.

What a skill is not
-------------------
A skill is **documentation**, not an implementation. Listing a skill for
``AlphaFold`` does not mean this application can fold a protein; it means the
application can tell you how the task is done and what it needs. The registry
records that distinction in :attr:`Skill.runnable`, which is false for every
skill until something in this codebase actually executes it, and the interface
is required to show it. Presenting a catalogue entry as a working feature is
the exact failure this project's rules name first:

    "A button, catalogue row, README, screenshot, mock result or earlier AI
     claim is not evidence of a working feature."

Counts
------
Nothing here is hard-coded. :func:`summary` counts the registry as loaded, so
a skill added or withdrawn changes what the interface reports without anyone
editing a number.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

#: Written by tools/build_skills_registry.py.
DATA = Path(__file__).resolve().parent / "data" / "skills_catalog.json"

#: The collection's own licence, from its LICENSE file.
LICENCE = "CC0 1.0 Universal"
SOURCE = "https://github.com/BioTender-max/awesome-bio-agent-skills"

#: Skill category -> the application categories it leans towards.
#:
#: These are a *ranking hint only*, never a filter. The collection's own
#: category labels do not survive inspection: ``autodock-vina-docking`` is
#: filed under "clinical", ``bio-primer-design-qpcr-primers`` under
#: "visualization", and ``bio-flow-cytometry-gating-analysis`` under
#: "bioinformatics-general". Gating on them threw away the right skills for
#: 143 of the 298 methods, flow cytometry and microscopy among them. So the
#: match is made on words, and a category that agrees only adds to the score.
CATEGORY_HOMES: dict[str, tuple[str, ...]] = {
    "genomics": ("02", "05"),
    "transcriptomics": ("05",),
    "single-cell": ("05",),
    "epigenomics": ("02", "05"),
    "metagenomics": ("02",),
    "multi-omics": ("05", "08"),
    "proteomics": ("03", "05"),
    "protein-design": ("03", "04"),
    "proteomics-structure": ("04",),
    "pathway": ("08",),
    "clinical": ("02", "09"),
    "database-query": ("10",),
    "workflow": ("11", "12"),
    "bioinformatics-general": ("01", "11", "12"),
    "biology-other": ("01", "06", "07"),
    "visualization": ("06", "11"),
}

STOPWORDS = frozenset({
    "the", "and", "or", "a", "an", "of", "for", "to", "in", "on", "with",
    "use", "this", "skill", "when", "using", "from", "by", "is", "are",
    "that", "it", "as", "at", "be", "can", "will", "which", "data",
    "analysis", "based", "into", "via", "their", "these", "your", "you",
})


class SkillRegistryError(Exception):
    """Raised where the registry cannot be read as documented."""


@dataclass(frozen=True)
class Skill:
    """One entry in the registry."""

    name: str
    folder: str
    repo: str
    category: str
    description: str
    files: int = 0
    path: str = ""
    #: Whether this application executes the skill. Always false today; a
    #: field rather than a constant so that wiring one up later is a change
    #: to data, and the interface needs no edit to stop over-claiming.
    runnable: bool = False
    keywords: tuple[str, ...] = field(default_factory=tuple)

    @property
    def licence(self) -> str:
        return LICENCE

    @property
    def status(self) -> str:
        """What the interface prints beside the skill."""
        return "Runnable here" if self.runnable else "Reference only"

    def explain(self) -> str:
        if self.runnable:
            return f"{self.name}: run by this application."
        return (f"{self.name}: a published description of how this is done, "
                f"from {self.repo}. This application does not run it; it is "
                f"here so you can see what the task involves and what it "
                f"needs.")

    @property
    def homes(self) -> tuple[str, ...]:
        """Application category numbers this skill belongs under."""
        return CATEGORY_HOMES.get(self.category, ())


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", (text or "").lower())
            if w not in STOPWORDS and len(w) > 2}


@lru_cache(maxsize=1)
def registry() -> dict:
    """The installed registry.

    A missing file is an empty registry, not an error: the application runs
    without the skills collection. A file that exists but cannot be read is
    an error, because then something is installed and broken, and silently
    reporting zero skills would hide that.
    """
    if not DATA.exists():
        return {"skills": [], "licence": LICENCE, "source": SOURCE,
                "installed": False}
    try:
        data = json.loads(DATA.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise SkillRegistryError(
            f"{DATA} exists but could not be read ({error}). The skills "
            f"registry is installed and broken; it is not empty.") from error
    if not isinstance(data, dict) or "skills" not in data:
        raise SkillRegistryError(f"{DATA} is not a skills registry.")
    data["installed"] = True
    return data


@lru_cache(maxsize=1)
def skills() -> tuple[Skill, ...]:
    """Every skill, as records."""
    out = []
    for row in registry()["skills"]:
        out.append(Skill(
            name=row.get("name", ""), folder=row.get("folder", ""),
            repo=row.get("repo", ""), category=row.get("category", ""),
            description=row.get("description", ""),
            files=int(row.get("files", 0)), path=row.get("path", ""),
            runnable=bool(row.get("runnable", False)),
            keywords=tuple(row.get("keywords", [])),
        ))
    return tuple(out)


def summary() -> dict:
    """Counts, computed from the registry rather than written down."""
    found = skills()
    by_category: dict[str, int] = {}
    by_repo: dict[str, int] = {}
    for skill in found:
        by_category[skill.category] = by_category.get(skill.category, 0) + 1
        by_repo[skill.repo] = by_repo.get(skill.repo, 0) + 1
    return {
        "installed": registry().get("installed", False),
        "skills": len(found),
        "categories": len(by_category),
        "repositories": len(by_repo),
        "runnable": sum(1 for s in found if s.runnable),
        "reference_only": sum(1 for s in found if not s.runnable),
        "licence": LICENCE,
        "by_category": dict(sorted(by_category.items(), key=lambda kv: -kv[1])),
    }


def search(query: str, *, limit: int = 20,
           category: str = "") -> list[tuple[Skill, float]]:
    """Skills matching ``query``, best first, each with its score.

    The score is returned rather than hidden so a caller can show how close a
    match is, and so a thin result reads as a thin result instead of as the
    answer.
    """
    wanted = _words(query)
    if not wanted:
        return []
    scored = []
    for skill in skills():
        if category and skill.category != category:
            continue
        haystack = set(skill.keywords) or _words(
            f"{skill.name} {skill.description}")
        shared = wanted & haystack
        if not shared:
            continue
        score = len(shared) / len(wanted)
        if skill.name.lower() in query.lower():
            score += 0.5
        scored.append((skill, round(min(score, 1.5), 3)))
    scored.sort(key=lambda pair: (-pair[1], pair[0].name))
    return scored[:limit]


#: A method's own words carry more weight than its subcategory's, which are
#: shared with every sibling method and so cannot tell them apart.
NAME_WEIGHT = 1.0
SUB_WEIGHT = 0.45
#: A skill needs at least this much of a method's own vocabulary before it is
#: worth showing. Below it the match is one incidental word, and an unrelated
#: skill on a method's page is worse than an empty list.
MIN_SCORE = 0.34


@lru_cache(maxsize=1)
def _rarity() -> dict[str, float]:
    """How much one shared word is worth, by how few skills use it.

    Counting shared words equally made "qPCR" worth the same as "analysis",
    so the one skill that genuinely matched a qPCR method scored below the
    threshold while three skills matching "analysis" and "data" sat above it.
    A word used by one skill in a thousand says far more than a word used by
    half of them, and this is what says so.
    """
    found = skills()
    if not found:
        return {}
    total = len(found)
    seen: dict[str, int] = {}
    for skill in found:
        for word in (set(skill.keywords) or _words(
                f"{skill.name} {skill.description}")):
            seen[word] = seen.get(word, 0) + 1
    import math
    return {word: math.log(total / count) for word, count in seen.items()}


def _weight(words: set[str]) -> float:
    """What a set of words is worth in total."""
    rarity = _rarity()
    # A word no skill uses still counts for something: it is as rare as the
    # rarest one seen, not worthless.
    unseen = math.log(len(skills())) if skills() else 1.0
    return sum(rarity.get(word, unseen) for word in words)


def for_method(method: dict, *, limit: int = 6,
               min_score: float = MIN_SCORE) -> list[Skill]:
    """The skills worth showing on one method's page.

    Matched on words, not on the collection's categories (see
    :data:`CATEGORY_HOMES` for why). A method whose vocabulary nothing shares
    gets an empty list, and the interface says there are none rather than
    showing the least-bad match.
    """
    name_words = _words(method.get("name", ""))
    sub_words = _words(method.get("sub", "")) - name_words
    if not name_words and not sub_words:
        return []
    budget = NAME_WEIGHT * _weight(name_words) + SUB_WEIGHT * _weight(sub_words)
    if budget <= 0:
        return []
    number = (method.get("category", "") or "")[:2]

    scored = []
    for skill in skills():
        haystack = set(skill.keywords) or _words(
            f"{skill.name} {skill.description}")
        hit_name = name_words & haystack
        hit_sub = sub_words & haystack
        if not hit_name and len(hit_sub) < 2:
            continue
        score = (NAME_WEIGHT * _weight(hit_name)
                 + SUB_WEIGHT * _weight(hit_sub)) / budget
        if number and number in skill.homes:
            score += 0.08           # the label agrees; a nudge, not a gate
        if score < min_score:
            continue
        scored.append((-score, skill.name, skill))
    scored.sort()
    return [s for _, _, s in scored[:limit]]


def by_category(name: str) -> list[Skill]:
    return [s for s in skills() if s.category == name]


def coverage(methods: list[dict]) -> dict:
    """How many methods have a related skill, and how many skills are used.

    Reported so nobody has to assume the mapping worked. A method with no
    related skill is a method with no related skill; the interface says so
    rather than showing an arbitrary one.
    """
    used: set[str] = set()
    with_any = 0
    for method in methods:
        found = for_method(method)
        if found:
            with_any += 1
            used.update(s.name for s in found)
    return {
        "methods": len(methods),
        "methods_with_skills": with_any,
        "methods_without": len(methods) - with_any,
        "skills_reachable": len(used),
        "skills_total": len(skills()),
    }
