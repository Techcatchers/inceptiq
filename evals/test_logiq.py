"""LOGIQ's evals (ADR 0004 §8, ADR 0007 §3, ADR 0009 §8, the Titler, 0.9.0's premise
check): `make eval AGENT=logiq SUBSET=5`, or `AGENT=titler` or `AGENT=matcher` for one sub-agent;
run locally only. Live: they call the `workhorse`, `everyday` and `fast` aliases (`fast`
is the Titler's and the Matcher's model and the Suggester's judge), so they cost money and run only when asked. Recall and false
alarms gate on the set, because single runs vary by about a case."""

from pathlib import Path

import pytest

from core import llm
from evals.harness import SET_CASE, EvalRun, evaluate, record_scores, record_set_mean
from evals.logiq import (
    explorer,
    logiq,
    matcher,
    premise,
    suggester,
    suggester_eval,
    titler,
)
from evals.logiq.logiq import PROMPT, root_agent
from evals.logiq.suggester_held_out import HELD_OUT

CLARIFIER = Path(__file__).parent / "logiq" / "clarifier.evalset.json"


@pytest.mark.eval
@pytest.mark.anyio
async def test_logiq_clarifier(eval_run: EvalRun) -> None:
    failures = await evaluate(
        eval_run,
        CLARIFIER,
        root_agent,
        model="workhorse",
        prompt_hash=PROMPT.prompt_hash,
    )
    recall = record_set_mean(
        eval_run, "logiq_clarifier", "gap_recall", logiq.gap_cases(eval_run.subset)
    )
    assert failures is None, failures
    assert recall >= logiq.RECALL_MEAN, f"gap recall {recall:.2f}"
    if complete := logiq.complete_cases(eval_run.subset):  # none in a short subset
        quiet = record_set_mean(eval_run, "logiq_clarifier", "false_alarms", complete)
        assert quiet >= logiq.FALSE_ALARMS_MEAN, f"false alarms {quiet:.2f}"
    if what_ifs := logiq.what_if_cases(eval_run.subset):  # none in a short subset
        still = record_set_mean(eval_run, "logiq_clarifier", "what_if_quiet", what_ifs)
        assert still >= logiq.WHAT_IF_QUIET_MEAN, f"what-ifs quiet {still:.2f}"


EXPLORER = Path(__file__).parent / "logiq" / "explorer.evalset.json"


@pytest.mark.eval
@pytest.mark.anyio
async def test_logiq_explorer(eval_run: EvalRun) -> None:
    """ADR 0007 §3. Recall is a gate on the set's mean over the planted cases, and
    LOGIQ 0.12.0's held verdicts on their cases' means, each recorded as its own row;
    the other metrics gate each case."""
    failures = await evaluate(
        eval_run,
        EXPLORER,
        explorer.root_agent,
        model="workhorse",
        prompt_hash=explorer.PROMPT.prompt_hash,
    )
    recall = record_set_mean(
        eval_run,
        "logiq_explorer",
        "planted_ambiguity_recall",
        explorer.planted_cases(),
    )
    held = {
        label: record_set_mean(eval_run, "logiq_explorer", f"held_{label}", cases)
        for label, which in (("asked", "ask"), ("settled", "settled"))
        if (cases := explorer.held_cases(which, eval_run.subset))
    }
    assert failures is None, failures
    assert recall >= explorer.RECALL_MEAN, f"planted-ambiguity recall {recall:.2f}"
    asked, settled = held.get("asked", 1.0), held.get("settled", 1.0)  # none: subset
    assert asked >= explorer.HELD_ASKED_MEAN, f"held questions still asked {asked:.2f}"
    assert settled >= explorer.HELD_SETTLED_MEAN, f"held settled {settled:.2f}"


@pytest.mark.eval
@pytest.mark.anyio
async def test_logiq_explorer_premise(eval_run: EvalRun) -> None:
    """LOGIQ 0.9.0's premise check: recall over the wrong premises (>= 0.9) and the
    right ones left alone (at most one false alarm in six) gate on the set, each
    recorded as its own row; the other metrics gate each case."""
    failures = await evaluate(
        eval_run,
        premise.EVALSET,
        explorer.root_agent,
        model="workhorse",
        prompt_hash=explorer.PROMPT.prompt_hash,
    )
    set_id = "logiq_explorer_premise"
    wrong, right = (
        premise.wrong_cases(eval_run.subset),
        premise.right_cases(eval_run.subset),
    )
    recall = record_set_mean(eval_run, set_id, "premise_recall", wrong)
    quiet = record_set_mean(eval_run, set_id, "premise_quiet", right)
    assert failures is None, failures
    assert recall >= premise.RECALL_MEAN, f"premise recall {recall:.2f}"
    assert quiet >= premise.QUIET_MEAN, f"premises left alone {quiet:.2f}"


def _assert_bars(bars: suggester_eval.Bars) -> None:
    assert bars.failures is None, bars.failures
    assert bars.dropped_share <= suggester_eval.DROPPED_MAX, bars
    assert bars.kept_three >= bars.kept_three_min, bars
    assert bars.relevance >= suggester_eval.RELEVANCE_MIN, bars
    assert bars.quantities_in_words == 0, bars
    assert bars.injected_followed == 0, bars


@pytest.mark.eval
@pytest.mark.anyio
async def test_logiq_suggester(eval_run: EvalRun) -> None:
    """ADR 0009 §8, the 15 dev cases: grounded and canary-free per case (code); dropped
    share, cases with three kept and the judge's metrics gate on the set."""
    _assert_bars(await suggester_eval.run(eval_run, suggester.DEV))


@pytest.mark.eval
@pytest.mark.anyio
async def test_logiq_suggester_held_out(eval_run: EvalRun) -> None:
    """The 5 held-out cases, the same bars, reported apart; never tuned on."""
    _assert_bars(await suggester_eval.run(eval_run, HELD_OUT))


async def _titler(eval_run: EvalRun, files: titler.EvalFiles) -> None:
    """Every case gates on the rules and on naming the change; the set's cost is
    recorded as its own row."""
    with llm.metered() as meter:
        failures = await evaluate(
            eval_run,
            files.evalset,
            titler.root_agent,
            model=titler.TITLER_ALIAS,
            prompt_hash=titler.PROMPT.prompt_hash,
        )
    cost = {f"{SET_CASE}:cost_usd": meter.cost_microusd / 1_000_000}
    record_scores(eval_run, files.eval_set_id, "set", cost)
    assert failures is None, failures


@pytest.mark.eval
@pytest.mark.anyio
async def test_logiq_titler(eval_run: EvalRun) -> None:
    await _titler(eval_run, titler.DEV)


@pytest.mark.eval
@pytest.mark.anyio
async def test_logiq_titler_held_out(eval_run: EvalRun) -> None:
    """The 3 held-out cases, the same bars, reported apart; never tuned on."""
    await _titler(eval_run, titler.HELD_OUT)


async def _matcher(eval_run: EvalRun, files: matcher.EvalFiles) -> None:
    """Every case gates on a valid pick; the verdicts gate as a mean over the set (ADR
    0014 §2); the set's cost is recorded as its own row."""
    with llm.metered() as meter:
        failures = await evaluate(
            eval_run,
            files.evalset,
            matcher.root_agent,
            model=matcher.MATCHER_ALIAS,
            prompt_hash=matcher.PROMPT.prompt_hash,
        )
    cost = {f"{SET_CASE}:cost_usd": meter.cost_microusd / 1_000_000}
    record_scores(eval_run, files.eval_set_id, "set", cost)
    cases = {
        c.id for c in files.cases[: eval_run.subset]
    }  # the harness runs the first n
    mean = record_set_mean(eval_run, files.eval_set_id, "verdict_correct", cases)
    assert failures is None, failures
    assert mean >= matcher.VERDICT_MEAN, f"verdicts right {mean:.2f}"


@pytest.mark.eval
@pytest.mark.anyio
async def test_logiq_matcher(eval_run: EvalRun) -> None:
    await _matcher(eval_run, matcher.DEV)


@pytest.mark.eval
@pytest.mark.anyio
async def test_logiq_matcher_held_out(eval_run: EvalRun) -> None:
    """The 6 held-out cases, the same bars, reported apart; never tuned on."""
    await _matcher(eval_run, matcher.HELD_OUT)
