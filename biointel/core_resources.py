"""The resource-connector layer: one record per online source.

Every online source the Live Cell Blueprint reads goes through here, so that
the things that are easy to get wrong once per connector are got right once:

* the host is on an allowlist and the scheme is HTTPS;
* a descriptive User-Agent identifies the application;
* a request that fails for a transient reason is retried with backoff, and one
  that fails for a permanent reason is not;
* a 429 or a 503 with ``Retry-After`` is obeyed rather than hammered;
* the release or version of the resource is captured, so a cached answer can
  say which release it came from;
* errors are classified, because "the network is down", "the identifier does
  not exist" and "the API changed shape" need different handling and a single
  exception type hides the difference.

This module imports no Qt and makes no call of its own at import time.

Honesty note that applies to the whole module: **no live call has ever
succeeded from the environment this was built in.** Every host below is
blocked there. The classification, the retry policy, the backoff arithmetic
and the parsing are tested against recorded responses and simulated failures;
the behaviour of the real endpoints is not. The first run on a connected
machine is the first real test, and ``health()`` exists to make that first run
report what it finds rather than fail obscurely.
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable

from .version import APP_VERSION

#: Sent on every request. A resource owner who sees traffic they do not like
#: needs a way to identify it; an anonymous agent is the thing that gets an IP
#: range blocked for everybody.
USER_AGENT = (f"BIOINTELLIGENCE/{APP_VERSION} "
              "(desktop research application; one user; "
              "contact via the application's About page)")

DEFAULT_TIMEOUT = 25
#: Transient HTTP statuses. Everything else is permanent and is not retried:
#: retrying a 404 cannot make the record exist.
TRANSIENT_STATUS = frozenset({408, 425, 429, 500, 502, 503, 504})
MAX_ATTEMPTS = 3
#: First backoff, doubled each attempt. Kept short because a desktop user is
#: waiting; a server asking for longer via Retry-After overrides it.
BACKOFF_SECONDS = 1.0
#: However long a server asks us to wait, do not block the application for
#: more than this. Past it, give up and say the resource asked for too long.
MAX_RETRY_AFTER = 30.0


# ---------------------------------------------------------------------------
# error classification
# ---------------------------------------------------------------------------

class ResourceError(Exception):
    """Base class, carrying the classification rather than only a message."""

    #: One of: blocked, offline, timeout, rate_limited, not_found,
    #: server_error, bad_response, refused.
    kind = "refused"

    def __init__(self, message: str, *, url: str = "", status: int | None = None):
        super().__init__(message)
        self.url = url
        self.status = status

    def as_dict(self) -> dict:
        return {"ok": False, "error": str(self), "kind": self.kind,
                "url": self.url, "status": self.status}


class HostNotAllowed(ResourceError):
    """The URL names a host that is not registered. Never fetched."""
    kind = "blocked"


class NotHttps(ResourceError):
    kind = "blocked"


class Offline(ResourceError):
    """The network could not be reached at all."""
    kind = "offline"


class Timeout(ResourceError):
    kind = "timeout"


class RateLimited(ResourceError):
    """The resource asked us to slow down, and said for how long."""
    kind = "rate_limited"

    def __init__(self, message: str, *, url: str = "", status: int | None = None,
                 retry_after: float | None = None):
        super().__init__(message, url=url, status=status)
        self.retry_after = retry_after

    def as_dict(self) -> dict:
        return dict(super().as_dict(), retry_after=self.retry_after)


class NotFound(ResourceError):
    """The resource answered, and the record does not exist."""
    kind = "not_found"


class ServerError(ResourceError):
    kind = "server_error"


class BadResponse(ResourceError):
    """The resource answered with something we cannot read.

    This is the one that matters most over time: it is what an API changing
    shape looks like from the inside. It must never be reported as "no data",
    because a user who is told a protein has no annotation will believe it.
    """
    kind = "bad_response"


# ---------------------------------------------------------------------------
# the registry
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Resource:
    """One online source and everything needed to call it safely."""

    key: str
    name: str
    #: Exact hostnames. A subdomain that is not listed is not allowed: the
    #: point of an allowlist is that it does not grow by accident.
    hosts: tuple[str, ...]
    base: str
    #: A cheap URL that proves the service answers. Should return a small body.
    health_url: str
    #: What a release probe reads, and the dotted path into the JSON that
    #: holds it. Empty means this resource does not publish a release.
    version_url: str = ""
    version_path: tuple[str, ...] = ()
    licence: str = ""
    #: Requests per second this build will not exceed, from the resource's own
    #: published guidance where it has any. Conservative by default.
    rate_per_second: float = 3.0
    #: What the connector is used for, in one line, for the GUI's source list.
    used_for: str = ""
    #: True where the resource is a Python package rather than an HTTP API,
    #: so health and version are answered by importing it.
    is_package: bool = False
    package: str = ""
    note: str = ""


RESOURCES: tuple[Resource, ...] = (
    Resource(
        key="uniprot", name="UniProt",
        hosts=("rest.uniprot.org", "www.uniprot.org"),
        base="https://rest.uniprot.org",
        health_url="https://rest.uniprot.org/uniprotkb/P00533.json?fields=accession",
        version_url="", version_path=(),
        licence="CC BY 4.0",
        rate_per_second=3.0,
        used_for="Protein entries, subcellular locations, evidence codes.",
        note=("UniProt publishes its release in the X-UniProt-Release "
              "response header rather than in a JSON body, so the release is "
              "read from the header by fetch_json and not by a version URL."),
    ),
    Resource(
        key="ols", name="EMBL-EBI Ontology Lookup Service",
        hosts=("www.ebi.ac.uk",),
        base="https://www.ebi.ac.uk/ols4/api",
        health_url="https://www.ebi.ac.uk/ols4/api/ontologies/cl",
        version_url="https://www.ebi.ac.uk/ols4/api/ontologies/cl",
        version_path=("config", "version"),
        licence="CC BY 4.0 (OLS); Cell Ontology is CC BY 4.0",
        rate_per_second=2.0,
        used_for="Cell Ontology terms, synonyms, hierarchy, Uberon links.",
        note=("The OLS4 endpoint shape was NOT verified when this registry was "
              "written: EBI rate-limited the check. health() is what confirms "
              "it on a connected machine, and the Cell Ontology tree must not "
              "be trusted until it reports ok."),
    ),
    Resource(
        key="ensembl", name="Ensembl REST",
        hosts=("rest.ensembl.org",),
        base="https://rest.ensembl.org",
        health_url="https://rest.ensembl.org/info/ping?content-type=application/json",
        version_url="https://rest.ensembl.org/info/data?content-type=application/json",
        version_path=("releases", "0"),
        licence="Apache 2.0 (code); data with no restriction",
        rate_per_second=10.0,
        used_for="Gene identifiers, species list, ortholog homology.",
        note="Ensembl asks for no more than 15 requests per second.",
    ),
    Resource(
        key="go", name="Gene Ontology (QuickGO)",
        hosts=("www.ebi.ac.uk",),
        base="https://www.ebi.ac.uk/QuickGO/services",
        health_url="https://www.ebi.ac.uk/QuickGO/services/ontology/go/terms/GO:0005886",
        licence="CC BY 4.0",
        rate_per_second=2.0,
        used_for="Cellular Component terms and GO annotations.",
    ),
    Resource(
        key="reactome", name="Reactome",
        hosts=("reactome.org",),
        base="https://reactome.org/ContentService",
        health_url="https://reactome.org/ContentService/data/database/name",
        version_url="https://reactome.org/ContentService/data/database/version",
        version_path=(),
        licence="CC0 1.0",
        rate_per_second=3.0,
        used_for="Pathways and the reactions a protein takes part in.",
        note="The version endpoint returns a bare number, not JSON.",
    ),
    Resource(
        key="hpa", name="Human Protein Atlas",
        hosts=("www.proteinatlas.org",),
        base="https://www.proteinatlas.org",
        health_url="https://www.proteinatlas.org/api/search_download.php?search=EGFR&format=json&columns=g&compress=no",
        licence="CC BY-SA 3.0",
        rate_per_second=1.0,
        used_for="Human tissue and single-cell-type expression, cell atlas locations.",
        note=("HUMAN ONLY. Non-human data exists only in the Brain Atlas, for "
              "mouse and pig, and only for human genes with one-to-one "
              "orthologues. There is no HPA data for rat, rabbit or guinea "
              "pig, so this resource must never be offered as a source for "
              "them."),
    ),
    Resource(
        key="string", name="STRING",
        hosts=("string-db.org", "version-12-0.string-db.org"),
        base="https://string-db.org/api",
        health_url="https://string-db.org/api/json/version",
        version_url="https://string-db.org/api/json/version",
        version_path=("0", "string_version"),
        licence="CC BY 4.0",
        rate_per_second=1.0,
        used_for="Protein interaction partners and their evidence channels.",
        note="STRING asks callers to keep to about one request per second.",
    ),
    Resource(
        key="census", name="CELLxGENE Census",
        hosts=("census.cellxgene.cziscience.com", "cellxgene.cziscience.com"),
        base="",
        health_url="",
        licence="CC BY 4.0 (data); per-dataset terms also apply",
        rate_per_second=1.0,
        used_for=("Measured single-cell expression per cell type. HUMAN AND "
                  "MOUSE ONLY."),
        is_package=True, package="cellxgene_census",
        note=("Read through the cellxgene_census package over S3, not over a "
              "plain HTTP API, so health and version are answered by opening "
              "the Census release directory. The Census contains only human "
              "and mouse cells, stored as one independent SOMAExperiment per "
              "organism, so each organism is queried separately."),
    ),
    Resource(
        key="phylo", name="Biomni / Phylo API",
        hosts=("api.phylo.bio", "biomni.phylo.bio", "docs.biomni.phylo.bio"),
        base="https://api.phylo.bio/v1",
        health_url="https://api.phylo.bio/v1/projects",
        licence=("Phylo terms of service; the user's own account and data. "
                 "Phylo states task sessions may be used to train their "
                 "models -- do not send anything confidential."),
        rate_per_second=1.0,
        used_for=("The user's own Biomni agent sessions, when they supply an "
                  "API key."),
        note=("Needs an API key the user creates in Biomni Lab (Settings -> "
              "API Keys) and a Pro or Team plan with a prepaid balance; the "
              "API is in early access. No key is bundled and none is stored "
              "in the source. A task can run for hours, so it is polled, "
              "never waited on. This endpoint is the only one in this "
              "registry that is written to as well as read."),
    ),
    Resource(
        key="taxonomy", name="NCBI Taxonomy (E-utilities)",
        hosts=("eutils.ncbi.nlm.nih.gov",),
        base="https://eutils.ncbi.nlm.nih.gov/entrez/eutils",
        health_url=("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"
                    "?db=taxonomy&id=9606&retmode=json"),
        licence="Public domain (US Government work)",
        rate_per_second=2.0,
        used_for="Resolving a species name to an NCBI taxon ID.",
        note=("NCBI allows 3 requests per second without an API key. The rate "
              "here is below that on purpose, because other NCBI connectors "
              "in this application share the same budget."),
    ),
    Resource(
        key="alphafold", name="AlphaFold DB",
        hosts=("alphafold.ebi.ac.uk",),
        base="https://alphafold.ebi.ac.uk/api",
        health_url="https://alphafold.ebi.ac.uk/api/prediction/P00533",
        licence="CC BY 4.0",
        rate_per_second=2.0,
        used_for="Predicted structures and per-residue confidence.",
        note="Every structure here is a prediction, never an experiment.",
    ),
    Resource(
        key="pdb", name="RCSB PDB",
        hosts=("data.rcsb.org", "www.rcsb.org"),
        base="https://data.rcsb.org/rest/v1",
        health_url="https://data.rcsb.org/rest/v1/core/entry/1M17",
        licence="CC0 1.0",
        rate_per_second=5.0,
        used_for="Experimental structures and their resolution and method.",
    ),
    Resource(
        key="reference_images", name="Published reference images",
        hosts=("upload.wikimedia.org", "commons.wikimedia.org",
               "cdn.ncbi.nlm.nih.gov"),
        base="https://commons.wikimedia.org/w/api.php",
        health_url=("https://commons.wikimedia.org/w/api.php"
                    "?action=query&format=json&meta=siteinfo"),
        licence=("Per image, read from the Commons API's own licence field "
                 "at fetch time. Only CC0, public domain, CC BY and CC BY-SA "
                 "are downloaded; anything else is refused and the drawn "
                 "schematic is shown instead."),
        rate_per_second=1.0,
        used_for=("Photographs of the instrument, specimen or subject shown "
                  "on category, subcategory and method tiles."),
        note=("Images and image metadata only. Two sources: the fixed "
              "records in ui_reference_images.REFERENCES, and a per-item "
              "Commons search in ui_live_images. No image is downloaded "
              "before its licence has been read. Nothing here is the "
              "user's own data, and no photograph is ever presented as the "
              "output of a method."),
    ),
    Resource(
        key="europepmc", name="Europe PMC",
        hosts=("www.ebi.ac.uk",),
        base="https://www.ebi.ac.uk/europepmc/webservices/rest",
        health_url=("https://www.ebi.ac.uk/europepmc/webservices/rest/search"
                    "?query=EGFR&format=json&pageSize=1"),
        licence="Per-record; open-access subset is reusable",
        rate_per_second=2.0,
        used_for="Literature behind an annotation.",
    ),
    Resource(
        key="opentargets", name="Open Targets Platform",
        hosts=("api.platform.opentargets.org", "platform.opentargets.org"),
        base="https://api.platform.opentargets.org/api/v4",
        health_url="https://api.platform.opentargets.org/api/v4/graphql/schema",
        licence="CC0 1.0",
        rate_per_second=2.0,
        used_for="Target-disease evidence.",
        note="GraphQL only; there is no REST record endpoint.",
    ),
    Resource(
        key="chembl", name="ChEMBL",
        hosts=("www.ebi.ac.uk",),
        base="https://www.ebi.ac.uk/chembl/api/data",
        health_url="https://www.ebi.ac.uk/chembl/api/data/status.json",
        version_url="https://www.ebi.ac.uk/chembl/api/data/status.json",
        version_path=("chembl_db_version",),
        licence="CC BY-SA 3.0",
        rate_per_second=2.0,
        used_for="Bioactivity for a target.",
    ),
)

BY_KEY: dict[str, Resource] = {r.key: r for r in RESOURCES}
#: Every host any connector may contact. Built from the records so the two
#: cannot drift apart.
ALLOWED_HOSTS: frozenset[str] = frozenset(
    host for resource in RESOURCES for host in resource.hosts)


def resource(key: str) -> Resource:
    try:
        return BY_KEY[key]
    except KeyError:
        raise ResourceError(
            f"{key!r} is not a registered resource. Registered: "
            f"{', '.join(sorted(BY_KEY))}.") from None


def registry() -> list[dict]:
    """The registry as rows, for the GUI's source table and for the docs."""
    return [{"key": r.key, "name": r.name, "hosts": list(r.hosts),
             "licence": r.licence, "used_for": r.used_for,
             "rate_per_second": r.rate_per_second,
             "kind": "python package" if r.is_package else "HTTP API",
             "note": r.note}
            for r in RESOURCES]


# ---------------------------------------------------------------------------
# the allowlist check
# ---------------------------------------------------------------------------

def check_url(url: str) -> Resource:
    """Return the resource a URL belongs to, or refuse it.

    This is the security boundary. A URL that does not pass here is never
    opened, whatever its path looks like and whoever supplied it.
    """
    text = (url or "").strip()
    if not text:
        raise HostNotAllowed("No address was given.", url=text)
    parsed = urllib.parse.urlsplit(text)
    if parsed.scheme.lower() != "https":
        raise NotHttps(
            f"Only HTTPS addresses are fetched; this one is "
            f"{parsed.scheme or 'missing a scheme'}.", url=text)
    host = (parsed.hostname or "").lower()
    matches = [item for item in RESOURCES if host in item.hosts]
    if matches:
        # Several databases share one host: QuickGO, Europe PMC, ChEMBL and
        # the Ontology Lookup Service all live on www.ebi.ac.uk. Matching on
        # the host alone named every one of them "Ontology Lookup Service" in
        # its error messages and paced them as one. The resource whose base
        # path the address sits under is the one being called.
        path = parsed.path or "/"
        best, best_length = matches[0], -1
        for item in matches:
            prefix = urllib.parse.urlsplit(item.base).path.rstrip("/")
            if prefix and (path == prefix or path.startswith(prefix + "/")):
                if len(prefix) > best_length:
                    best, best_length = item, len(prefix)
        return best
    raise HostNotAllowed(
        f"{host or 'that address'} is not one of the databases this build "
        f"contacts. Supported: "
        f"{', '.join(sorted({r.name for r in RESOURCES}))}.", url=text)


# ---------------------------------------------------------------------------
# rate limiting
# ---------------------------------------------------------------------------

class _Pace:
    """The last time each resource was called, so the gap can be kept.

    Per-process and in-memory on purpose. It is not a distributed limiter; it
    stops one desktop application from being the thing that gets an IP
    blocked, which is the only problem it has to solve.
    """

    def __init__(self) -> None:
        self._last: dict[str, float] = {}

    def wait(self, key: str, per_second: float,
             sleep: Callable[[float], None] = time.sleep,
             now: Callable[[], float] = time.monotonic) -> float:
        if per_second <= 0:
            return 0.0
        gap = 1.0 / per_second
        last = self._last.get(key)
        current = now()
        waited = 0.0
        if last is not None and current - last < gap:
            waited = gap - (current - last)
            sleep(waited)
            current = now()
        self._last[key] = current
        return waited

    def forget(self, key: str = "") -> None:
        if key:
            self._last.pop(key, None)
        else:
            self._last.clear()


PACE = _Pace()

#: NCBI E-utilities allow three requests a second without an API key, per
#: user, across every page. The dataset search sends GEO, SRA and Gene
#: searches at once from separate threads and got HTTP 429 for all three on
#: its first live run. Every call to eutils waits its turn here.
NCBI_HOST = "eutils.ncbi.nlm.nih.gov"
NCBI_PER_SECOND = 2.5
_HOST_LOCK = __import__("threading").Lock()


def pace_host(url: str, sleep: Callable[[float], None] = time.sleep,
              now: Callable[[], float] = time.monotonic) -> float:
    """Wait, if needed, before calling a host with a shared rate limit."""
    host = (urllib.parse.urlsplit(url or "").hostname or "").lower()
    if host != NCBI_HOST:
        return 0.0
    with _HOST_LOCK:
        return PACE.wait("ncbi_eutils", NCBI_PER_SECOND, sleep=sleep, now=now)


def _retry_after(headers: Any) -> float | None:
    """Seconds a server asked us to wait, if it asked in a form we can read."""
    if headers is None:
        return None
    try:
        raw = headers.get("Retry-After")
    except Exception:
        return None
    if not raw:
        return None
    try:
        seconds = float(str(raw).strip())
    except ValueError:
        # The header also allows an HTTP date. Parsing it is possible but the
        # value is rarely used that way by these resources, and a wrong parse
        # would produce a silent wait of hours.
        return None
    return seconds if seconds >= 0 else None


# ---------------------------------------------------------------------------
# fetching
# ---------------------------------------------------------------------------

def _open(url: str, timeout: int, accept: str):
    request = urllib.request.Request(
        url, headers={"Accept": accept, "User-Agent": USER_AGENT})
    return urllib.request.urlopen(request, timeout=timeout)


def fetch(url: str, *, timeout: int = DEFAULT_TIMEOUT,
          accept: str = "application/json",
          attempts: int = MAX_ATTEMPTS,
          sleep: Callable[[float], None] = time.sleep,
          opener: Callable[..., Any] | None = None) -> dict:
    """Fetch a URL from a registered host and return a provenance envelope.

    The envelope is the unit everything else stores and displays:

    ``ok`` ``url`` ``status`` ``body`` ``release`` ``resource`` ``retrieved``
    ``attempts`` ``paced``

    Raises a :class:`ResourceError` subclass rather than returning a falsy
    envelope, so that a caller cannot mistake a failure for an empty result.
    """
    item = check_url(url)
    open_url = opener or _open
    paced = PACE.wait(item.key, item.rate_per_second, sleep=sleep)
    last: ResourceError | None = None

    for attempt in range(1, max(1, attempts) + 1):
        try:
            with open_url(url, timeout, accept) as response:
                raw = response.read()
                status = getattr(response, "status", 200) or 200
                headers = getattr(response, "headers", None)
                return {
                    "ok": True, "url": url, "status": int(status),
                    "body": raw.decode("utf-8", "replace"),
                    "release": _release_from_headers(headers),
                    "resource": item.key,
                    "retrieved": _timestamp(),
                    "attempts": attempt, "paced": round(paced, 3),
                }
        except urllib.error.HTTPError as error:
            status = int(getattr(error, "code", 0) or 0)
            after = _retry_after(getattr(error, "headers", None))
            if status in (401, 403):
                raise ResourceError(
                    f"{item.name} refused the request (HTTP {status}). This "
                    f"usually means a key or a different endpoint is needed.",
                    url=url, status=status) from None
            if status == 404:
                raise NotFound(
                    f"{item.name} has no record at that address (HTTP 404).",
                    url=url, status=status) from None
            if status == 429:
                last = RateLimited(
                    f"{item.name} asked for fewer requests (HTTP 429)"
                    + (f"; it asked to wait {after:g}s." if after else "."),
                    url=url, status=status, retry_after=after)
            elif status in TRANSIENT_STATUS:
                last = ServerError(
                    f"{item.name} returned HTTP {status}.", url=url,
                    status=status)
            else:
                raise ServerError(
                    f"{item.name} returned HTTP {status}.", url=url,
                    status=status) from None
        except TimeoutError:
            last = Timeout(f"{item.name} did not answer within {timeout}s.",
                           url=url)
        except urllib.error.URLError as error:
            reason = getattr(error, "reason", error)
            if isinstance(reason, TimeoutError):
                last = Timeout(
                    f"{item.name} did not answer within {timeout}s.", url=url)
            else:
                last = Offline(
                    f"{item.name} could not be reached: {reason}. Check the "
                    f"network, or use offline mode, which reads the cache.",
                    url=url)
        except (ValueError, OSError) as error:
            raise BadResponse(
                f"{item.name} answered with something this build could not "
                f"read: {error}", url=url) from None

        if attempt >= max(1, attempts):
            break
        delay = BACKOFF_SECONDS * (2 ** (attempt - 1))
        asked = getattr(last, "retry_after", None)
        if asked is not None:
            if asked > MAX_RETRY_AFTER:
                raise RateLimited(
                    f"{item.name} asked to wait {asked:g}s, which is longer "
                    f"than this build will block for. Try again later.",
                    url=url, status=getattr(last, "status", None),
                    retry_after=asked)
            delay = asked
        sleep(delay)

    raise last or Offline(f"{item.name} could not be reached.", url=url)


def post_json(url: str, body: dict, *, token: str = "",
              timeout: int = DEFAULT_TIMEOUT,
              attempts: int = MAX_ATTEMPTS,
              sleep: Callable[[float], None] = time.sleep,
              opener: Callable[..., Any] | None = None) -> dict:
    """Send JSON to a registered host and read JSON back.

    Everything :func:`fetch` enforces applies here too -- the allowlist, the
    scheme, the pacing, the classification -- because a request that writes
    is the last one that should skip those checks.

    ``token`` is sent as a bearer credential. It is never logged, never
    cached, and the value is not placed in the URL: a key in a query string
    ends up in server logs and in this application's own cache index.
    """
    item = check_url(url)
    payload = json.dumps(body or {}).encode("utf-8")
    headers = {"Content-Type": "application/json",
               "Accept": "application/json",
               "User-Agent": USER_AGENT}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    def open_post(target: str, how_long: int, accept: str):
        request = urllib.request.Request(target, data=payload,
                                         headers=headers, method="POST")
        return urllib.request.urlopen(request, timeout=how_long)

    envelope = fetch(url, timeout=timeout, attempts=attempts, sleep=sleep,
                     opener=opener or open_post)
    try:
        envelope["data"] = json.loads(envelope.pop("body") or "{}")
    except json.JSONDecodeError as error:
        raise BadResponse(
            f"{item.name} answered with something that is not JSON "
            f"({error}).", url=url, status=envelope.get("status")) from None
    return envelope


def fetch_json_with_token(url: str, *, token: str = "", **kwargs) -> dict:
    """:func:`fetch_json` with a bearer credential on the request."""
    if not token:
        return fetch_json(url, **kwargs)

    def open_with_token(target: str, how_long: int, accept: str):
        request = urllib.request.Request(target, headers={
            "Accept": accept, "User-Agent": USER_AGENT,
            "Authorization": f"Bearer {token}"})
        return urllib.request.urlopen(request, timeout=how_long)

    return fetch_json(url, opener=open_with_token, **kwargs)


def fetch_json(url: str, **kwargs) -> dict:
    """:func:`fetch`, with the body parsed. ``data`` replaces ``body``."""
    envelope = fetch(url, **kwargs)
    try:
        envelope["data"] = json.loads(envelope.pop("body"))
    except json.JSONDecodeError as error:
        name = BY_KEY[envelope["resource"]].name
        raise BadResponse(
            f"{name} answered with something that is not JSON ({error}). "
            f"This is what an API changing shape looks like; it is not the "
            f"same as the record being absent.", url=url,
            status=envelope.get("status")) from None
    return envelope


def _release_from_headers(headers: Any) -> str:
    """A resource's release, where it puts it in a header."""
    if headers is None:
        return ""
    for name in ("X-UniProt-Release", "X-Ensembl-Release", "X-API-Version"):
        try:
            value = headers.get(name)
        except Exception:
            value = None
        if value:
            return str(value).strip()
    return ""


def _timestamp() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ---------------------------------------------------------------------------
# health and release
# ---------------------------------------------------------------------------

def health(key: str, *, timeout: int = 10,
           fetcher: Callable[..., dict] | None = None) -> dict:
    """Ask one resource whether it is answering, and with what.

    The first thing to run on a machine that has a network, because nothing in
    this layer has ever been exercised against a live endpoint.
    """
    item = resource(key)
    report = {"key": item.key, "name": item.name, "ok": False,
              "checked": _timestamp(), "detail": "", "release": "",
              "kind": "python package" if item.is_package else "HTTP API"}

    if item.is_package:
        try:
            module = __import__(item.package)
        except ImportError as error:
            report["detail"] = (
                f"the {item.package} package is not installed ({error}). "
                f"{item.name} cannot be read without it.")
            report["kind_of_problem"] = "missing_package"
            return report
        report["ok"] = True
        report["release"] = str(getattr(module, "__version__", "") or "")
        report["detail"] = (
            f"{item.package} {report['release']} is importable. This says the "
            f"package is present, not that its data can be reached: that "
            f"needs a call, which health() does not make because opening the "
            f"Census downloads an index.")
        return report

    if not item.health_url:
        report["detail"] = "no health endpoint is registered for this resource."
        return report

    call = fetcher or fetch
    try:
        envelope = call(item.health_url, timeout=timeout, attempts=1,
                        accept="application/json, text/plain;q=0.9")
    except ResourceError as error:
        report["detail"] = str(error)
        report["kind_of_problem"] = error.kind
        return report
    report["ok"] = True
    report["status"] = envelope.get("status")
    report["release"] = envelope.get("release", "")
    report["detail"] = f"answered HTTP {envelope.get('status')}."
    return report


def release(key: str, *, timeout: int = 10,
            fetcher: Callable[..., dict] | None = None) -> str:
    """The release or version string a resource publishes, or ``""``.

    An empty answer is not an error: several of these resources publish no
    release at all. It is recorded as empty so a cached answer says "release
    unknown" rather than implying one.
    """
    item = resource(key)
    if item.is_package:
        try:
            return str(getattr(__import__(item.package), "__version__", "") or "")
        except ImportError:
            return ""
    if not item.version_url:
        return ""
    call = fetcher or fetch
    try:
        envelope = call(item.version_url, timeout=timeout, attempts=1)
    except ResourceError:
        return ""
    body = envelope.get("body", "")
    if not item.version_path:
        text = body.strip().strip('"')
        return text[:40]
    try:
        value: Any = json.loads(body)
    except json.JSONDecodeError:
        return ""
    for step in item.version_path:
        try:
            value = value[int(step)] if step.isdigit() else value[step]
        except (KeyError, IndexError, TypeError, ValueError):
            return ""
    return str(value)


def health_report(keys: tuple[str, ...] = (), **kwargs) -> dict:
    """Health for several resources at once, for the Build Status page."""
    chosen = keys or tuple(BY_KEY)
    checks = [health(key, **kwargs) for key in chosen]
    return {
        "checked": _timestamp(),
        "resources": checks,
        "answering": sum(1 for c in checks if c["ok"]),
        "total": len(checks),
        "method": ("One cheap request per resource, no retry, short timeout. "
                   "A resource that answers is reachable; it does not follow "
                   "that every endpoint this build uses is still the right "
                   "shape."),
        "limitations": ("No live call has been made from the environment this "
                        "application was built in: every host is blocked "
                        "there. This report is the first evidence that any "
                        "connector works."),
    }


# ---------------------------------------------------------------------------
# plain messages for failures that did not come through fetch()
# ---------------------------------------------------------------------------

def plain_failure(name: str, error: BaseException) -> str:
    """Say in plain words why an online source failed.

    Several pages call their databases directly rather than through
    :func:`fetch`, and used to show the raw exception, such as
    "URLError: <urlopen error [Errno 11001] getaddrinfo failed>". That tells a
    user nothing about whether to check the network, wait, or report a bug.
    This sorts the error into those cases. The technical text is kept by the
    caller next to it, for a bug report.
    """
    import socket
    if isinstance(error, ResourceError):
        return str(error)
    status = None
    try:
        import requests
        if isinstance(error, requests.Timeout):
            return f"{name} did not answer in time. Try again in a minute."
        if isinstance(error, requests.ConnectionError):
            return (f"Could not reach {name}. Check the internet connection, "
                    f"then try again.")
        if isinstance(error, requests.HTTPError) and error.response is not None:
            status = int(error.response.status_code)
    except ImportError:
        pass
    if isinstance(error, urllib.error.HTTPError):
        status = int(getattr(error, "code", 0) or 0)
    if status is not None:
        if status == 404:
            return f"{name} has no record for this search (HTTP 404)."
        if status == 429:
            return (f"{name} asked for fewer requests (HTTP 429). Wait a "
                    f"minute and try again.")
        if status >= 500:
            return (f"{name} had a problem on its side (HTTP {status}). Try "
                    f"again later.")
        return f"{name} refused the request (HTTP {status})."
    if isinstance(error, (TimeoutError, socket.timeout)):
        return f"{name} did not answer in time. Try again in a minute."
    if isinstance(error, urllib.error.URLError):
        if isinstance(getattr(error, "reason", None), (TimeoutError, socket.timeout)):
            return f"{name} did not answer in time. Try again in a minute."
        return (f"Could not reach {name}. Check the internet connection, "
                f"then try again.")
    if isinstance(error, ConnectionError):
        return (f"Could not reach {name}. Check the internet connection, "
                f"then try again.")
    if isinstance(error, (ValueError, KeyError)) and "JSON" in type(error).__name__ + str(error):
        return (f"{name} sent an answer this version cannot read. The service "
                f"may have changed; please report it.")
    if isinstance(error, json.JSONDecodeError):
        return (f"{name} sent an answer this version cannot read. The service "
                f"may have changed; please report it.")
    return f"{name} failed: {error}"
