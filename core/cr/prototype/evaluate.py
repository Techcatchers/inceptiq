"""The evaluator, both orders (ADR 0012 §12.6): call 1 shows Run 1 as ``a``, call 2
Run 2 as ``a``, in parallel, each validated with its one retry. Code reconciles them by
run, never by label (``scoring``): a section's score per run is the mean of its orders,
a pick that flips with the order counts as ``tie`` (logged ``evaluation.order_flip``),
and coverage is a ``duplicate`` only when both orders that came back agree. One order
alone stands, its flips not checked (``scoring.state`` reads ``one_order``). Neither:
no evaluation (``failed``), and code makes its own choice, so a material difference
is a close call (§12.7).

``evaluate`` scores every section of every system both runs passed; ``logic_only`` is
act 6's pair, the ``logic`` section alone (§12.9). Logs carry counts and section names
only, never a reason, a score's text or a figure.
"""

import asyncio
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Literal

from core.agents.protolab import agent, eval_input, scoring
from core.agents.protolab.eval_input import LOGIC_ONLY, Basis
from core.agents.protolab.eval_schemas import Evaluation, StoredEvaluation
from core.cr.prototype import derive
from core.cr.prototype.derive import Called
from core.db.cr_rows import RunResult
from core.logging import get_logger

log = get_logger("core.cr.prototype")


@dataclass(frozen=True)
class Evaluated:
    stored: StoredEvaluation
    """The ``simulation.evaluation`` column."""
    called: tuple[Called[Evaluation], ...]
    scores: dict[str, list[dict[str, float]]]
    """Each system's section means per run index (``scoring.means``); empty when
    neither order came back."""

    @property
    def ledger(self) -> list[tuple[str, datetime, RunResult]]:
        """``(alias, started, result)`` per order, for the ``agent_run`` rows."""
        return [(self.stored.alias, c.started, c.result) for c in self.called]


type Failed = Literal["schema_invalid", "provider_error"]


def _failed(called: tuple[Called[Evaluation], ...]) -> Failed | None:
    """Why neither order came back: ``provider_error`` only when both calls failed at
    the provider; any refused reply makes it ``schema_invalid``."""
    if any(c.output is not None for c in called):
        return None
    errors = all(c.result.outcome == "error" for c in called)
    return "provider_error" if errors else "schema_invalid"


async def evaluate(basis: Basis, trace: str) -> Evaluated:
    """Both orders on ``basis``; ``basis.systems`` must be non-empty."""
    spec = agent.EVALUATE
    called = tuple(
        await asyncio.gather(
            *(
                derive.evaluate(spec, eval_input.build(basis, order), trace)
                for order in (0, 1)
            )
        )
    )
    stored = StoredEvaluation(
        alias=spec.model,
        version=spec.version,
        orders=[c.output for c in called],
        failed=_failed(called),
    )
    for s in scoring.flips(stored):
        log.info("evaluation.order_flip", outcome="ok", attrs={"section": s.section})
    return Evaluated(stored, called, scoring.means(stored))


async def logic_only(basis: Basis, trace: str) -> Evaluated:
    """Act 6's pair (§12.9): both orders, the ``logic`` section of each system alone,
    on today alone (``scope="today"``: the to-be is the signed contract's, so no
    to-be output or read is sent), against the sources ``basis.inputs`` holds (the
    new commit's)."""
    return await evaluate(replace(basis, sections=LOGIC_ONLY, scope="today"), trace)
