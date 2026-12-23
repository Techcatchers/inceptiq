"""The Jira plugin (ADR 0011 §1): our Atlassian OAuth 2.0 (3LO) app, authorization code
grant, through core's generic connect flow with no step of its own.

Deployment settings (env): ``client_id`` and the credential ``client_secret``. Nothing
per connection: each resource's ref names its site. The tokens go to core, which stores
them (the refresh token rotates on every refresh) and hands back access tokens through
``Connection.tokens``.
"""

import re
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Annotated
from urllib.parse import urlsplit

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
from inceptiq_sdk.http import HttpClient, token_client
from inceptiq_sdk.tickets import TicketQuery
from iq_jira import mapping, oauth, source
from iq_jira.connection import NO_SITE, JiraConnection
from iq_jira.mapping import KEY
from iq_jira.source import LiveSource, RecordedJira

API_URL = "https://api.atlassian.com"
API_HEADERS = {"Accept": "application/json", "User-Agent": "INCEPTIQ"}
_BROWSE = re.compile(rf"/browse/(?P<key>{KEY.pattern})/?")


class JiraConfig(ConnectionConfig):
    client_id: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9._-]+$")]


class JiraCredentials(Credentials):
    client_secret: SecretStr


def _api() -> HttpClient:
    return HttpClient(API_URL, headers=API_HEADERS)


def _key(text: str) -> str | None:
    """A bare key, or an ``https://<site>.atlassian.net/browse/<KEY>`` URL."""
    if KEY.fullmatch(text):
        return text
    try:
        parts = urlsplit(text)
    except ValueError:
        return None
    host = (parts.hostname or "").lower()
    match = _BROWSE.fullmatch(parts.path)
    on_site = parts.scheme == "https" and host.endswith(".atlassian.net")
    return match["key"] if on_site and match and not parts.fragment else None


class JiraPlugin(Plugin):
    connection_class = JiraConnection
    modes = frozenset(Mode)
    config_model = JiraConfig
    credentials_model = JiraCredentials
    query_model = TicketQuery

    async def open(
        self, config: JiraConfig, credentials: JiraCredentials | None
    ) -> JiraConnection:
        if config.mode is Mode.RECORDED:
            files = RecordedSource("iq_jira")
            return JiraConnection(
                Mode.RECORDED, RecordedJira(files), lambda: files.recorded_at
            )
        return JiraConnection(Mode.LIVE, LiveSource(_api()), lambda: datetime.now(UTC))

    async def begin_connect(
        self,
        config: JiraConfig,
        credentials: JiraCredentials,
        *,
        state: str,
        redirect_uri: str,
        install: bool = False,
    ) -> str:
        """Nothing to install: ``finish_connect`` never returns ``None``."""
        return oauth.authorize_url(
            config.client_id, redirect_uri=redirect_uri, state=state
        )

    async def finish_connect(
        self,
        config: JiraConfig,
        credentials: JiraCredentials,
        *,
        params: Mapping[str, str],
        redirect_uri: str,
    ) -> ConnectResult:
        """The code's tokens, the sites that grant ``read:jira-work``, and the user
        as ``myself`` names them on the first (``myself`` needs ``read:jira-user``;
        ``oauth.SCOPES`` asks for it).

        Raises:
            AuthError: The code was refused, no refresh token came back, or no site
                grants us anything.
        """
        if not (code := params.get("code")):
            msg = "the callback carries no code"
            raise AuthError(msg)
        async with token_client(oauth.AUTH_URL) as http:
            tokens, scope = await oauth.exchange_code(
                http,
                config.client_id,
                credentials.client_secret,
                code=code,
                redirect_uri=redirect_uri,
            )
        token = fixed_token(tokens.access_token)
        async with _api() as http:
            live = LiveSource(http)
            found = mapping.sites(await source.get_json(live, token, source.SITES_PATH))
            if not found:
                raise AuthError(NO_SITE)
            path = source.api(found[0].id, "myself")
            me = mapping.user(await source.get_json(live, token, path))
        return mapping.connect_result(me, found, tokens=tokens, scope=scope)

    async def refresh_tokens(
        self,
        config: JiraConfig,
        credentials: JiraCredentials,
        *,
        refresh_token: SecretStr,
    ) -> TokenSet:
        async with token_client(oauth.AUTH_URL) as http:
            return await oauth.refresh(
                http,
                config.client_id,
                credentials.client_secret,
                refresh_token=refresh_token,
            )

    def ticket_key(self, text: str) -> str | None:
        return _key(text.strip())
