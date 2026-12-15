"""Which one tool on a page a method actually means.

The problem
-----------
Several hundred methods open 30 pages, and those pages hold 204 tabs
between them. So
choosing "Standard curve (ELISA)" opened the Lab Assays page with ELISA,
Western blot, qPCR, enzyme kinetics and dose-response all side by side, and
choosing qPCR opened exactly the same screen. The catalogue knew which
method you picked and then showed you everything.

What this decides
-----------------
Given a method and the tab names its page actually has, which single tab the
method means -- and, just as importantly, when it does not know.

Three outcomes, and the interface says which it got:

``recorded``  the pairing is written down in :data:`TAB_FOR_METHOD`.
``matched``   nothing is written down, but the method's own wording covers
              the tab's wording well enough to be worth acting on.
``unknown``   neither. The whole page is shown, unchanged. Picking the
              nearest tab in this case would quietly send someone to the
              wrong tool, which is worse than showing them the page they
              were already getting.

Why the matching alone is not enough
------------------------------------
It was measured against the real catalogue before any of this was written,
when it still listed 394 methods with their duplicates. Of the 340 that
opened a page: 37 open a page with no tabs and are already one thing;
108 cover a tab's wording confidently; 25 cover one weakly; and 170 share
nothing with any tab on their own page. So wording settles about a third
of it, and the remaining 195 are decisions someone has to make and write
down. :data:`TAB_FOR_METHOD` is where they go, and
:func:`coverage` reports how many are still outstanding.

That number is meant to be read, not hidden. A mapping that guessed the
other 195 would look finished and be wrong in a way nobody could see.
"""
from __future__ import annotations

import re

from .core_skills import STOPWORDS

#: Method id -> the exact tab text it means, as the page spells it.
#:
#: Written by hand, one at a time, by reading what the method says and what
#: the tab does. Everything in here was decided; nothing was generated.
TAB_FOR_METHOD: dict[str, str] = {}

#: Words that appear in tab names and say nothing about which tool it is.
#: "How to read these" and "Methods && limitations" are reference tabs on
#: almost every page, and without this they attract any method whose
#: description mentions a method or a limitation -- which is all of them.
GENERIC = frozenset({
    "analysis", "analyse", "analyze", "advanced", "how", "read", "these",
    "this", "what", "numbers", "mean", "means", "can", "cannot", "show",
    "tell", "you", "summary", "tools", "external", "methods", "limitations",
    "not", "and", "the", "for", "with", "from", "into", "its",
})

#: How much of a tab's own wording the method has to cover before the match
#: is acted on. Measured, not chosen by eye: at 0.5 the 108 confident
#: matches are the ones whose names genuinely name the same thing
#: ("BLAST search" -> "BLAST search", "Compensation" -> "Compensation"),
#: and the weak band below it is where the wrong answers start
#: ("Language-model embeddings" -> "Signature scan (sequence)").
MIN_COVER = 0.5


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", (text or "").lower())
            if w not in STOPWORDS and w not in GENERIC and len(w) > 2}


def _clean_tab(text: str) -> str:
    """A tab's label as Qt gives it.

    Qt doubles an ampersand in a tab label to escape the keyboard mnemonic,
    so "Domains && PTMs" is displayed as "Domains & PTMs". Both spellings
    have to match the same tab.
    """
    return (text or "").replace("&&", "&")


def focus_for(method: dict, tab_names) -> tuple[str | None, str]:
    """The one tab this method means, and how that was decided.

    Returns ``(tab_name, how)`` where *how* is ``recorded``, ``matched`` or
    ``unknown``. ``tab_name`` is None when it is unknown.
    """
    names = [n for n in (tab_names or []) if n]
    if not names:
        return None, "unknown"

    recorded = TAB_FOR_METHOD.get(method.get("id", ""))
    if recorded:
        wanted = _clean_tab(recorded)
        for name in names:
            if _clean_tab(name) == wanted:
                return name, "recorded"
        # Written down, but that tab is not on the page any more. Say
        # nothing rather than silently picking a different one.
        return None, "unknown"

    if len(names) == 1:
        return names[0], "matched"

    method_words = _words(method.get("name", "")) | _words(method.get("principle", ""))
    if not method_words:
        return None, "unknown"
    best, best_score = None, 0.0
    for name in names:
        tab_words = _words(_clean_tab(name))
        if not tab_words:
            continue
        covered = len(method_words & tab_words) / len(tab_words)
        if covered > best_score:
            best, best_score = name, covered
    if best is not None and best_score >= MIN_COVER:
        return best, "matched"
    return None, "unknown"


def explain(how: str, tab_name: str | None, total: int) -> str:
    """What the interface tells the user about the narrowing it did."""
    if how == "recorded":
        return (f"Showing {tab_name} only, which is the tool this method "
                f"uses. {total} tools on this page.")
    if how == "matched":
        return (f"Showing {tab_name} only -- matched to this method by its "
                f"wording, so check it is the right one. {total} tools on "
                f"this page.")
    return (f"This page holds {total} tools and it is not recorded which one "
            f"this method uses, so all of them are shown.")


def coverage(methods: list[dict], tabs_by_page: dict) -> dict:
    """How much of the catalogue can be narrowed to one tool, and how.

    Written for the Build Status page and for the tests: the point of the
    number is that the work left is visible.
    """
    out = {"no_page": 0, "page_has_no_tabs": 0,
           "recorded": 0, "matched": 0, "unknown": 0}
    for method in methods:
        page = method.get("page")
        if not page:
            out["no_page"] += 1
            continue
        names = tabs_by_page.get(page) or []
        if not names:
            out["page_has_no_tabs"] += 1
            continue
        _tab, how = focus_for(method, names)
        out[how if how != "unknown" else "unknown"] += 1
    out["decisions_outstanding"] = out["unknown"]
    return out
