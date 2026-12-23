import re
from collections.abc import Callable
from importlib.metadata import EntryPoint
from typing import NoReturn

import pytest
from pydantic import JsonValue, SecretStr

from inceptiq_sdk import (
    ConfigError,
    Connection,
    ConnectionConfig,
    Credentials,
    Health,
    Mode,
    Plugin,
    PluginContractError,
    ProbeInput,
    Query,
    Scope,
    VerbNotSupported,
    validate_plugin,
)
from inceptiq_sdk.manifest import MANIFEST_FILE

RECORDED: dict[str, JsonValue] = {"mode": "recorded"}
type EditToy = Callable[[str, str, str], None]


def load(entry_point: EntryPoint) -> Plugin:
    plugin: Plugin = entry_point.load()
    return plugin


def test_the_toy_plugin_passes(toy_entry_point: EntryPoint) -> None:
    validate_plugin(load(toy_entry_point), entry_point=toy_entry_point)


@pytest.mark.parametrize(
    ("old", "new", "error"),
    [
        (
            'id = "toy"',
            'id = "other"',
            "manifest id 'other' isn't the entry-point name",
        ),
        ('version = "0.1.0"', 'version = "0.2.0"', "isn't the installed version 0.1.0"),
        (
            '"probe"]',
            '"probe", "webhooks"]',
            "webhooks is declared but ToyConnection.subscribe isn't written",
        ),
        (', "probe"]', "]", "ToyConnection.probe is written but probe isn't declared"),
    ],
)
def test_manifest_mismatches_fail(
    toy_entry_point: EntryPoint, edit_toy: EditToy, old: str, new: str, error: str
) -> None:
    edit_toy(MANIFEST_FILE, old, new)
    with pytest.raises(PluginContractError, match=re.escape(error)):
        validate_plugin(load(toy_entry_point), entry_point=toy_entry_point)


def test_a_verb_without_its_own_docstring_fails(
    toy_entry_point: EntryPoint, monkeypatch: pytest.MonkeyPatch
) -> None:
    plugin = load(toy_entry_point)
    monkeypatch.setattr(plugin.connection_class.probe, "__doc__", None)
    with pytest.raises(
        PluginContractError, match=r"ToyConnection.probe needs a docstring"
    ):
        validate_plugin(plugin, entry_point=toy_entry_point)


def test_an_undeclared_writeback_fails(
    toy_entry_point: EntryPoint, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def writeback(self: Connection, kind: str, payload: object) -> None:
        """Write something."""

    plugin = load(toy_entry_point)
    monkeypatch.setattr(plugin.connection_class, "writeback", writeback)
    with pytest.raises(PluginContractError, match=r"writeback\.\* isn't declared"):
        validate_plugin(plugin, entry_point=toy_entry_point)


def test_every_problem_is_reported_at_once(
    toy_entry_point: EntryPoint, edit_toy: EditToy, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Half(Connection):
        pass

    class Clash(Credentials):
        region: SecretStr

    edit_toy(MANIFEST_FILE, 'id = "toy"', 'id = "other"')
    plugin = load(toy_entry_point)
    monkeypatch.setattr(type(plugin), "connection_class", Half)
    monkeypatch.setattr(type(plugin), "credentials_model", Clash)
    with pytest.raises(PluginContractError) as caught:
        validate_plugin(plugin, entry_point=toy_entry_point)
    for error in (
        "isn't the entry-point name",
        "share fields ['region']",
        "Half is abstract",
    ):
        assert error in str(caught.value)


def test_secrets_belong_in_credentials_and_modes_must_be_declared(
    toy_entry_point: EntryPoint, monkeypatch: pytest.MonkeyPatch
) -> None:
    class PlainCredentials(Credentials):
        api_key: SecretStr
        token: str  # would be printed and logged like any string

    class SecretConfig(ConnectionConfig):
        password: SecretStr | None = None

    plugin = load(toy_entry_point)
    monkeypatch.setattr(type(plugin), "credentials_model", PlainCredentials)
    monkeypatch.setattr(type(plugin), "config_model", SecretConfig)
    monkeypatch.setattr(type(plugin), "modes", frozenset[Mode]())
    with pytest.raises(PluginContractError) as caught:
        validate_plugin(plugin, entry_point=toy_entry_point)
    for error in (
        "credentials ['token'] must be SecretStr or SecretStr | None",
        "config ['password'] holds a SecretStr",
        "modes is empty",
    ):
        assert error in str(caught.value)


def test_optional_secrets_are_allowed(
    toy_entry_point: EntryPoint, monkeypatch: pytest.MonkeyPatch
) -> None:
    class OptionalSecrets(Credentials):
        api_key: SecretStr
        refresh_token: SecretStr | None = None

    plugin = load(toy_entry_point)
    monkeypatch.setattr(type(plugin), "credentials_model", OptionalSecrets)
    validate_plugin(plugin, entry_point=toy_entry_point)


def test_a_missing_connection_class_or_distribution_fails(
    toy_entry_point: EntryPoint, monkeypatch: pytest.MonkeyPatch
) -> None:
    plugin = load(toy_entry_point)
    monkeypatch.delattr(type(plugin), "connection_class")
    bare = EntryPoint(name="toy", value="iq_toy:plugin", group="inceptiq.integrations")
    with pytest.raises(PluginContractError) as caught:
        validate_plugin(plugin, entry_point=bare)
    assert "connection_class isn't set" in str(caught.value)
    assert "no installed distribution" in str(caught.value)


@pytest.mark.anyio
async def test_recorded_mode_needs_no_credentials(toy_entry_point: EntryPoint) -> None:
    connection = await load(toy_entry_point).connect(RECORDED, {})
    assert await connection.health() == Health(
        ok=True, mode=Mode.RECORDED, detail="recorded payloads"
    )
    with pytest.raises(VerbNotSupported, match="webhooks is not declared"):
        await connection.subscribe("https://example.invalid/hook")
    # The base verbs the toy overrides raise the same way.
    for verb, arguments in (
        (Connection.export_config, Scope()),
        (Connection.export_transactions, Query()),
        (Connection.probe, ProbeInput()),
    ):
        with pytest.raises(VerbNotSupported, match="is not declared"):
            await verb(connection, arguments)
    with pytest.raises(VerbNotSupported, match=r"writeback\.comment is not declared"):
        await connection.writeback("comment", {})
    await connection.aclose()


@pytest.mark.anyio
async def test_a_mode_the_plugin_doesnt_offer_is_a_config_error(
    toy_entry_point: EntryPoint, monkeypatch: pytest.MonkeyPatch
) -> None:
    plugin = load(toy_entry_point)
    monkeypatch.setattr(type(plugin), "modes", frozenset({Mode.RECORDED}))
    with pytest.raises(
        ConfigError, match=re.escape("toy config: mode: live isn't offered (recorded)")
    ):
        await plugin.connect({"mode": "live"}, {"api_key": SecretStr("k-123")})


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("config", "credentials", "error"),
    [
        ({}, {}, "toy credentials: api_key: Field required"),  # live by default
        ({"mode": "replay"}, {}, "toy config: mode: Input should be"),
        (RECORDED | {"colour": "teal"}, {}, "toy config: colour: Extra inputs"),
        ({"mode": "live"}, {}, "toy credentials: api_key: Field required"),
    ],
)
async def test_bad_config_raises_config_error_with_nothing_chained(
    toy_entry_point: EntryPoint,
    config: dict[str, JsonValue],
    credentials: dict[str, SecretStr],
    error: str,
) -> None:
    with pytest.raises(ConfigError, match=f"^{re.escape(error)}") as caught:
        await load(toy_entry_point).connect(config, credentials)
    # pydantic's own error, if chained, would print the input values in a traceback.
    assert caught.value.__cause__ is None
    assert caught.value.__suppress_context__


@pytest.mark.anyio
async def test_config_errors_never_show_a_credential(
    toy_entry_point: EntryPoint,
) -> None:
    secrets = {"api_key": SecretStr("k-123"), "token": SecretStr("hunter2")}
    with pytest.raises(ConfigError) as caught:
        await load(toy_entry_point).connect({"mode": "live"}, secrets)
    assert "token" in str(caught.value)
    assert "hunter2" not in str(caught.value)
    assert caught.value.__cause__ is None


@pytest.mark.anyio
async def test_connect_hands_the_connection_cores_token_source(
    toy_entry_point: EntryPoint,
) -> None:
    async def tokens(*, rejected: SecretStr | None = None) -> SecretStr:
        return SecretStr("at-1")

    plugin = load(toy_entry_point)
    connection = await plugin.connect(
        {}, {"api_key": SecretStr("k-123")}, tokens=tokens
    )
    assert (connection.mode, connection.tokens) == (Mode.LIVE, tokens)
    assert (await plugin.connect(RECORDED, {})).tokens is None


@pytest.mark.anyio
@pytest.mark.parametrize("close_fails", [False, True])
async def test_a_connection_in_the_wrong_mode_is_refused(
    toy_entry_point: EntryPoint, monkeypatch: pytest.MonkeyPatch, close_fails: bool
) -> None:
    plugin = load(toy_entry_point)
    honest_open = type(plugin).open

    async def open_live(
        self: Plugin, config: object, credentials: object
    ) -> Connection:
        connection = await honest_open(self, config, credentials)
        connection.mode = Mode.LIVE
        return connection

    async def failing_close(self: Connection) -> NoReturn:
        msg = "close failed"
        raise RuntimeError(msg)

    monkeypatch.setattr(type(plugin), "open", open_live)
    if close_fails:
        monkeypatch.setattr(plugin.connection_class, "aclose", failing_close)
    # A failing aclose() mustn't hide the contract error.
    with pytest.raises(PluginContractError, match="asked for recorded mode"):
        await plugin.connect(RECORDED, {})


# -- the connect flow and per-connection reads (ADR 0002 §3) -------------------


def test_half_a_connect_flow_fails(
    toy_entry_point: EntryPoint, monkeypatch: pytest.MonkeyPatch
) -> None:
    plugin = load(toy_entry_point)
    monkeypatch.setattr(type(plugin), "refresh_tokens", Plugin.refresh_tokens)
    with pytest.raises(
        PluginContractError,
        match=re.escape(
            "ToyPlugin writes ['begin_connect', 'finish_connect'] of the connect flow "
            "but not ['refresh_tokens']"
        ),
    ):
        validate_plugin(plugin, entry_point=toy_entry_point)


def test_no_connect_flow_at_all_passes(
    toy_entry_point: EntryPoint, monkeypatch: pytest.MonkeyPatch
) -> None:
    plugin = load(toy_entry_point)
    monkeypatch.setattr(type(plugin), "begin_connect", Plugin.begin_connect)
    monkeypatch.setattr(type(plugin), "finish_connect", Plugin.finish_connect)
    monkeypatch.setattr(type(plugin), "refresh_tokens", Plugin.refresh_tokens)
    validate_plugin(plugin, entry_point=toy_entry_point)


@pytest.mark.anyio
async def test_the_base_connect_flow_and_reads_raise_verb_not_supported(
    toy_entry_point: EntryPoint,
) -> None:
    plugin = load(toy_entry_point)
    config = plugin.config_model.model_validate(RECORDED)
    with pytest.raises(VerbNotSupported, match="begin_connect is not declared"):
        await Plugin.begin_connect(plugin, config, None, state="s", redirect_uri="u")
    with pytest.raises(VerbNotSupported, match="finish_connect is not declared"):
        await Plugin.finish_connect(plugin, config, None, params={}, redirect_uri="u")
    with pytest.raises(VerbNotSupported, match="refresh_tokens is not declared"):
        await Plugin.refresh_tokens(plugin, config, None, refresh_token=SecretStr("r"))
    connection = await plugin.connect(RECORDED, {})
    with pytest.raises(VerbNotSupported, match="resources is not declared"):
        await Connection.resources(connection)
    with pytest.raises(VerbNotSupported, match="checkout is not declared"):
        await connection.checkout("AC-1")
    with pytest.raises(VerbNotSupported, match="revision is not declared"):
        await connection.revision("AC-1")
    await connection.aclose()


def test_core_can_build_any_plugins_scope_from_resources(
    toy_entry_point: EntryPoint,
) -> None:
    assert Scope().resources == []
    scope = load(toy_entry_point).scope_model.model_validate(
        {"accounts": ["AC-1"], "resources": ["AC-1"]}
    )
    assert scope.model_dump() == {"resources": ["AC-1"], "accounts": ("AC-1",)}
    with pytest.raises(ValueError, match="at least 1 character"):
        Scope(resources=[""])


def test_connection_fields_are_optional_config_fields(
    toy_entry_point: EntryPoint, monkeypatch: pytest.MonkeyPatch
) -> None:
    plugin = load(toy_entry_point)
    monkeypatch.setattr(type(plugin), "connection_fields", frozenset({"nope"}))
    with pytest.raises(PluginContractError) as caught:
        validate_plugin(plugin, entry_point=toy_entry_point)
    assert "connection_fields ['nope'] aren't config_model fields" in str(caught.value)


def test_connection_fields_must_be_optional(
    toy_entry_point: EntryPoint, monkeypatch: pytest.MonkeyPatch
) -> None:
    plugin = load(toy_entry_point)

    class Required(plugin.config_model):
        account_id: str

    monkeypatch.setattr(type(plugin), "config_model", Required)
    with pytest.raises(
        PluginContractError, match=re.escape("['account_id'] must be optional")
    ):
        validate_plugin(plugin, entry_point=toy_entry_point)
