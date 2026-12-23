"""The plugin interface (PRD 04 §2.1, ADR 0001 §2).

A plugin package exposes one ``Plugin`` instance as an entry point in the
``inceptiq.integrations`` group. The plugin holds no state; ``connect()`` returns a
``Connection``, which offers the verbs its manifest declares and nothing else.

Verb inputs and ``open()``'s arguments are typed ``Any`` in the base classes on purpose:
each plugin narrows them to its own ``scope_model``, ``query_model``, ``probe_model``,
``config_model`` and ``credentials_model``, which the caller has already validated
against. A narrower override of a typed parameter would break the override rules.
"""

from abc import ABC, abstractmethod
from collections.abc import Mapping
from typing import Any, ClassVar, final

from pydantic import JsonValue, SecretStr, ValidationError

from inceptiq_sdk.connect import (
    Checkout,
    ConnectResult,
    Resource,
    TokenSet,
    TokenSource,
    UploadSource,
)
from inceptiq_sdk.errors import (
    ConfigError,
    PluginContractError,
    VerbNotSupported,
    describe,
    fields_of,
)
from inceptiq_sdk.inputs import (
    ConnectionConfig,
    Credentials,
    Health,
    Mode,
    ProbeInput,
    Query,
    Scope,
)
from inceptiq_sdk.manifest import Manifest, load_manifest
from inceptiq_sdk.records import Batch, ProbeResult
from inceptiq_sdk.tables import RowQuery, Rows

ENTRY_POINT_GROUP = "inceptiq.integrations"
VERBS = ("export_config", "export_transactions", "probe")
"""The verbs core turns into agent tools, in a stable order."""


def _not_declared(capability: str) -> str:
    return f"{capability} is not declared in this plugin's manifest"


class Connection(ABC):
    """An open connection to one system. Override exactly the verbs the manifest
    declares; each override's docstring becomes its agent tool's description."""

    mode: Mode
    tokens: TokenSource | None = None
    """Core's access token for this connection's user (ADR 0003 §3), set by
    ``Plugin.connect()`` after ``open()``. Call it before each request and, after a
    401, once more with ``rejected=`` the token that was refused."""
    upload: UploadSource | None = None
    """Core's copy of the connection's uploaded file (ADR 0013 §5), set by
    ``Plugin.connect()`` as ``tokens`` is; ``None`` when it has none."""

    @abstractmethod
    async def health(self) -> Health:
        """Check the connection without changing anything."""

    async def export_config(self, scope: Any) -> Batch:
        """Export how the system works today."""
        raise VerbNotSupported(_not_declared("export_config"))

    async def export_transactions(self, query: Any) -> Batch:
        """Export what actually happened."""
        raise VerbNotSupported(_not_declared("export_transactions"))

    async def probe(self, input: Any) -> ProbeResult:
        """Give the system inputs and read back its result."""
        raise VerbNotSupported(_not_declared("probe"))

    async def subscribe(self, webhook_url: str) -> None:
        """Ask the system to call ``webhook_url`` on change."""
        raise VerbNotSupported(_not_declared("webhooks"))

    async def writeback(self, kind: str, payload: Mapping[str, JsonValue]) -> None:
        """Write to the system. Opt-in only, one ``writeback.<kind>`` at a time."""
        raise VerbNotSupported(_not_declared(f"writeback.{kind}"))

    async def resources(self) -> list[Resource]:
        """What this connection can read, for an admin to scope projects to.
        Not a verb: it never becomes an agent tool."""
        raise VerbNotSupported(_not_declared("resources"))

    async def checkout(self, resource: str) -> Checkout:
        """How core fetches ``resource``'s code. Not a verb: the header it returns
        must never reach a model."""
        raise VerbNotSupported(_not_declared("checkout"))

    async def revision(self, resource: str) -> str:
        """A cheap token that changes when ``resource``'s config may have changed, so
        core can skip an unchanged export. Not a verb: it never becomes an agent tool."""
        raise VerbNotSupported(_not_declared("revision"))

    async def matches(self, resource: str, filter: str) -> int:
        """How many of ``resource``'s tickets ``filter`` matches now, for an admin
        saving an intake rule (ADR 0011 §4). Not a verb: never an agent tool.

        Raises:
            InvalidFilter: The system refused the filter; its words are the message.
        """
        raise VerbNotSupported(_not_declared("matches"))

    async def read_rows(self, query: RowQuery) -> Rows:
        """Read rows for a simulation (ADR 0013 §8): at most ``query.limit``, ordered
        by the base table's primary key. Not a verb: rows never reach an agent tool.

        Raises:
            QueryRefused: ``schema_changed`` or ``invalid_query``, before any read.
        """
        raise VerbNotSupported(_not_declared("read_rows"))

    async def aclose(self) -> None:
        """Release the connection's resources."""
        return


class Plugin(ABC):
    """A plugin: its manifest, its models, and how to open a connection.

    ``__init__`` loads ``inceptiq-plugin.toml`` from the root of the package that
    defines the subclass.
    """

    connection_class: ClassVar[type[Connection]]
    modes: ClassVar[frozenset[Mode]] = frozenset()
    """The modes ``open()`` can open. It must not be empty, and config naming any other
    mode fails validation, so a plugin can't be enabled in a mode it lacks."""
    config_model: ClassVar[type[ConnectionConfig]] = ConnectionConfig
    connection_fields: ClassVar[frozenset[str]] = frozenset()
    """``config_model`` fields that come only from a stored connection, never from the
    deployment's settings: an installation ID, an account. Each must be optional, so
    the deployment's settings validate without them. A ``ConnectResult.config`` holds
    these keys and no others."""
    connection_secrets: ClassVar[frozenset[str]] = frozenset()
    """``connection_fields``' twin (ADR 0013 §2): ``credentials_model`` fields that
    only a stored connection supplies, such as a database password. Each must be
    optional, so the deployment's settings validate without them."""
    connect_starts_at_install: ClassVar[bool] = False
    """Connect, reconnect and connect-again start at ``begin_connect(install=True)``,
    the system's page where the user picks what the app may read, rather than at
    authorize, which a system may skip for a user who already authorized it."""
    credentials_model: ClassVar[type[Credentials]] = Credentials
    scope_model: ClassVar[type[Scope]] = Scope
    query_model: ClassVar[type[Query]] = Query
    probe_model: ClassVar[type[ProbeInput]] = ProbeInput

    def __init__(self) -> None:
        self.manifest: Manifest = load_manifest(type(self).__module__.partition(".")[0])

    @final
    def parse_config(
        self, config: Mapping[str, JsonValue], credentials: Mapping[str, SecretStr]
    ) -> tuple[ConnectionConfig, Credentials | None]:
        """Validate ``config``, check its mode is one of ``modes``, and validate
        ``credentials`` in live mode only.

        Core calls this at boot, so bad config fails before any connection opens.

        Raises:
            ConfigError: Either mapping doesn't validate, or the mode isn't offered.
                The message holds no values, and nothing is chained: pydantic's own
                error would print them.
        """
        plugin_id = self.manifest.id
        try:
            parsed = self.config_model.model_validate(dict(config))
        except ValidationError as exc:
            msg = f"{plugin_id} config: {describe(exc)}"
            raise ConfigError(msg, fields=fields_of(exc)) from None
        if parsed.mode not in self.modes:
            offered = ", ".join(sorted(self.modes)) or "none"
            msg = f"{plugin_id} config: mode: {parsed.mode} isn't offered ({offered})"
            raise ConfigError(msg)
        if parsed.mode is not Mode.LIVE:
            return parsed, None
        try:
            secrets = self.credentials_model.model_validate(dict(credentials))
        except ValidationError as exc:
            msg = f"{plugin_id} credentials: {describe(exc)}"
            raise ConfigError(msg, fields=fields_of(exc)) from None
        self.check_settings(parsed, secrets)
        return parsed, secrets

    def check_settings(self, config: Any, credentials: Any) -> None:
        """A live plugin's rules across ``config_model`` and ``credentials_model``,
        after both validate (``parse_config`` calls it, so a breach fails at boot).
        Nothing by default.

        Raises:
            ConfigError: The settings break a rule; the message holds no values.
        """
        del config, credentials

    def signs_in(self, config: Any) -> bool:
        """Whether this deployment offers the plugin's OAuth sign-in. ``False`` when
        a plugin with ``fallback_auth`` was deployed without its app, so only the
        credentials route connects (ADR 0019 §1). ``True`` by default."""
        del config
        return True

    @final
    async def connect(
        self,
        config: Mapping[str, JsonValue],
        credentials: Mapping[str, SecretStr],
        *,
        tokens: TokenSource | None = None,
        upload: UploadSource | None = None,
    ) -> Connection:
        """Validate the config, then open a connection in the mode it names, and give
        it ``tokens`` and ``upload``.

        Raises:
            ConfigError: The config or credentials are invalid.
            PluginContractError: The connection reports a different mode.
        """
        parsed, secrets = self.parse_config(config, credentials)
        connection = await self.open(parsed, secrets)
        if getattr(connection, "mode", None) is not parsed.mode:
            msg = f"{self.manifest.id}: open() was asked for {parsed.mode} mode and broke it"
            try:
                await connection.aclose()
            finally:
                raise PluginContractError(msg)  # even if aclose() fails
        connection.tokens = tokens
        connection.upload = upload
        return connection

    async def begin_connect(
        self,
        config: Any,
        credentials: Any,
        *,
        state: str,
        redirect_uri: str,
        install: bool = False,
    ) -> str:
        """The URL that sends the user to authorize the app, carrying ``state``.
        ``install``: the URL that installs the app first, for a system where
        ``finish_connect`` found nothing installed. Live mode only: core passes the
        parsed ``config_model`` and ``credentials_model``."""
        raise VerbNotSupported(_not_declared("begin_connect"))

    async def finish_connect(
        self,
        config: Any,
        credentials: Any,
        *,
        params: Mapping[str, str],
        redirect_uri: str,
    ) -> ConnectResult | None:
        """Exchange the callback's ``code``, once, and return the user's grant with
        their tokens. ``None``: they authorized, but the app isn't installed anywhere
        they can reach, so core sends them to ``begin_connect(install=True)`` once.
        Core has checked ``state`` first.

        Raises:
            AuthError: The code was refused, no refresh token came back, or the
                callback names an account the user can't reach.
        """
        raise VerbNotSupported(_not_declared("finish_connect"))

    async def refresh_tokens(
        self, config: Any, credentials: Any, *, refresh_token: SecretStr
    ) -> TokenSet:
        """One refresh call, in one attempt: core owns the lock, the storage and the
        timeout (ADR 0003 §3). Raises ``AuthError`` when the system refuses it."""
        raise VerbNotSupported(_not_declared("refresh_tokens"))

    async def verify_credentials(
        self,
        config: Any,
        credentials: Any,
        *,
        upload: UploadSource | None = None,
    ) -> ConnectResult:
        """The credentials flow's one call (ADR 0013 §2), for ``auth =
        "db_credentials"``: open with the admin's ``config`` and ``credentials`` (the
        parsed models, ``connection_secrets`` included) and ``upload``, check them,
        and return the grant with ``tokens=None``. Nothing is stored before it
        returns: saving is the test.

        Raises:
            ConnectRefused: The system or the file refused, with its reason.
            AuthError: The system refused the credentials.
        """
        raise VerbNotSupported(_not_declared("verify_credentials"))

    def line_url(
        self,
        ref: str,
        sha: str,
        path: str,
        start: int | None = None,
        end: int | None = None,
    ) -> str | None:
        """A link to ``path`` in resource ``ref`` at commit ``sha``, at lines
        ``start``..``end`` when given, for a person to open. Pure string building, no
        network. None when this plugin can't link (the default)."""
        del ref, sha, path, start, end
        return None

    def ticket_key(self, text: str) -> str | None:
        """The ticket key when the whole of ``text`` is one key or one ticket URL
        this plugin recognises (ADR 0011 §1). Pure string work, no network. None
        when it isn't, or the plugin has no tickets (the default)."""
        del text
        return None

    @abstractmethod
    async def open(self, config: Any, credentials: Any) -> Connection:
        """Open a connection. ``config`` is an instance of ``config_model``, and
        ``credentials`` of ``credentials_model`` in live mode, otherwise ``None``.
        No network I/O is needed in recorded mode."""
