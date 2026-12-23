"""The Anaplan plugin (ADR 0003 §5): connection only, through our own tenant's OAuth 2.0
client, authorization code grant only.

Deployment settings (env): ``app_url`` and ``api_url`` (the region's two hosts, A3),
``client_id`` and the credential ``client_secret``. Per connection (the stored row):
``customer_id``, the authorizing user's tenant. The tokens go to core, which stores
them and hands back access tokens through ``Connection.tokens``.
"""

from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Annotated

from pydantic import AfterValidator, SecretStr, StringConstraints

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
from iq_anaplan import mapping, oauth
from iq_anaplan.connection import AnaplanConnection
from iq_anaplan.source import LiveSource, RecordedAnaplan

API_HEADERS = {"Accept": "application/json", "User-Agent": "INCEPTIQ"}

AnaplanUrl = Annotated[str, AfterValidator(oauth.anaplan_url)]
"""An origin on anaplan.com, https, nothing else: it receives our client secret."""


class AnaplanConfig(ConnectionConfig):
    app_url: AnaplanUrl
    """A3's auth host, such as https://us1a.app.anaplan.com."""
    api_url: AnaplanUrl
    """A3's API host, such as https://api.anaplan.com."""
    client_id: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9._-]+$")]
    customer_id: str | None = None
    """From the stored connection: the authorizing user's tenant."""


class AnaplanCredentials(Credentials):
    client_secret: SecretStr


def _oauth(config: AnaplanConfig) -> HttpClient:
    return token_client(config.app_url, headers={"Accept": "application/json"})


class AnaplanPlugin(Plugin):
    connection_class = AnaplanConnection
    modes = frozenset(Mode)
    config_model = AnaplanConfig
    connection_fields = frozenset({"customer_id"})
    credentials_model = AnaplanCredentials

    async def open(
        self, config: AnaplanConfig, credentials: AnaplanCredentials | None
    ) -> AnaplanConnection:
        if config.mode is Mode.RECORDED:
            files = RecordedSource("iq_anaplan")
            return AnaplanConnection(
                Mode.RECORDED, RecordedAnaplan(files), lambda: files.recorded_at
            )
        source = LiveSource(HttpClient(config.api_url, headers=API_HEADERS))
        return AnaplanConnection(Mode.LIVE, source, lambda: datetime.now(UTC))

    async def begin_connect(
        self,
        config: AnaplanConfig,
        credentials: AnaplanCredentials,
        *,
        state: str,
        redirect_uri: str,
        install: bool = False,
    ) -> str:
        """Anaplan has nothing to install: ``finish_connect`` never returns ``None``."""
        return oauth.authorize_url(
            config.app_url, config.client_id, redirect_uri=redirect_uri, state=state
        )

    async def finish_connect(
        self,
        config: AnaplanConfig,
        credentials: AnaplanCredentials,
        *,
        params: Mapping[str, str],
        redirect_uri: str,
    ) -> ConnectResult:
        if not (code := params.get("code")):
            msg = "the callback carries no code"
            raise AuthError(msg)
        async with _oauth(config) as http:
            tokens, scope = await oauth.exchange_code(
                http,
                config.client_id,
                credentials.client_secret,
                code=code,
                redirect_uri=redirect_uri,
            )
        async with HttpClient(config.api_url, headers=API_HEADERS) as api:
            me = mapping.user(
                await LiveSource(api).user(fixed_token(tokens.access_token))
            )
        return mapping.connect_result(me, tokens=tokens, scope=scope)

    async def refresh_tokens(
        self,
        config: AnaplanConfig,
        credentials: AnaplanCredentials,
        *,
        refresh_token: SecretStr,
    ) -> TokenSet:
        async with _oauth(config) as http:
            return await oauth.refresh(
                http,
                config.client_id,
                credentials.client_secret,
                refresh_token=refresh_token,
            )
