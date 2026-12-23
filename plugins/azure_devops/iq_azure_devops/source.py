"""Where raw payloads come from: Azure DevOps' REST API (live) or ``recorded/``
(recorded). Both answer the same questions, so ``mapping`` runs unchanged on either.

**Read-only:** ``LiveSource._get`` is the only method that sends to Azure DevOps, and
it sends GET (ADR 0019 §4). It authenticates as one route: the PAT as Basic, built per
request from the ``SecretStr``, or core's token source as Bearer. A 203, or a 2xx body
that isn't JSON, is a sign-in page: ``AuthError``. The SDK never follows a redirect.
"""

from collections.abc import Collection, Mapping
from typing import Self

from pydantic import JsonValue, SecretStr

from inceptiq_sdk import (
    AuthError,
    ConfigError,
    FixtureMissing,
    RecordedSource,
    TokenSource,
    UpstreamError,
)
from inceptiq_sdk.http import HttpClient, Response
from iq_azure_devops import mapping
from iq_azure_devops.mapping import q

API_VERSION = "7.1"
HEADERS = {
    "Accept": "application/json",
    "User-Agent": "INCEPTIQ",
    "X-TFS-FedAuthRedirect": "Suppress",
}
"""Without the last, a refused credential can come back as a 302 to a sign-in page."""
DEV_URL = "https://dev.azure.com"
VSSPS_URL = "https://app.vssps.visualstudio.com"
FORBIDDEN = 403


def _body(response: Response, path: str) -> JsonValue:
    if response.status == 203:
        msg = f"GET {path} answered 203: a sign-in page"
        raise AuthError(msg)
    try:
        return response.json()
    except UpstreamError:
        msg = f"GET {path} answered with a page, not JSON: a sign-in page"
        raise AuthError(msg) from None


class LiveSource:
    """What one PAT, or one signed-in user, can read."""

    def __init__(
        self, dev: HttpClient, vssps: HttpClient, pat: SecretStr | None
    ) -> None:
        self._dev = dev
        self._vssps = vssps
        self._pat = pat

    @property
    def pat(self) -> SecretStr | None:
        return self._pat

    async def _get(
        self,
        api: HttpClient,
        tokens: TokenSource | None,
        path: str,
        params: Mapping[str, str] | None = None,
        *,
        accept: Collection[int] = (),
        version: str = API_VERSION,
    ) -> Response:
        """GET ``path`` as this connection's route.

        Raises:
            ConfigError: No PAT and no token source: core didn't open it.
        """
        query = {"api-version": version, **(params or {})}
        if self._pat is not None:
            auth = {"Authorization": mapping.basic(self._pat)}
            try:
                return await api.request(
                    "GET", path, params=query, headers=auth, accept=accept
                )
            except UpstreamError as exc:
                if exc.status == FORBIDDEN:  # the PAT's grant doesn't reach it
                    msg = f"GET {path} was refused: 403"
                    raise AuthError(msg) from None
                raise
        if tokens is None:
            msg = "azure_devops: a live connection needs a PAT or core's token source"
            raise ConfigError(msg)
        return await api.request(
            "GET", path, params=query, tokens=tokens, accept=accept
        )

    async def _json(
        self, api: HttpClient, tokens: TokenSource | None, path: str, **kw: str
    ) -> JsonValue:
        return _body(await self._get(api, tokens, path, kw), path)

    async def profile(self, tokens: TokenSource | None) -> JsonValue:
        return await self._json(self._vssps, tokens, "/_apis/profile/profiles/me")

    async def accounts(
        self, tokens: TokenSource | None, member_id: str
    ) -> list[JsonValue]:
        body = await self._json(
            self._vssps, tokens, "/_apis/accounts", memberId=member_id
        )
        return mapping.listed(body, "accounts")

    async def connection_data(self, org: str) -> JsonValue:
        """The PAT's user. Only a preview version serves it (task 0, 27 Nov)."""
        path = f"/{q(org)}/_apis/connectionData"
        response = await self._get(
            self._dev, None, path, version=f"{API_VERSION}-preview"
        )
        return _body(response, path)

    async def repositories(
        self, tokens: TokenSource | None, org: str
    ) -> list[JsonValue]:
        """Every repo in the org, all projects, in one unpaged call."""
        body = await self._json(self._dev, tokens, f"/{q(org)}/_apis/git/repositories")
        return mapping.listed(body, "repositories")

    async def repositories_if_allowed(
        self, tokens: TokenSource | None, org: str
    ) -> list[JsonValue] | None:
        """``repositories``, or None when the org refuses this signed-in user: a 403,
        or a 401 after the client's one refresh (another tenant, conditional
        access)."""
        if tokens is None or self._pat is not None:
            return await self.repositories(tokens, org)
        path = f"/{q(org)}/_apis/git/repositories"
        try:
            response = await self._get(self._dev, tokens, path, accept=(FORBIDDEN,))
        except AuthError:
            return None
        if response.status == FORBIDDEN:
            return None
        return mapping.listed(_body(response, path), "repositories")

    async def repo(self, tokens: TokenSource | None, ref: str) -> JsonValue:
        org, project, name = mapping.parts(ref)
        path = f"/{q(org)}/{q(project)}/_apis/git/repositories/{q(name)}"
        return await self._json(self._dev, tokens, path)

    async def refs(
        self, tokens: TokenSource | None, ref: str, branch: str
    ) -> JsonValue:
        org, project, name = mapping.parts(ref)
        path = f"/{q(org)}/{q(project)}/_apis/git/repositories/{q(name)}/refs"
        return await self._json(self._dev, tokens, path, filter=f"heads/{branch}")

    async def aclose(self) -> None:
        await self._dev.aclose()
        await self._vssps.aclose()

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_exc: object) -> None:
        await self.aclose()


class RecordedAzureDevops:
    """The same answers, from ``recorded/``: one org's repositories and their heads."""

    pat = None

    def __init__(self, files: RecordedSource) -> None:
        self._files = files

    async def repositories(
        self, tokens: TokenSource | None, org: str
    ) -> list[JsonValue]:
        found = mapping.listed(self._files.json("repositories.json"), "repositories")
        if not found:
            msg = "iq_azure_devops: recorded/repositories.json lists no repositories"
            raise FixtureMissing(msg)
        return found

    async def repositories_if_allowed(
        self, tokens: TokenSource | None, org: str
    ) -> list[JsonValue] | None:
        return await self.repositories(tokens, org)

    async def repo(self, tokens: TokenSource | None, ref: str) -> JsonValue:
        _, project, name = mapping.parts(ref)
        for payload in await self.repositories(tokens, ""):
            found = mapping.repo(payload)
            if (found.project.name, found.name) == (project, name):
                return payload
        msg = f"iq_azure_devops: no recorded repository {ref}"
        raise FixtureMissing(msg)

    async def refs(
        self, tokens: TokenSource | None, ref: str, branch: str
    ) -> JsonValue:
        return self._files.json("refs.json")

    async def aclose(self) -> None:
        return


type Source = LiveSource | RecordedAzureDevops
