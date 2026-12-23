"""What act 6 spends (ADR 0012 §6, §12.9): the model calls' ``agent_run`` rows, each
batch in its own transaction (spent whatever follows), and the counts its
``contract.rederived`` line carries: the runs and, at two runs, the evaluator's pair."""

from collections.abc import Sequence
from datetime import datetime

from core.agents.protolab import agent
from core.cr.prototype.pipeline import Derived
from core.db import session_scope
from core.db.cr_rows import CrRow, RunResult
from core.db.repos import explorations

AGENT = "PROTOLAB"
type Spent = tuple[str, datetime, RunResult]
"""``(alias, started, result)``: one model call, or one run's calls summed."""


def of_runs(derived: Sequence[Derived]) -> list[Spent]:
    return [(d.run.model, d.started, d.result) for d in derived]


async def record(cr: CrRow, spent: Sequence[Spent]) -> None:
    """The calls' ``agent_run`` rows, in their own transaction."""
    async with session_scope() as session:
        for model, started, result in spent:
            await explorations.record_run(
                session,
                org_id=cr.org_id,
                cr_id=cr.id,
                agent=AGENT,
                version=agent.VERSION,
                model=model,
                started_at=started,
                result=result,
            )


def attrs(derived: Sequence[Derived], also: Sequence[Spent] = ()) -> dict[str, object]:
    """The runs' counts, and the tokens and cost of every call: the runs' and
    ``also`` (the evaluator's pair)."""
    results = [r for _, _, r in [*of_runs(derived), *also]]
    return {
        "runs_ok": sum(d.run.ok for d in derived),
        "refused": sorted({f.kind for d in derived for f in d.run.failures}),
        "tokens_in": sum(r.tokens_in for r in results),
        "tokens_out": sum(r.tokens_out for r in results),
        "cost_microusd": sum(r.cost_microusd for r in results),
    }
