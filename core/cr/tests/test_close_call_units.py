"""The close call becomes a question (ADR 0012 §12.8), its pure half: the question's
text, key, scope and readings; its options priced from the two runs; the basis that
leaves out an answer picking a run (but not "Neither"); the answer fixing the pick;
and two runs' cell marks (open, answered, single; ``reuse.marked``, step 2's
``pick.cells`` stand-in)."""

from typing import cast

from core.agents.protolab import cells
from core.agents.protolab.pick import Pick
from core.agents.protolab.schemas import Line, Run, code_hash
from core.cr import pricing, question_view
from core.cr.loop import current_fingerprint
from core.cr.prototype import close_call, guess, reuse
from core.cr.prototype.store import basis_of
from core.cr.tests.fixture import bundle, decision, question
from core.cr.tests.simulation_factory import (
    AS_IS,
    FINGERPRINT,
    TO_BE_BY_RUN,
    frame,
    matrix,
    runs,
    simulation_row,
)
from core.db.cr_rows import SimulationRow

CODE_HASHES = [code_hash({"as_is": AS_IS, "to_be": TO_BE_BY_RUN[i]}) for i in (0, 1)]
OPEN = Pick(system="code", run=0, verdict="close_call", by="code")
AGREE = Pick(system="plan", run=0, verdict="agree", by="code")


def two_runs() -> list[Run]:
    """The factory's Runs 1 and 2: S3 on the code differs (6,400 vs 8,000 dollars);
    every other cell agrees. Each run's after line is its own."""
    out: list[Run] = []
    for i, run in enumerate(runs()[:2]):
        logic = [
            rl.model_copy(
                update={
                    "logic": rl.logic.model_copy(
                        update={"after": [Line(text=f"Reading {'AB'[i]} of credits")]}
                    )
                }
            )
            for rl in run.logic
        ]
        out.append(run.model_copy(update={"logic": logic}))
    return out


def _cells(two: list[Run], picks: list[Pick]):
    return reuse.marked(two, picks, matrix(), frame().outputs).cells


def two_run_row(*picks: Pick) -> SimulationRow:
    two = two_runs()
    found = _cells(two, list(picks))
    return simulation_row(
        runs=[r.model_dump(mode="json") for r in two],
        cells=matrix().model_copy(update={"cells": found}).model_dump(mode="json"),
        canonical=None,
        picks=[p.model_dump(mode="json") for p in picks],
    )


def test_an_open_close_call_is_one_blocking_question_with_both_readings() -> None:
    found = close_call.draft("CR-1042", OPEN, frame(), matrix(), two_runs())
    assert found is not None
    assert (found.key, found.scope, found.detector) == (
        "reading.code",
        {"cr": "CR-1042"},
        "close_call",
    )
    assert (found.blocking, found.needs_authority) == (True, True)
    assert found.text == (
        "The two runs read Commission code differently on 1 case. Which is right?"
    )
    assert "S3" in found.why
    assert "own words" in found.why  # "Neither" is the free-text answer
    # the text is what later frames read once decided; the label is the UI's; the
    # rule is the decision ``{run: <code hash>}``
    assert found.options == [
        {
            "id": "1",
            "label": "Run 1's reading",
            "text": "Reading A of credits",
            "rules": {"run": CODE_HASHES[0]},
        },
        {
            "id": "2",
            "label": "Run 2's reading",
            "text": "Reading B of credits",
            "rules": {"run": CODE_HASHES[1]},
        },
    ]


def test_only_an_unasked_open_close_call_is_asked() -> None:
    assert close_call.to_ask(OPEN)
    assert not close_call.to_ask(OPEN.model_copy(update={"question_id": "Q-1042-03"}))
    assert not close_call.to_ask(OPEN.model_copy(update={"left_out": True}))
    assert not close_call.to_ask(OPEN.model_copy(update={"by": "answer"}))
    assert not close_call.to_ask(AGREE)


def test_each_reading_is_priced_from_its_runs_sandbox_figure() -> None:
    priced = pricing.readings(two_run_row(OPEN, AGREE), "code")
    assert priced is not None
    one, two = priced["1"], priced["2"]
    assert (one.figure, two.figure) == (640_000, 800_000)
    assert (one.unit, one.spread, two.spread) == ("USD cents", None, None)
    assert one.changed_share == two.changed_share == 1 / 3  # S3 of S1 to S3
    assert one.relative_spread == 160_000 / 640_000  # the gap, over the picked run's
    assert (one.simulation_id, one.fingerprint) == ("SIM-0001", FINGERPRINT)
    assert (one.differ, one.of) == (two.differ, two.of) == (1, 3)  # "1 of 3 cases"
    assert [(c.scenario, c.figure, c.unit, c.to_be) for c in one.cases] == [
        ("S3", 640_000, "USD cents", True)
    ]
    assert [c.figure for c in two.cases] == [800_000]  # each reading its own run's
    assert pricing.readings(two_run_row(OPEN, AGREE), "plan") is None  # no difference


def _answered(value: str, rules: dict[str, str] | None):
    asked = question(
        3,
        "reading.code",
        None,
        "confirmed",
        decision_id="D-9",
        detector="close_call",
        scope={"cr": "CR-1042"},
        options=[
            {"id": "1", "text": "Reading A", "rules": {"run": CODE_HASHES[0]}},
            {"id": "2", "text": "Reading B", "rules": {"run": CODE_HASHES[1]}},
        ],
    )
    found = decision("D-9", "reading.code", None, "CR-1042")
    found = found.model_copy(update={"value": value, "rules": rules})
    return bundle(questions=[asked], decisions={"D-9": found}, examples=[])


def test_an_answer_picking_a_run_moves_the_fingerprint_but_not_the_basis() -> None:
    before = bundle(questions=[], decisions={}, examples=[])
    after = _answered("Reading B", {"run": CODE_HASHES[1]})
    assert close_call.answered(after) == {"code": CODE_HASHES[1]}
    assert current_fingerprint(after) != current_fingerprint(before)
    assert basis_of(after) == basis_of(before)  # so the re-run needs no model


def test_neither_is_a_decision_that_moves_the_basis() -> None:
    before = bundle(questions=[], decisions={}, examples=[])
    after = _answered("Pay on the gross amount; credits never count", None)
    assert close_call.answered(after) == {}
    assert basis_of(after) != basis_of(before)  # a full re-run reads it


def test_the_answer_fixes_the_pick_to_the_chosen_run() -> None:
    asked = OPEN.model_copy(update={"question_id": "Q-1042-03"})
    two = two_runs()
    fixed, plan = close_call.with_answers([asked, AGREE], two, {"code": CODE_HASHES[1]})
    assert (fixed.run, fixed.by, fixed.verdict) == (1, "answer", "close_call")
    assert (fixed.question_id, fixed.left_out) == ("Q-1042-03", False)
    assert plan == AGREE
    assert close_call.with_answers([asked], two, {"code": "0" * 64}) == [asked]  # gone
    assert close_call.with_answers([AGREE], two, {"plan": CODE_HASHES[0]}) == [AGREE]


def test_two_run_cells_mark_open_answered_and_single_calls() -> None:
    two = two_runs()
    shown = {(c.scenario, c.system): c for c in _cells(two, [OPEN, AGREE])}
    s3 = shown["S3", "code"]
    assert (s3.agreement, s3.picked, s3.to_be) == (
        "close_call",
        0,
        {"commission_cents": 640_000},
    )
    assert [(d.run, d.to_be) for d in s3.dissent] == [
        (1, {"commission_cents": 800_000})
    ]
    assert cells.split(s3)
    assert shown["S1", "code"].agreement == "agree"
    assert shown["S3", "plan"].agreement == "agree"

    answered = OPEN.model_copy(update={"run": 1, "by": "answer"})
    after = {(c.scenario, c.system): c for c in _cells(two, [answered])}
    s3 = after["S3", "code"]
    assert (s3.agreement, s3.picked, s3.to_be) == (
        "differ",
        1,
        {"commission_cents": 800_000},
    )
    assert not cells.split(s3)  # someone chose: it is priced, pinned and passed

    single = Pick(system="code", run=0, verdict="single", by="single")
    alone = _cells(two, [single])
    assert {c.agreement for c in alone if c.system == "code"} == {"single"}


def test_one_protolab_round_covers_guesses_and_close_calls() -> None:
    def asked(detector: str):
        return [question(3, "rules.x", None, "asked", detector=detector)]

    assert guess.had_round(asked("guess_check"))
    assert guess.had_round(asked("close_call"))  # so no guess is asked after it
    assert not guess.had_round(asked("vague"))


def test_a_readings_label_reaches_the_api_and_other_options_have_none() -> None:
    found = close_call.draft("CR-1042", OPEN, frame(), matrix(), two_runs())
    assert found is not None
    shown = [question_view.option_out(o, None) for o in found.options]
    assert (shown[0].label, shown[0].text) == (
        "Run 1's reading",
        "Reading A of credits",
    )
    assert question_view.option_out({"id": "a", "text": "Gross"}, None).label is None


def test_a_readings_lines_keep_their_conditions() -> None:
    """CR-1055: three lines each read "The row is left out of the view." and
    one "No currency label is shown." beside a line that shows the label, because the
    option dropped each line's ``when``."""
    lines = [
        Line(text="The view shows the Local Currency label beside Change."),
        Line(text="The row is left out of the view.", when="When the period is open"),
        Line(text="The row is left out of the view.", when="When the period is past,"),
    ]
    run = two_runs()[0]
    logic = [
        rl.model_copy(update={"logic": rl.logic.model_copy(update={"after": lines})})
        for rl in run.logic
    ]
    runs = [run.model_copy(update={"logic": logic}), two_runs()[1]]
    found = close_call.draft("CR-1055", OPEN, frame(), matrix(), runs)
    assert found is not None
    first = cast("dict[str, str]", found.options[0])
    assert first["text"] == (
        "The view shows the Local Currency label beside Change. "
        "When the period is open: The row is left out of the view. "
        "When the period is past: The row is left out of the view."
    )
