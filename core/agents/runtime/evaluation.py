"""ADK evaluation behind the runtime facade (PRD 08 §3): runs an eval set through ADK's
``AgentEvaluator`` and returns plain scores, so ``evals/`` never imports ``google.adk``.
"""

import asyncio
from collections.abc import AsyncGenerator, Callable
from dataclasses import dataclass
from pathlib import Path
from statistics import fmean
from typing import override

from google.adk.agents import BaseAgent
from google.adk.agents.invocation_context import InvocationContext
from google.adk.evaluation.agent_evaluator import AgentEvaluator
from google.adk.evaluation.eval_case import ConversationScenario, Invocation
from google.adk.evaluation.eval_config import EvalConfig
from google.adk.evaluation.eval_metrics import EvalMetric
from google.adk.evaluation.eval_result import EvalCaseResult, EvalSetResult
from google.adk.evaluation.eval_set import EvalSet
from google.adk.evaluation.eval_set_results_manager import EvalSetResultsManager
from google.adk.evaluation.evaluator import (
    EvalStatus,
    EvaluationResult,
    PerInvocationResult,
)
from google.adk.evaluation.simulation.llm_backed_user_simulator import (
    LlmBackedUserSimulatorConfig,
)
from google.adk.events import Event
from google.genai import types

from core import llm
from core.agents.runtime import register_model_aliases

Agent = BaseAgent
type AdkMetric = Callable[
    [
        EvalMetric,
        list[Invocation],
        list[Invocation] | None,
        ConversationScenario | None,
    ],
    EvaluationResult,
]


@dataclass(frozen=True)
class CaseScore:
    case_id: str
    metric: str
    score: float | None


@dataclass(frozen=True)
class EvalOutcome:
    eval_set_id: str
    scores: list[CaseScore]
    failures: str | None  # ADK's failure report; None when every case passed


class _FixedReply(BaseAgent):
    reply: str

    @override
    async def _run_async_impl(self, ctx: InvocationContext) -> AsyncGenerator[Event]:
        text = types.Part(text=self.reply)
        yield Event(
            author=self.name,
            invocation_id=ctx.invocation_id,
            content=types.Content(role="model", parts=[text]),
        )


def fixed_reply_agent(name: str, reply: str) -> Agent:
    """A model-free agent that always answers ``reply``: for smoke runs that check the eval
    wiring, never behaviour."""
    return _FixedReply(name=name, reply=reply)


def _reply_text(invocation: Invocation) -> str:
    content = invocation.final_response
    parts = (content.parts if content else None) or []
    return "".join(part.text or "" for part in parts)


def _status(score: float | None, threshold: float) -> EvalStatus:
    if score is None:
        return EvalStatus.NOT_EVALUATED
    return EvalStatus.PASSED if score >= threshold else EvalStatus.FAILED


def metric(scorer: Callable[[str], float]) -> AdkMetric:
    """Wrap a plain scorer (one agent reply in, a score from 0 to 1 out) as the function an
    eval config's ``custom_metrics`` entry names. A case passes when its mean meets the
    threshold set in ``criteria``."""

    def evaluate(
        eval_metric: EvalMetric,
        actual_invocations: list[Invocation],
        _expected: list[Invocation] | None,
        _scenario: ConversationScenario | None,
    ) -> EvaluationResult:
        if eval_metric.criterion is None:
            raise ValueError(f"{eval_metric.metric_name} needs a threshold in criteria")
        threshold = eval_metric.criterion.threshold
        scores = [scorer(_reply_text(invocation)) for invocation in actual_invocations]
        per_invocation = [
            PerInvocationResult(
                actual_invocation=invocation,
                score=score,
                eval_status=_status(score, threshold),
            )
            for invocation, score in zip(actual_invocations, scores, strict=True)
        ]
        overall = fmean(scores) if scores else None
        return EvaluationResult(
            overall_score=overall,
            overall_eval_status=_status(overall, threshold),
            per_invocation_results=per_invocation,
        )

    return evaluate


def metric_against(scorer: Callable[[str, str], float]) -> AdkMetric:
    """Like ``metric``, for static cases: the scorer gets the agent's reply and the
    case's expected ``final_response`` text, which describes what a good reply holds."""

    def evaluate(
        eval_metric: EvalMetric,
        actual_invocations: list[Invocation],
        expected: list[Invocation] | None,
        _scenario: ConversationScenario | None,
    ) -> EvaluationResult:
        if eval_metric.criterion is None:
            raise ValueError(f"{eval_metric.metric_name} needs a threshold in criteria")
        threshold = eval_metric.criterion.threshold
        wanted = [_reply_text(invocation) for invocation in expected or []]
        scores = [
            scorer(_reply_text(invocation), want)
            for invocation, want in zip(actual_invocations, wanted, strict=False)
        ]
        overall = fmean(scores) if scores else None
        return EvaluationResult(
            overall_score=overall,
            overall_eval_status=_status(overall, threshold),
            per_invocation_results=[
                PerInvocationResult(
                    actual_invocation=invocation,
                    score=score,
                    eval_status=_status(score, threshold),
                )
                for invocation, score in zip(actual_invocations, scores, strict=False)
            ],
        )

    return evaluate


def _pin_simulator(config: EvalConfig, alias: str) -> EvalConfig:
    """Run the user simulator on ``alias``. A config naming another model is an error, not
    something to override quietly."""
    simulator = config.user_simulator_config or LlmBackedUserSimulatorConfig()
    if not isinstance(simulator, LlmBackedUserSimulatorConfig) or (
        "model" in simulator.model_fields_set and simulator.model != alias
    ):
        raise ValueError(
            f"the user simulator runs on the {alias!r} alias; drop its model"
        )
    pinned = simulator.model_copy(update={"model": alias})
    return config.model_copy(update={"user_simulator_config": pinned})


class _Capture(EvalSetResultsManager):
    """Keeps ADK's case results in memory for the caller; nothing is persisted by ADK."""

    def __init__(self) -> None:
        self.cases: list[EvalCaseResult] = []

    @override
    def save_eval_set_result(
        self, app_name: str, eval_set_id: str, eval_case_results: list[EvalCaseResult]
    ) -> None:
        self.cases.extend(eval_case_results)

    @override
    def get_eval_set_result(
        self, app_name: str, eval_set_result_id: str
    ) -> EvalSetResult:
        raise NotImplementedError  # Note: never read back; the caller's rows are the record

    @override
    def list_eval_set_results(self, app_name: str) -> list[str]:
        return []


def _load(
    eval_set_file: Path, subset: int | None, simulator_alias: str
) -> tuple[EvalSet, EvalConfig]:
    eval_set = EvalSet.model_validate_json(eval_set_file.read_bytes())
    if subset is not None:
        eval_set.eval_cases = eval_set.eval_cases[:subset]
    own = eval_set_file.with_name(
        eval_set_file.name.replace(".evalset.json", ".test_config.json")
    )  # two sets in one folder each keep their own criteria
    config_file = own if own.is_file() else eval_set_file.parent / "test_config.json"
    config = EvalConfig.model_validate_json(config_file.read_bytes())
    return eval_set, _pin_simulator(config, simulator_alias)


async def run_eval_set(
    agent: Agent,
    eval_set_file: Path,
    *,
    simulator_alias: str,
    subset: int | None = None,
) -> EvalOutcome:
    """Run ``eval_set_file`` (ADK's ``.evalset.json``, with ``<name>.test_config.json``
    or else ``test_config.json`` beside it)
    once against ``agent``, keeping only the first ``subset`` cases when given."""
    register_model_aliases()
    eval_set, config = await asyncio.to_thread(
        _load, eval_set_file, subset, simulator_alias
    )
    capture = _Capture()
    try:
        await AgentEvaluator.evaluate_eval_set(
            agent_module=agent,
            eval_set=eval_set,
            eval_config=config,
            num_runs=1,  # Note: one run; E13's repeat runs pass their own count
            app_name=eval_set.eval_set_id,
            eval_set_results_manager=capture,
        )
    except AssertionError as failed:  # ADK reports failing cases with an assert
        failures: str | None = str(failed)
    else:
        failures = None
    finally:
        await llm.flush()  # the caller's event loop may close right after this
    scores = [
        CaseScore(case_id=case.eval_id, metric=result.metric_name, score=result.score)
        for case in capture.cases
        for result in case.overall_eval_metric_results
    ]
    return EvalOutcome(
        eval_set_id=eval_set.eval_set_id, scores=scores, failures=failures
    )
