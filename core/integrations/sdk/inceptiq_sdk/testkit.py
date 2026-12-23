"""Contract tests every plugin passes (PRD 04 §2.1, ADR 0001 §5). Needs the ``testkit``
extra: ``inceptiq-sdk[testkit]``.

Usage, the whole of a plugin's ``tests/test_contract.py``::

    from inceptiq_sdk.testkit import PluginContract
    from iq_example import plugin


    class TestContract(PluginContract):
        plugin = plugin
        scope = {"projects": ["demo"]}  # one input per declared verb

The tests run in recorded mode with the network blocked, under ``-m contract``.
"""

import socket
from collections.abc import Awaitable, Callable, Mapping, Sequence
from importlib.metadata import entry_points
from typing import ClassVar, NoReturn

import pytest
from pydantic import JsonValue, ValidationError

from inceptiq_sdk import planning, tables, tickets
from inceptiq_sdk.errors import PluginContractError, VerbNotSupported
from inceptiq_sdk.inputs import (
    Mode,
    ProbeInput,
    Query,
    Scope,
)
from inceptiq_sdk.plugin import (
    ENTRY_POINT_GROUP,
    Connection,
    Plugin,
)
from inceptiq_sdk.records import Batch, ProbeResult, Provenance
from inceptiq_sdk.validate import validate_plugin

type Result = Batch | ProbeResult


def _refuse(*_args: object, **_kwargs: object) -> NoReturn:
    msg = "contract tests run offline: recorded mode must not open a socket"
    raise RuntimeError(msg)


def block_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make Python-level outbound connections and DNS lookups raise until the test ends.

    Note: patches the ``socket`` module only. C-level clients (libpq, gRPC), UDP
    ``sendto``, subprocesses and a sync ``ssl.SSLSocket.connect`` get past it. Move to
    an audit hook (``sys.addaudithook`` on ``socket.connect``) if a plugin needs one.
    """
    monkeypatch.setattr(socket.socket, "connect", _refuse)
    monkeypatch.setattr(socket.socket, "connect_ex", _refuse)
    monkeypatch.setattr(socket, "getaddrinfo", _refuse)


def _provenances(result: Result) -> list[Provenance]:
    if isinstance(result, ProbeResult):
        return [result.provenance]
    records = [*result.nodes, *result.edges, *result.facts, *result.snapshots]
    return [record.provenance for record in records]


def _is_empty(result: Result) -> bool:
    if isinstance(result, ProbeResult):
        return not result.output
    return not _provenances(result)


def _undeclared_calls(
    connection: Connection,
) -> dict[str, Callable[[], Awaitable[object]]]:
    return {
        "export_config": lambda: connection.export_config(Scope()),
        "export_transactions": lambda: connection.export_transactions(Query()),
        "probe": lambda: connection.probe(ProbeInput()),
        "webhooks": lambda: connection.subscribe("https://example.invalid/hook"),
    }


@pytest.mark.contract
@pytest.mark.anyio
class PluginContract:
    """Subclass it as ``TestContract`` and set ``plugin``, plus ``scope``, ``query``
    or ``probe_inputs`` for the verbs the plugin declares, and ``config`` if recorded
    mode needs more than its mode."""

    plugin: ClassVar[Plugin]
    config: ClassVar[Mapping[str, JsonValue]] = {}
    """Extra config for recorded mode; ``mode`` is always ``recorded``."""
    scope: ClassVar[Mapping[str, JsonValue]] = {}
    query: ClassVar[Mapping[str, JsonValue]] = {}
    probe_inputs: ClassVar[Sequence[Mapping[str, JsonValue]]] = ()
    read_query: ClassVar[Mapping[str, JsonValue]] = {}
    """A ``RowQuery`` for a plugin that writes ``read_rows`` (ADR 0013 §8)."""

    @pytest.fixture
    def anyio_backend(self) -> str:
        return "asyncio"

    @pytest.fixture(autouse=True)
    def _offline(self, monkeypatch: pytest.MonkeyPatch) -> None:
        block_network(monkeypatch)

    async def _connect(self) -> Connection:
        config = {**self.config, "mode": Mode.RECORDED.value}
        return await self.plugin.connect(config, {})

    async def _call_declared(self, connection: Connection) -> list[tuple[str, Result]]:
        plugin, caps = self.plugin, self.plugin.manifest.capabilities
        results: list[tuple[str, Result]] = []
        if "export_config" in caps:
            scope = plugin.scope_model.model_validate(self.scope)
            results.append(("export_config", await connection.export_config(scope)))
        if "export_transactions" in caps:
            query = plugin.query_model.model_validate(self.query)
            results.append(
                ("export_transactions", await connection.export_transactions(query))
            )
        if "probe" in caps:
            if not self.probe_inputs:
                pytest.fail("probe is declared: set probe_inputs on the test class")
            for raw in self.probe_inputs:
                probe = plugin.probe_model.model_validate(raw)
                results.append(("probe", await connection.probe(probe)))
        return results

    async def _results(self) -> list[tuple[str, Result]]:
        """Call every declared verb once, on a fresh recorded connection."""
        connection = await self._connect()
        try:
            return await self._call_declared(connection)
        finally:
            await connection.aclose()

    def test_entry_point_resolves_and_validates(self) -> None:
        plugin_id = self.plugin.manifest.id
        found = entry_points(group=ENTRY_POINT_GROUP, name=plugin_id)
        if len(found) != 1:
            pytest.fail(
                f"expected one {ENTRY_POINT_GROUP} entry point {plugin_id!r}, found {len(found)}"
            )
        (entry_point,) = found
        if entry_point.load() is not self.plugin:
            pytest.fail(f"entry point {entry_point.value} isn't this plugin object")
        validate_plugin(self.plugin, entry_point=entry_point)

    async def test_declared_verbs_return_records_that_round_trip(self) -> None:
        for verb, result in await self._results():
            if _is_empty(result):
                pytest.fail(f"{verb} returned an empty result")
            if type(result).model_validate_json(result.model_dump_json()) != result:
                pytest.fail(f"{verb}'s result changes in a JSON round trip")

    async def test_provenance_names_this_plugin(self) -> None:
        plugin_id = self.plugin.manifest.id
        for verb, result in await self._results():
            systems = {p.source_system for p in _provenances(result)}
            if systems != {plugin_id}:
                pytest.fail(
                    f"{verb}: source_system is {sorted(systems)}, not {plugin_id!r}"
                )

    async def test_typed_nodes_carry_valid_attrs(self) -> None:
        """Planning kinds (ADR 0006 §2), ticket kinds (ADR 0011 §2) and tables (ADR
        0013 §6)."""
        for verb, result in await self._results():
            if not isinstance(result, Batch):
                continue
            kinds = {node.ref: node.kind for node in result.nodes}
            try:
                for node in result.nodes:
                    planning.check(node)
                    tickets.check(node)
                    tables.check(node)
                for edge in result.edges:
                    planning.check_edge(edge, kinds.get(edge.src.ref, ""))
            except PluginContractError as exc:
                pytest.fail(f"{verb}: {exc}")

    async def test_undeclared_verbs_raise(self) -> None:
        caps = self.plugin.manifest.capabilities
        connection = await self._connect()
        try:
            for capability, call in _undeclared_calls(connection).items():
                if capability not in caps:
                    with pytest.raises(VerbNotSupported):
                        await call()
            if not any(cap.startswith("writeback.") for cap in caps):
                if self.plugin.connection_class.writeback is not Connection.writeback:
                    pytest.fail("writeback is written but no writeback.* is declared")
                with pytest.raises(VerbNotSupported):
                    await connection.writeback("any", {})
        finally:
            await connection.aclose()

    async def test_repeat_calls_are_equal(self) -> None:
        if await self._results() != await self._results():
            pytest.fail("two calls with the same input gave different results")

    async def test_reads_keep_to_their_query(self) -> None:
        """A plugin that reads rows (ADR 0013 §8): a read past 200 is refused, and a
        read's rows fit its columns, keep to its limit and name this plugin."""
        if self.plugin.connection_class.read_rows is Connection.read_rows:
            return
        if not self.read_query:
            pytest.fail("read_rows is written: set read_query on the test class")
        with pytest.raises(ValidationError):
            tables.RowQuery.model_validate(
                {**self.read_query, "limit": tables.MAX_ROWS + 1}
            )
        query = tables.RowQuery.model_validate(self.read_query)
        connection = await self._connect()
        try:
            read = await connection.read_rows(query)
        finally:
            await connection.aclose()
        asked = [(c.table, c.column) for c in query.columns]
        if [(c.table, c.column) for c in read.columns] != asked:
            pytest.fail("read_rows' columns aren't the query's, in its order")
        if len(read.rows) > query.limit:
            pytest.fail(f"read_rows returned {len(read.rows)} rows for {query.limit}")
        if read.provenance.source_system != self.plugin.manifest.id:
            pytest.fail("read_rows' provenance doesn't name this plugin")
