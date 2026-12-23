"""Boot-time plugin loading (ADR 0001 §4 and §6, ADR 0002 §3, ADR 0003 §1): discover
every installed plugin, validate each against the SDK contract, and parse the env
settings of each enabled one, with no network I/O. Any failure raises
``PluginLoadError`` naming the plugin, and the process doesn't start: a broken plugin is
never skipped.

Each ``IQ_PLUGIN_<ID>_<FIELD>`` key belongs to the longest installed ID it starts with,
so ``erp`` and ``crm_cua`` can both be installed. Env never sets ``mode``:
every enabled plugin runs live.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from importlib.metadata import EntryPoint, entry_points

from pydantic import JsonValue, SecretStr

from inceptiq_sdk import (
    ENTRY_POINT_GROUP,
    ConfigError,
    ConnectionConfig,
    Credentials,
    Mode,
    Plugin,
    PluginContractError,
    validate_plugin,
)

ENV_PREFIX = "IQ_PLUGIN_"


class PluginLoadError(Exception):
    """A plugin can't be loaded, so the process must not start."""

    def __init__(self, plugin_id: str, reason: str) -> None:
        super().__init__(f"plugin {plugin_id!r} can't load: {reason}")
        self.plugin_id = plugin_id


@dataclass(frozen=True)
class Enabled:
    """An enabled plugin's deployment settings: raw for merging, parsed at boot."""

    config: dict[str, JsonValue]
    credentials: dict[str, SecretStr]
    parsed: ConnectionConfig
    secrets: Credentials | None

    @property
    def mode(self) -> Mode:
        return self.parsed.mode


def _load_plugin(entry_point: EntryPoint) -> Plugin:
    try:
        plugin = entry_point.load()
    except Exception as exc:  # anything a plugin's import raises must name the plugin
        raise PluginLoadError(entry_point.name, f"import failed: {exc}") from exc
    if not isinstance(plugin, Plugin):
        reason = f"{entry_point.value} isn't a Plugin instance"
        raise PluginLoadError(entry_point.name, reason)
    try:
        validate_plugin(plugin, entry_point=entry_point)
    except PluginContractError as exc:
        raise PluginLoadError(entry_point.name, str(exc)) from exc
    return plugin


def _check_ids(ids: Sequence[str]) -> None:
    for plugin_id in ids:
        if ids.count(plugin_id) > 1:
            raise PluginLoadError(plugin_id, "two distributions install it")


def discover() -> dict[str, Plugin]:
    found = list(entry_points(group=ENTRY_POINT_GROUP))
    _check_ids([entry_point.name for entry_point in found])
    return {entry_point.name: _load_plugin(entry_point) for entry_point in found}


def _owner(key: str, ids: Iterable[str]) -> str | None:
    """The installed plugin an ``IQ_PLUGIN_*`` key belongs to: the longest ID it starts
    with, so ``IQ_PLUGIN_CRM_CUA_X`` is ``crm_cua``'s, not ``erp``'s."""
    matches = [i for i in ids if key.startswith(f"{ENV_PREFIX}{i.upper()}_")]
    return max(matches, key=len, default=None)


def _env_settings(
    plugin_id: str, plugins: Mapping[str, Plugin], environ: Mapping[str, str]
) -> tuple[dict[str, JsonValue], dict[str, SecretStr]]:
    """Route this plugin's ``IQ_PLUGIN_<ID>_<FIELD>`` keys into config or credentials
    by field name."""
    plugin = plugins[plugin_id]
    prefix = f"{ENV_PREFIX}{plugin_id.upper()}_"
    config_fields = plugin.config_model.model_fields
    credential_fields = plugin.credentials_model.model_fields
    config: dict[str, JsonValue] = {}
    credentials: dict[str, SecretStr] = {}
    for key, value in environ.items():
        if _owner(key, plugins) != plugin_id:
            continue
        field = key.removeprefix(prefix).lower()
        if field == "mode":
            reason = f"{key} is retired: remove this line (every plugin runs live)"
            raise PluginLoadError(plugin_id, reason)
        if field not in config_fields and field not in credential_fields:
            reason = f"{key} isn't one of its settings: remove this line"
            raise PluginLoadError(plugin_id, reason)
        if field in plugin.connection_fields | plugin.connection_secrets:
            reason = f"{key} comes from a stored connection, never from env"
            raise PluginLoadError(plugin_id, reason)
        if not value:
            continue  # empty means unset, so a required field still fails
        if field in config_fields:
            config[field] = value
        else:
            credentials[field] = SecretStr(value)
    return config, credentials


def _missing(
    plugin_id: str,
    plugin: Plugin,
    config: Mapping[str, JsonValue],
    credentials: Mapping[str, SecretStr],
) -> list[str]:
    """The env keys of required settings that are unset or empty."""
    prefix = f"{ENV_PREFIX}{plugin_id.upper()}_"
    given = config.keys() | credentials.keys()
    fields = plugin.config_model.model_fields | plugin.credentials_model.model_fields
    return [
        f"{prefix}{name.upper()}"
        for name, field in fields.items()
        if field.is_required() and name not in given
    ]


def enable(
    plugin_id: str, plugins: Mapping[str, Plugin], environ: Mapping[str, str]
) -> Enabled:
    plugin = plugins[plugin_id]
    config, credentials = _env_settings(plugin_id, plugins, environ)
    if missing := _missing(plugin_id, plugin, config, credentials):
        reason = f"set {', '.join(missing)} in the environment (.env)"
        raise PluginLoadError(plugin_id, reason)
    try:
        parsed, secrets = plugin.parse_config(config, credentials)
    except ConfigError as exc:
        reason = f"bad {ENV_PREFIX}{plugin_id.upper()}_* settings: {exc}"
        raise PluginLoadError(plugin_id, reason) from exc
    return Enabled(config, credentials, parsed, secrets)
