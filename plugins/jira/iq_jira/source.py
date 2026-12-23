"""Where raw payloads come from: Atlassian's API (live) or ``recorded/``, and the paged
reads on top of either (ADR 0011 §1).

**Read-only:** ``LiveSource.get`` is the only method that sends to the API host, and it
sends GET with the user's token (``HttpClient.request(tokens=)``), on an allow-list of
paths: the sites, and under ``/ex/jira/{cloudid}/rest/api/3/`` only ``myself``,
``project/search``, a project's ``components``, ``search/jql``, and an issue's
``comment`` and ``changelog``. Nothing else reaches Atlassian.

``RecordedJira.get`` answers the same paths from ``recorded/``, so the reads and the
mapping are the same in both modes.
"""

import re
from collections.abc import Mapping

from pydantic import JsonValue

from inceptiq_sdk import (
    ConfigError,
    InvalidFilter,
    PluginContractError,
    RecordedSource,
    TokenSource,
    UpstreamError,
)
from inceptiq_sdk.http import HttpClient
from iq_jira.mapping import CLOUD, PROJECT

SITES_PATH = "/oauth/token/accessible-resources"
_KEY = r"[A-Z][A-Z0-9_]{0,9}-[1-9][0-9]{0,8}"
_ALLOWED = re.compile(
    rf"{SITES_PATH}|/ex/jira/(?P<cloud>{CLOUD.pattern})/rest/api/3/"
    rf"(?P<call>myself|project/search|search/jql"
    rf"|project/(?P<project>{PROJECT.pattern})/components"
    rf"|issue/(?P<key>{_KEY})/(?:comment|changelog))"
)
ISSUE_FIELDS = (
    "summary,description,status,issuetype,components,reporter,issuelinks,comment,"
    "created,updated,security,project"
)
PAGE = 100
MAX_ISSUES = 5000
"""Note: a full read keeps a project's newest 5,000 issues; page past it if a
project in scope outgrows it."""
MAX_PAGES = 20
"""Note: 1,000 projects per site is far past a sandbox; raise it if one grows."""


def allowed(path: str) -> bool:
    """Whether ``path`` is one of ADR 0011 §1's calls."""
    return _ALLOWED.fullmatch(path) is not None


def api(cloud: str, call: str) -> str:
    return f"/ex/jira/{cloud}/rest/api/3/{call}"


class LiveSource:
    """One Atlassian user's view, through ``api.atlassian.com``."""

    def __init__(self, http: HttpClient) -> None:
        self._http = http

    async def get(
        self,
        tokens: TokenSource | None,
        path: str,
        params: Mapping[str, str | int] | None = None,
        *,
        accept: frozenset[int] = frozenset(),
    ) -> tuple[int, JsonValue]:
        """GET ``path`` with the user's token, if ``allowed``: the status and the body.

        Raises:
            ConfigError: No token source: the connection wasn't opened by core.
            PluginContractError: The path isn't allowed; nothing was sent.
        """
        if not allowed(path):
            msg = "jira: a path outside the read allow-list was refused"
            raise PluginContractError(msg)
        if tokens is None:
            msg = "jira: a live connection needs core's token source"
            raise ConfigError(msg)
        response = await self._http.request(
            "GET", path, params=params, tokens=tokens, accept=accept
        )
        return response.status, response.json()

    async def aclose(self) -> None:
        await self._http.aclose()


class RecordedJira:
    """The same answers, from the synthetic payloads in ``recorded/``: a search page
    is ``search-<nextPageToken or 1>.json`` whatever the query (the reads drop other
    projects' issues); a site's projects ``projects-<cloudid>.json``."""

    def __init__(self, files: RecordedSource) -> None:
        self._files = files

    async def get(
        self,
        tokens: TokenSource | None,
        path: str,
        params: Mapping[str, str | int] | None = None,
        *,
        accept: frozenset[int] = frozenset(),
    ) -> tuple[int, JsonValue]:
        del tokens, accept
        match = _ALLOWED.fullmatch(path)
        if match is None:
            msg = "jira: a path outside the read allow-list was refused"
            raise PluginContractError(msg)
        call = match["call"] or ""
        if path == SITES_PATH:
            name = "accessible-resources.json"
        elif call in ("myself", "project/search"):
            name = (
                "myself.json" if call == "myself" else f"projects-{match['cloud']}.json"
            )
        elif call == "search/jql":
            name = f"search-{(params or {}).get('nextPageToken', 1)}.json"
        elif match["project"]:
            name = f"components-{match['project']}.json"
        else:
            name = f"{call.rpartition('/')[2]}s-{match['key']}.json"  # comments, changelogs
        return 200, self._files.json(name)

    async def aclose(self) -> None:
        return


type Source = LiveSource | RecordedJira


def _field(body: JsonValue, name: str) -> JsonValue:
    return body.get(name) if isinstance(body, dict) else None


def _items(body: JsonValue, name: str) -> list[JsonValue]:
    found = _field(body, name)
    if not isinstance(found, list):
        msg = f"no {name} list in the response"
        raise UpstreamError(None, msg)
    return found


async def get_json(source: Source, tokens: TokenSource | None, path: str) -> JsonValue:
    return (await source.get(tokens, path))[1]


async def projects(
    source: Source, tokens: TokenSource | None, cloud: str
) -> list[JsonValue]:
    """Every project the user can browse on the site (``startAt`` pages)."""
    found: list[JsonValue] = []
    for _ in range(MAX_PAGES):
        params = {"startAt": len(found), "maxResults": 50}
        _, body = await source.get(tokens, api(cloud, "project/search"), params)
        page = _items(body, "values")
        found += page
        if _field(body, "isLast") is not False or not page:
            return found
    msg = f"more than {MAX_PAGES} pages of projects"
    raise UpstreamError(None, msg)


def _refusal(body: JsonValue) -> str:
    messages = _field(body, "errorMessages")
    said = (
        [m for m in messages if isinstance(m, str)]
        if isinstance(messages, list)
        else []
    )
    return "; ".join(said)[:500] or "the filter was refused"


async def search(
    source: Source,
    tokens: TokenSource | None,
    cloud: str,
    jql: str,
    *,
    fields: str = ISSUE_FIELDS,
    page: int = PAGE,
) -> list[JsonValue]:
    """``search/jql`` (GET, ``nextPageToken``), at most ``MAX_ISSUES`` issues.

    Raises:
        InvalidFilter: A 400: Atlassian refused the query, in its own words.
    """
    found: list[JsonValue] = []
    token: str | None = None
    while len(found) < MAX_ISSUES:
        params: dict[str, str | int] = {
            "jql": jql,
            "fields": fields,
            "maxResults": page,
        }
        if token is not None:
            params["nextPageToken"] = token
        status, body = await source.get(
            tokens, api(cloud, "search/jql"), params, accept=frozenset({400})
        )
        if status == 400:
            raise InvalidFilter(_refusal(body))
        found += _items(body, "issues")
        next_token = _field(body, "nextPageToken")
        if _field(body, "isLast") is not False or not isinstance(next_token, str):
            break
        token = next_token
    return found[:MAX_ISSUES]


async def comments(
    source: Source, tokens: TokenSource | None, cloud: str, key: str
) -> JsonValue:
    """The issue's newest 50 comments, when the search held fewer than its total."""
    params = {"orderBy": "-created", "maxResults": 50}
    return (await source.get(tokens, api(cloud, f"issue/{key}/comment"), params))[1]


async def changelog(
    source: Source, tokens: TokenSource | None, cloud: str, key: str
) -> list[JsonValue]:
    """The issue's newest 100 changes, oldest first: one call, two past 100."""
    path = api(cloud, f"issue/{key}/changelog")
    _, body = await source.get(tokens, path, {"startAt": 0, "maxResults": PAGE})
    total = _field(body, "total")
    if isinstance(total, int) and total > PAGE:
        params = {"startAt": total - PAGE, "maxResults": PAGE}
        _, body = await source.get(tokens, path, params)
    return _items(body, "values")
