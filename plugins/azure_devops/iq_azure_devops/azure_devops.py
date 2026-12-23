"""The Azure DevOps Repos plugin (ADR 0019): one plugin, two routes.

- **Microsoft sign-in, primary** (``auth = "oauth2"``): a multi-tenant Entra app;
  core stores and refreshes the user's tokens (ADR 0003). The connection reads every
  organization the user's profile belongs to.
- **A personal access token, the fallback** (``fallback_auth = "api_key"``): an admin
  pastes ``organization`` and ``pat`` in the credentials form; ``verify_credentials``
  checks them, and core stores the PAT on the row (ADR 0013 §2).

Deployment settings (env): ``client_id``, ``sign_in_tenant`` (``organizations`` or a
tenant ID) and the credential ``client_secret``. The app's pair is both or neither:
without it the deployment offers the token route alone (``signs_in``). ``open()`` uses the PAT when the row
gave one, else core's token source: core passes one or the other, never both.
"""

from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Annotated

from pydantic import SecretStr, StringConstraints, field_validator

from inceptiq_sdk import (
    AuthError,
    ConfigError,
    ConnectionConfig,
    ConnectResult,
    Credentials,
    Mode,
    Plugin,
    RecordedSource,
    TokenSet,
    UploadSource,
    UpstreamError,
    VerbNotSupported,
    fixed_token,
)
from inceptiq_sdk.http import HttpClient
from inceptiq_sdk.records import parse
from iq_azure_devops import entra, mapping
from iq_azure_devops.connection import AzureDevopsConnection
from iq_azure_devops.source import (
    DEV_URL,
    HEADERS,
    VSSPS_URL,
    LiveSource,
    RecordedAzureDevops,
)

GUID = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
MANAGE_URL = "https://myapplications.microsoft.com/"
"""Where a person sees and removes the apps they signed in to."""


class AzureDevopsConfig(ConnectionConfig):
    client_id: Annotated[str, StringConstraints(pattern=f"^{GUID}$")] | None = None
    """The Entra app's ID; unset with ``client_secret``, only the token route connects."""
    sign_in_tenant: Annotated[
        str, StringConstraints(pattern=f"^(organizations|{GUID})$")
    ] = "organizations"
    """``organizations`` issues the token from the user's home tenant; a guest in the
    org's tenant needs that tenant's ID instead (ADR 0019 §1)."""
    organization: str | None = None
    """The PAT route's one organization, from the form: a name or a pasted URL."""

    @field_validator("organization")
    @classmethod
    def _bare_name(cls, value: str | None) -> str | None:
        return None if value is None else mapping.organization(value)


class AzureDevopsCredentials(Credentials):
    client_secret: SecretStr | None = None
    pat: SecretStr | None = None
    """The PAT route's token, from the form; never from env."""


def _app(
    config: AzureDevopsConfig, credentials: AzureDevopsCredentials
) -> tuple[str, SecretStr]:
    """The Entra app's ID and secret.

    Raises:
        VerbNotSupported: This deployment has no app: only the token route connects.
    """
    if config.client_id is None or credentials.client_secret is None:
        msg = "azure_devops: Microsoft sign-in isn't set up here; use a token"
        raise VerbNotSupported(msg)
    return config.client_id, credentials.client_secret


def _clients() -> tuple[HttpClient, HttpClient]:
    return HttpClient(DEV_URL, headers=HEADERS), HttpClient(VSSPS_URL, headers=HEADERS)


class AzureDevopsPlugin(Plugin):
    connection_class = AzureDevopsConnection
    modes = frozenset(Mode)
    config_model = AzureDevopsConfig
    credentials_model = AzureDevopsCredentials
    connection_fields = frozenset({"organization"})
    connection_secrets = frozenset({"pat"})

    def check_settings(
        self, config: AzureDevopsConfig, credentials: AzureDevopsCredentials
    ) -> None:
        if (config.client_id is None) != (credentials.client_secret is None):
            msg = (
                "set both IQ_PLUGIN_AZURE_DEVOPS_CLIENT_ID and _CLIENT_SECRET for "
                "Microsoft sign-in, or neither for the token route alone"
            )
            raise ConfigError(msg)

    def signs_in(self, config: AzureDevopsConfig) -> bool:
        return config.client_id is not None

    def line_url(
        self,
        ref: str,
        sha: str,
        path: str,
        start: int | None = None,
        end: int | None = None,
    ) -> str | None:
        return mapping.line_url(ref, sha, path, start, end)

    async def open(
        self, config: AzureDevopsConfig, credentials: AzureDevopsCredentials | None
    ) -> AzureDevopsConnection:
        org = config.organization
        if config.mode is Mode.RECORDED:
            files = RecordedSource("iq_azure_devops")
            source = RecordedAzureDevops(files)
            return AzureDevopsConnection(
                Mode.RECORDED, source, lambda: files.recorded_at, org
            )
        pat = credentials.pat if credentials else None
        live = LiveSource(*_clients(), pat)
        return AzureDevopsConnection(Mode.LIVE, live, lambda: datetime.now(UTC), org)

    async def verify_credentials(
        self,
        config: AzureDevopsConfig,
        credentials: AzureDevopsCredentials,
        *,
        upload: UploadSource | None = None,
    ) -> ConnectResult:
        """The PAT route (ADR 0019 §4): the org's repositories, then who the token
        reads as. Saving is the test.

        Raises:
            ConfigError: No organization or token, or no organization by that name
                (``organization``).
            AuthError: Azure DevOps refused the token.
        """
        del upload
        org, pat = config.organization, credentials.pat
        if pat is not None and not pat.get_secret_value().strip():
            pat = None
        if not org or pat is None:
            missing = tuple(
                n for n, v in (("organization", org), ("pat", pat)) if not v
            )
            raise ConfigError("an organization and a token", fields=missing)
        async with LiveSource(*_clients(), pat) as source:
            try:
                await source.repositories(None, org)
            except UpstreamError as exc:
                if exc.status == 404:
                    raise ConfigError(
                        "no such organization", fields=("organization",)
                    ) from None
                raise
            me = mapping.who(await source.connection_data(org)).authenticatedUser
        return ConnectResult(
            external_id=me.id,
            account=me.providerDisplayName,
            config={"organization": org},
            manage_url=f"{mapping.WEB_URL}/{mapping.q(org)}/_usersSettings/tokens",
            tenant=org,
        )

    async def begin_connect(
        self,
        config: AzureDevopsConfig,
        credentials: AzureDevopsCredentials,
        *,
        state: str,
        redirect_uri: str,
        install: bool = False,
    ) -> str:
        del install  # nothing to install: the sign-in reaches every org (ADR 0019 §2)
        client_id, _ = _app(config, credentials)
        return entra.authorize_url(
            config.sign_in_tenant,
            client_id,
            state=state,
            redirect_uri=redirect_uri,
        )

    async def finish_connect(
        self,
        config: AzureDevopsConfig,
        credentials: AzureDevopsCredentials,
        *,
        params: Mapping[str, str],
        redirect_uri: str,
    ) -> ConnectResult | None:
        if not (code := params.get("code")):
            msg = "the callback carries no code"
            raise AuthError(msg)
        client_id, secret = _app(config, credentials)
        async with entra.client() as web:
            tokens, scopes = await entra.exchange_code(
                web,
                config.sign_in_tenant,
                client_id,
                secret,
                code=code,
                redirect_uri=redirect_uri,
            )
        async with LiveSource(*_clients(), None) as source:
            once = fixed_token(tokens.access_token)
            me = parse(
                mapping.Profile.model_validate, await source.profile(once), "profile"
            )
            orgs = mapping.account_names(await source.accounts(once, me.id))
        if not orgs:
            msg = "this account belongs to no Azure DevOps organization"
            raise AuthError(msg)
        account = me.emailAddress or me.displayName or me.id
        return ConnectResult(
            external_id=me.id,
            account=account,
            scopes=scopes,
            manage_url=MANAGE_URL,
            tokens=tokens,
            tenant=", ".join(orgs),
        )

    async def refresh_tokens(
        self,
        config: AzureDevopsConfig,
        credentials: AzureDevopsCredentials,
        *,
        refresh_token: SecretStr,
    ) -> TokenSet:
        client_id, secret = _app(config, credentials)
        async with entra.client() as web:
            return await entra.refresh(
                web,
                config.sign_in_tenant,
                client_id,
                secret,
                refresh_token=refresh_token,
            )
