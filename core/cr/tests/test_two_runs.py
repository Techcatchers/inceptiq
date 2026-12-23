"""ADR 0012 §12.2 to §12.4 behind ``agent.TWO_RUNS``, no database: Run 1 on ``workhorse``,
Run 2 on ``crosscheck`` with its own cases, both programs on the union, the gates, code's
pick and check 5 on the picked runs, the frame swap. The model is scripted per alias and
per prompt (the Logic and the cases calls run in parallel on one alias); the sandbox is
the k = 3 tests' stand-in."""

import json
import re
from collections.abc import Callable, Generator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import replace
from typing import Any, cast

import pytest

from core import llm
from core.agents.protolab import agent
from core.agents.protolab.inputs import SystemIn
from core.agents.protolab.schemas import SystemRef
from core.agents.protolab.tests.judge import judge
from core.agents.protolab.tests.world import (
    GROSS_TO_BE,
    INPUTS,
    SYSTEM,
    TO_BE,
    frame,
    logic,
)
from core.agents.testing import scripted_by_alias
from core.cr.prototype.inputs import Read
from core.cr.prototype.pipeline import simulate_inputs
from core.cr.tests.test_prototype_pipeline import BROKEN, FakeSandbox, to_be

pytestmark = pytest.mark.anyio
_REAL = llm.acompletion
type Reply = str | Callable[[Any], str]
SYSTEM_TAG = re.compile(r'<system id="([^"]+)"')
KINDS = {
    "Case writer": "cases",
    "Framer": "frame",
    "Deriver": "logic",
    "Evaluator": "evaluate",
}
CASES: dict[str, Any] = {
    "records": [
        {"id": "big", "amount_cents": 5_000_000, "credits_cents": 6_000_000},
        {"id": "twin", "amount_cents": 22_500_000, "credits_cents": 0},  # = DL-1
    ],
    "scenarios": [
        {
            "id": "c1",
            "kind": "exception",
            "title": "Credits larger than the deal",
            "record_id": "big",
            "exercises": ["D2"],
        },
        {
            "id": "c2",
            "kind": "normal",
            "title": "A deal with no credits",
            "record_id": "twin",
            "exercises": [],
        },
    ],
}


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@contextmanager
def scripted(
    monkeypatch: pytest.MonkeyPatch, replies: Mapping[tuple[str, str], Sequence[Reply]]
) -> Generator[list[tuple[str, str]]]:
    """One queue per ``(alias, prompt)``: the prompt is read from the instruction. A
    callable reply is built from the messages sent (the scripted evaluator)."""
    with scripted_by_alias(monkeypatch, {}):
        pending = {k: list(v) for k, v in replies.items()}
        called: list[tuple[str, str]] = []

        async def fake(alias: str, **kwargs: Any) -> Any:
            text = str(kwargs.get("messages"))
            kind = next(
                v for k, v in KINDS.items() if "You are PROTOLAB" in text and k in text
            )
            called.append((alias, kind))
            for system in SYSTEM_TAG.findall(text) if kind == "logic" else []:
                if (alias, f"logic:{system}") in pending:
                    kind = f"logic:{system}"  # one queue per system, if scripted so
            queue = pending.get((alias, kind))
            if not queue:
                msg = f"no scripted reply for {alias} {kind}"
                raise AssertionError(msg)
            got = queue.pop(0)
            text = got(kwargs["messages"]) if callable(got) else got
            return await _REAL(alias, **kwargs, mock_response=text)

        monkeypatch.setattr(llm, "acompletion", fake)
        yield called


def two_replies(
    run1: str = TO_BE,
    run2: str = TO_BE,
    cases: Sequence[object] = (CASES,),
    evaluator: Reply | None = None,
) -> dict[tuple[str, str], list[Reply]]:
    """The frame, each run's logic (and its execution retry), Run 2's cases and the
    evaluator's two orders with their retries (all equal scores by default)."""
    return {
        ("evaluator", "evaluate"): [evaluator or judge()] * 4,
        ("workhorse", "frame"): [frame().model_dump_json()],
        ("workhorse", "logic"): [logic(run1).model_dump_json()] * 2,
        ("crosscheck", "logic"): [logic(run2).model_dump_json()] * 2,
        ("crosscheck", "cases"): [
            c if isinstance(c, str) else json.dumps(c) for c in cases
        ],
    }


async def _simulate(box: FakeSandbox | None = None) -> Any:
    return await simulate_inputs(
        Read(INPUTS, ["acme/comp"]),
        cast("Any", box or FakeSandbox()),
        "t" * 32,
        two=True,
    )


async def test_both_programs_run_on_the_union_and_agree(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with scripted(monkeypatch, two_replies()) as called:
        done = await _simulate()
    assert sorted(called) == [
        ("crosscheck", "cases"),
        ("crosscheck", "logic"),
        ("evaluator", "evaluate"),
        ("evaluator", "evaluate"),  # both orders
        ("workhorse", "frame"),
        ("workhorse", "logic"),
    ]
    assert (done.outcome, done.canonical) == ("ok", None)
    assert [r.model for r in done.runs] == ["workhorse", "crosscheck"]
    stored = done.cases
    assert stored is not None
    assert (stored.run, stored.problems) == (2, [])
    assert stored.accepted is not None
    assert [r["id"] for r in stored.accepted.records] == ["R2-01"]
    assert (stored.duplicate_records, stored.duplicate_scenarios) == (
        ["R2-02"],  # DL-1's twin
        ["R2-02"],  # then its case, S1's
    )
    ids = [s.id for s in done.frame.scenarios]
    assert ids == ["S1", "S2", "S3", "R2-01"]  # S3's D2 dropped, its change shown
    for run in done.runs:  # every case, Run 2's too, ran on both programs
        assert {c.scenario for c in run.cells} == set(ids)
    marks = {(c.scenario, c.agreement, c.picked) for c in done.matrix.cells}
    assert marks == {
        ("S1", "agree", 0),
        ("S2", "agree", 0),
        ("S3", "agree", 0),
        ("R2-01", "agree", 0),
    }
    assert [(p.system, p.run, p.verdict, p.by) for p in done.pick_rows] == [
        ("code:acme/comp", 0, "agree", "code")  # equal totals: code's choice
    ]
    assert done.evaluation is not None
    assert all(o is not None for o in done.evaluation.orders)
    assert done.picks == {"code:acme/comp": 0}
    assert "R2-01" in {r.id for r in done.records}
    assert [m for m, _, _ in done.ledger] == [
        "workhorse",
        "workhorse",
        "crosscheck",
        "crosscheck",
        "evaluator",
        "evaluator",
    ]  # the frame, Run 1, Run 2, the cases, then the evaluator's two orders
    assert done.frames == 1
    assert done.derivations == 4


async def test_refused_cases_fall_back_to_run_1s_and_never_fail_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bad = {"records": [{"id": "x", "amount_cents": 1}], "scenarios": []}
    with scripted(monkeypatch, two_replies(cases=[bad, bad])):
        done = await _simulate()
    assert done.outcome == "ok"
    assert done.cases is not None
    assert done.cases.accepted is None
    assert any("credits_cents is missing" in p for p in done.cases.problems)
    assert [s.id for s in done.frame.scenarios] == ["S1", "S2", "S3"]


async def test_a_material_difference_with_no_evaluation_is_a_close_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with scripted(monkeypatch, two_replies(run2=GROSS_TO_BE, evaluator="no")):
        done = await _simulate()
    assert done.evaluation is not None
    assert (done.evaluation.orders, done.evaluation.failed) == (
        [None, None],
        "schema_invalid",
    )
    (p,) = done.pick_rows
    assert (p.verdict, p.by, p.run, p.substance) == ("close_call", "code", 0, None)
    marks = {c.scenario: c.agreement for c in done.matrix.cells}
    assert marks["S2"] == "close_call"
    assert marks["S1"] == "agree"  # no credits: both programs pay the same


async def test_a_run_that_fails_its_gate_after_its_retry_stands_out(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with scripted(monkeypatch, two_replies(run2=BROKEN)) as called:
        done = await _simulate()
    (p,) = done.pick_rows
    assert (p.run, p.verdict, p.by) == (0, "single", "single")
    assert ("evaluator", "evaluate") not in called  # no system with two passing runs
    assert done.evaluation is None
    assert not done.runs[1].ok
    assert all(c.refused for c in done.runs[1].cells)
    assert {c.agreement for c in done.matrix.cells} == {"single"}
    assert all(not c.dissent for c in done.matrix.cells)  # a refused run shows nothing


async def test_the_frame_swap_lets_run_2_write_the_skeleton(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    replies = two_replies()
    refused = frame(statement="Pay half of it.").model_dump_json()
    replies["workhorse", "frame"] = [refused, refused]
    replies["crosscheck", "frame"] = [frame().model_dump_json()]
    replies["workhorse", "cases"] = replies.pop(("crosscheck", "cases"))
    with scripted(monkeypatch, replies) as called:
        done = await _simulate()
    assert done.outcome == "ok"
    assert called.count(("workhorse", "frame")) == 2
    assert ("crosscheck", "frame") in called
    assert ("workhorse", "cases") in called
    assert done.frames == 2
    assert done.cases is not None
    assert done.cases.run == 1  # generator 1 wrote the cases: Run 2 wrote the frame
    assert [m for m, _, _ in done.ledger][:2] == ["workhorse", "crosscheck"]


async def test_two_runs_are_the_default_and_k3_still_runs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert agent.TWO_RUNS is True  # 0.6.0 (§12.14 row 7)
    replies = {
        "workhorse": [frame().model_dump_json(), *[logic().model_dump_json()] * 2],
        "crosscheck": [logic().model_dump_json()],
    }
    with scripted_by_alias(monkeypatch, replies):
        done = await simulate_inputs(
            Read(INPUTS, []), cast("Any", FakeSandbox()), "t" * 32, two=False
        )
    assert (done.canonical, done.pick_rows, done.cases) == (0, None, None)


ALWAYS_NET = TO_BE.replace("== 'net'", "!= 'never'")
"""A run that always nets, whatever D2 says."""


def _always_net(record: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    return to_be(record, {**params, "credit_basis": "net"})


async def test_check_5_never_hides_a_close_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Neither program moves on D2, so D2's claims fail on the picked run (Run 1, code's
    choice on a tie); S2 and Run 2's case still differ (gross against net): they stay,
    their claims emptied, and the system stays a close call."""
    box = FakeSandbox()
    box.programs[ALWAYS_NET] = _always_net
    with scripted(monkeypatch, two_replies(GROSS_TO_BE, ALWAYS_NET)):
        done = await _simulate(box)
    (p,) = done.pick_rows
    assert (p.run, p.verdict) == (0, "close_call")
    shown = {s.id: s.exercises for s in done.frame.scenarios}
    assert shown == {"S1": [], "S2": [], "S3": [], "R2-01": []}  # S3 shows the rate
    marks = {c.scenario: c.agreement for c in done.matrix.cells}
    assert marks == {
        "S1": "agree",
        "S2": "close_call",
        "S3": "agree",
        "R2-01": "close_call",
    }
    assert done.dropped == 3  # S2's, S3's and R2-01's D2


SYSTEM2 = SystemIn(
    SystemRef(id="code:acme/pay", label="acme/pay", kind="code", commit="b" * 40),
    SYSTEM.pieces,
)


async def test_a_single_system_counts_its_own_run_for_dropped_other(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Two systems: the first agrees on gross (D2 never moves there), the second has
    Run 1 alone (Run 2's program breaks twice), where D2 holds. The runs not picked
    are Run 2 on the first and, for a single system, its own run."""
    replies = two_replies()
    del replies["workhorse", "logic"], replies["crosscheck", "logic"]
    one, two = SYSTEM.ref.id, SYSTEM2.ref.id
    gross = logic(GROSS_TO_BE).model_dump_json()
    replies |= {
        ("workhorse", f"logic:{one}"): [gross],
        ("crosscheck", f"logic:{one}"): [gross],
        ("workhorse", f"logic:{two}"): [logic(system=two).model_dump_json()],
        ("crosscheck", f"logic:{two}"): [logic(BROKEN, system=two).model_dump_json()]
        * 2,
    }
    with scripted(monkeypatch, replies):
        done = await simulate_inputs(
            Read(replace(INPUTS, systems=(SYSTEM, SYSTEM2)), []),
            cast("Any", FakeSandbox()),
            "t" * 32,
            two=True,
        )
    assert {(p.system, p.run, p.verdict) for p in done.pick_rows or []} == {
        (one, 0, "agree"),
        (two, 0, "single"),
    }
    assert (done.dropped, done.dropped_other) == (1, 1)  # S3 alone: no credits to net
