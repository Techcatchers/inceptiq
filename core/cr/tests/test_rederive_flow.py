"""Act 6's job flow with its collaborators faked (ADR 0012 §6), no database, sandbox or
model: the k runs' cells against the contract's to-be, refused logic as ``not_run``,
the planning read by ref, and each way the job ends (stored, skipped, a failed sync,
nothing to read, provider errors alone), each logged once with counts only."""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import cast

import pytest

from core import queue
from core.agents.protolab import cells
from core.agents.protolab.inputs import Inputs, Piece, SystemIn
from core.agents.protolab.schemas import Cite, Failure, Run, SourceSlice
from core.blobs import BlobError
from core.cr import (
    conformance,
    prototype,
    rederive,
    rederive_checks,
    rederive_read,
    rederive_spend,
)
from core.cr.contract_schemas import (
    Behaviour,
    ConformanceCell,
    Outcome,
    Rederiving,
    TouchedSystem,
)
from core.cr.prototype.pipeline import Derived
from core.cr.tests.simulation_factory import SYSTEMS, runs, simulation_row
from core.db.cr_rows import ContractRow, CrRow, RunResult
from core.db.rows import ConnectionRow, PlanItemRow, RepoSync
from core.index_store import IndexMissing
from core.logging import captured

pytestmark = pytest.mark.anyio
CODE = SYSTEMS[0]
FIX = "f" * 40
EXPECTED = Behaviour(
    statement="Pay 8%",
    outcomes=[
        Outcome(scenario="S1", outputs={"commission_cents": 1_800_000}),
        Outcome(scenario="S2", outputs={"commission_cents": 0}),
    ],
)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


SENT = SourceSlice(ref="erp:commission.py#compute", path="commission.py",
                   start_line=40, text="def compute(deal):\n    return deal")  # fmt: skip
OLD = CODE.model_copy(update={"sources": [SENT]})
SAME = Piece(
    ref=SENT.ref, path=SENT.path, start_line=40, lines=tuple(SENT.text.split("\n"))
)
NEW = Piece(ref=SENT.ref, path=SENT.path, start_line=40, lines=("def compute(deal):",))


def _start() -> rederive._Start:  # pyright: ignore[reportPrivateUsage]
    p = conformance.pinned(simulation_row())
    assert not isinstance(p, str)
    cr = cast("CrRow", SimpleNamespace(id="CR-1", project_id=uuid.uuid4()))
    connection = cast("ConnectionRow", object())
    return rederive._Start(  # pyright: ignore[reportPrivateUsage]
        cr, 1, EXPECTED, p, OLD, connection, CODE.commit
    )


def _code_runs(*, refused: bool = False, provider: bool = False) -> list[Derived]:
    out: list[Derived] = []
    for i, r in enumerate(runs()):
        cells = [
            c.model_copy(update={"refused": refused})
            for c in r.cells
            if c.system == CODE.id
        ]
        failures = [Failure(kind="execution", detail="x")] if refused else []
        if provider and i == 0:
            failures = [Failure(kind="provider_error", detail="x")]
        cited = Cite(ref=SENT.ref, lines=[40])
        logic = [
            rl.model_copy(
                update={
                    "logic": rl.logic.model_copy(
                        update={
                            "as_is": rl.logic.as_is.model_copy(
                                update={"cites": [cited, cited]}
                            )
                        }
                    )
                }
            )
            for rl in r.logic
            if rl.logic.system == CODE.id
        ]
        run = r.model_copy(
            update={
                "logic": logic,
                "cells": cells,
                "failures": failures,
            }
        )
        out.append(Derived(run, RunResult(outcome="ok"), datetime.now(UTC)))
    return out


def k3_cells(
    s: rederive._Start,  # pyright: ignore[reportPrivateUsage]
    derived: list[Derived],
) -> list[ConformanceCell] | None:
    """k = 3's path through ``_cells``: the runs voting on the as-is, the canonical."""
    expected = {o.scenario: o.outputs for o in s.behaviour.outcomes}
    voted = rederive_checks.as_is_votes([d.run for d in derived], expected)
    return rederive._cells(s, s.pinned.frame, {}, voted, cells.canonical(voted))  # pyright: ignore[reportPrivateUsage]


def test_the_runs_cells_meet_the_contracts_to_be() -> None:
    s = _start()
    found = k3_cells(s, _code_runs())
    assert found is not None
    status = {c.scenario: (c.status, c.reason) for c in found}
    assert status == {
        "S1": ("fail", None),  # today's 6% on the gross amount
        "S2": ("fail", None),
        "S3": ("not_run", "left_out"),  # the to-be split; the as-is agreed
    }
    assert {c.system for c in found} == {CODE.id}
    refused = k3_cells(s, _code_runs(refused=True))
    assert refused is not None
    assert {(c.status, c.reason) for c in refused} == {("not_run", "refused")}
    shown = {
        c.scenario: c.trace.to_be for c in s.pinned.matrix.cells if c.system == CODE.id
    }
    assert {c.scenario: c.traces.to_be for c in found} == shown  # the signed to-be's
    assert {len(c.cites) for c in found} == {1}  # today's cite, once
    mixed = _code_runs(refused=True, provider=True)  # refused, but a provider failed
    assert k3_cells(s, mixed) is None


def test_planning_reads_the_same_line_items_at_the_revision() -> None:
    sent = SourceSlice(ref="ws/comp:L1", path="M / L1", start_line=1, text="x")
    old = SYSTEMS[1].model_copy(update={"id": "plan:ws/comp", "sources": [sent]})
    items = [
        PlanItemRow(
            node_id=n, ref=f"ws/comp:{name}", object=model, module="M", name=name,
            format="NUMBER", applies_to=["Deals"], formula="Amount * Rate", notes=None,
        )
        for n, (model, name) in enumerate(
            [("ws/comp", "L1"), ("ws/comp", "L2"), ("ws/other", "L1")]
        )
    ]  # fmt: skip
    (piece,) = rederive_read._plan(items, old)  # pyright: ignore[reportPrivateUsage]
    assert (piece.ref, piece.path, piece.lines, piece.model) == (
        "ws/comp:L1",
        "M / L1",
        ("Amount * Rate",),
        "ws/comp",
    )


def _synced(sha: str | None) -> RepoSync:
    return RepoSync(
        connection_id=uuid.uuid4(), plugin_id="toy", enabled=True, health="ok",
        ref="acme/comp", status="ok" if sha else "failed", sha=sha, error=None,
        finished_at=None,
    )  # fmt: skip


def _wire(
    monkeypatch: pytest.MonkeyPatch,
    *,
    started: object,
    sha: str | None = FIX,
    pieces: tuple[Piece, ...] | Exception = (NEW,),  # an error: the index read failed
    derived: Sequence[Derived] | Exception = (),  # an error: the sandbox lost a run
    stored: list[list[ConformanceCell]] | None = None,
) -> None:
    async def start(*_: object) -> object:
        return started

    async def synced(*_: object) -> RepoSync:
        return _synced(sha)

    async def read(*_: object) -> rederive_read.Read:
        if isinstance(pieces, Exception):
            raise pieces
        return rederive_read.Read(SystemIn(OLD, pieces), [])

    async def inputs(*_: object) -> Inputs:
        return Inputs(request="r", card="{}")

    async def runs_(*_: object) -> tuple[list[Derived], bool]:
        if isinstance(derived, Exception):  # the sandbox lost one run of three
            return _code_runs()[:2], True
        return list(derived), False

    async def finish(
        s: object, at: str, cells: list[ConformanceCell], d: object
    ) -> dict[str, int]:
        del s, at, d
        (stored if stored is not None else []).append(cells)
        return {"pass": 0, "fail": 2, "not_run": 1, "waits_structure": 0}

    async def ledger(*_: object) -> None:
        return None

    monkeypatch.setattr(rederive, "_start", start)
    monkeypatch.setattr(rederive_read, "synced", synced)
    monkeypatch.setattr(rederive_read, "read", read)
    monkeypatch.setattr(rederive_read, "inputs", inputs)
    monkeypatch.setattr(rederive, "derive_runs", runs_)
    monkeypatch.setattr(prototype, "sandbox", object)
    monkeypatch.setattr(rederive, "_finish", finish)
    monkeypatch.setattr(rederive_spend, "record", ledger)


async def _ended(**changes: object) -> dict[str, object]:
    with captured() as logs:
        await rederive.rederive(cr_id="CR-1", system=CODE.id, commit=FIX, **changes)  # pyright: ignore[reportArgumentType]
    (line,) = [entry for entry in logs if entry["event"] == "contract.rederived"]
    return line


async def test_each_way_the_job_ends_is_logged_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stored: list[list[ConformanceCell]] = []
    _wire(monkeypatch, started=_start(), derived=_code_runs(), stored=stored)
    ok = await _ended(traceparent=f"00-{'a' * 32}-{'b' * 16}-01")
    assert ok["outcome"] == "ok"
    assert len(stored) == 1
    attrs = cast("dict[str, object]", ok["attrs"])
    assert (attrs["runs_ok"], attrs["fail"], attrs["moved"]) == (3, 2, False)
    _wire(monkeypatch, started="done")
    assert (await _ended())["outcome"] == "skipped"
    _wire(monkeypatch, started=_start(), sha=None)
    assert (await _ended())["error"] == {"kind": "sync_failed"}
    _wire(monkeypatch, started=_start(), sha=CODE.commit)
    assert (await _ended())["outcome"] == "skipped"  # no news, no model
    _wire(monkeypatch, started=_start(), pieces=IndexMissing())  # ADR 0018 §4
    assert (await _ended())["error"] == {"kind": "index_missing"}
    _wire(monkeypatch, started=_start(), pieces=BlobError("unavailable"))
    assert (await _ended())["error"] == {"kind": "index_unavailable"}
    _wire(monkeypatch, started=_start(), derived=ConnectionError("down"))
    lost = await _ended()
    assert lost["error"] == {"kind": "sandbox_unavailable"}
    assert cast("dict[str, object]", lost["attrs"])["runs_ok"] == 2  # spend kept
    gone = [
        Derived(
            Run(
                model="workhorse",
                ok=False,
                code_hash="0" * 64,
                logic=[],
                cells=[],
                failures=[Failure(kind="provider_error", detail="x")],
            ),
            RunResult(outcome="error"),
            datetime.now(UTC),
        )
    ]
    _wire(monkeypatch, started=_start(), derived=gone)
    assert (await _ended())["error"] == {"kind": "provider_error"}


async def test_gone_and_identical_symbols_store_without_a_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stored: list[list[ConformanceCell]] = []
    _wire(monkeypatch, started=_start(), pieces=(), stored=stored)
    gone = await _ended()
    assert cast("dict[str, object]", gone["attrs"])["how"] == "refs_gone"
    assert {(c.status, c.reason) for c in stored[-1]} == {("not_run", "refs_gone")}
    _wire(monkeypatch, started=_start(), pieces=(SAME,), stored=stored)
    same = await _ended()
    assert cast("dict[str, object]", same["attrs"])["how"] == "identical"
    assert {c.status for c in stored[-1] if c.system == CODE.id} == {"fail", "not_run"}


async def test_rederiving_reads_the_queue_and_never_fails_a_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    system = TouchedSystem(
        id=CODE.id, label="code", kind="code", source="code@a", roles=[], touched=[],
        change_kinds=[], assertions=[], assertion_count=0,
    )  # fmt: skip
    row = cast(
        "ContractRow",
        SimpleNamespace(cr_id="CR-1", status="signed", systems=[system.model_dump()]),
    )

    async def pending(key: str) -> dict[str, object] | None:
        return {"commit": FIX} if key == rederive.key("CR-1", CODE.id) else None

    monkeypatch.setattr(queue, "pending_args", pending)
    assert await rederive.rederiving(row) == [Rederiving(system=CODE.id, commit=FIX)]

    async def down(key: str) -> None:
        raise ConnectionError(key)

    monkeypatch.setattr(queue, "pending_args", down)
    with captured() as logs:
        assert await rederive.rederiving(row) == []
    assert [e["event"] for e in logs] == ["queue.pending_failed"]


def test_the_logs_counts_and_what_was_stored() -> None:
    derived = _code_runs(refused=True)
    attrs = rederive_spend.attrs(derived)
    assert attrs == {
        "runs_ok": 3,
        "refused": ["execution"],
        "tokens_in": 0,
        "tokens_out": 0,
        "cost_microusd": 0,
    }
    counts = {"pass": 1, "fail": 0, "not_run": 0, "waits_structure": 0}
    assert rederive._stored("ok", counts) == ("ok", counts)  # pyright: ignore[reportPrivateUsage]
    assert rederive._stored("ok", None) == ("moved_on", {})  # pyright: ignore[reportPrivateUsage]
