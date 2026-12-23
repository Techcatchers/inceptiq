"""Connecting by credentials (ADR 0013 §2): ``verify_credentials``,
``connection_secrets``, the upload and the read, against the toy plugin."""

import re
import tomllib
from collections.abc import Callable
from datetime import UTC, datetime
from importlib.metadata import EntryPoint
from pathlib import Path
from typing import Any

import pytest
from pydantic import JsonValue, SecretStr, ValidationError

from inceptiq_sdk import (
    Connection,
    ConnectRefused,
    ConnectResult,
    Credentials,
    Manifest,
    Plugin,
    PluginContractError,
    Provenance,
    VerbNotSupported,
    validate_plugin,
)
from inceptiq_sdk.manifest import MANIFEST_FILE
from inceptiq_sdk.tables import ColumnType, RowColumn, RowQuery, Rows
from inceptiq_sdk.testkit import PluginContract

RECORDED: dict[str, JsonValue] = {"mode": "recorded"}
type EditToy = Callable[[str, str, str], None]
Failed = pytest.fail.Exception
QUERY = {
    "table": "main.deal",
    "columns": [{"table": "main.deal", "column": "id"}],
    "limit": 1,
}


async def verify(
    self: Plugin, config: object, credentials: object, *, upload: object = None
) -> ConnectResult:
    """Check the credentials."""
    return ConnectResult(external_id="u@h:1/db", account="u")


def load(entry_point: EntryPoint) -> Plugin:
    plugin: Plugin = entry_point.load()
    return plugin


def as_db_credentials(
    entry_point: EntryPoint, edit_toy: EditToy, monkeypatch: pytest.MonkeyPatch
) -> Plugin:
    """The toy as a credentials plugin: no OAuth flow, ``verify_credentials`` written."""
    edit_toy(MANIFEST_FILE, 'auth = "api_key"', 'auth = "db_credentials"')
    plugin = load(entry_point)
    for name in ("begin_connect", "finish_connect", "refresh_tokens"):
        monkeypatch.setattr(type(plugin), name, getattr(Plugin, name))
    monkeypatch.setattr(type(plugin), "verify_credentials", verify)
    return plugin


def test_a_credentials_plugin_passes(
    toy_entry_point: EntryPoint, edit_toy: EditToy, monkeypatch: pytest.MonkeyPatch
) -> None:
    validate_plugin(
        as_db_credentials(toy_entry_point, edit_toy, monkeypatch),
        entry_point=toy_entry_point,
    )


def test_a_credentials_plugin_writes_verify_and_no_oauth_flow(
    toy_entry_point: EntryPoint, edit_toy: EditToy, monkeypatch: pytest.MonkeyPatch
) -> None:
    edit_toy(MANIFEST_FILE, 'auth = "api_key"', 'auth = "db_credentials"')
    plugin = load(toy_entry_point)
    with pytest.raises(PluginContractError) as caught:
        validate_plugin(plugin, entry_point=toy_entry_point)
    assert "write ToyPlugin.verify_credentials" in str(caught.value)
    assert "auth is db_credentials, but ToyPlugin writes" in str(caught.value)


def test_only_a_credentials_plugin_writes_verify(
    toy_entry_point: EntryPoint, monkeypatch: pytest.MonkeyPatch
) -> None:
    plugin = load(toy_entry_point)
    monkeypatch.setattr(type(plugin), "verify_credentials", verify)
    with pytest.raises(
        PluginContractError,
        match=re.escape("ToyPlugin.verify_credentials is written but auth is api_key"),
    ):
        validate_plugin(plugin, entry_point=toy_entry_point)


def test_an_oauth_plugin_writes_its_flow(
    toy_entry_point: EntryPoint, edit_toy: EditToy, monkeypatch: pytest.MonkeyPatch
) -> None:
    edit_toy(MANIFEST_FILE, 'auth = "api_key"', 'auth = "oauth2"')
    plugin = load(toy_entry_point)
    validate_plugin(plugin, entry_point=toy_entry_point)
    for name in ("begin_connect", "finish_connect", "refresh_tokens"):
        monkeypatch.setattr(type(plugin), name, getattr(Plugin, name))
    with pytest.raises(PluginContractError, match="auth is oauth2: write"):
        validate_plugin(plugin, entry_point=toy_entry_point)


def test_connection_secrets_are_optional_credentials_fields(
    toy_entry_point: EntryPoint, monkeypatch: pytest.MonkeyPatch
) -> None:
    class WithPassword(Credentials):
        api_key: SecretStr
        password: SecretStr | None = None

    plugin = load(toy_entry_point)
    monkeypatch.setattr(type(plugin), "credentials_model", WithPassword)
    monkeypatch.setattr(type(plugin), "connection_secrets", frozenset({"password"}))
    validate_plugin(plugin, entry_point=toy_entry_point)
    monkeypatch.setattr(
        type(plugin), "connection_secrets", frozenset({"api_key", "nope"})
    )
    with pytest.raises(PluginContractError) as caught:
        validate_plugin(plugin, entry_point=toy_entry_point)
    assert "connection_secrets ['nope'] aren't credentials_model fields" in str(
        caught.value
    )
    assert "connection_secrets ['api_key'] must be optional" in str(caught.value)


@pytest.mark.anyio
async def test_connect_hands_the_connection_its_upload(
    toy_entry_point: EntryPoint,
) -> None:
    async def upload() -> bytes:
        return b"file"

    plugin = load(toy_entry_point)
    connection = await plugin.connect(RECORDED, {}, upload=upload)
    assert connection.upload is upload
    assert (await plugin.connect(RECORDED, {})).upload is None
    with pytest.raises(VerbNotSupported, match="read_rows is not declared"):
        await connection.read_rows(RowQuery.model_validate(QUERY))
    with pytest.raises(VerbNotSupported, match="verify_credentials is not declared"):
        await Plugin.verify_credentials(plugin, None, None)


def test_a_connect_result_may_carry_no_tokens_and_reasons_are_fixed() -> None:
    assert ConnectResult(external_id="e", account="a").tokens is None
    refused = ConnectRefused("role_can_write", privileges=("INSERT",))
    assert (refused.reason, refused.privileges) == ("role_can_write", ("INSERT",))
    with pytest.raises(ValueError, match="unknown reason"):
        ConnectRefused("anything")
    assert ConnectRefused("bad_file", code="no_tables").code == "no_tables"
    for text in ("ERROR: file is not a database", "X", "a" * 33):
        with pytest.raises(ValueError, match="lowercase"):
            ConnectRefused("bad_file", code=text)


def contract(plugin: Plugin, query: dict[str, object]) -> PluginContract:
    class ToyContract(PluginContract):  # not collected: no Test prefix
        read_query = query  # pyright: ignore[reportAssignmentType]

    ToyContract.plugin = plugin
    return ToyContract()


def rows_reader(count: int, system: str = "toy"):  # the method's type is long
    async def read_rows(self: Connection, query: RowQuery) -> Rows:
        """Read the toy's deals."""
        return Rows(
            columns=[RowColumn(table="main.deal", column="id", type=ColumnType.STR)],
            rows=[[f"D-{n}"] for n in range(count)],
            truncated=False,
            provenance=Provenance(
                source_system=system,
                source_ref="main.deal",
                source_version="v1",
                observed_at=datetime(2026, 11, 15, tzinfo=UTC),
            ),
        )

    return read_rows


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("count", "system", "query", "error"),
    [
        (1, "toy", QUERY, None),
        (2, "toy", QUERY, "returned 2 rows for 1"),
        (1, "other", QUERY, "doesn't name this plugin"),
        (1, "toy", {}, "set read_query"),
    ],
)
async def test_the_testkit_checks_a_read(
    toy_entry_point: EntryPoint,
    monkeypatch: pytest.MonkeyPatch,
    count: int,
    system: str,
    query: dict[str, object],
    error: str | None,
) -> None:
    plugin = load(toy_entry_point)
    monkeypatch.setattr(
        plugin.connection_class, "read_rows", rows_reader(count, system)
    )
    check = contract(plugin, query).test_reads_keep_to_their_query
    if error is None:
        await check()
    else:
        with pytest.raises(Failed, match=error):
            await check()


# -- a credentials route beside OAuth (ADR 0019 §1) ----------------------------


def toy_manifest() -> dict[str, Any]:  # Any: TOML values
    return tomllib.loads((Path(__file__).parent / "iq_toy" / MANIFEST_FILE).read_text())


def test_a_fallback_beside_oauth_takes_credentials() -> None:
    manifest = Manifest.model_validate(
        toy_manifest() | {"auth": "oauth2", "fallback_auth": "api_key"}
    )
    assert manifest.takes_credentials
    assert Manifest.model_validate(
        toy_manifest() | {"auth": "db_credentials"}
    ).takes_credentials
    assert not Manifest.model_validate(
        toy_manifest() | {"auth": "oauth2"}
    ).takes_credentials


@pytest.mark.parametrize(
    ("auth", "fallback"),
    [
        ("api_key", "api_key"),
        ("db_credentials", "api_key"),
        ("oauth2", "oauth2"),
        ("oauth2", "db_credentials"),
    ],
)
def test_fallback_auth_is_only_api_key_and_only_beside_oauth(
    auth: str, fallback: str
) -> None:
    with pytest.raises(ValidationError, match="fallback_auth: only api_key"):
        Manifest.model_validate(
            toy_manifest() | {"auth": auth, "fallback_auth": fallback}
        )


def test_a_fallback_plugin_writes_the_oauth_flow_and_verify(
    toy_entry_point: EntryPoint, edit_toy: EditToy, monkeypatch: pytest.MonkeyPatch
) -> None:
    edit_toy(
        MANIFEST_FILE, 'auth = "api_key"', 'auth = "oauth2"\nfallback_auth = "api_key"'
    )
    plugin = load(toy_entry_point)
    with pytest.raises(PluginContractError, match="fallback_auth is api_key: write"):
        validate_plugin(plugin, entry_point=toy_entry_point)
    monkeypatch.setattr(type(plugin), "verify_credentials", verify)
    validate_plugin(plugin, entry_point=toy_entry_point)
    monkeypatch.setattr(type(plugin), "refresh_tokens", Plugin.refresh_tokens)
    with pytest.raises(PluginContractError, match="but not \\['refresh_tokens'\\]"):
        validate_plugin(plugin, entry_point=toy_entry_point)
