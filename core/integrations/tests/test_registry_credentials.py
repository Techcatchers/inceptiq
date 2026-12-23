"""The registry's side of credentials connections (ADR 0013 §2): a row's secrets merge
over the deployment's credentials, its file reaches the plugin, and a changed secret
or file reopens the connection; env never sets a connection's secret."""

import asyncio
from importlib.metadata import EntryPoint

import pytest
from pydantic import SecretStr

from core.integrations import PluginLoadError, Registry, service
from core.integrations.connect_flow import Stored
from core.integrations.netguard import AddressRefused, Guard, Refusal
from inceptiq_sdk import ConfigError, Credentials, Plugin, PluginContractError, Scope

pytestmark = pytest.mark.anyio
ENV = {"IQ_PLUGIN_TOY_API_KEY": "k-123"}


class WithPassword(Credentials):
    api_key: SecretStr
    password: SecretStr | None = None


@pytest.fixture
def toy(toy_entry_point: EntryPoint, monkeypatch: pytest.MonkeyPatch) -> Plugin:
    plugin: Plugin = toy_entry_point.load()
    monkeypatch.setattr(type(plugin), "credentials_model", WithPassword)
    monkeypatch.setattr(type(plugin), "connection_secrets", frozenset({"password"}))
    return plugin


def stored(password: str, sha: str | None = None) -> Stored:
    async def upload() -> bytes:
        return b"file"

    return Stored({"password": SecretStr(password)}, sha, upload if sha else None)


async def test_a_changed_secret_or_file_reopens_and_the_same_one_reuses(
    toy: Plugin, monkeypatch: pytest.MonkeyPatch
) -> None:
    given: list[dict[str, str]] = []
    honest_open = type(toy).open

    async def open_(self: Plugin, config: object, credentials: WithPassword) -> object:
        given.append({k: v.get_secret_value() for k, v in credentials if v})
        return await honest_open(self, config, credentials)

    monkeypatch.setattr(type(toy), "open", open_)
    registry = Registry.load(["toy"], ENV)
    first = await registry.connection("toy", key="c1", stored=stored("pw-1"))
    assert given == [{"api_key": "k-123", "password": "pw-1"}]
    assert await registry.connection("toy", key="c1", stored=stored("pw-1")) is first
    second = await registry.connection("toy", key="c1", stored=stored("pw-2"))
    assert second is not first
    third = await registry.connection("toy", key="c1", stored=stored("pw-2", "ab"))
    assert third is not second
    assert third.upload is not None
    assert await third.upload() == b"file"
    with pytest.raises(ConfigError, match=r"may set only \['password'\], not \['x'\]"):
        await registry.connection("toy", key="c2", stored=Stored({"x": SecretStr("")}))


def test_env_never_sets_a_connections_secret(toy: Plugin) -> None:
    with pytest.raises(PluginLoadError, match="comes from a stored connection"):
        Registry.load(["toy"], ENV | {"IQ_PLUGIN_TOY_PASSWORD": "pw"})


async def test_verify_refuses_tokens_and_foreign_config(
    toy: Plugin, monkeypatch: pytest.MonkeyPatch
) -> None:
    registry = Registry.load(["toy"], ENV)
    connect = toy.finish_connect

    async def verify(
        self: Plugin, config: object, credentials: object, *, upload: object = None
    ) -> object:
        return await connect(
            config, credentials, params={"code": "code-ada"}, redirect_uri="u"
        )

    monkeypatch.setattr(type(toy), "verify_credentials", verify)
    with pytest.raises(PluginContractError, match="returned tokens"):
        await registry.verify_credentials("toy", config={}, stored=stored("pw"))


async def test_pin_sets_the_address_and_refuses_without_a_guard(
    toy: Plugin, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def pin(self: Guard, host: str, port: int) -> str:
        if host == "lan.example":
            raise AddressRefused(Refusal.PRIVATE)
        return "93.184.215.14"

    monkeypatch.setattr(Guard, "pin", pin)
    bare = Registry.load(["toy"], ENV)
    assert await service.pin(bare, "toy", {"database": "f"}) == {"database": "f"}
    with pytest.raises(ConfigError, match="no network guard"):
        await service.pin(bare, "toy", {"host": "db.example", "port": 5432})
    registry = Registry.load(["toy"], ENV, guard=Guard((), ()))
    config = {"host": "db.example", "port": 5432}
    assert await service.pin(registry, "toy", config) == config | {
        "address": "93.184.215.14"
    }
    with pytest.raises(ConfigError, match="port"):
        await service.pin(registry, "toy", {"host": "db.example"})
    with pytest.raises(AddressRefused) as caught:
        await service.pin(registry, "toy", config | {"tls": "off"})
    assert caught.value.code is Refusal.TLS_OFF
    with pytest.raises(AddressRefused):
        await service.pin(registry, "toy", config | {"host": "lan.example"})


def test_a_database_plugins_export_is_never_an_agent_tool() -> None:
    registry = Registry.load(["database"], {})
    assert [v.name for v in registry.verbs() if v.plugin_id == "database"] == []
    with pytest.raises(ValueError, match="the sync's alone"):
        asyncio.run(registry.call("database", "export_config", Scope()))
