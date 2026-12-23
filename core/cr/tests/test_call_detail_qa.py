"""QA for one call on the Timeline: for every purpose, the response
never holds a connected database's row, a value a sandbox error quoted, or a secret,
and a slice's text only where Simulate already shows it (a Logic run's programs and
draft); the request is the text as it was when the call ran; a PROTOLAB call's
decisions are those its frame bound."""

import json
import uuid
from datetime import timedelta
from typing import Any

import pytest
from pydantic import JsonValue

from core.agents.protolab.schemas import (
    Draft,
    Execution,
    Failure,
    Frame,
    Logic,
    Run,
    RunCell,
)
from core.agents.protolab.tests.world import PATCH
from core.cr import call_detail
from core.cr.bundle import Bundle
from core.cr.tests import fixture
from core.cr.tests.fixture import LOGIQ, event
from core.cr.tests.simulation_factory import AT
from core.cr.tests.test_call_detail import BODY, CALLS, ROW, call, sim
from core.db.cr_rows import AgentRunRow, ExplorationRow, SimulationRow
from core.db.repos.crs import LINKER, TITLER

SANDBOX_VALUE = "SANDBOX-RECORD-VALUE-4471"
SECRET = "sk-live-SECRET-CANARY"
SLICE_LINE = " def compute(deal):"
"""A kept line of ``PATCH``: the slice's own source, as a unified diff carries it."""


def _leaky_sim(*, draft: bool = False, echo: bool = False) -> SimulationRow:
    """``sim()`` with a sandbox error quoting a record in every place one is kept,
    the stored rows' and a secret-shaped param, and optionally a draft (a diff on
    the slice) or an as-is program that copies the slice's body."""
    base = sim()
    runs = [Run.model_validate(r) for r in base.runs]
    cell = RunCell(
        scenario="S1",
        system="code",
        as_is=Execution(error=f"KeyError: {SANDBOX_VALUE}"),
        to_be=Execution(error=f"ValueError: {SANDBOX_VALUE}"),
        refused=True,
    )
    failures = [
        *runs[0].failures,
        Failure(kind="execution", detail=f"S1: {SANDBOX_VALUE}", system="code"),
    ]
    logic = runs[0].logic
    if draft or echo:
        first = logic[0].logic
        update: dict[str, Any] = {}
        if draft:
            update["draft"] = Draft(
                kind="code", target_ref="erp/c.py#f", text=PATCH + f" # {BODY}\n"
            )
        if echo:
            update["as_is"] = first.as_is.model_copy(
                update={"code": f"def compute(deal):\n    # {BODY}\n"}
            )
        logic = [
            logic[0].model_copy(update={"logic": first.model_copy(update=update)}),
            *logic[1:],
        ]
    runs[0] = runs[0].model_copy(
        update={"cells": [*runs[0].cells, cell], "failures": failures, "logic": logic}
    )
    frame = Frame.model_validate(base.frame)
    return base.model_copy(
        update={
            "runs": [r.model_dump(mode="json") for r in runs],
            "refusals": ["statement: names no output"],
            "frame": frame.model_dump(mode="json"),
        }
    )


def _all(bundle: Bundle, s: SimulationRow, runs: list[AgentRunRow]) -> list[str]:
    return [
        json.dumps(call_detail.detail(bundle, r, s, runs).model_dump(mode="json"))
        for r in runs
    ]


def _logiq_world() -> tuple[Bundle, list[AgentRunRow]]:
    """LOGIQ's read, title, link and explore, with a slice canary in the notes' refs'
    neighbours and a secret in the request's later text."""
    read = call(10, "LOGIQ", purpose="read", minute=30)
    found = event(
        80,
        "finding",
        LOGIQ,
        at=read.started_at + timedelta(seconds=10),
        data={"text": "Nothing to ask.", "understood": "Pay 8%"},
    )
    explore = call(11, "LOGIQ", purpose="explore", minute=40)
    linker = call(12, LINKER, "fast", purpose="link", minute=39)
    title = call(13, TITLER, "fast", purpose="title", minute=30)
    link: dict[str, JsonValue] = {
        "input_hash": "h",
        "commits": {"acme/erp": "a1b2c3d"},
        "agent_run_id": str(linker.id),
        "systems": [],
        "state": "linked",
        "at": AT.isoformat(),
        "query_terms": [],
    }
    row = ExplorationRow(
        id=1,
        cr_id="CR-1042",
        started_at=linker.started_at,
        ended_at=explore.ended_at,
        outcome="ok",
        error_kind=None,
        systems=[],
        impact=None,
        agent_run_id=explore.id,
        notes=[
            {"ref": "erp/c.py#f", "changes": "likely", "why": "It pays", "lines": [1]}
        ],
        link=link,
    )
    b = fixture.bundle(events=[*fixture.EVENTS, found], explorations=[row])
    return b, [read, explore, linker, title]


def test_no_purpose_returns_a_sandbox_value_a_row_or_a_secret() -> None:
    s = _leaky_sim()
    for text in _all(fixture.bundle(), s, CALLS):
        assert SANDBOX_VALUE not in text
        assert ROW not in text
        assert BODY not in text
        assert SECRET not in text
    b, runs = _logiq_world()
    for r in runs:
        got = call_detail.detail(b, r, None, runs).model_dump(mode="json")
        text = json.dumps(got)
        assert BODY not in text
        assert got["call"]["purpose"] == r.purpose
        assert got["output"] is not None, r.purpose  # each LOGIQ purpose maps


def test_a_refused_or_failed_call_still_never_quotes_the_sandbox() -> None:
    s = _leaky_sim()
    for r in CALLS:
        for outcome in ("schema_invalid", "error", None):
            bad = r.model_copy(update={"outcome": outcome})
            text = json.dumps(
                call_detail.detail(fixture.bundle(), bad, s, CALLS).model_dump(
                    mode="json"
                )
            )
            assert SANDBOX_VALUE not in text
            assert ROW not in text


SIMULATE_SHOWS = (("as_is", "code"), ("to_be", "code"), ("draft", "text"))
"""The Logic fields Simulate already shows every CR viewer:
the only place a slice's text may reach the admin-only popup."""


@pytest.mark.parametrize("where", ["draft", "as_is"])
def test_a_logic_calls_slice_text_is_only_where_simulate_shows_it(where: str) -> None:
    s = _leaky_sim(draft=where == "draft", echo=where == "as_is")
    got: Any = call_detail.detail(fixture.bundle(), CALLS[2], s, CALLS).model_dump(
        mode="json"
    )
    shown = [
        lg[part][key] if isinstance(lg.get(part), dict) else None
        for lg in got["output"]["logic"]
        for part, key in SIMULATE_SHOWS
    ]
    assert any(BODY in str(v) for v in shown)  # the canary did reach the output
    for lg in got["output"]["logic"]:
        for part, key in SIMULATE_SHOWS:
            if isinstance(lg.get(part), dict):
                lg[part][key] = None
    rest = json.dumps(got)
    assert BODY not in rest  # never in ``input``, ``refused`` or any other field
    assert SLICE_LINE not in rest


def test_the_request_is_the_words_when_the_call_ran() -> None:
    run = CALLS[2]  # started at AT + 2 min
    before, during, after = "First words.", "Second words.", "Third words."
    edits = [
        event(  # before the call: the call read ``during``
            90,
            "edited",
            "person:x",
            at=run.started_at - timedelta(minutes=1),
            data={"from": before, "to": during},
        ),
        event(
            91,
            "edited",
            "person:x",
            at=run.started_at + timedelta(hours=1),
            data={"from": during, "to": after},
        ),
        event(
            92,
            "edited",
            "person:x",
            at=run.started_at + timedelta(days=1),
            data={"from": after, "to": fixture.CR.text},
        ),
    ]
    b = fixture.bundle(events=[*fixture.EVENTS, *edits])
    got = call_detail.detail(b, run, sim(), CALLS).input
    assert (got.request, got.edited_since) == (during, True)
    late = run.model_copy(update={"started_at": run.started_at + timedelta(days=2)})
    now = call_detail.detail(b, late, sim(), CALLS).input
    assert (now.request, now.edited_since) == (fixture.CR.text, False)


def test_decisions_are_the_frames_bound_ones_never_the_crs_whole_list() -> None:
    """Review, 25 Nov: a PROTOLAB call lists only the decisions its frame bound to
    params, at the value the frame bound (so a decision superseded later still reads
    as it stood); the CR's other decisions, made before or after, never appear."""
    run = CALLS[0]
    early = fixture.DECISIONS["D-0143"]
    b = fixture.bundle(
        decisions={early.id: early.model_copy(update={"decided_at": run.started_at})}
    )
    got = call_detail.detail(b, run, sim(), CALLS).input.decisions
    assert [(d.label, d.param, d.value) for d in got] == [("D4", "credits_rule", "net")]


def test_an_unknown_call_id_is_none_not_another_crs() -> None:
    """``detail`` takes the run it is given; ``load`` filters by CR (the API test)."""
    stray = call(9).model_copy(update={"id": uuid.uuid4(), "cr_id": "CR-9999"})
    got = call_detail.detail(fixture.bundle(), stray, None, [stray])
    assert got.simulation_id is None
    assert got.input.records is None


def test_a_logic_reply_is_returned_as_stored_never_reparsed() -> None:
    s = sim()
    stored = Run.model_validate(s.runs[0]).logic[0].logic
    got = call_detail.detail(fixture.bundle(), CALLS[2], s, CALLS).model_dump(
        mode="json"
    )
    first = got["output"]["logic"][0]
    assert Logic.model_validate(first) == stored
