"""The registry's per-row connections and the connect flow (ADR 0002 §3, ADR 0003
§2 and §4), with the toy plugin."""

import re
from importlib.metadata import EntryPoint

import pytest
from pydantic import SecretStr

from core.integrations import PluginLoadError, Registry
from core.integrations.conftest import Recorder
from inceptiq_sdk import (
    AuthError,
    Batch,
    ConfigError,
    Connection,
    ConnectResult,
    Grant,
    PluginContractError,
    TokenSet,
)
from inceptiq_sdk import granted as granted_tokens
from inceptiq_sdk.testkit import block_network

ENV = {"IQ_PLUGIN_TOY_API_KEY": "k-123"}


# -- connections per stored row, and the connect flow (ADR 0002 §3) ------------


@pytest.mark.anyio
async def test_each_key_gets_its_own_connection_with_the_rows_config(
    toy_entry_point: EntryPoint,
) -> None:
    registry = Registry.load(["toy"], ENV)
    shared = await registry.connection("toy")
    first = await registry.connection("toy", key="row-1", config={"account_id": "a-1"})
    assert (
        await registry.connection("toy", key="row-1", config={"account_id": "a-1"})
        is first
    )
    assert first is not shared
    assert first is not await registry.connection("toy", key="row-2")
    await registry.drop("toy", "row-1")
    assert await registry.connection("toy", key="row-1") is not first
    await registry.drop("toy", "never-opened")  # nothing to close
    await registry.aclose()


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("config", "error"),
    [
        ({"mode": "recorded"}, "may set only ['account_id'], not ['mode']"),
        ({"mode": "live"}, "may set only ['account_id'], not ['mode']"),
        ({"region": "us"}, "may set only ['account_id'], not ['region']"),
        ({"colour": "teal"}, "not ['colour']"),
    ],
)
async def test_a_rows_config_adds_keys_and_never_overrides_the_deployments(
    toy_entry_point: EntryPoint, config: dict[str, str], error: str
) -> None:
    registry = Registry.load(["toy"], ENV)
    with pytest.raises(ConfigError, match=re.escape(error)):
        await registry.connection("toy", key="row-1", config=config)


@pytest.mark.anyio
async def test_call_runs_a_verb_on_a_rows_connection(
    toy_entry_point: EntryPoint, logged: Recorder
) -> None:
    registry = Registry.load(["toy"], ENV)
    plugin_scope = next(s for s in registry.verbs() if s.verb == "export_config")
    scope = plugin_scope.input_model.model_validate({"accounts": ["AC-2"]})
    batch = await registry.call("toy", "export_config", scope, key="row-1")
    assert isinstance(batch, Batch)
    assert [node.ref for node in batch.nodes] == ["AC-2"]
    assert logged.lines[-1][1] == "plugin.call"
    with pytest.raises(ValueError, match="'checkout' isn't a verb"):
        await registry.call("toy", "checkout", scope)
    await registry.aclose()


@pytest.mark.anyio
async def test_a_plugin_that_isnt_enabled_has_no_connect_flow(
    toy_entry_point: EntryPoint,
) -> None:
    registry = Registry.load([], {})
    with pytest.raises(LookupError, match="isn't enabled"):
        await registry.begin_connect("toy", state="s", redirect_uri="u")
    with pytest.raises(LookupError, match="isn't enabled"):
        await registry.refresh_tokens("toy", refresh_token=SecretStr("rt"))
    with pytest.raises(LookupError, match="isn't enabled"):
        registry.starts_at_install("toy")


@pytest.mark.anyio
async def test_the_connect_flow_authorizes_installs_exchanges_and_refreshes(
    toy_entry_point: EntryPoint, monkeypatch: pytest.MonkeyPatch
) -> None:
    block_network(monkeypatch)
    registry = Registry.load(["toy"], ENV)
    query = "state=s-1&redirect_uri=https%3A%2F%2Fapp%2Fcb"
    url = await registry.begin_connect(
        "toy", state="s-1", redirect_uri="https://app/cb"
    )
    assert url == f"https://toy.example/authorize?{query}"
    install = await registry.begin_connect(
        "toy", state="s-1", redirect_uri="https://app/cb", install=True
    )
    assert install == f"https://toy.example/install?{query}"
    assert registry.starts_at_install("toy") is False  # the SDK's default
    result = await registry.finish_connect(
        "toy", params={"code": "code-ada"}, redirect_uri="u"
    )
    assert result is not None
    assert result.tokens is not None
    assert (result.external_id, result.config) == ("u-ada", {"account_id": "u-ada"})
    assert result.tokens.refresh_token is not None
    nothing = await registry.finish_connect(
        "toy", params={"code": "code-none"}, redirect_uri="u"
    )
    assert nothing is None
    with pytest.raises(AuthError, match="refused"):
        await registry.finish_connect("toy", params={"code": "x"}, redirect_uri="u")
    spent = result.tokens.refresh_token
    fresh = await registry.refresh_tokens("toy", refresh_token=spent)
    assert fresh.refresh_token is not None
    assert fresh.refresh_token != spent  # rotated
    with pytest.raises(AuthError):  # a rotated refresh token works once
        await registry.refresh_tokens("toy", refresh_token=spent)


@pytest.mark.anyio
async def test_a_rows_connection_gets_its_token_source(
    toy_entry_point: EntryPoint,
) -> None:
    async def tokens(*, rejected: SecretStr | None = None) -> SecretStr:
        return SecretStr("at")

    registry = Registry.load(["toy"], ENV)
    opened = await registry.connection("toy", key="row-1", tokens=tokens)
    assert opened.tokens is tokens
    assert (await registry.connection("toy")).tokens is None
    await registry.aclose()


@pytest.mark.anyio
async def test_a_changed_row_config_reopens_the_connection(
    toy_entry_point: EntryPoint, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Another process may have updated the row without calling drop() here."""
    closed: list[Connection] = []

    async def aclose(self: Connection) -> None:
        closed.append(self)

    registry = Registry.load(["toy"], ENV)
    first = await registry.connection("toy", key="row-1", config={"account_id": "a-1"})
    monkeypatch.setattr(type(first), "aclose", aclose)
    second = await registry.connection("toy", key="row-1", config={"account_id": "a-2"})
    assert second is not first
    assert closed == [first]
    assert (
        await registry.connection("toy", key="row-1", config={"account_id": "a-2"})
        is second
    )


def test_a_per_connection_field_in_env_fails_boot(toy_entry_point: EntryPoint) -> None:
    with pytest.raises(
        PluginLoadError,
        match=re.escape("IQ_PLUGIN_TOY_ACCOUNT_ID comes from a stored connection"),
    ):
        Registry.load(["toy"], ENV | {"IQ_PLUGIN_TOY_ACCOUNT_ID": ""})


def test_the_secret_digest_is_stable_and_hides_the_credentials(
    toy_entry_point: EntryPoint,
) -> None:
    digest = Registry.load(["toy"], ENV).secret_digest("toy")
    assert digest == Registry.load(["toy"], ENV).secret_digest("toy")
    other = ENV | {"IQ_PLUGIN_TOY_API_KEY": "k-456"}
    assert digest != Registry.load(["toy"], other).secret_digest("toy")
    assert b"k-123" not in digest


@pytest.mark.anyio
async def test_a_connect_result_is_held_to_the_contract(
    toy_entry_point: EntryPoint, monkeypatch: pytest.MonkeyPatch
) -> None:
    import iq_toy  # type: ignore[import-not-found]  # noqa: PLC0415 - installed above

    granted = Grant(
        access_token=SecretStr("at"), expires_in=60, refresh_token=SecretStr("rt")
    )
    results = [
        ConnectResult(
            external_id="x", account="X", config={"region": "us"}, tokens=granted
        ),
    ]

    async def finish(*_args: object, **_kwargs: object) -> ConnectResult:
        return results.pop(0)

    monkeypatch.setattr(iq_toy.ToyPlugin, "finish_connect", finish)  # type: ignore[attr-defined]
    registry = Registry.load(["toy"], ENV)
    with pytest.raises(PluginContractError, match=r"config keys \['region'\]"):
        await registry.finish_connect("toy", params={}, redirect_uri="u")
    # A connect without a refresh token can't even be built: granted() refuses it.
    without = TokenSet(access_token=SecretStr("at"), expires_in=60)
    with pytest.raises(AuthError, match="no refresh token"):
        granted_tokens(without)
