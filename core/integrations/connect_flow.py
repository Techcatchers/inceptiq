"""The connect flow's calls on the registry (ADR 0002 §3, ADR 0003 §3, ADR 0013 §2):
the URL that starts it, the callback's exchange, the one refresh call, the credentials
flow's check, and the digest that keys the state's HMAC; and how a stored row's config
and secrets merge over the deployment's settings. ``Registry`` inherits them; split out
so each module stays under 400 lines.
"""

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass, field

from pydantic import JsonValue, SecretStr

from core.integrations.loading import Enabled
from inceptiq_sdk import (
    ConfigError,
    ConnectionConfig,
    ConnectResult,
    Credentials,
    Mode,
    ModeNotSupported,
    Plugin,
    PluginContractError,
    TokenSet,
    UploadSource,
)


@dataclass(frozen=True)
class Stored:
    """A credentials connection's stored secrets and file (ADR 0013 §2, §5), as core
    hands them to the plugin. Never logged; ``digest`` keys the registry's cache, so a
    changed password or file reopens the connection in every process."""

    secrets: Mapping[str, SecretStr] = field(default_factory=dict[str, SecretStr])
    file_sha: str | None = None
    upload: UploadSource | None = None

    def digest(self) -> str:
        digest = hashlib.sha256((self.file_sha or "").encode())
        for name in sorted(self.secrets):
            value = self.secrets[name].get_secret_value()
            digest.update(f"\0{name}\0{len(value)}\0{value}".encode())
        return digest.hexdigest()


class ConnectFlow:
    """The registry's plugins and settings, and the connect flow over them."""

    _plugins: dict[str, Plugin]
    _enabled: dict[str, Enabled]

    def _settings(self, plugin_id: str) -> Enabled:
        if (settings := self._enabled.get(plugin_id)) is None:
            msg = f"plugin {plugin_id!r} isn't enabled"
            raise LookupError(msg)
        return settings

    def connection_keys(self, plugin_id: str) -> tuple[frozenset[str], frozenset[str]]:
        """The plugin's ``connection_fields`` and ``connection_secrets``: all a stored
        connection may set (ADR 0013 §2)."""
        plugin = self._plugins[plugin_id]
        return plugin.connection_fields, plugin.connection_secrets

    def _merge(
        self, plugin_id: str, config: Mapping[str, JsonValue] | None
    ) -> dict[str, JsonValue]:
        """Deployment settings come from env and were validated at boot; a row adds
        only the plugin's ``connection_fields``, so it can never change the mode or
        the app."""
        settings = self._settings(plugin_id)
        row = dict(config or {})
        allowed = self._plugins[plugin_id].connection_fields
        if extra := sorted(row.keys() - allowed):
            msg = (
                f"{plugin_id}: a connection's config may set only "
                f"{sorted(allowed)}, not {extra}"
            )
            raise ConfigError(msg)
        return settings.config | row

    def _credentials(
        self, plugin_id: str, secrets: Mapping[str, SecretStr] | None
    ) -> dict[str, SecretStr]:
        """The deployment's credentials with a row's secrets over them: only the
        plugin's ``connection_secrets``."""
        settings = self._settings(plugin_id)
        row = dict(secrets or {})
        allowed = self._plugins[plugin_id].connection_secrets
        if extra := sorted(row.keys() - allowed):
            msg = (
                f"{plugin_id}: a connection's secrets may set only "
                f"{sorted(allowed)}, not {extra}"
            )
            raise ConfigError(msg)
        return settings.credentials | row

    def secret_digest(self, plugin_id: str) -> bytes:
        """A digest of the plugin's deployment credentials: a value only this
        deployment knows, for keying HMACs. Nothing about the values can be read
        back from it.

        Raises:
            LookupError: The plugin isn't enabled.
            ModeNotSupported: It has no credentials (recorded mode).
        """
        credentials = self._settings(plugin_id).credentials
        if not credentials:
            msg = f"{plugin_id} has no credentials to key a state with"
            raise ModeNotSupported(msg)
        digest = hashlib.sha256(plugin_id.encode())
        for name in sorted(credentials):
            value = credentials[name].get_secret_value()
            digest.update(f"\0{name}\0{len(value)}\0{value}".encode())
        return digest.digest()

    def _live(self, plugin_id: str) -> tuple[Plugin, ConnectionConfig, Credentials]:
        settings = self._settings(plugin_id)
        if settings.secrets is None:
            msg = f"{plugin_id} runs in {settings.mode} mode, which has no connect flow"
            raise ModeNotSupported(msg)
        return self._plugins[plugin_id], settings.parsed, settings.secrets

    def starts_at_install(self, plugin_id: str) -> bool:
        """Whether the plugin's connect starts at its install page.

        Raises:
            LookupError: The plugin isn't enabled.
        """
        self._settings(plugin_id)
        return self._plugins[plugin_id].connect_starts_at_install

    async def begin_connect(
        self,
        plugin_id: str,
        *,
        state: str,
        redirect_uri: str,
        install: bool = False,
    ) -> str:
        """The URL that starts the plugin's connect flow: authorize, or ``install``.

        Raises:
            LookupError: The plugin isn't enabled.
            ModeNotSupported: It runs in recorded mode, so it has no credentials.
            VerbNotSupported: It has no connect flow.
        """
        plugin, config, credentials = self._live(plugin_id)
        return await plugin.begin_connect(
            config,
            credentials,
            state=state,
            redirect_uri=redirect_uri,
            install=install,
        )

    async def finish_connect(
        self, plugin_id: str, *, params: Mapping[str, str], redirect_uri: str
    ) -> ConnectResult | None:
        """Exchange a callback's code for the user's grant; ``None`` when the app
        isn't installed anywhere they can reach. The caller must have checked
        ``state`` first.

        Raises:
            LookupError, ModeNotSupported, VerbNotSupported: As ``begin_connect``.
            AuthError: The plugin couldn't verify the callback.
            PluginContractError: The result's config holds a key that isn't one of
                the plugin's ``connection_fields``.
        """
        plugin, config, credentials = self._live(plugin_id)
        result = await plugin.finish_connect(
            config, credentials, params=params, redirect_uri=redirect_uri
        )
        if result is None:
            return None
        if result.tokens is None:
            msg = f"{plugin_id}: finish_connect returned no tokens"
            raise PluginContractError(msg)
        if extra := sorted(result.config.keys() - plugin.connection_fields):
            msg = f"{plugin_id}: finish_connect returned config keys {extra}"
            raise PluginContractError(msg)
        return result

    async def refresh_tokens(
        self, plugin_id: str, *, refresh_token: SecretStr
    ) -> TokenSet:
        """One refresh call to the plugin. The caller holds the row lock.

        Raises:
            LookupError, ModeNotSupported, VerbNotSupported: As ``begin_connect``.
            AuthError: The system refused the refresh token.
        """
        plugin, config, credentials = self._live(plugin_id)
        return await plugin.refresh_tokens(
            config, credentials, refresh_token=refresh_token
        )

    async def verify_credentials(
        self, plugin_id: str, *, config: Mapping[str, JsonValue], stored: Stored
    ) -> ConnectResult:
        """The credentials flow's one call (ADR 0013 §2): ``config`` (the row's
        connection fields, ``address`` pinned) and ``stored`` merged over the
        deployment's settings, checked by the plugin.

        Raises:
            LookupError: The plugin isn't enabled.
            ConfigError: The merged config or credentials don't validate.
            ModeNotSupported: It runs in recorded mode.
            ConnectRefused, AuthError, UpstreamError: The plugin refused them.
            PluginContractError: The result holds tokens, or config keys that aren't
                its ``connection_fields``.
        """
        plugin = self._plugins[plugin_id]
        parsed, credentials = plugin.parse_config(
            self._merge(plugin_id, config), self._credentials(plugin_id, stored.secrets)
        )
        if parsed.mode is not Mode.LIVE:
            msg = f"{plugin_id} runs in {parsed.mode} mode, which has no connect flow"
            raise ModeNotSupported(msg)
        result = await plugin.verify_credentials(
            parsed, credentials, upload=stored.upload
        )
        if result.tokens is not None:
            msg = f"{plugin_id}: verify_credentials returned tokens"
            raise PluginContractError(msg)
        if extra := sorted(result.config.keys() - plugin.connection_fields):
            msg = f"{plugin_id}: verify_credentials returned config keys {extra}"
            raise PluginContractError(msg)
        return result
