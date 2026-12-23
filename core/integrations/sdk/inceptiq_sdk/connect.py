"""What a connect flow returns, what a connection can read, and how a plugin gets a
user's access token or an uploaded file (ADR 0002 §3, ADR 0003 §3, ADR 0013 §2).

None of these is a verb, so none becomes an agent tool: a token must never reach one.
"""

from typing import Annotated, Protocol

from pydantic import Field, JsonValue, PositiveInt, SecretStr, StringConstraints

from inceptiq_sdk.errors import AuthError
from inceptiq_sdk.records import Provenance, Record, Str1

TOKEN_TIMEOUT_S = 10.0
"""The one wait for a token endpoint, in a plugin (``http.token_client``) and in core's
refresh."""


class TokenSet(Record):
    """What a code exchange or a refresh returns. Core stores it on the connection."""

    access_token: SecretStr
    expires_in: PositiveInt
    """Seconds the access token lasts."""
    refresh_token: SecretStr | None = None
    """``None`` on a refresh keeps the stored one (a non-rotating refresh token). An
    exchange must return one: core never stores a token it can't refresh."""
    refresh_expires_in: PositiveInt | None = None
    """Seconds the refresh token lasts, when the system says."""


class Grant(Record):
    """A connect's tokens: as ``TokenSet``, but a refresh token is required, so core
    never stores a token it can't refresh. Made by ``granted()``."""

    access_token: SecretStr
    expires_in: PositiveInt
    refresh_token: SecretStr
    refresh_expires_in: PositiveInt | None = None


def granted(tokens: TokenSet) -> Grant:
    """The code exchange's tokens, as a connect must store them.

    Raises:
        AuthError: No refresh token came back: the app must issue expiring tokens
            with refresh tokens (offline access).
    """
    if tokens.refresh_token is None:
        msg = "no refresh token came back: the app must issue refresh tokens"
        raise AuthError(msg)
    return Grant.model_validate(tokens.model_dump())


class TokenSource(Protocol):
    """Core's access token for one connection (ADR 0003 §3). A plugin calls it before
    each request and, after a 401, once more with the token that was refused."""

    async def __call__(self, *, rejected: SecretStr | None = None) -> SecretStr:
        """A token with time left. ``rejected``: the system refused this one, so
        refresh unless another caller already has."""
        ...


class UploadSource(Protocol):
    """Core's copy of a connection's uploaded file (ADR 0013 §5), read on each call so
    the bytes are never held longer than the plugin needs them. Never a path."""

    async def __call__(self) -> bytes:
        """The file's bytes."""
        ...


def fixed_token(token: SecretStr) -> TokenSource:
    """A source for the one token a connect flow holds, before core stores anything."""

    async def source(*, rejected: SecretStr | None = None) -> SecretStr:
        return token

    return source


class ConnectResult(Record):
    """The connecting user's grant, as ``finish_connect`` verified it."""

    external_id: Str1
    """The user's stable ID in the system."""
    account: Str1
    """Their display name there: a login or an email."""
    config: dict[str, JsonValue] = Field(default_factory=dict[str, JsonValue])
    """Per-connection config, stored on the row and merged over the deployment's
    settings whenever the connection opens. Never a secret."""
    scopes: list[str] = Field(default_factory=list[str])
    """The permissions the system granted."""
    manage_url: str | None = None
    """Where an admin changes or removes the grant, in the system itself."""
    tenant: str | None = None
    """The account, workspace or tenant the user signed in to, when the system has
    one, so an admin can check it isn't a client's before scoping."""
    server_version: Annotated[str, StringConstraints(max_length=100)] | None = None
    """The server's product and version, for an admin (``Postgres 14.12``): a
    credentials connection's (ADR 0013 §9). Never a host or a user."""
    warnings: list[
        Annotated[str, StringConstraints(pattern=r"^[a-z][a-z_]{0,31}$")]
    ] = Field(default_factory=list[str])
    """Codes the web words for an admin, such as ``create_on_schema``: a credentials
    connection that is allowed but worth a look. Never the server's text."""
    tokens: Grant | None = None
    """The user's tokens, from ``granted()``. Core refuses ``None`` from
    ``finish_connect`` and anything else from ``verify_credentials`` (ADR 0013 §2)."""


class Resource(Record):
    """Something a connection can read, such as one repository."""

    ref: Str1
    """Its key in a project's scope."""
    name: str
    attrs: dict[str, JsonValue] = Field(default_factory=dict[str, JsonValue])


class Checkout(Record):
    """How core fetches one resource's code itself (ADR 0002 §7)."""

    clone_url: Str1
    sha: Str1
    auth_header: SecretStr
    """A complete ``Authorization: …`` header line. Never stored, never logged."""
    owners_paths: list[str] = Field(default_factory=list[str])
    noreply_domain: str | None = None
    """The host's no-reply email domain: a commit authored as ``<login>@`` or
    ``<digits>+<login>@`` it names a login there, matched against people's
    identities for this plugin."""
    provenance: Provenance
