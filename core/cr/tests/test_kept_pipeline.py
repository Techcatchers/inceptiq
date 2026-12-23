"""Kept records in PROTOLAB's two paths (ADR 0012 §4), with the stand-in sandbox: a full
run takes them as fixed records and code's own scenarios "Added by <person>"; the
re-run with no model swaps the earlier keeps for the current ones and recomputes the
cells, the frame's own cells unchanged. The same against Postgres and the real
sandbox is ``core/api/tests/test_keep_records.py``."""

import uuid
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any, cast

import pytest

from core.agents.protolab.schemas import Failure, Frame, Matrix, Record, Run
from core.agents.protolab.tests.world import INPUTS, TO_BE, frame_dict
from core.agents.testing import scripted_by_alias
from core.cr import held
from core.cr.kept import Kept, example_id
from core.cr.prototype import reuse
from core.cr.prototype.inputs import Read
from core.cr.prototype.pipeline import Outcome
from core.cr.tests.test_prototype_pipeline import FakeSandbox, replies, simulate
from core.db.cr_rows import SimulationRow

pytestmark = [pytest.mark.anyio, pytest.mark.usefixtures("k3")]  # k = 3, as written
PERSON = uuid.UUID(int=9)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def _kept(record: Record, title: str) -> Kept:
    return Kept(
        id=example_id("CR-1042", record),
        values=record,
        kind="normal",
        title=title,
        person=PERSON,
    )


FIRST = _kept({"amount_cents": 5_000_000, "credits_cents": 1_000_000}, "A fifth off")
SECOND = _kept({"amount_cents": 1_000_000, "credits_cents": 0}, "A small deal")


def _row(done: Outcome) -> SimulationRow:
    assert done.frame is not None
    assert done.matrix is not None
    return SimulationRow(
        id="SIM-0001",
        org_id=uuid.uuid4(),
        cr_id="CR-1042",
        started_at=datetime.now(UTC),
        fingerprint="a" * 64,
        basis="b" * 64,
        outcome="ok",
        frame=done.frame.model_dump(mode="json"),
        records=[r.model_dump(mode="json") for r in done.records],
        runs=[r.model_dump(mode="json") for r in done.runs],
        cells=done.matrix.model_dump(mode="json"),
        canonical=done.canonical,
    )


def _cells(row: SimulationRow) -> dict[str, Any]:
    return {c.scenario: c.to_be for c in Matrix.model_validate(row.cells).cells}


async def _full(monkeypatch: pytest.MonkeyPatch) -> Outcome:
    inputs = replace(INPUTS, kept=(FIRST.record(),))
    records = [*frame_dict()["records"], FIRST.record()]  # the model copies it in
    framed = cast("Any", frame_dict(records=records))
    text = Frame.model_validate(framed).model_dump_json()
    with scripted_by_alias(monkeypatch, replies(TO_BE, TO_BE, TO_BE, frame_json=text)):
        return await simulate(Read(inputs, ["acme/comp"], (FIRST,)))


async def test_a_full_run_takes_kept_records_as_fixed_scenarios(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    done = await _full(monkeypatch)
    assert done.outcome == "ok", done.error_kind
    assert done.frame is not None
    assert done.matrix is not None
    added = done.frame.scenarios[-1]
    assert (added.id, added.title, added.exercises) == (
        FIRST.record_id,
        "A fifth off",
        [],
    )
    stored = {r.id: r for r in done.records}
    assert stored[FIRST.record_id].source == f"kept:{PERSON}"
    assert stored[FIRST.record_id].example_id == FIRST.id  # what Remove sends
    assert done.record_source == "generated"
    cell = next(c for c in done.matrix.cells if c.scenario == FIRST.record_id)
    assert cell.to_be == {"commission_cents": 320_000}


async def test_the_rerun_swaps_keeps_with_no_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    prior = _row(await _full(monkeypatch))
    lite = replace(INPUTS, systems=())
    with scripted_by_alias(monkeypatch, {}) as called:
        done = await reuse.rerun(prior, [SECOND], lite, cast("Any", FakeSandbox()))
    assert called == []
    assert done.outcome == "ok"
    assert done.frame is not None
    assert done.matrix is not None
    ids = [s.id for s in done.frame.scenarios]
    assert FIRST.record_id not in ids
    assert ids[-1] == SECOND.record_id
    assert {r.id for r in done.records} == {"DL-1", "DL-3", SECOND.record_id}
    before = _cells(prior)
    after = {c.scenario: c.to_be for c in done.matrix.cells}
    assert after["S2"] == before["S2"]  # the frame's own figures don't move
    assert after[SECOND.record_id] == {"commission_cents": 80_000}
    assert done.matrix.systems[0].sources[0].text.startswith("def compute")


async def test_a_keep_rerun_holds_as_its_prior_did(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """CR-1061: Keep's re-run (no model) re-reads ``held`` from its new cells, so a
    simulation that didn't hold still doesn't after a keep, and one that did still
    does."""
    prior = _row(await _full(monkeypatch))
    assert held.held(prior).held
    out = [Failure(kind="schema_invalid", detail="a reply", system=None)]
    knocked = [
        r if i == 0 else {**r, "ok": False, "logic": [], "cells": [], "failures": out}
        for i, r in enumerate(cast("list[dict[str, Any]]", prior.runs))
    ]
    failed = prior.model_copy(
        update={
            "runs": [Run.model_validate(r).model_dump(mode="json") for r in knocked]
        }
    )
    lite = replace(INPUTS, systems=())
    for before, holds in ((prior, True), (failed, False)):
        with scripted_by_alias(monkeypatch, {}) as called:
            done = await reuse.rerun(before, [SECOND], lite, cast("Any", FakeSandbox()))
        assert called == []
        assert done.outcome == "ok", done.error_kind
        found = held.held(_row(done))
        assert found.held is holds
        assert found.reason == (None if holds else "too_few_runs")


async def test_a_keep_rerun_carries_its_row_s_refusals_as_stored(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A waived rounding rule (0.7.0) stays visible after a Keep; a row with none, as
    every row from before 0.7.0, gains none."""
    prior = _row(await _full(monkeypatch))
    lite = replace(INPUTS, systems=())
    with scripted_by_alias(monkeypatch, {}):
        bare = await reuse.rerun(prior, [SECOND], lite, cast("Any", FakeSandbox()))
        waived = prior.model_copy(update={"refusals": ["output share is a decimal"]})
        kept = await reuse.rerun(waived, [SECOND], lite, cast("Any", FakeSandbox()))
    assert bare.frame_refused is None
    assert kept.frame_refused == "output share is a decimal"
