"""Act 6's reads and writes with the repositories faked (ADR 0012 §6), no database:
why the job has nothing to do, what it stores once (and not again at the same
commit, nor on a version that moved on), the newer-commit check, the connection that
holds the resource, and what the read step returns per system kind. The integration
tests run the same paths on Postgres."""

import contextlib
import json
import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest
from pydantic import JsonValue

from core import codetext
from core.agents.protolab.inputs import Piece
from core.agents.protolab.schemas import SourceSlice
from core.cr import explore_map, rederive, rederive_read
from core.cr.contract_schemas import Rederivation, StoredConformance
from core.cr.coverage import Baseline
from core.cr.tests.simulation_factory import closed_of, new_contract, simulation_row
from core.db.cr_rows import ClosedContract, ContractRow, CrRow, NewEvent, SimulationRow
from core.db.rows import ConnectionRow, PlanGraph, PlanItemRow, RepoSync
from core.index_store import IndexMissing
from core.tests.conftest import ast_nodes

pytestmark = pytest.mark.anyio
SYSTEM = "code:acme/comp"
FIX = "f" * 40
AT = datetime(2026, 11, 16, 9, 0, tzinfo=UTC)
HASH = "c" * 64
CR = cast("CrRow", SimpleNamespace(id="CR-1", org_id=uuid.uuid4(), project_id=uuid.uuid4(),
                                   text="Pay 8%"))  # fmt: skip


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@contextlib.asynccontextmanager
async def _no_session() -> AsyncGenerator[object]:
    yield object()


def _named(raw: str) -> str:
    raw = raw.replace('"system": "code"', f'"system": "{SYSTEM}"')
    return raw.replace('"id": "code"', f'"id": "{SYSTEM}"')


def _simulation() -> SimulationRow:
    return SimulationRow.model_validate_json(
        _named(json.dumps(simulation_row().model_dump(mode="json")))
    )


def _contract(
    status: str = "signed", conformance: StoredConformance | None = None
) -> ContractRow:
    new = json.loads(
        _named(json.dumps(new_contract("SIM-0001").model_dump(mode="json")))
    )
    stored: JsonValue = conformance.model_dump(mode="json") if conformance else None
    return ContractRow.model_validate(
        new | {"cr_id": "CR-1", "version": 1, "org_id": str(uuid.uuid4()),
               "status": status, "conformance": stored, "conformance_at": None,
               "created_at": AT.isoformat(), "signed_at": None}
    )  # fmt: skip


def _done_at(commit: str) -> StoredConformance:
    entry = Rederivation(system=SYSTEM, commit=commit, code_hashes=[], at=AT)
    return StoredConformance(cells=[], rederived=[entry])


def _repos(
    monkeypatch: pytest.MonkeyPatch,
    *,
    cr: CrRow | None = CR,
    row: ContractRow | None = None,
    simulation: SimulationRow | None = None,
    target: object = "connection",
    writes: list[object] | None = None,
    replacing: list[ClosedContract] | None = None,
) -> None:
    async def closed(*_: object) -> list[ClosedContract]:
        return replacing or []

    async def get_cr(*_: object, **__: object) -> CrRow | None:
        return cr

    async def current(*_: object) -> ContractRow | None:
        return row

    async def get(*_: object) -> SimulationRow | None:
        return simulation

    async def found(*_: object) -> object:
        return target

    async def set_conformance(
        _: object, cr_id: str, version: int, value: dict[str, JsonValue]
    ) -> None:
        (writes if writes is not None else []).append((cr_id, version, value))

    async def add_event(_: object, __: object, ___: object, event: NewEvent) -> None:
        (writes if writes is not None else []).append(event)

    monkeypatch.setattr(rederive, "session_scope", _no_session)
    monkeypatch.setattr(rederive.crs, "get_cr", get_cr)
    monkeypatch.setattr(rederive.crs, "add_event", add_event)
    monkeypatch.setattr(rederive.contracts, "current", current)
    monkeypatch.setattr(rederive.contracts, "set_conformance", set_conformance)
    monkeypatch.setattr(rederive.simulations, "get", get)
    monkeypatch.setattr(rederive.contracts, "closed", closed)
    monkeypatch.setattr(rederive_read, "target", found)


async def test_why_the_job_has_nothing_to_do(monkeypatch: pytest.MonkeyPatch) -> None:
    sim = _simulation()
    cases: list[tuple[dict[str, object], str]] = [
        ({"cr": None}, "not_signed"),
        ({"row": _contract("in_sign_off")}, "not_signed"),
        ({"row": _contract(conformance=_done_at(FIX))}, "done"),
        ({"row": _contract(), "simulation": None}, "no_pin"),
        ({"row": _contract(), "simulation": sim, "target": None}, "no_connection"),
    ]
    for given, why in cases:
        _repos(monkeypatch, **given)  # pyright: ignore[reportArgumentType]
        assert await rederive._start("CR-1", SYSTEM, FIX) == why  # pyright: ignore[reportPrivateUsage]
    _repos(monkeypatch, row=_contract(), simulation=sim)
    assert await rederive._start("CR-1", "code:other", FIX) == "no_system"  # pyright: ignore[reportPrivateUsage]
    _repos(monkeypatch, row=_contract(conformance=_done_at("b" * 40)), simulation=sim)
    started = await rederive._start("CR-1", SYSTEM, FIX)  # pyright: ignore[reportPrivateUsage]
    assert not isinstance(started, str)
    assert (started.old.id, started.read_at, started.version) == (SYSTEM, "b" * 40, 1)


async def test_it_stores_once_and_only_on_the_same_version(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _repos(monkeypatch, row=_contract(), simulation=_simulation())
    started = await rederive._start("CR-1", SYSTEM, FIX)  # pyright: ignore[reportPrivateUsage]
    assert not isinstance(started, str)
    green = [
        c.model_copy(update={"status": "pass"})
        for c in rederive.conformance.cells(started.behaviour, started.pinned).cells
        if c.system == SYSTEM
    ]
    writes: list[object] = []
    _repos(monkeypatch, row=_contract(), writes=writes)
    counts = await rederive._finish(started, FIX, green, [HASH])  # pyright: ignore[reportPrivateUsage]
    assert counts is not None
    assert counts["pass"] == len(green)
    stored_write, event = writes
    _, version, value = cast("tuple[str, int, dict[str, JsonValue]]", stored_write)
    held = StoredConformance.model_validate(value)
    assert version == 1
    assert [(r.system, r.commit, r.code_hashes) for r in held.rederived] == [
        (SYSTEM, FIX, [HASH])
    ]
    assert isinstance(event, NewEvent)
    assert (event.type, event.data["commit"]) == ("conformance_run", FIX)
    _repos(monkeypatch, row=_contract(conformance=held), writes=writes)
    assert await rederive._finish(started, FIX, green, []) is None  # pyright: ignore[reportPrivateUsage]
    _repos(monkeypatch, row=_contract("superseded"), writes=writes)
    assert await rederive._finish(started, FIX, green, []) is None  # pyright: ignore[reportPrivateUsage]
    assert len(writes) == 2


async def test_the_newer_commit_check_reads_the_index(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sync = RepoSync(
        connection_id=uuid.uuid4(), plugin_id="toy", enabled=True, health="ok",
        ref="acme/comp", status="ok", sha=FIX, error=None, finished_at=None,
    )  # fmt: skip

    async def state(*_: object) -> list[RepoSync]:
        return [sync]

    _repos(monkeypatch, simulation=_simulation())
    monkeypatch.setattr(rederive.connections, "project_sync_state", state)
    session = cast("rederive.Session", object())
    assert await rederive.stale(session, CR, _contract()) == {SYSTEM: FIX}
    assert await rederive.stale(session, CR, _contract("in_sign_off")) == {}
    _repos(monkeypatch, simulation=None)
    assert await rederive.stale(session, CR, _contract()) == {}
    # ADR 0015 §6: a system a later contract replaced is that contract's to check
    gone = Baseline(cr=CR.id, version=1, system=SYSTEM, refs=[], closed_at=AT)
    later = closed_of(
        _contract().model_copy(
            update={
                "cr_id": "CR-2",
                "signed_at": AT,
                "inherits": [gone.model_dump(mode="json")],
            }
        )
    )
    _repos(monkeypatch, simulation=_simulation(), replacing=[later])
    assert await rederive.stale(session, CR, _contract()) == {}


def _connection(*, enabled: bool = True, health: str = "ok") -> object:
    scope = SimpleNamespace(all=False, resources=["acme/comp"])
    return SimpleNamespace(enabled=enabled, health=health, scope=scope, id=uuid.uuid4(),
                           plugin_id="toy", project_id=CR.project_id, org_id=CR.org_id)  # fmt: skip


async def test_the_connection_that_holds_the_resource(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rows = [_connection(enabled=False), _connection(health="needs_reconnect")]

    async def listed(*_: object) -> list[object]:
        return rows

    monkeypatch.setattr(rederive_read.connections, "list_connections", listed)
    session = cast("rederive_read.Session", object())
    assert await rederive_read.target(session, CR.project_id, SYSTEM) is None
    rows.append(on := _connection())
    assert await rederive_read.target(session, CR.project_id, SYSTEM) is on


async def test_the_read_step_per_system_kind(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    tree = tmp_path / "tree"
    (tree / "comp").mkdir(parents=True)
    (tree / "comp" / "c.py").write_text("def compute(d):\n    return d\n")
    db = tmp_path / "text.db"
    codetext.build(tree, db, ast_nodes(tree))
    item = PlanItemRow(
        node_id=1, ref="ws/m:L1", object="ws/m", module="M", name="L1",
        format="NUMBER", applies_to=[], formula="A * B", notes=None,
    )  # fmt: skip

    async def graph(*_: object) -> PlanGraph:
        return PlanGraph(models=[], items=[item], reads=[])

    held: list[Path | None] = [db]
    monkeypatch.setattr(rederive_read, "session_scope", _no_session)
    monkeypatch.setattr(rederive_read.plan_repo, "plan_graph", graph)

    async def text_db(*_: object) -> Path:
        if held[0] is None:
            raise IndexMissing
        return held[0]

    monkeypatch.setattr(explore_map, "text_db", text_db)
    sent = SourceSlice(ref="acme/comp:comp/c.py#compute", path="comp/c.py",
                       start_line=1, text="x")  # fmt: skip
    ref = rederive.conformance.pinned(_simulation())
    assert not isinstance(ref, str)
    mine = ref.matrix.systems[0].model_copy(update={"sources": [sent]})
    connection = cast("ConnectionRow", _connection())
    found = await rederive_read.read(CR.project_id, connection, mine, FIX)
    assert [(p.ref, p.lines) for p in found.system.pieces] == [
        (sent.ref, ("def compute(d):", "    return d"))
    ]
    assert (found.system.ref.commit, found.existing) == (FIX, [item])
    held[0] = None  # ADR 0018 §4: no index at FIX raises, for the job's error kind
    with pytest.raises(IndexMissing):
        await rederive_read.read(CR.project_id, connection, mine, FIX)
    plan = ref.matrix.systems[1].model_copy(
        update={
            "id": "plan:ws/m",
            "sources": [sent.model_copy(update={"ref": item.ref})],
        }
    )
    read = await rederive_read.read(CR.project_id, connection, plan, "rev-2")
    assert list(read.system.pieces) == [
        Piece(ref=item.ref, path="M / L1", start_line=1, lines=("A * B",), module="M",
              name="L1", format="NUMBER", applies_to=(), model="ws/m")
    ]  # fmt: skip
