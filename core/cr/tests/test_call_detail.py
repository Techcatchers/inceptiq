"""One call on the Timeline: each purpose maps to the piece stored
for it, an old row with no purpose says so, and no slice's source text or connected
database row ever reaches the response."""

import uuid
from datetime import timedelta
from typing import Any

from pydantic import JsonValue

from core.agents.protolab.case_schemas import StoredCases
from core.agents.protolab.params import FromDecision, Param
from core.agents.protolab.schemas import Failure, Run, StoredRecord, SystemRef
from core.agents.protolab.structure import SourceSlice
from core.agents.protolab.tests.test_scoring import _eval  # pyright: ignore[reportPrivateUsage]
from core.cr import call_detail, reread
from core.cr.bundle import Bundle
from core.cr.tests import fixture, simulation_factory
from core.cr.tests.fixture import LOGIQ, event, question
from core.cr.tests.simulation_factory import AT
from core.db.cr_rows import AgentRunRow, ExplorationRow, SimulationRow
from core.db.repos.crs import LINKER, TITLER

BODY = "SLICE-BODY-NEVER-SENT"
ROW = "ROW-VALUE-NEVER-SENT"
IDS = [uuid.uuid4() for _ in range(6)]
REPO = uuid.uuid4()


def symbol(ref: str, rank: int) -> dict[str, JsonValue]:
    return {"ref": ref, "name": ref, "symbol_kind": "function", "path": "erp/c.py",
            "start_line": rank * 10, "end_line": rank * 10 + 5, "signature": None,
            "rank": rank, "why": [], "source": None}  # fmt: skip  # frame, cases, logic 1, logic 2, eval 0, eval 1


def call(
    n: int,
    agent: str = "PROTOLAB",
    model: str = "workhorse",
    *,
    purpose: str | None = None,
    run: int | None = None,
    outcome: str | None = "ok",
    minute: int = 0,
) -> AgentRunRow:
    return AgentRunRow(
        id=IDS[n] if n < len(IDS) else uuid.uuid4(),
        cr_id="CR-1042",
        agent=agent,
        version="0.7.0",
        model=model,
        prompt_hash="h",
        tokens_in=10,
        tokens_out=2,
        cost_microusd=5,
        trace_id="t",
        started_at=AT + timedelta(minutes=minute),
        ended_at=AT + timedelta(minutes=minute, seconds=30),
        outcome=outcome,
        error_kind=None,
        purpose=purpose,
        run=run,
    )


def sim() -> SimulationRow:
    frame = simulation_factory.frame()
    row = {"id": "row:7f3a", "amount_cents": ROW}
    bound = Param(name="credits_rule", value="net", source=FromDecision(decision="D4"))
    frame = frame.model_copy(
        update={"records": [*frame.records, row], "params": [*frame.params, bound]}
    )
    sliced = [
        SystemRef(
            id="code",
            label="Commission code",
            kind="code",
            commit="a1b2c3d",
            sources=[
                SourceSlice(ref="erp/c.py#f", path="erp/c.py", start_line=4, text=BODY)
            ],
        )
    ]
    matrix = simulation_factory.matrix().model_copy(update={"systems": sliced})
    runs: list[Run] = simulation_factory.runs()[:2]
    failed = [
        Failure(kind="execution", detail=ROW),
        Failure(kind="draft_refused", detail="off the slice"),
    ]
    inherited = runs[0].cells[0].model_copy(update={"scenario": "I-01"})
    runs[0] = runs[0].model_copy(
        update={"failures": failed, "cells": [*runs[0].cells, inherited]}
    )
    runs = [
        r.model_copy(update={"agent_run_id": IDS[2 + n]}) for n, r in enumerate(runs)
    ]
    accepted: dict[str, JsonValue] = {
        "records": [{"id": "R2-01"}],
        "scenarios": [
            {
                "id": "R2-01",
                "kind": "boundary",
                "title": "At the cap",
                "record_id": "R2-01",
                "exercises": [],
            }
        ],
    }
    stored_row = StoredRecord(
        id="row:7f3a",
        source=f"connection:{uuid.UUID(int=7)}",
        values={"amount_cents": ROW},
    )
    return simulation_factory.simulation_row(
        frame=frame.model_dump(mode="json"),
        cells=matrix.model_dump(mode="json"),
        runs=[r.model_dump(mode="json") for r in runs],
        records=[stored_row.model_dump(mode="json")],
        cases=StoredCases.model_validate({"accepted": accepted}).model_dump(mode="json"),
        evaluation={"alias": "evaluator", "version": "0.7.0", "orders": [_eval([(4, 3)]), None]},
        agent_run_ids=IDS,
    )  # fmt: skip


CALLS = [
    call(0, purpose="frame", run=1),
    call(1, "PROTOLAB", "crosscheck", purpose="cases", run=2, minute=1),
    call(2, purpose="logic", run=1, minute=2),
    call(3, "PROTOLAB", "crosscheck", purpose="logic", run=2, minute=2),
    call(4, "PROTOLAB", "evaluator", purpose="evaluate", minute=3),
    # order 1 starts after order 0 (they run in parallel, order 0 first)
    call(5, "PROTOLAB", "evaluator", purpose="evaluate", minute=4, outcome="schema_invalid"),
]  # fmt: skip


def _detail(n: int, bundle: Bundle | None = None) -> Any:
    got = call_detail.detail(bundle or fixture.bundle(), CALLS[n], sim(), CALLS)
    return got.model_dump(mode="json")


def test_each_protolab_purpose_returns_its_stored_piece() -> None:
    frame = _detail(0)
    assert frame["output"]["statement"] == simulation_factory.frame().statement
    assert (
        frame["input"]["params"] is None
    )  # the frame's own call: params are its output
    cases = _detail(1)
    assert [s["id"] for s in cases["output"]["scenarios"]] == ["R2-01"]
    logic = _detail(2)
    assert [lg["system"] for lg in logic["output"]["logic"]] == ["code", "plan"]
    assert logic["refused"] == ["draft_refused: off the slice"]  # never the sandbox's
    assert {c["id"] for c in logic["input"]["cases"]} == {"S1", "S2", "S3"}
    assert logic["input"]["params"]  # the frame's params, by name, value and source
    assert _detail(3)["output"]["logic"]
    first = _detail(4)
    assert first["output"]["overall"]["pick"] == "a"
    second = _detail(5)
    assert (second["output"], second["missing"]) == (None, "refused")


def test_inputs_are_by_reference_with_a_record_count() -> None:
    got = _detail(2)["input"]
    assert got["slices"] == [
        {"ref": "erp/c.py#f", "system": "code", "path": "erp/c.py", "start_line": 4}
    ]
    assert got["systems"][0]["commit"] == "a1b2c3d"
    assert got["request"] == fixture.CR.text
    assert got["frame_of"] == "SIM-0001"
    assert got["replies"] is None


def test_a_logic_call_counts_only_the_records_and_cases_its_prompt_held() -> None:
    """``logic_message`` reads ``without_rows(frame)``: no ``row:`` record, and no
    inherited ``I-`` case, which only the sandbox runs."""
    got = _detail(2)["input"]
    assert got["records"] == len(simulation_factory.RECORDS)  # the row left out
    assert {c["id"] for c in got["cases"]} == {"S1", "S2", "S3"}  # no I-01
    assert got["decisions"] == [
        {"label": "D4", "param": "credits_rule", "value": "net"}
    ]
    assert _detail(0)["input"]["records"] is None  # the frame wrote its records


def test_a_rederivation_reads_the_signed_contracts_pinned_frame() -> None:
    act6 = call(13, purpose="logic", run=1, minute=50)
    got = call_detail.detail(fixture.bundle(), act6, None, [act6], pinned=sim())
    assert (got.simulation_id, got.input.frame_of) == (None, "SIM-0001")
    assert [d.label for d in got.input.decisions] == ["D4"]
    assert got.input.records == len(simulation_factory.RECORDS)
    assert (got.output, got.missing) == (None, "not_stored")


def test_no_slice_body_or_connected_row_reaches_the_response() -> None:
    for n in range(len(CALLS)):
        text = str(_detail(n))
        assert BODY not in text
        assert ROW not in text
        assert "row:7f3a" not in text


def test_an_old_row_with_no_purpose_says_so() -> None:
    old = call(9, minute=2).model_copy(update={"timed": False})
    got = call_detail.detail(fixture.bundle(), old, sim(), [*CALLS, old])
    assert (got.call.purpose, got.output, got.missing) == (None, None, "not_recorded")
    first = CALLS[0].model_copy(update={"purpose": None, "run": None})
    inferred = call_detail.detail(fixture.bundle(), first, sim(), CALLS)
    assert (inferred.call.purpose, inferred.missing) == ("frame", None)


def test_logiq_purposes_return_their_stored_pieces() -> None:
    read = call(10, "LOGIQ", purpose="read", minute=30)
    found = event(
        80,
        "finding",
        LOGIQ,
        at=read.started_at + timedelta(seconds=10),
        data={
            "text": "1 phrase can be read more than one way.",
            "understood": "Pay 8%",
        },
    )
    asked = question(9, "credits", None, "asked", asked_at=found.at)
    link: dict[str, JsonValue] = {
        "input_hash": "h",
        "commits": {"acme/erp": "a1b2c3d"},
        "agent_run_id": str(IDS[0]),
        "systems": [],
        "state": "linked",
        "at": AT.isoformat(),
        "query_terms": [],
    }
    explore = call(11, "LOGIQ", purpose="explore", minute=40)
    linker = call(0, LINKER, "fast", purpose="link", minute=39)
    row = ExplorationRow(
        id=1,
        cr_id="CR-1042",
        started_at=linker.started_at,
        ended_at=explore.ended_at,
        outcome="ok",
        error_kind=None,
        systems=[
            {
                "connection_id": str(REPO),
                "system": "github",
                "object": "acme/erp",
                "state": "done",
                "commit": "a1b2c3d",
                "error": None,
            }
        ],
        impact=[
            {
                "connection_id": str(REPO),
                "impact": {
                    "commit": "a1b2c3d",
                    "files": [],
                    "touches": [],
                    "data_models": [],
                    "symbols": [symbol("erp/c.py#late", 2), symbol("erp/c.py#f", 1)],
                },
            }
        ],
        agent_run_id=explore.id,
        notes=[
            {
                "ref": "erp/c.py#f",
                "changes": "likely",
                "why": "it pays",
                "lines": [1, 2],
            }
        ],
        link=link,
    )
    explored = event(
        81,
        "explored",
        LOGIQ,
        at=explore.started_at + timedelta(seconds=20),
        data={"slices_read": 1, "line_items_read": 0},  # the cap kept the first
    )
    reply = event(
        79,
        "message",
        f"person:{fixture.CR.owner_id}",
        at=read.started_at - timedelta(seconds=5),
        data={"text": "From Q3"},
    )
    b = fixture.bundle(
        events=[*fixture.EVENTS, reply, found, explored],
        questions=[asked],
        explorations=[row],
    )
    got = call_detail.detail(b, read, None, [read])
    assert got.output == {
        "text": "1 phrase can be read more than one way.",
        "understood": "Pay 8%",
        "questions": [{"id": asked.id, "label": "D9", "text": asked.text}],
    }
    earlier = [e for e in b.events if e.at < read.started_at]
    replies = reread.owner_replies(b.cr, earlier)
    assert reply.id in [i for i, _ in replies]
    assert (got.input.decisions, got.input.replies) == ([], len(replies))
    read_code = call_detail.detail(b, explore, None, [explore])
    assert read_code.output is not None
    assert [x.ref for x in read_code.input.slices] == ["erp/c.py#f"]  # by rank, capped
    assert read_code.input.decisions == []
    linked = call_detail.detail(b, linker, None, [linker])
    assert linked.output == {"state": "linked", "systems": []}
    assert (linked.input.decisions, linked.input.slices) == ([], [])  # maps, no slices
    assert [(m.id, m.kind) for m in linked.input.systems] == [("acme/erp", "code")]
    title = call(12, TITLER, "fast", purpose="title")
    named = call_detail.detail(b, title, None, [title])
    assert named.output == {"title": fixture.CR.title}
    assert (named.input.decisions, named.input.replies, named.input.slices) == (
        [],
        None,
        [],
    )


def test_a_logiq_calls_own_refusals_are_returned_as_stored() -> None:
    """LOGIQ keeps no simulation: its call's problems are the row's own."""
    problems = ["write the label in business words", "these numbers aren't in it"]
    linker = call(14, LINKER, "fast", purpose="link", outcome="schema_invalid")
    linker = linker.model_copy(update={"refused": problems, "refusals": 1})
    got = call_detail.detail(fixture.bundle(), linker, None, [linker])
    assert got.refused == problems
    plain = call(15, LINKER, "fast", purpose="link")
    assert call_detail.detail(fixture.bundle(), plain, None, [plain]).refused is None
