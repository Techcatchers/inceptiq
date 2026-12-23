"""The default path's failures and edges at two runs (ADR 0012 §12, on since 0.6.0),
counterparts of ``test_prototype_pipeline.py``'s and ``test_kept_pipeline.py``'s k = 3
tests: the model login expired, every run failed, every scenario dropped, a full run
with a kept record, and a refused draft. No database; the model is scripted per alias
and prompt (``test_two_runs.scripted``), the sandbox is the stand-in."""

import json
from dataclasses import replace
from typing import Any, cast

import pytest

from core.agents.protolab.schemas import MAX_DRAFT, Frame
from core.agents.protolab.tests.world import (
    AS_IS,
    INPUTS,
    PATCH,
    REF,
    TO_BE,
    frame,
    frame_dict,
    logic,
    logic_dict,
)
from core.cr.prototype.inputs import Read
from core.cr.prototype.pipeline import simulate_inputs
from core.cr.tests.test_kept_pipeline import FIRST, PERSON
from core.cr.tests.test_prototype_pipeline import BROKEN, FakeSandbox
from core.cr.tests.test_two_runs import scripted, two_replies

pytestmark = pytest.mark.anyio
REFUSED_CASES = {"records": [{"id": "x", "amount_cents": 1}], "scenarios": []}
"""Run 2's cases refused twice: the union is Run 1's frame alone."""


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def _simulate(read: Read | None = None) -> Any:
    return await simulate_inputs(
        read or Read(INPUTS, ["acme/comp"]), cast("Any", FakeSandbox()), "t" * 32
    )  # ``two`` unset: the default (``agent.TWO_RUNS``)


def _expired(_: object) -> str:
    msg = (
        "Reauthentication is needed. Please run `gcloud auth application-default login`"
    )
    raise RuntimeError(msg)  # as LiteLLM rewraps google.auth's RefreshError


async def test_an_expired_model_login_is_named_not_runs_failed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    replies = two_replies()
    replies["workhorse", "logic"] = [_expired] * 2
    replies["crosscheck", "logic"] = [_expired] * 2
    replies["crosscheck", "cases"] = [_expired] * 2
    with scripted(monkeypatch, replies):
        done = await _simulate()
    assert (done.outcome, done.error_kind) == ("error", "model_auth")
    assert done.pick_rows is None
    assert {f.detail for r in done.runs for f in r.failures} == {"model_auth"}


async def test_an_expired_login_on_the_frame_is_named(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with scripted(monkeypatch, {("workhorse", "frame"): [_expired]}) as called:
        done = await _simulate()
    assert (done.outcome, done.error_kind) == ("error", "model_auth")
    assert called == [("workhorse", "frame")]  # no swap to Run 2's model


async def test_every_run_failing_is_runs_failed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with scripted(monkeypatch, two_replies(BROKEN, BROKEN)):
        done = await _simulate()
    assert (done.outcome, done.error_kind) == ("error", "runs_failed")
    assert [r.ok for r in done.runs] == [False, False]
    assert {f.kind for r in done.runs for f in r.failures} == {"execution"}


async def test_every_scenario_dropped_is_an_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    scenarios = [  # D2 on a deal with no credits: net and gross pay the same
        s | {"exercises": ["D2"], "record_id": "DL-1"}
        for s in frame_dict()["scenarios"]
    ]
    # a to-be that is today's: no scenario shows a change, so none is kept (0.6.1)
    replies = two_replies(AS_IS, AS_IS, cases=[REFUSED_CASES] * 2)
    replies["workhorse", "frame"] = [frame(scenarios=scenarios).model_dump_json()]
    with scripted(monkeypatch, replies):
        done = await _simulate()
    assert (done.outcome, done.error_kind, done.dropped) == ("error", "no_scenarios", 3)


async def test_a_full_run_takes_kept_records_as_fixed_scenarios(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    inputs = replace(INPUTS, kept=(FIRST.record(),))
    records = [*frame_dict()["records"], FIRST.record()]  # the model copies it in
    framed = Frame.model_validate(frame_dict(records=records)).model_dump_json()
    replies = two_replies()
    replies["workhorse", "frame"] = [framed]
    with scripted(monkeypatch, replies):
        done = await _simulate(Read(inputs, ["acme/comp"], (FIRST,)))
    assert done.outcome == "ok", done.error_kind
    ids = [s.id for s in done.frame.scenarios]
    assert FIRST.record_id in ids
    assert "R2-01" in ids  # Run 2's case joins the union beside the keep
    added = next(s for s in done.frame.scenarios if s.id == FIRST.record_id)
    assert (added.title, added.exercises) == ("A fifth off", [])
    stored = {r.id: r for r in done.records}
    assert stored[FIRST.record_id].source == f"kept:{PERSON}"
    assert stored[FIRST.record_id].example_id == FIRST.id
    for run in done.runs:  # the keep ran on both programs
        assert FIRST.record_id in {c.scenario for c in run.cells}
    cell = next(c for c in done.matrix.cells if c.scenario == FIRST.record_id)
    assert (cell.agreement, cell.to_be) == ("agree", {"commission_cents": 320_000})


async def test_a_refused_draft_costs_no_retry_and_drops_only_the_draft(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    good = {"kind": "code", "target_ref": REF, "text": PATCH}
    bad = good | {"text": PATCH.replace("rate = 0.08", "rate = 0.09")}
    replies = two_replies()
    replies["workhorse", "logic"] = [logic(TO_BE, draft=bad).model_dump_json()]
    replies["crosscheck", "logic"] = [logic(TO_BE, draft=good).model_dump_json()]
    with scripted(monkeypatch, replies) as called:
        done = await _simulate()
    assert done.outcome == "ok"
    assert [k for _, k in called].count("logic") == 2  # one call a run: no retry
    assert [r.ok for r in done.runs] == [True, True]
    assert [[f.kind for f in r.failures] for r in done.runs] == [["draft_refused"], []]
    assert "0.09 isn't a param" in done.runs[0].failures[0].detail
    drafts = [r.logic[0].logic.draft for r in done.runs]
    assert drafts[0] is None
    assert drafts[1] is not None
    assert drafts[1].text == PATCH
    assert {c.agreement for c in done.matrix.cells} == {"agree"}


async def test_a_draft_over_the_cap_is_refused_too(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    too_long = {"kind": "code", "target_ref": REF, "text": PATCH + " " * MAX_DRAFT}
    replies = two_replies()
    replies["crosscheck", "logic"] = [logic(TO_BE, draft=too_long).model_dump_json()]
    with scripted(monkeypatch, replies):
        done = await _simulate()
    assert done.outcome == "ok"
    (failure,) = done.runs[1].failures
    assert (failure.kind, done.runs[1].ok) == ("draft_refused", True)
    assert "under 4000 characters" in failure.detail


async def test_a_line_still_stating_a_number_word_is_dropped_not_the_run(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """CR-1061, SIM-0035: Run 1's "one" in a today line, on both replies, lost the run.
    Since 0.6.1 the retry still asks; then only the line goes, recorded."""
    wordy = logic_dict(TO_BE, today=[{"text": "Pays one rate on the gross amount"}])
    replies = two_replies()
    replies["workhorse", "logic"] = [json.dumps(wordy)] * 2
    with scripted(monkeypatch, replies) as called:
        done = await _simulate()
    assert done.outcome == "ok"
    assert [k for _, k in called].count("logic") == 3  # Run 1's retry was asked
    assert [r.ok for r in done.runs] == [True, True]
    assert [[f.kind for f in r.failures] for r in done.runs] == [["line_dropped"], []]
    assert done.runs[0].failures[0].detail == "today line 1 dropped: it states 'one'"
    assert done.runs[0].logic[0].logic.today == []


async def test_a_why_over_its_cap_is_clipped_at_a_word_not_the_run(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """CR-1062, SIM-0036: Run 2's ``change.why`` over 200 characters, on both replies,
    lost the run. Since 0.6.1 it is clipped at a word, recorded, with no retry."""
    why = " ".join(["Pays the new rate on the amount net of credits"] * 6)[:260]
    long = logic_dict(TO_BE)
    long["change"] = long["change"] | {"why": why}
    replies = two_replies()
    replies["crosscheck", "logic"] = [json.dumps(long)]
    with scripted(monkeypatch, replies) as called:
        done = await _simulate()
    assert done.outcome == "ok"
    assert [k for _, k in called].count("logic") == 2  # no retry
    assert [r.ok for r in done.runs] == [True, True]
    kept = done.runs[1].logic[0].logic.change.why
    assert len(why) == 260
    assert len(kept) <= 200
    assert why.startswith(kept)
    assert why[len(kept)] == " "  # at a word boundary
    assert "…" not in kept
    (clipped,) = done.runs[1].failures
    assert (clipped.kind, clipped.detail) == (
        "prose_clipped",
        "clipped to its cap at a word: why",
    )
