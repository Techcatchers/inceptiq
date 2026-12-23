import asyncio
import itertools
import socket
from collections.abc import Sequence
from datetime import UTC, datetime
from importlib.metadata import EntryPoint

import httpx
import pytest
from pydantic import JsonValue

from inceptiq_sdk import (
    Batch,
    ConfigError,
    Connection,
    Edge,
    EdgeKind,
    Node,
    NodeRef,
    Plugin,
    ProbeResult,
    Provenance,
)
from inceptiq_sdk.testkit import PluginContract, block_network

pytest_plugins = ["pytester"]

SCOPE: dict[str, JsonValue] = {"accounts": ["AC-1"]}
PROBES: list[dict[str, JsonValue]] = [{"amount_cents": 30_000_000}]
Failed = pytest.fail.Exception


def contract_for(
    toy: Plugin,
    probes: Sequence[dict[str, JsonValue]] = PROBES,
    settings: dict[str, JsonValue] | None = None,
) -> PluginContract:
    class ToyContract(PluginContract):  # not collected: no Test prefix
        plugin = toy
        config = settings or {}
        scope = SCOPE
        probe_inputs = probes

    return ToyContract()


def load(entry_point: EntryPoint) -> Plugin:
    plugin: Plugin = entry_point.load()
    return plugin


@pytest.mark.anyio
async def test_the_toy_passes_every_check(toy_entry_point: EntryPoint) -> None:
    contract = contract_for(load(toy_entry_point))
    contract.test_entry_point_resolves_and_validates()
    await contract.test_declared_verbs_return_records_that_round_trip()
    await contract.test_provenance_names_this_plugin()
    await contract.test_typed_nodes_carry_valid_attrs()
    await contract.test_undeclared_verbs_raise()
    await contract.test_repeat_calls_are_equal()


def test_another_plugin_object_fails(toy_entry_point: EntryPoint) -> None:
    lookalike = type(load(toy_entry_point))()
    with pytest.raises(Failed, match="isn't this plugin object"):
        contract_for(lookalike).test_entry_point_resolves_and_validates()


@pytest.mark.anyio
async def test_an_empty_result_fails(
    toy_entry_point: EntryPoint, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def export_transactions(self: Connection, query: object) -> Batch:
        """Nothing happened."""
        return Batch()

    plugin = load(toy_entry_point)
    monkeypatch.setattr(
        plugin.connection_class, "export_transactions", export_transactions
    )
    with pytest.raises(Failed, match="export_transactions returned an empty result"):
        await contract_for(plugin).test_declared_verbs_return_records_that_round_trip()


@pytest.mark.anyio
async def test_a_record_from_another_system_fails(
    toy_entry_point: EntryPoint, monkeypatch: pytest.MonkeyPatch
) -> None:
    plugin = load(toy_entry_point)
    monkeypatch.setattr("iq_toy.SYSTEM", "elsewhere")
    with pytest.raises(Failed, match=r"source_system is \['elsewhere'\], not 'toy'"):
        await contract_for(plugin).test_provenance_names_this_plugin()


@pytest.mark.anyio
async def test_a_planning_node_with_bad_attrs_fails(
    toy_entry_point: EntryPoint, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def export_config(self: Connection, scope: object) -> Batch:
        """A line item without its module."""
        seen = Provenance(
            source_system="toy",
            source_ref="m-1",
            source_version="v1",
            observed_at=datetime(2026, 11, 10, tzinfo=UTC),
        )
        node = Node(
            kind="line_item",
            ref="m-1:line_item/1",
            name="Rate",
            attrs={"format": "NUMBER", "formula": "SECRET * 2"} | good,
            provenance=seen,
        )
        ref = NodeRef(system="toy", ref=node.ref)
        reads = Edge(
            kind=EdgeKind.READS,
            src=ref,
            dst=ref,
            attrs={"roles": ["SECRET"]},
            provenance=seen,
        )
        return Batch(nodes=[node], edges=[reads])

    good: dict[str, JsonValue] = {}
    plugin = load(toy_entry_point)
    monkeypatch.setattr(plugin.connection_class, "export_config", export_config)
    with pytest.raises(Failed, match="line_item m-1:line_item/1: attrs: module") as exc:
        await contract_for(plugin).test_typed_nodes_carry_valid_attrs()
    assert "SECRET" not in str(exc.value)
    good = {"module": "CALC Pay"}  # the node is fine now; its reads edge isn't
    with pytest.raises(Failed, match="reads m-1:line_item/1: attrs: roles") as exc:
        await contract_for(plugin).test_typed_nodes_carry_valid_attrs()
    assert "SECRET" not in str(exc.value)


@pytest.mark.anyio
async def test_results_that_change_between_calls_fail(
    toy_entry_point: EntryPoint, monkeypatch: pytest.MonkeyPatch
) -> None:
    counter = itertools.count()

    async def probe(self: Connection, input: object) -> ProbeResult:
        """Answer differently every time."""
        seen = Provenance(
            source_system="toy",
            source_ref="probe",
            source_version="v1",
            observed_at=datetime(2026, 11, 10, tzinfo=UTC),
        )
        return ProbeResult(input={}, output={"n": next(counter)}, provenance=seen)

    plugin = load(toy_entry_point)
    monkeypatch.setattr(plugin.connection_class, "probe", probe)
    with pytest.raises(Failed, match="different results"):
        await contract_for(plugin).test_repeat_calls_are_equal()


@pytest.mark.anyio
async def test_a_declared_probe_needs_inputs(toy_entry_point: EntryPoint) -> None:
    with pytest.raises(Failed, match="set probe_inputs"):
        await contract_for(
            load(toy_entry_point), probes=()
        ).test_repeat_calls_are_equal()


@pytest.mark.anyio
async def test_config_reaches_the_plugin_but_mode_stays_recorded(
    toy_entry_point: EntryPoint,
) -> None:
    toy = load(toy_entry_point)
    # The toy has recorded mode only, so a live mode leaking through would fail.
    await contract_for(
        toy, settings={"mode": "live", "region": "us"}
    ).test_repeat_calls_are_equal()
    with pytest.raises(ConfigError, match="colour: Extra inputs"):
        await contract_for(
            toy, settings={"colour": "teal"}
        ).test_repeat_calls_are_equal()


@pytest.mark.anyio
async def test_an_undeclared_writeback_fails(
    toy_entry_point: EntryPoint, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def writeback(self: Connection, kind: str, payload: object) -> None:
        """Write something."""

    plugin = load(toy_entry_point)
    monkeypatch.setattr(plugin.connection_class, "writeback", writeback)
    with pytest.raises(Failed, match="writeback is written"):
        await contract_for(plugin).test_undeclared_verbs_raise()


def test_the_network_is_blocked(monkeypatch: pytest.MonkeyPatch) -> None:
    block_network(monkeypatch)
    with pytest.raises(RuntimeError, match="offline"):
        socket.create_connection(("127.0.0.1", 9))
    with socket.socket() as raw, pytest.raises(RuntimeError, match="offline"):
        raw.connect(("127.0.0.1", 9))


@pytest.mark.anyio
async def test_asyncio_open_connection_is_blocked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """asyncio.open_connection must also be blocked (ADR 0001 §5 offline mandate)."""
    block_network(monkeypatch)
    with pytest.raises(RuntimeError, match="offline"):
        await asyncio.open_connection("127.0.0.1", 9)


@pytest.mark.anyio
async def test_asyncio_dns_lookup_is_blocked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """DNS via asyncio must also be blocked when the network is off."""
    block_network(monkeypatch)
    with pytest.raises(RuntimeError, match="offline"):
        await asyncio.open_connection("example.invalid", 80)


@pytest.mark.anyio
async def test_httpx_async_client_is_blocked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """httpx.AsyncClient (via anyio -> asyncio) must be blocked too."""
    block_network(monkeypatch)
    async with httpx.AsyncClient() as client:
        with pytest.raises(RuntimeError, match="offline"):
            await client.get("https://example.invalid/")


CONTRACT_FILE = """
import socket

import pytest

from inceptiq_sdk.testkit import PluginContract
from iq_toy import plugin


class TestContract(PluginContract):
    plugin = plugin
    scope = {"accounts": ["AC-1"]}
    probe_inputs = [{"amount_cents": 30000000}]

    def test_sockets_are_blocked(self):
        with pytest.raises(RuntimeError, match="offline"):
            socket.create_connection(("127.0.0.1", 9))
"""


def test_a_contract_file_runs_offline_under_the_contract_marker(
    toy_entry_point: EntryPoint, pytester: pytest.Pytester
) -> None:
    pytester.makeini("[pytest]\nmarkers =\n    contract: plugin contract tests\n")
    pytester.makepyfile(test_contract=CONTRACT_FILE)
    pytester.runpytest_inprocess("-m", "contract").assert_outcomes(passed=8)
    pytester.runpytest_inprocess("-m", "not contract").assert_outcomes(deselected=8)
