"""The close call's pure edges (ADR 0012 §12.8, §12.7): an answer re-applied after a full
re-run by the run that reproduces the chosen figures (``close_call.reread``), the
reading priced on the first to-be that differs (as-is only when none does), and an
``agree`` a kept record splits taking §12.7's verdict (``reuse.reverdict``)."""

from core.agents.protolab.pick import Pick
from core.agents.protolab.schemas import Execution, Run
from core.cr import pricing
from core.cr.prototype import close_call, reuse
from core.cr.tests.simulation_factory import frame
from core.cr.tests.test_close_call_units import (
    AGREE,
    CODE_HASHES,
    OPEN,
    two_run_row,
    two_runs,
)

NEW_HASH = "e" * 64


def _recoded(run: Run, code_hash: str = NEW_HASH) -> Run:
    """The same figures from code with another hash: a full re-run's run."""
    logic = [rl.model_copy(update={"code_hash": code_hash}) for rl in run.logic]
    return run.model_copy(update={"logic": logic})


def test_a_full_reruns_run_with_the_chosen_figures_takes_the_answer() -> None:
    asked = two_run_row(OPEN, AGREE)  # Run 2 (800,000 on S3) is the reading chosen
    one, two = two_runs()
    swapped = [_recoded(two), _recoded(one, "d" * 64)]  # the new Run 1 reads as Run 2
    assert close_call.reread(asked, CODE_HASHES[1], "code", frame(), swapped) == 0


def test_no_run_or_both_reproducing_the_reading_is_no_answer() -> None:
    asked = two_run_row(OPEN, AGREE)
    one, _ = two_runs()
    both = [_recoded(one), _recoded(one, "d" * 64)]  # neither reads as Run 2
    assert close_call.reread(asked, CODE_HASHES[1], "code", frame(), both) is None
    twins = [_recoded(one), _recoded(one, "d" * 64)]  # both read as Run 1
    assert close_call.reread(asked, CODE_HASHES[0], "code", frame(), twins) is None


def test_with_no_case_left_to_compare_the_answer_isnt_reapplied() -> None:
    asked = two_run_row(OPEN, AGREE)
    _, two = two_runs()
    other = frame()
    records = [
        r | {"credits_cents": 1} if r["id"] == "DL-4519" else r for r in other.records
    ]
    moved = other.model_copy(update={"records": records})  # S3's deal isn't the same
    runs = [_recoded(two), _recoded(two, "d" * 64)]
    assert close_call.reread(asked, CODE_HASHES[1], "code", moved, runs) is None


def _as_is(run: Run, scenario: str, cents: int) -> Run:
    cells = [
        c.model_copy(update={"as_is": Execution(outputs={"commission_cents": cents})})
        if (c.scenario, c.system) == (scenario, "code")
        else c
        for c in run.cells
    ]
    return run.model_copy(update={"cells": cells})


def test_a_reading_is_priced_on_the_first_to_be_that_differs() -> None:
    one, two = two_runs()
    row = two_run_row(OPEN, AGREE).model_copy(
        update={  # S1's as-is differs first, but S3's to-be does too
            "runs": [r.model_dump(mode="json") for r in (one, _as_is(two, "S1", 1))]
        }
    )
    priced = pricing.readings(row, "code")
    assert priced is not None
    assert (priced["1"].figure, priced["2"].figure) == (640_000, 800_000)  # S3's to-be


def test_with_no_to_be_differing_the_as_is_is_priced() -> None:
    one, _ = two_runs()
    row = two_run_row(OPEN, AGREE).model_copy(
        update={
            "runs": [r.model_dump(mode="json") for r in (one, _as_is(one, "S1", 1))]
        }
    )
    priced = pricing.readings(row, "code")
    assert priced is not None
    assert (priced["1"].figure, priced["2"].figure) == (1_350_000, 1)  # S1's as-is


def test_an_agree_a_keep_splits_takes_the_verdict_of_section_12_7() -> None:
    two, specs = two_runs(), frame().outputs
    agreed = Pick(system="code", run=1, verdict="agree", by="code")  # no evaluation
    (call,) = reuse.reverdict([agreed], two, specs)
    assert (call.verdict, call.run, call.by) == ("close_call", 1, "code")
    assert close_call.to_ask(call)  # so the round can still ask it

    near = agreed.model_copy(update={"by": "evaluator", "substance": [10, 9]})
    assert reuse.reverdict([near], two, specs)[0].verdict == "close_call"
    far = agreed.model_copy(update={"by": "evaluator", "substance": [6, 11]})
    (clear,) = reuse.reverdict([far], two, specs)
    assert (clear.verdict, clear.run) == ("clear", 1)
    assert reuse.reverdict([AGREE], two, specs) == [AGREE]  # the plan still agrees
