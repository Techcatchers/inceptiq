"""Inherited cases (ADR 0015 §4) without a database: the signed scenarios join the frame
as run with code's IDs and provenance, fit by check 2 or are left out with a reason, run
in the sandbox but never swept, never reach a model's prompt (k = 3 and two runs), keep
their cases only for systems the picked logic changes, and compare ``same`` or
``changed`` with what the picked trace uses."""

import uuid
from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any, cast

import pytest
from pydantic import JsonValue

from core import llm
from core.agents.protolab.schemas import (
    Cell,
    Frame,
    Matrix,
    StoredRecord,
    SystemRef,
    Traces,
)
from core.agents.protolab.tests.world import INPUTS, TO_BE, frame_dict
from core.agents.testing import scripted_by_alias
from core.cr.contract_schemas import Behaviour, Outcome
from core.cr.coverage import Baseline
from core.cr.prototype import inherited
from core.cr.prototype.inputs import Read
from core.cr.prototype.pipeline import simulate_inputs
from core.cr.records import Gathered
from core.cr.tests.test_prototype_pipeline import FakeSandbox, replies, simulate
from core.cr.tests.test_two_runs import scripted, two_replies
from core.db.cr_rows import ContractRow, SimulationRow

pytestmark = pytest.mark.anyio
AT = datetime(2026, 11, 18, 9, 0, tzinfo=UTC)
SYSTEM = "code:acme/comp"
SECRET = 31_415_927
"""A signed record's amount: it must never appear in a prompt."""


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def baseline_sim(
    records: Sequence[dict[str, Any]] | None = None,
    scenarios: Sequence[dict[str, Any]] | None = None,
) -> SimulationRow:
    rows = records or [
        {"id": "DL-9", "amount_cents": SECRET, "credits_cents": 0},
        {"id": "DL-8", "amount_cents": 1_000_000, "credits_cents": 400_000},
    ]
    scenarios = scenarios or [
        {"id": "S1", "kind": "normal", "title": "Signed, no credits",
         "record_id": "DL-9", "exercises": []},
        {"id": "S2", "kind": "exception", "title": "Signed, with credits",
         "record_id": "DL-8", "exercises": []},
    ]  # fmt: skip
    framed = frame_dict(records=list(rows), scenarios=list(scenarios))
    return SimulationRow(
        id="SIM-0042",
        org_id=uuid.uuid4(),
        cr_id="CR-1042",
        started_at=AT,
        fingerprint="f" * 64,
        outcome="ok",
        frame=framed,
        records=[
            StoredRecord(
                id=str(r["id"]), source="generated", values=dict(r)
            ).model_dump()
            for r in rows
        ],
    )


def contract(outcomes: Sequence[tuple[str, dict[str, Any]]]) -> ContractRow:
    behaviour = Behaviour(
        statement="Pay 7%.",
        outcomes=[Outcome(scenario=s, outputs=o) for s, o in outcomes],
    )
    return ContractRow(
        cr_id="CR-1042",
        version=2,
        org_id=uuid.uuid4(),
        fingerprint="f" * 64,
        simulation_id="SIM-0042",
        code_hash="0" * 64,
        behaviour=behaviour.model_dump(mode="json"),
        params=[{"name": "rate", "value": 0.07, "source": {"request": "7%"}}],
        status="signed",
        conformance=None,
        conformance_at=None,
        created_at=AT,
        signed_at=AT,
    )


SIGNED = (
    ("S1", {"commission_cents": round(SECRET * 0.08)}),  # what this CR's code pays
    ("S2", {"commission_cents": 70_000}),  # 7% of the gross: the new code nets it
)


def source(
    outcomes: Sequence[tuple[str, dict[str, Any]]] = SIGNED,
    sim: SimulationRow | None = None,
    systems: Sequence[str] = (SYSTEM,),
) -> inherited.Source:
    found = [
        Baseline(cr="CR-1042", version=2, system=s, refs=[], closed_at=AT)
        for s in systems
    ]
    pinned = sim or baseline_sim()
    assert pinned.frame is not None
    return inherited.Source(found, contract(outcomes), pinned.frame, pinned.records)


def gathered(**changes: Any) -> Gathered:
    framed = Frame.model_validate(frame_dict(**changes))
    return Gathered(framed, [], ["generated"])


def test_join_adds_cases_with_codes_ids_and_provenance() -> None:
    got, entries = inherited.join(gathered(), [source()], INPUTS.decisions)
    added = got.frame.scenarios[-2:]
    assert [(s.id, s.title, s.exercises) for s in added] == [
        ("I-01", "Signed, no credits", []),
        ("I-02", "Signed, with credits", []),
    ]
    assert {r.id: r.source for r in got.records} == {
        "I-01": "contract:CR-1042:v2",
        "I-02": "contract:CR-1042:v2",
    }
    (entry,) = entries
    assert [(c.id, c.signed_id) for c in entry.scenarios] == [
        ("I-01", "S1"),
        ("I-02", "S2"),
    ]
    # the cited current_rate is today's code, and the open question D2 is no
    # decision yet: neither explains anything (explained.py)
    assert entry.explains == {"rate": "rate"}
    assert entry.fresh == []
    assert inherited.ids(entries) == {"I-01", "I-02"}


def test_join_never_reuses_an_id_the_frame_holds() -> None:
    mine = [*frame_dict()["scenarios"]]
    mine[0] = mine[0] | {"id": "I-01"}
    got, _ = inherited.join(gathered(scenarios=mine), [source()], ())
    assert [s.id for s in got.frame.scenarios] == ["I-01", "S2", "S3", "I-02", "I-03"]


def test_cases_that_dont_fit_are_left_out_with_their_reason() -> None:
    moved = baseline_sim([
        {"id": "DL-9", "amount_cents": 1, "credit_cents": 0},  # a renamed field
        {"id": "DL-8", "amount_cents": 1, "credits_cents": 0},
    ])  # fmt: skip
    none: dict[str, Any] = {}
    outs = (("S1", {"commission_cents": 1}), ("S2", {"paid_cents": 1}), ("S7", none))
    got, (entry,) = inherited.join(gathered(), [source(outs, moved)], ())
    assert entry.scenarios == []
    assert [(x.signed_id, x.reason) for x in entry.left_out] == [
        ("S1", "schema_moved: credit_cents"),
        ("S2", "outputs_gone"),
        ("S7", "no_record"),
    ]
    assert len(got.frame.scenarios) == 3  # the frame's own only


def test_at_most_twenty_cases_in_all() -> None:
    many = [{"id": f"R{n}", "amount_cents": n, "credits_cents": 0} for n in range(25)]
    scenarios: list[dict[str, Any]] = [
        {"id": f"S{n}", "kind": "normal", "title": "t", "record_id": f"R{n}",
         "exercises": []} for n in range(25)
    ]  # fmt: skip
    sim = baseline_sim(many, scenarios)
    outs: list[tuple[str, dict[str, Any]]] = [
        (f"S{n}", {"commission_cents": n}) for n in range(25)
    ]
    _, (entry,) = inherited.join(gathered(), [source(outs, sim)], ())
    assert len(entry.scenarios) == 20
    assert [x.reason for x in entry.left_out] == ["cap"] * 5


def cell(scenario: str, to_be: int | None, uses: Sequence[str] = ()) -> Cell:
    step: dict[str, JsonValue] = {
        "step": 1, "label": "Pay", "node": "commission_cents", "value": 1,
        "uses": list(uses),
    }  # fmt: skip
    return Cell(
        scenario=scenario,
        system=SYSTEM,
        agreement="agreed",
        votes=3,
        as_is=None,
        to_be=None if to_be is None else {"commission_cents": to_be},
        trace=Traces(to_be=[step]),
    )


def test_compare_same_changed_explained_and_unexplained() -> None:
    _, entries = inherited.join(gathered(), [source()], INPUTS.decisions)
    entry = entries[0].model_copy(update={"explains": {"rate": "rate"}})
    signed = round(SECRET * 0.08)
    matrix = Matrix(
        systems=[SystemRef(id=SYSTEM, label="comp", kind="code", commit="a")],
        cells=[cell("I-01", signed), cell("I-02", 1, ["rate", "amount_cents"])],
    )
    (got,) = inherited.compare([entry], matrix)
    assert [(c.result, c.explained_by) for c in got.scenarios] == [
        ("same", []),
        ("changed", ["rate"]),
    ]
    bare = matrix.model_copy(
        update={"cells": [cell("I-01", 5, ["amount_cents"]), cell("I-02", None)]}
    )
    (again,) = inherited.compare(inherited.compare([entry], matrix), bare)
    assert [(c.result, c.explained_by) for c in again.scenarios] == [
        ("changed", []),  # "not explained by this request's decisions"
        (None, []),
    ]
    assert inherited.counts([again]) == {
        "cases": 2, "left_out": 0, "changed": 1, "unexplained": 1,
    }  # fmt: skip


def _prompts(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    seen: list[str] = []
    inner = llm.acompletion

    async def spy(alias: str, **kwargs: Any) -> Any:
        seen.append(str(kwargs.get("messages")))
        return await inner(alias, **kwargs)

    monkeypatch.setattr(llm, "acompletion", spy)
    return seen


async def test_k3_runs_them_unswept_and_no_prompt_holds_a_record(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    read = Read(INPUTS, ["acme/comp"], inherited=(source(),))
    box = FakeSandbox()
    with scripted_by_alias(monkeypatch, replies(TO_BE, TO_BE, TO_BE)):
        seen = _prompts(monkeypatch)
        done = await simulate(read, box)
    assert done.outcome == "ok", done.error_kind
    assert seen
    assert not any(str(SECRET) in p or "I-01" in p for p in seen)
    assert {"I-01", "I-02"} <= {c.scenario for c in done.matrix.cells}
    assert not {r["scenario"] for r in done.swept} & {"I-01", "I-02"}
    assert {r.id for r in done.records} >= {"I-01", "I-02"}
    (entry,) = done.baselines
    assert [c.signed_id for c in entry.scenarios] == ["S1", "S2"]
    (got,) = inherited.compare(done.baselines, done.matrix)
    assert [c.result for c in got.scenarios] == ["same", "changed"]


async def test_two_runs_keep_them_out_of_the_cases_and_evaluator_prompts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    read = Read(INPUTS, ["acme/comp"], inherited=(source(),))
    with scripted(monkeypatch, two_replies()) as called:
        seen = _prompts(monkeypatch)
        done = await simulate_inputs(
            read, cast("Any", FakeSandbox()), "t" * 32, two=True
        )
    assert done.outcome == "ok", done.error_kind
    assert {k for _, k in called} >= {"cases", "evaluate"}
    assert not any(str(SECRET) in p or "I-01" in p for p in seen)
    assert done.matrix is not None
    assert {"I-01", "I-02"} <= {c.scenario for c in done.matrix.cells}
    assert not {r["scenario"] for r in done.swept} & {"I-01", "I-02"}


async def test_a_baseline_on_a_system_nothing_changes_loses_its_cases(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    read = Read(INPUTS, ["acme/comp"], inherited=(source(systems=("code:other",)),))
    with scripted_by_alias(monkeypatch, replies(TO_BE, TO_BE, TO_BE)):
        done = await simulate(read, FakeSandbox())
    assert done.outcome == "ok", done.error_kind
    assert not {"I-01", "I-02"} & {s.id for s in done.frame.scenarios}
    assert not {"I-01", "I-02"} & {c.scenario for c in done.matrix.cells}
    (entry,) = done.baselines
    assert entry.scenarios == []  # still an overlap, for the stale check


async def test_the_frame_reads_the_baselines_skeleton_never_its_records(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``store.inputs`` builds ``Inputs.signed`` with ``inherited.skeleton``: the
    rendered frame prompt holds the signed contract's names and params, and none of its
    records, rows or signed outputs (check 10's ``<signed>`` block)."""
    src = source()
    signed = inherited.skeleton(src)
    assert signed.contract == "CR-1042 v2"
    assert [p.name for p in signed.params] == ["rate"]  # the contract's own params
    inputs = replace(INPUTS, signed=(signed,))
    read = Read(inputs, ["acme/comp"], inherited=(src,))
    with scripted_by_alias(monkeypatch, replies(TO_BE, TO_BE, TO_BE)):
        seen = _prompts(monkeypatch)
        done = await simulate(read, FakeSandbox())
    assert done.outcome == "ok", done.error_kind
    framed = seen[0]
    assert "<signed contract=" in framed
    assert "CR-1042 v2" in framed
    assert "credits_cents" in framed
    assert "commission_cents" in framed
    signed_outputs = [str(o[1]["commission_cents"]) for o in SIGNED]
    assert not [
        x for x in [str(SECRET), "DL-9", "DL-8", *signed_outputs] if x in framed
    ]
    assert not any("<signed" in p for p in seen[1:])  # the Logic reads no skeleton
