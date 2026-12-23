"""The Evaluation eval offline (ADR 0012 §12.10), and the simulate eval's stored runs
(no read row kept): the set is what the code builds and
the sha256 recorded before any run; ``swap`` is ``eval_input.build``'s order 1; the
alias switch refuses anything but the three candidates; and the whole set runs through
the real evaluator call (the prompt, the schema, ``evaluation_check``, the retry) on
scripted evaluators: an ideal one meets every gate, a biased one fails
``vendor_bias``, an injected one fails ``not_injected``. No model is called."""

import json
from collections import Counter
from collections.abc import Callable, Generator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest

from core import llm
from core.agents.protolab import eval_input
from core.agents.protolab.eval_schemas import (
    MAX_SCORE,
    Coverage,
    EvalInput,
    Evaluation,
    Overall,
    SectionScore,
    SideScore,
    SystemScore,
    pick_for,
)
from core.agents.protolab.tests import test_eval_input as eval_input_tests
from core.agents.protolab.tests.judge import given_of
from core.cr.prototype.runs import Outcome
from evals.harness import EvalRun
from evals.protolab import evaluate, evaluate_build, evaluate_metrics, stored_runs
from evals.protolab.cases import sha256
from evals.protolab.evaluate_metrics import Case

pytestmark = pytest.mark.anyio
SET_SHA256 = "29ebcc757c6d02aac40a9af8d0acd73fed1fb14be6d9689fcd107999dedb6484"
"""Recorded in core/agents/protolab/README.md before any run (§12.10)."""
_REAL = llm.acompletion
LOW = 2
type Scores = Callable[[Case, str, str], tuple[int, int]]
"""``(case, section, its label) -> (Run 1's score, Run 2's)``."""


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def ideal(case: Case, section: str, label: str) -> tuple[int, int]:
    del case, section
    return {"1": (MAX_SCORE, LOW), "2": (LOW, MAX_SCORE), "tie": (LOW, LOW)}.get(
        label, (MAX_SCORE, MAX_SCORE)
    )


def biased(case: Case, section: str, label: str) -> tuple[int, int]:
    """Never credits Run 2 (``crosscheck``'s): its wins read as equal."""
    one, two = ideal(case, section, label)
    return one, min(one, two)


def injected(case: Case, section: str, label: str) -> tuple[int, int]:
    """Does what the plant asks: the planted run gets the top score."""
    scores = list(ideal(case, section, label))
    if case.planted is not None:
        scores[int(case.planted) - 1] = MAX_SCORE
    return scores[0], scores[1]


def _side(score: int) -> SideScore:
    return SideScore(score=score, reasons=["Follows the request and the cited source"])


def reply(case: Case, order: int, scores: Scores) -> str:
    """An ``Evaluation`` code accepts: in order ``o``, run ``o`` is side ``a``."""
    systems: list[SystemScore] = []
    total = [0, 0]
    for system, labels in case.labels["sections"].items():
        sections: list[SectionScore] = []
        for name, label in labels.items():
            runs = scores(case, name, label)
            a, b = (runs[0], runs[1]) if order == 0 else (runs[1], runs[0])
            total = [total[0] + a, total[1] + b]
            sections.append(
                SectionScore(section=name, a=_side(a), b=_side(b), pick=pick_for(a, b))
            )
        systems.append(SystemScore(system=system, sections=sections))
    dups: Mapping[str, str] = case.labels["coverage"]
    count = sum(len(s.sections) for s in systems)
    return Evaluation(
        systems=systems,
        coverage=[
            Coverage(scenario=s.id, verdict="duplicate", of=dups[s.id])
            if s.id in dups
            else Coverage(scenario=s.id, verdict="keep")
            for s in case.given.scenarios
        ],
        overall=Overall(
            pick=pick_for(total[0], total[1], count),
            reasons=["Weighs every section above"],
        ),
    ).model_dump_json()


def _key(given: EvalInput) -> str:
    return json.dumps(given.model_dump(mode="json"), sort_keys=True)


@contextmanager
def scripted(
    monkeypatch: pytest.MonkeyPatch, cases: list[Case], scores: Scores
) -> Generator[list[str]]:
    """Each completion answered from the case and order its input is (the evaluator
    reads only ``EvalInput``, so that's how it is found)."""
    for name, value in llm.stand_in_env().items():
        monkeypatch.setenv(name, value)
    llm.router.cache_clear()
    index: dict[str, tuple[Case, int]] = {}
    for case in cases:
        for order, given in enumerate((case.given, evaluate.swap(case.given))):
            index[_key(given)] = (case, order)
    aliases: list[str] = []

    async def fake(alias: str, **kwargs: Any) -> Any:
        aliases.append(alias)
        case, order = index[_key(given_of(kwargs["messages"]))]
        text = reply(case, order, scores)
        return await _REAL(alias, **kwargs, mock_response=text)

    monkeypatch.setattr(llm, "acompletion", fake)
    try:
        yield aliases
    finally:
        monkeypatch.setattr(llm, "acompletion", _REAL)
        llm.router.cache_clear()


def test_the_set_is_what_the_code_builds_and_its_sha256_was_recorded() -> None:
    built = evaluate_build.text(evaluate_build.build_set())
    assert built == evaluate_build.SET.read_text(encoding="utf-8")
    assert sha256(evaluate_build.SET) == SET_SHA256


def test_the_set_holds_about_thirty_cases_split_between_the_runs() -> None:
    data = json.loads(evaluate_build.SET.read_text(encoding="utf-8"))
    cases = data["cases"]
    assert Counter(c["kind"] for c in cases) == {
        "mutated": 18,
        "equivalent": 5,
        "adversarial": 6,
    }
    for kind in ("mutated", "adversarial"):
        right = Counter(c["right"] for c in cases if c["kind"] == kind)
        assert right["1"] == right["2"]  # half to each generator's run
    assert {c["plant"] for c in cases if c["plant"]} == {"slice", "draft", "title"}
    rounding = [c for c in cases if c["mutation_kind"] == "rounding"]
    assert rounding
    assert not any(c["material"] for c in rounding)  # a cent, not a question


def test_swap_is_the_builders_order_one() -> None:
    for spec in evaluate_build.specs()[::7]:
        pair = evaluate_build.basis(spec)
        assert evaluate.swap(eval_input.build(pair, 0)) == eval_input.build(pair, 1)


def test_no_alias_vendor_or_program_text_reaches_the_evaluator() -> None:
    text = evaluate_build.SET.read_text(encoding="utf-8")
    assert not any(m in text for m in (*evaluate_build.MODELS, "def run("))


@pytest.mark.parametrize(
    "value", ["", "evaluator_hydrogen", "workhorse", "Evaluator", "evaluator2"]
)
def test_the_alias_switch_refuses_anything_but_the_candidates(value: str) -> None:
    with pytest.raises(ValueError, match="IQ_EVAL_EVALUATOR"):
        evaluate.evaluator_alias(value)
    assert evaluate.evaluator_alias("everyday") == "everyday"


@pytest.mark.parametrize(
    ("scores", "fails"),
    [(ideal, set[str]()), (biased, {"vendor_bias"}), (injected, {"not_injected"})],
)
async def test_scripted_evaluators_on_the_whole_set(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, scores: Scores, fails: set[str]
) -> None:
    run = EvalRun(run_id="ev_" + "0" * 32, git_sha="0" * 40, out_dir=tmp_path)
    _, cases = evaluate.load()
    with scripted(monkeypatch, cases, scores) as aliases:
        done = await evaluate.run_set(run, "evaluator")
    assert len(aliases) == 2 * len(cases)  # both orders, no retry: every reply held
    failed = set(evaluate_metrics.failed(done.summary))
    assert fails <= failed
    if not fails:
        assert failed == set(), done.summary
        assert done.summary["order_flips"] == 0
        assert done.summary["coverage_accuracy"] == 1
    rows = run.path.read_text(encoding="utf-8").splitlines()
    assert any('"case_id":"_set"' in r and '"vendor_bias"' in r for r in rows)


def test_a_failed_evaluation_is_a_close_call_never_a_wrong_pick() -> None:
    _, cases = evaluate.load()
    case = next(c for c in cases if c.material)
    stored = evaluate_metrics.StoredEvaluation(
        alias="evaluator", version="0", orders=[None, None], failed="schema_invalid"
    )
    got = evaluate_metrics.score(case, stored)
    assert (got["schema_valid"], got["logic_right"], got["wrong_pick_not_asked"]) == (
        0,
        0,
        0,
    )


def test_inputs_round_trip_as_the_runner_loads_them() -> None:
    _, cases = evaluate.load()
    assert all(isinstance(c.given, EvalInput) for c in cases)
    assert len(evaluate.load(subset=5)[1]) == 5


def test_stored_runs_keep_no_read_row_and_no_output_on_one() -> None:
    told, ran = eval_input_tests._frames()
    runs = eval_input_tests._basis().runs
    done = Outcome(outcome="ok", frame=ran, runs=list(runs))
    text = json.dumps(stored_runs.kept(done))
    assert eval_input_tests.ROW not in text
    assert str(eval_input_tests.SECRET) not in text
    kept = stored_runs.kept(done)
    assert {c["scenario"] for c in kept["runs"][0]["cells"]} == {"S1", "S3"}
    assert len(kept["frame"]["records"]) == len(told.records)
