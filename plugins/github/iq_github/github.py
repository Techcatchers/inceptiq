"""The GitHub plugin (ADR 0003 §4): a GitHub App, read with each connecting user's own
token, which core stores and refreshes.

Deployment settings (env): ``app_slug``, ``client_id`` and the credential
``client_secret``. There is no private key: nothing mints an App JWT. Every connect
(first, reconnect, again after a disconnect) starts at the install page (G6), where
the user installs the app or, where it is already installed, configures which repos
it reads. GitHub returns them to the Setup URL, which is the callback, after an install
or (with "Redirect on update") an update. That return carries no code, so core sends
it once to authorize, which GitHub skips for a user who already authorized. With
"Request user authorization (OAuth) during installation" an install's return carries
a code instead (G7), but GitHub then offers no Setup URL, so an update never returns.
"""

import re
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Annotated
from urllib.parse import quote

from pydantic import SecretStr, StringConstraints

from inceptiq_sdk import (
    AuthError,
    ConnectionConfig,
    ConnectResult,
    Credentials,
    Mode,
    Plugin,
    RecordedSource,
    TokenSet,
    fixed_token,
)
from inceptiq_sdk.http import HttpClient
from iq_github import mapping, oauth
from iq_github.connection import GithubConnection
from iq_github.source import LiveSource, RecordedGithub

API_URL = "https://api.github.com"
API_HEADERS = {
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
    "User-Agent": "INCEPTIQ",
}


class GithubConfig(ConnectionConfig):
    app_slug: Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9-]*$")]
    client_id: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9._-]+$")]


class GithubCredentials(Credentials):
    client_secret: SecretStr


class GithubPlugin(Plugin):
    connection_class = GithubConnection
    modes = frozenset(Mode)
    connect_starts_at_install = True
    config_model = GithubConfig
    credentials_model = GithubCredentials

    def line_url(
        self,
        ref: str,
        sha: str,
        path: str,
        start: int | None = None,
        end: int | None = None,
    ) -> str | None:
        owner, _, name = ref.partition("/")
        parts = (owner, name, path)
        if not all(parts) or "/" in name or not re.fullmatch(r"[0-9a-f]{40}", sha):
            return None
        url = f"{oauth.WEB_URL}/{quote(owner)}/{quote(name)}/blob/{sha}/{quote(path, safe='/')}"
        if start is None:
            return url
        return url + (f"#L{start}" if end in (None, start) else f"#L{start}-L{end}")

    async def open(
        self, config: GithubConfig, credentials: GithubCredentials | None
    ) -> GithubConnection:
        if config.mode is Mode.RECORDED:
            files = RecordedSource("iq_github")
            source = RecordedGithub(files)
            return GithubConnection(Mode.RECORDED, source, lambda: files.recorded_at)
        source = LiveSource(HttpClient(API_URL, headers=API_HEADERS))
        return GithubConnection(Mode.LIVE, source, lambda: datetime.now(UTC))

    async def begin_connect(
        self,
        config: GithubConfig,
        credentials: GithubCredentials,
        *,
        state: str,
        redirect_uri: str,
        install: bool = False,
    ) -> str:
        app_slug, client_id = config.app_slug, config.client_id
        if install:
            return oauth.install_url(app_slug, state=state)
        return oauth.authorize_url(client_id, state=state, redirect_uri=redirect_uri)

    async def finish_connect(
        self,
        config: GithubConfig,
        credentials: GithubCredentials,
        *,
        params: Mapping[str, str],
        redirect_uri: str,
    ) -> ConnectResult | None:
        if not (code := params.get("code")):
            msg = "the callback carries no code"
            raise AuthError(msg)
        app_slug, client_id = config.app_slug, config.client_id
        async with oauth.client() as web:
            tokens = await oauth.exchange_code(
                web,
                client_id,
                credentials.client_secret,
                code=code,
                redirect_uri=redirect_uri,
            )
        async with HttpClient(API_URL, headers=API_HEADERS) as api:
            source = LiveSource(api)
            once = fixed_token(tokens.access_token)
            user = await source.user(once)
            found = mapping.installations(await source.installations(once))
        return mapping.connect_result(
            user,
            found,
            params.get("installation_id"),
            tokens=tokens,
            manage_url=oauth.install_url(app_slug),
        )

    async def refresh_tokens(
        self,
        config: GithubConfig,
        credentials: GithubCredentials,
        *,
        refresh_token: SecretStr,
    ) -> TokenSet:
        async with oauth.client() as web:
            return await oauth.refresh(
                web,
                config.client_id,
                credentials.client_secret,
                refresh_token=refresh_token,
            )
