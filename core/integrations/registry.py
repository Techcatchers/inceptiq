"""Core's plugin registry (ADR 0001 §4 and §6).

At boot it loads every installed plugin and the settings of each enabled one
(``loading.py``), with no network I/O; a broken plugin stops the process. Connections
open on first use.

A connection is per stored row, not per plugin (ADR 0002 §3): ``connection()`` caches
on ``(plugin_id, key)`` and merges the row's per-connection config over the deployment's
settings, which boot validated. A row's connection also gets core's token source for
that row (ADR 0003 §3); ``refresh_tokens()`` is the one call that source makes. ``verbs()`` is the seam for ``core/agents/tools.py``,
which turns each ``VerbSpec`` into an agent tool; ``core/integrations/service.py`` is
the other caller, for the connect flow and refresh.
"""

import asyncio
import inspect
import time
import traceback
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Self

from pydantic import BaseModel, JsonValue

from core.integrations.connect_flow import ConnectFlow, Stored
from core.integrations.loading import Enabled, PluginLoadError, discover, enable
from core.integrations.netguard import Guard
from core.logging import get_logger
from inceptiq_sdk import (
    VERBS,
    Batch,
    Connection,
    Manifest,
    Mode,
    Plugin,
    ProbeResult,
    RateLimited,
    TokenSource,
)

log = get_logger("core.integrations.registry")


@dataclass(frozen=True)
class VerbSpec:
    """One declared verb of one enabled plugin, ready to become an agent tool."""

    plugin_id: str
    verb: str
    name: str
    """``<plugin_id>.<verb>``: the tool's name."""
    description: str
    """The verb's docstring in the plugin."""
    input_model: type[BaseModel]
    output_model: type[BaseModel]
    call: Callable[[BaseModel], Awaitable[BaseModel]]
    """Runs the verb on the plugin's deployment-wide connection, and logs
    ``plugin.call``. It stays keyless until the agent loop binds it to a project."""


_SYNC_ONLY = {
    ("planning", "export_config"),
    ("tickets", "export_transactions"),
    ("database", "export_config"),  # ADR 0013 §6: a table's sample is never a tool's
}


def _elapsed_ms(started: float) -> int:
    return round((time.perf_counter() - started) * 1000)


class Registry(ConnectFlow):
    """The installed plugins, and connections to the enabled ones. The connect flow's
    calls are ``ConnectFlow``'s."""

    def __init__(
        self,
        plugins: dict[str, Plugin],
        enabled: dict[str, Enabled],
        *,
        guard: Guard | None = None,
    ) -> None:
        self._plugins = plugins
        self._enabled = enabled
        self.guard = guard
        """The network guard for a host an admin types (ADR 0013 §4); ``None`` until
        boot gives one, and a credentials connection with a host refuses to open
        without it."""
        self._connections: dict[
            tuple[str, str], tuple[Connection, dict[str, JsonValue], str]
        ] = {}
        """Each open connection, with the merged config and the stored digest it was
        opened with."""
        # Note: one lock for every first connect; per-plugin locks if opens get slow.
        self._lock = asyncio.Lock()

    @classmethod
    def load(
        cls,
        enabled: Sequence[str],
        environ: Mapping[str, str],
        *,
        guard: Guard | None = None,
    ) -> Self:
        """Discover, validate and configure plugins. No network I/O.

        Raises:
            PluginLoadError: Any plugin, enabled or not, fails to import or validate;
                two plugin IDs clash; an enabled ID isn't installed or is listed twice;
                or an enabled plugin's settings are bad.
        """
        plugins = discover()
        for plugin_id in enabled:
            if plugin_id not in plugins:
                raise PluginLoadError(plugin_id, "it is enabled but not installed")
            if enabled.count(plugin_id) > 1:
                raise PluginLoadError(plugin_id, "it is enabled twice")
        settings = {pid: enable(pid, plugins, environ) for pid in enabled}
        return cls(plugins, settings, guard=guard)

    def manifests(self) -> list[Manifest]:
        """Every installed plugin's manifest, enabled or not, by ID."""
        return [self._plugins[pid].manifest for pid in sorted(self._plugins)]

    def signs_in(self, plugin_id: str) -> bool:
        """Whether this deployment offers the plugin's OAuth sign-in; ``False`` when
        it isn't enabled, or was deployed for its credentials route alone."""
        enabled = self._enabled.get(plugin_id)
        return bool(enabled) and self._plugins[plugin_id].signs_in(enabled.parsed)

    def modes(self) -> dict[str, Mode]:
        """The enabled plugins and the mode each runs in."""
        return {pid: self._enabled[pid].mode for pid in sorted(self._enabled)}

    async def connection(
        self,
        plugin_id: str,
        *,
        key: str = "",
        config: Mapping[str, JsonValue] | None = None,
        tokens: TokenSource | None = None,
        stored: Stored | None = None,
    ) -> Connection:
        """A connection, opened on first use and reused per ``(plugin_id, key)`` while
        its config and stored secrets and file are unchanged. A change closes it and
        opens a new one, so a process that missed ``drop()`` (another worker, say)
        never runs on a stale row.

        Args:
            key: The stored connection's ID; ``""`` is the deployment-wide one.
            config: The row's per-connection config, merged over the deployment's.
            tokens: Core's token source for the row. It reads the row on each call,
                so a cached connection keeps the one it opened with.
            stored: A credentials connection's secrets, merged over the
                deployment's credentials, and its file (ADR 0013 §2).

        Raises:
            LookupError: The plugin isn't enabled.
            ConfigError: The merged config doesn't validate, or the row sets a key
                that isn't one of the plugin's ``connection_fields``, or secrets that
                aren't its ``connection_secrets``.
        """
        merged = self._merge(plugin_id, config)
        stored = stored or Stored()
        credentials = self._credentials(plugin_id, stored.secrets)
        digest = stored.digest()
        cached = self._connections.get((plugin_id, key))
        if cached is not None and cached[1:] == (merged, digest):
            return cached[0]
        async with self._lock:
            cached = self._connections.get((plugin_id, key))
            if cached is not None and cached[1:] == (merged, digest):
                return cached[0]
            if cached is not None:
                del self._connections[plugin_id, key]
                await cached[0].aclose()
            opened = await self._plugins[plugin_id].connect(
                merged, credentials, tokens=tokens, upload=stored.upload
            )
            self._connections[plugin_id, key] = (opened, merged, digest)
            return opened

    async def drop(self, plugin_id: str, key: str) -> None:
        """Close and forget one connection now, rather than at its next use."""
        if (cached := self._connections.pop((plugin_id, key), None)) is not None:
            await cached[0].aclose()

    async def aclose(self) -> None:
        """Close every open connection, even when one fails.

        Raises:
            ExceptionGroup: One or more connections failed to close; each error
                carries a note naming its plugin.
        """
        connections, self._connections = self._connections, {}
        failures: list[Exception] = []
        for (plugin_id, _), (connection, *_) in connections.items():
            try:
                await connection.aclose()
            except Exception as exc:  # noqa: BLE001 - collected, raised as a group below
                exc.add_note(f"closing plugin {plugin_id!r}")
                failures.append(exc)
        if failures:
            msg = "plugin connections failed to close"
            raise ExceptionGroup(msg, failures)

    def line_url(
        self,
        plugin_id: str,
        ref: str,
        sha: str,
        path: str,
        start: int | None = None,
        end: int | None = None,
    ) -> str | None:
        """The plugin's link to a file (and lines) at a commit; None when the plugin
        isn't enabled or can't link. No connection is opened."""
        plugin = self._plugins.get(plugin_id)
        return plugin.line_url(ref, sha, path, start, end) if plugin else None

    def ticket_key(self, plugin_id: str, text: str) -> str | None:
        """The ticket key the whole of ``text`` names, as the plugin recognises it
        (ADR 0011 §1); None when the plugin isn't installed or doesn't. No
        connection is opened."""
        plugin = self._plugins.get(plugin_id)
        return plugin.ticket_key(text) if plugin else None

    async def call(
        self,
        plugin_id: str,
        verb: str,
        arguments: BaseModel,
        *,
        key: str = "",
        config: Mapping[str, JsonValue] | None = None,
    ) -> BaseModel:
        """Run one verb on a connection (as ``connection()`` picks it), logging
        ``plugin.call`` or ``plugin.rate_limited``. ``arguments`` must already be the
        verb's input model."""
        if verb not in VERBS:  # resources() and checkout() are never called as tools
            msg = f"{verb!r} isn't a verb"
            raise ValueError(msg)
        if self._sync_only(plugin_id, verb):
            msg = f"{plugin_id}.{verb} is the sync's alone"
            raise ValueError(msg)
        tool = f"{plugin_id}.{verb}"
        started = time.perf_counter()
        try:
            connection = await self.connection(plugin_id, key=key, config=config)
            result: BaseModel = await getattr(connection, verb)(arguments)
        except RateLimited as exc:
            log.warning(
                "plugin.rate_limited",
                plugin_id=plugin_id,
                tool=tool,
                outcome="retry",
                duration_ms=_elapsed_ms(started),
                attrs={"retry_after_s": exc.retry_after},
            )
            raise
        except Exception as exc:
            # The kind and the frames, never the message or exc_info: a plugin's message
            # may quote the source system's data, and exc_info renders locals.
            log.error(
                "plugin.call",
                plugin_id=plugin_id,
                tool=tool,
                outcome="error",
                duration_ms=_elapsed_ms(started),
                error={
                    "kind": type(exc).__name__,
                    "stack": "".join(traceback.format_tb(exc.__traceback__)),
                },
            )
            raise
        log.info(
            "plugin.call",
            plugin_id=plugin_id,
            tool=tool,
            outcome="ok",
            duration_ms=_elapsed_ms(started),
        )
        return result

    def _spec(self, plugin_id: str, verb: str) -> VerbSpec:
        plugin = self._plugins[plugin_id]
        models: dict[str, tuple[type[BaseModel], type[BaseModel]]] = {
            "export_config": (plugin.scope_model, Batch),
            "export_transactions": (plugin.query_model, Batch),
            "probe": (plugin.probe_model, ProbeResult),
        }

        input_model, output_model = models[verb]

        async def call(arguments: BaseModel) -> BaseModel:
            if not isinstance(arguments, input_model):
                msg = (
                    f"{plugin_id}.{verb} takes {input_model.__name__}, "
                    f"not {type(arguments).__name__}"
                )
                raise TypeError(msg)
            return await self.call(plugin_id, verb, arguments)

        return VerbSpec(
            plugin_id=plugin_id,
            verb=verb,
            name=f"{plugin_id}.{verb}",
            description=inspect.cleandoc(
                getattr(plugin.connection_class, verb).__doc__ or ""
            ),
            input_model=input_model,
            output_model=output_model,
            call=call,
        )

    def _sync_only(self, plugin_id: str, verb: str) -> bool:
        """A planning or database plugin's ``export_config`` and a tickets plugin's
        ``export_transactions``: only the sync calls them, one ref of the saved scope
        at a time (ADR 0006 §8, ADR 0011 §2, ADR 0013 §6). Never an agent tool."""
        plugin = self._plugins.get(plugin_id)
        category = plugin.manifest.category if plugin is not None else None
        return (category, verb) in _SYNC_ONLY

    def verbs(self) -> list[VerbSpec]:
        """The declared verbs of the enabled plugins that may be agent tools.
        Undeclared verbs never appear."""
        return [
            self._spec(pid, verb)
            for pid in sorted(self._enabled)
            for verb in VERBS
            if verb in self._plugins[pid].manifest.capabilities
            and not self._sync_only(pid, verb)
        ]
