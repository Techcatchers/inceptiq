"""Where raw payloads come from: GitHub's REST API with the user's token (live) or
``recorded/`` (recorded). Both answer the same questions, so ``mapping`` runs unchanged
on either.

**Read-only:** ``LiveSource._get`` is the only method that sends to api.github.com, and
it sends GET with the user's token (``HttpClient.request(tokens=)``).
"""

from collections.abc import Mapping
from urllib.parse import quote

from pydantic import JsonValue

from inceptiq_sdk import (
    ConfigError,
    FixtureMissing,
    RecordedSource,
    TokenSource,
    UpstreamError,
)
from inceptiq_sdk.http import HttpClient, Response

PER_PAGE = 100
MAX_PAGES = 50
"""Note: 5,000 items is far past any grant we expect; raise it if one outgrows it."""


def _listed(body: JsonValue, key: str, status: int) -> tuple[list[JsonValue], int]:
    chunk = body.get(key) if isinstance(body, dict) else None
    total = body.get("total_count") if isinstance(body, dict) else None
    if not isinstance(chunk, list) or not isinstance(total, int):
        msg = f"no {key} list in the response"
        raise UpstreamError(status, msg)
    return chunk, total


class LiveSource:
    """What one GitHub user can read through the app (G4, G5)."""

    def __init__(self, api: HttpClient) -> None:
        self._api = api

    async def _get(
        self,
        tokens: TokenSource | None,
        path: str,
        params: Mapping[str, str | int] | None = None,
    ) -> Response:
        """GET ``path`` with the user's token.

        Raises:
            ConfigError: No token source: the connection wasn't opened by core.
        """
        if tokens is None:
            msg = "github: a live connection needs core's token source"
            raise ConfigError(msg)
        return await self._api.request("GET", path, params=params, tokens=tokens)

    async def _pages(
        self, tokens: TokenSource | None, path: str, key: str
    ) -> list[JsonValue]:
        """Every item of a paged ``{"total_count": n, "<key>": [...]}`` listing."""
        items: list[JsonValue] = []
        for page in range(1, MAX_PAGES + 1):
            params = {"per_page": PER_PAGE, "page": page}
            response = await self._get(tokens, path, params)
            chunk, total = _listed(response.json(), key, response.status)
            items.extend(chunk)
            if len(chunk) < PER_PAGE or len(items) >= total:
                return items
        msg = f"GET {path}: more than {MAX_PAGES} pages"
        raise UpstreamError(None, msg)

    async def user(self, tokens: TokenSource | None) -> JsonValue:
        return (await self._get(tokens, "/user")).json()

    async def installations(self, tokens: TokenSource | None) -> list[JsonValue]:
        """The app's installations the user can reach (G5)."""
        return await self._pages(tokens, "/user/installations", "installations")

    async def repositories(
        self, tokens: TokenSource | None, installation_id: int
    ) -> list[JsonValue]:
        """The repositories in one installation that the user can read (G5)."""
        path = f"/user/installations/{installation_id}/repositories"
        return await self._pages(tokens, path, "repositories")

    async def repo(self, tokens: TokenSource | None, full_name: str) -> JsonValue:
        return (await self._get(tokens, f"/repos/{full_name}")).json()

    async def branch(
        self, tokens: TokenSource | None, full_name: str, branch: str
    ) -> JsonValue:
        path = f"/repos/{full_name}/branches/{quote(branch, safe='')}"
        return (await self._get(tokens, path)).json()

    async def aclose(self) -> None:
        await self._api.aclose()


class RecordedGithub:
    """The same answers, from the payloads in ``recorded/``."""

    def __init__(self, files: RecordedSource) -> None:
        self._files = files

    async def installations(self, tokens: TokenSource | None) -> list[JsonValue]:
        chunk, _ = _listed(self._files.json("installations.json"), "installations", 200)
        return chunk

    async def repositories(
        self, tokens: TokenSource | None, installation_id: int
    ) -> list[JsonValue]:
        repos, _ = _listed(self._files.json("repositories.json"), "repositories", 200)
        if not repos:
            msg = "iq_github: recorded/repositories.json lists no repositories"
            raise FixtureMissing(msg)
        return repos

    async def repo(self, tokens: TokenSource | None, full_name: str) -> JsonValue:
        for repo in await self.repositories(tokens, 0):
            if isinstance(repo, dict) and repo.get("full_name") == full_name:
                return repo
        msg = f"iq_github: no recorded repository {full_name}"
        raise FixtureMissing(msg)

    async def aclose(self) -> None:
        return


type Source = LiveSource | RecordedGithub
