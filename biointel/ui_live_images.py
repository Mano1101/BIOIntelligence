"""Resolve a real published photograph for every category, subcategory and
method, live, from Wikimedia Commons.

Why this exists
---------------
The schematics in :mod:`biointel.ui_method_art` are drawings this application
makes. They are honest about being drawings, but they are drawings. For a tile
to carry an actual photograph of the instrument, the gel, the plate or the
specimen, the picture has to come from somewhere that publishes photographs
under a licence that allows redistribution.

No URL is written into this file. Writing one would mean asserting, from here,
that a particular file exists at a particular address under a particular
licence -- three claims that cannot be checked from a build machine with no
route to the internet. Instead each item carries a **search term**, and the
licence is read out of the Commons API's own answer at the moment the image is
fetched. If the answer does not say the file is CC0, public domain, CC BY or
CC BY-SA, the image is not downloaded and the schematic is shown instead.

That ordering matters: the licence gate is applied to the API's statement about
the file, before any image bytes are requested.

What can come back
------------------
``Resolution.reason`` is never a guess. The five outcomes are kept apart on
purpose, because collapsing them is how an absence of data turns into a
finding:

``ok``              a licence-clean file was found.
``no_result``       the API answered and had nothing for this term.
``licence_blocked`` files came back; none carried a licence we may use.
``api_change``      the answer did not have the shape the API documents.
``offline``         offline mode, and nothing for this term is in the cache.

``no_result`` means "Commons has no such photograph". ``api_change`` means
"we could not read the answer". They are different sentences and the interface
shows them as different sentences.
"""

from __future__ import annotations

import html
import re
import urllib.parse
from dataclasses import dataclass, field
from typing import Any, Callable

from . import core_cache as cache
from . import core_resources as res

#: The Commons API endpoint. The host is on the ``reference_images``
#: allowlist; :func:`core_resources.fetch` refuses anything that is not.
API = "https://commons.wikimedia.org/w/api.php"

#: Licences this build may redistribute inside a desktop application.
#: Matched against the API's own ``LicenseShortName``/``UsageTerms``.
#: Deliberately narrow: an unrecognised licence is refused, never assumed.
ALLOWED = (
    re.compile(r"\bCC0\b", re.I),
    re.compile(r"\bpublic\s*domain\b", re.I),
    re.compile(r"\bPD[- ]", re.I),
    re.compile(r"\bCC[ -]BY(?:[ -]SA)?(?:[ -][0-9.]+)?\b", re.I),
)

#: Licences that look free at a glance and are not. Checked first, so a
#: string like "CC BY-NC 4.0" can never match the CC BY pattern above.
REFUSED = (
    re.compile(r"\bNC\b|\bnon[- ]?commercial\b", re.I),
    re.compile(r"\bND\b|\bno[- ]?deriv", re.I),
    re.compile(r"\bfair\s*use\b|\bnon[- ]?free\b", re.I),
    re.compile(r"\bGFDL\b", re.I),  # share-alike but with an invariant clause
)

#: Only real raster photographs. A diagram uploaded as SVG is still a drawing,
#: which is the thing this module exists to replace.
ACCEPTED_MIME = ("image/jpeg", "image/png", "image/tiff")

#: Below this a file is a thumbnail or an icon, not a usable photograph.
MIN_WIDTH = 320

#: Thumbnail width requested from Commons. Tiles are 290px wide at most.
THUMB_WIDTH = 640


class LiveImageError(Exception):
    """Raised only where a caller asked for something that cannot be done."""


@dataclass(frozen=True)
class Resolution:
    """What a search term resolved to, and why."""

    term: str
    reason: str
    title: str = ""
    url: str = ""
    descriptor: str = ""
    artist: str = ""
    licence: str = ""
    licence_url: str = ""
    width: int = 0
    height: int = 0
    #: Every licence string seen while deciding, so a ``licence_blocked``
    #: result can say what it refused rather than just that it refused.
    refused: tuple[str, ...] = field(default_factory=tuple)

    @property
    def ok(self) -> bool:
        return self.reason == "ok"

    @property
    def attribution(self) -> str:
        """The credit line shown under the image.

        Built only from fields the API returned. An empty artist is left
        empty rather than filled with "Unknown": a credit line that invents
        an author is worse than one that is short.
        """
        parts = ["Wikimedia Commons"]
        if self.artist:
            parts.append(self.artist)
        if self.licence:
            parts.append(self.licence)
        return " · ".join(parts)

    def explain(self) -> str:
        """One sentence a person can act on."""
        if self.reason == "ok":
            return f"{self.title} ({self.licence})."
        if self.reason == "no_result":
            return (f"Wikimedia Commons has no photograph for "
                    f"'{self.term}'. The schematic is shown instead.")
        if self.reason == "licence_blocked":
            seen = ", ".join(self.refused) if self.refused else "none readable"
            return (f"Photographs exist for '{self.term}', but none carries a "
                    f"licence this application may redistribute ({seen}). "
                    f"The schematic is shown instead.")
        if self.reason == "api_change":
            return (f"The Commons answer for '{self.term}' did not have the "
                    f"documented shape, so it could not be read. This is an "
                    f"API change, not an absence of photographs.")
        if self.reason == "offline":
            return (f"Offline, and '{self.term}' has not been fetched before, "
                    f"so there is nothing cached. The schematic is shown "
                    f"instead.")
        return f"Unrecognised outcome '{self.reason}' for '{self.term}'."


def _plain(value: str) -> str:
    """Commons returns small HTML fragments in ``Artist``. Strip to text."""
    text = re.sub(r"<[^>]+>", " ", value or "")
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def licence_allowed(statement: str) -> bool:
    """Whether a licence string, as the API wrote it, may be redistributed.

    Refusals are tested before permissions so that a narrower variant of a
    permitted family ("CC BY-NC 4.0") cannot pass on the strength of the
    broader pattern.
    """
    text = statement or ""
    if not text.strip():
        return False
    if any(pattern.search(text) for pattern in REFUSED):
        return False
    return any(pattern.search(text) for pattern in ALLOWED)


def query_url(term: str, *, limit: int = 8) -> str:
    """The Commons API call for one search term.

    ``generator=search`` with ``prop=imageinfo`` asks for the candidate files
    and their licence metadata in one round trip, so the licence is known
    before anything is downloaded.
    """
    if not term or not term.strip():
        raise LiveImageError("A search term is required.")
    params = {
        "action": "query",
        "format": "json",
        "formatversion": "2",
        "generator": "search",
        "gsrsearch": f"filetype:bitmap {term.strip()}",
        "gsrnamespace": "6",
        "gsrlimit": str(limit),
        "prop": "imageinfo",
        "iiprop": "url|size|mime|extmetadata",
        "iiurlwidth": str(THUMB_WIDTH),
    }
    return f"{API}?{urllib.parse.urlencode(params)}"


def _meta(page: dict, key: str) -> str:
    """One ``extmetadata`` value, or an empty string."""
    info = (page.get("imageinfo") or [{}])[0]
    extra = info.get("extmetadata") or {}
    return _plain(str((extra.get(key) or {}).get("value", "")))


def _candidate(page: dict) -> dict | None:
    """The usable parts of one search hit, or ``None`` if it is not usable."""
    info_list = page.get("imageinfo")
    if not isinstance(info_list, list) or not info_list:
        return None
    info = info_list[0]
    if not isinstance(info, dict):
        return None
    if info.get("mime") not in ACCEPTED_MIME:
        return None
    width = info.get("width") or 0
    if not isinstance(width, int) or width < MIN_WIDTH:
        return None
    url = info.get("thumburl") or info.get("url") or ""
    if not url.startswith("https://"):
        return None
    return {
        "title": page.get("title", ""),
        "url": url,
        "descriptor": info.get("descriptionurl", ""),
        "width": info.get("thumbwidth") or width,
        "height": info.get("thumbheight") or info.get("height") or 0,
    }


def resolve(term: str, *, limit: int = 8, pick: int = 0,
            fetch: Callable[..., dict] | None = None,
            **kwargs: Any) -> Resolution:
    """Find one licence-clean photograph for ``term``.

    ``pick`` chooses among the licence-clean hits for the same term, wrapping
    if there are fewer than asked for. 155 of the 298 methods share their
    subcategory's term, and without this every tile in a subcategory would
    carry the identical photograph; with it they draw different files from
    the same search. It changes which image is shown, never whether the
    licence gate was applied.

    ``fetch`` is injected so the whole of this module can be tested without
    a network. It must behave like :func:`core_resources.fetch_json`.
    """
    call = fetch or res.fetch_json
    url = query_url(term, limit=limit)

    try:
        envelope = call(url, accept="application/json", **kwargs)
    except res.BadResponse:
        return Resolution(term=term, reason="api_change")
    except res.Offline:
        return Resolution(term=term, reason="offline")

    data = envelope.get("data")
    if not isinstance(data, dict):
        return Resolution(term=term, reason="api_change")

    if "query" not in data:
        # The documented shape for "nothing matched" is a response with no
        # ``query`` key at all. An error object is a different thing.
        if "error" in data:
            return Resolution(term=term, reason="api_change")
        return Resolution(term=term, reason="no_result")

    pages = data["query"].get("pages")
    if not isinstance(pages, list):
        return Resolution(term=term, reason="api_change")
    if not pages:
        return Resolution(term=term, reason="no_result")

    refused: list[str] = []
    clean: list[Resolution] = []
    for page in pages:
        if not isinstance(page, dict):
            continue
        candidate = _candidate(page)
        if candidate is None:
            continue
        licence = _meta(page, "LicenseShortName") or _meta(page, "UsageTerms")
        if not licence_allowed(licence):
            refused.append(licence or "licence not stated")
            continue
        clean.append(Resolution(
            term=term, reason="ok",
            title=candidate["title"],
            url=candidate["url"],
            descriptor=candidate["descriptor"],
            artist=_meta(page, "Artist"),
            licence=licence,
            licence_url=_meta(page, "LicenseUrl"),
            width=candidate["width"], height=candidate["height"],
        ))

    if clean:
        return clean[pick % len(clean)]

    if refused:
        # Keep the list short; the point is to name the kind of refusal.
        unique = list(dict.fromkeys(refused))[:4]
        return Resolution(term=term, reason="licence_blocked",
                          refused=tuple(unique))
    return Resolution(term=term, reason="no_result")


def image_bytes(resolution: Resolution, *,
                fetch: Callable[..., dict] | None = None,
                **kwargs: Any) -> bytes:
    """Download the photograph a resolution points at.

    Refuses outright unless the resolution passed the licence gate, so there
    is no path through this module that downloads a file whose licence was
    not read first.
    """
    if not resolution.ok:
        raise LiveImageError(
            f"Nothing to download: {resolution.explain()}")
    if not licence_allowed(resolution.licence):
        raise LiveImageError(
            f"'{resolution.licence}' is not a licence this build "
            f"redistributes, so {resolution.title} is not downloaded.")
    call = fetch or res.fetch
    envelope = call(resolution.url, accept="image/*", **kwargs)
    body = envelope.get("body")
    if isinstance(body, str):
        return body.encode("latin-1", "ignore")
    return body or b""


# -- cache ------------------------------------------------------------------
# Raw API answers and parsed resolutions are stored under different keys, so
# a parsed record can never be mistaken for what the service actually said.

def _raw_key(term: str) -> str:
    return f"{API}#search={urllib.parse.quote(term)}"


def _parsed_key(term: str, pick: int = 0) -> str:
    return f"{API}#resolved={urllib.parse.quote(term)}&pick={pick}"


def cached(term: str, *, pick: int = 0,
           ttl_days: float = 30.0) -> Resolution | None:
    """A previously resolved term, or ``None``."""
    entry = cache.read(_parsed_key(term, pick), ttl_days=ttl_days)
    if entry is None or not isinstance(entry.data, dict):
        return None
    fields = dict(entry.data)
    fields["refused"] = tuple(fields.get("refused") or ())
    try:
        return Resolution(**fields)
    except TypeError:
        # A cache written by an older build. Treat as a miss rather than
        # guessing which fields it meant.
        return None


def remember(resolution: Resolution, *, pick: int = 0,
             raw: Any = None) -> None:
    """Store a resolution, and the answer it was read out of."""
    if raw is not None:
        cache.write(_raw_key(resolution.term), raw,
                    resource="reference_images")
    cache.write(_parsed_key(resolution.term, pick), {
        "term": resolution.term, "reason": resolution.reason,
        "title": resolution.title, "url": resolution.url,
        "descriptor": resolution.descriptor, "artist": resolution.artist,
        "licence": resolution.licence, "licence_url": resolution.licence_url,
        "width": resolution.width, "height": resolution.height,
        "refused": list(resolution.refused),
    }, resource="reference_images")


def resolve_cached(term: str, *, pick: int = 0, offline: bool = False,
                   ttl_days: float = 30.0,
                   fetch: Callable[..., dict] | None = None,
                   **kwargs: Any) -> Resolution:
    """:func:`resolve`, through the cache.

    In offline mode a miss is reported as ``offline`` -- "not asked" -- and
    never as ``no_result``, which would claim Commons had been consulted.
    """
    hit = cached(term, pick=pick, ttl_days=ttl_days)
    if hit is not None:
        return hit
    if offline:
        return Resolution(term=term, reason="offline")
    found = resolve(term, pick=pick, fetch=fetch, **kwargs)
    remember(found, pick=pick)
    return found
