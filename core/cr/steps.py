"""The Timeline's agent steps:
the CR's ``agent_run`` rows grouped into the steps that ran them, each with
its time and outcome for every viewer, and its models, calls and cost for admins. Code
adds every figure; no model states one. Costs are estimates at list prices.

A step groups only what the data links: a simulation's ``agent_run_ids``; an
exploration's ``agent_run_id`` (the Explorer) with the Linker's run of the same trace;
LOGIQ's read of the request with the Titler's run of the same trace; a re-derivation's
runs by their job's ``trace_id``. Any other run is a step of its own. Runs with no CR
(the Suggester, the Matcher) are the project's, not here.
"""

import uuid
from collections.abc import Iterable, Sequence
from datetime import datetime

from core.cr.step_schemas import CallOut, ModelStep, TimelineStep
from core.db.cr_rows import AgentRunRow, SimulationStep
from core.db.repos.crs import LINKER, TITLER

NOTE = "Estimated at list prices"
"""What the UI says beside every figure.
Note: one constant while every alias is priced at list price; read it per alias from
``config/models.yaml`` once a contract price is confirmed for any."""
FAILED = ("schema_invalid", "error")
"""A group's outcome is its worst run's, in this order."""
type Window = tuple[datetime, datetime]


def merged(windows: Iterable[Window]) -> list[Window]:
    """The windows' union, as disjoint windows in order."""
    out: list[Window] = []
    for start, end in sorted(windows):
        if out and start <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], end))
        else:
            out.append((start, end))
    return out


def seconds(windows: Iterable[Window]) -> float:
    """Wall time covered: overlapping windows count once."""
    return sum((end - start).total_seconds() for start, end in merged(windows))


def _outcome(runs: Sequence[AgentRunRow]) -> str | None:
    found = {r.outcome for r in runs}
    if None in found:
        return None
    return next((o for o in FAILED if o in found), "ok")


def _call(r: AgentRunRow) -> CallOut:
    return CallOut.model_validate(r.model_dump(include=set(CallOut.model_fields)))


def _busy(runs: Sequence[AgentRunRow]) -> float | None:
    if not all(r.timed and r.ended_at for r in runs):
        return None
    return seconds((r.started_at, r.ended_at) for r in runs if r.ended_at)


def _models(runs: Sequence[AgentRunRow]) -> list[ModelStep]:
    by: dict[str, list[AgentRunRow]] = {}
    for r in runs:
        by.setdefault(r.model, []).append(r)
    return [
        ModelStep(
            alias=alias,
            calls=len(rows),
            seconds=_busy(rows),
            refused=sum(r.refusals for r in rows),
            failed=sum(r.outcome in FAILED for r in rows),
            tokens_in=sum(r.tokens_in for r in rows),
            tokens_out=sum(r.tokens_out for r in rows),
            cost_microusd=sum(r.cost_microusd for r in rows),
            calls_detail=[_call(r) for r in rows],
        )
        for alias, rows in by.items()
    ]


def _step(
    runs: Sequence[AgentRunRow],
    label: str,
    *,
    admin: bool,
    sim: SimulationStep | None = None,
    anchor: AgentRunRow | None = None,
) -> TimelineStep:
    """One step: ``runs`` non-empty unless ``sim`` is given. Its outcome is the
    simulation's own, else its ``anchor``'s (the read, the Explorer) when it has one:
    a Titler or Linker that failed beside it stays a failed call for admins, never
    the step's."""
    runs = sorted(runs, key=lambda r: (r.started_at, r.id))
    ends = [r.ended_at for r in runs]
    judged = [anchor] if anchor else runs
    if sim is not None:
        at, ended, outcome = sim.started_at, sim.ended_at, sim.outcome
    else:
        at, outcome = runs[0].started_at, _outcome(judged)
        ended = None if None in ends else max(e for e in ends if e)
    failed = (r.error_kind for r in judged if r.outcome in FAILED and r.error_kind)
    kind = (sim.error_kind if sim else None) or next(failed, None)
    return TimelineStep(
        id=str(runs[0].id) if runs else sim.id if sim else "",
        at=at,
        agent=runs[0].agent.partition(".")[0] if runs else "PROTOLAB",
        label=label,
        ended_at=ended,
        seconds=(ended - at).total_seconds() if ended else None,
        timed=all(r.timed for r in runs),
        outcome=outcome,
        error_kind=None if outcome in ("ok", None) else kind,  # a recovered call: none
        refused=sum(r.refusals for r in runs),
        simulation_id=sim.id if sim else None,
        total_microusd=sum(r.cost_microusd for r in runs) if admin else None,
        models=_models(runs) if admin else None,
    )


def _nearest(run: AgentRunRow, anchors: Sequence[AgentRunRow]) -> AgentRunRow | None:
    """The anchor of ``run``'s trace that started closest to it: one trace can hold a
    read and an exploration when the request that queued them carried a traceparent."""
    mine = [a for a in anchors if run.trace_id and a.trace_id == run.trace_id]
    return min(
        mine,
        key=lambda a: abs((a.started_at - run.started_at).total_seconds()),
        default=None,
    )


def _alone(agent: str) -> str:
    if agent == TITLER:
        return "LOGIQ named the request"
    if agent == LINKER:  # its exploration's Explorer didn't run (a reused reading)
        return "LOGIQ read the code"
    if agent == "PROTOLAB":  # not a simulation's: a re-derivation (act 6)
        return "PROTOLAB re-derived"
    return f"{agent} ran"  # a run no step names yet: shown, never dropped


def group(
    runs: Sequence[AgentRunRow],
    simulated: Sequence[SimulationStep],
    explored: Sequence[uuid.UUID],
    *,
    admin: bool,
) -> list[TimelineStep]:
    """``runs`` oldest first; ``simulated`` the CR's simulations; ``explored`` each
    exploration's Explorer run ID. Newest first."""
    by_id = {r.id: r for r in runs}
    linked: set[uuid.UUID] = set()
    steps: list[TimelineStep] = []
    for sim in simulated:
        mine = [by_id[i] for i in sim.agent_run_ids if i in by_id and i not in linked]
        steps.append(_step(mine, "PROTOLAB simulated", admin=admin, sim=sim))
        linked.update(r.id for r in mine)
    code = [by_id[i] for i in dict.fromkeys(explored) if i in by_id and i not in linked]
    linked.update(r.id for r in code)
    reads = [r for r in runs if r.agent == "LOGIQ" and r.id not in linked]
    linked.update(r.id for r in reads)
    groups = {a.id: [a] for a in [*code, *reads]}
    rest: dict[object, list[AgentRunRow]] = {}
    for r in runs:
        if r.id in linked:
            continue
        anchor = _nearest(r, code if r.agent == LINKER else reads)
        if r.agent in (TITLER, LINKER) and anchor is not None:
            groups[anchor.id].append(r)
            continue
        # Note: a re-derivation's runs share its job's trace, but one Run checks
        # press that re-derives two systems shares it too, so they read as one step.
        # Upgrade: store the run IDs on ``Rederivation`` and link them here.
        many = r.agent == "PROTOLAB" and r.trace_id
        rest.setdefault((r.agent, r.trace_id) if many else r.id, []).append(r)
    steps += [
        _step(groups[a.id], "LOGIQ read the code", admin=admin, anchor=a) for a in code
    ]
    for n, a in enumerate(reads):
        label = "LOGIQ re-read the request" if n else "LOGIQ read the request"
        steps.append(_step(groups[a.id], label, admin=admin, anchor=a))
    steps += [_step(r, _alone(r[0].agent), admin=admin) for r in rest.values()]
    steps.sort(key=lambda s: s.at, reverse=True)
    return steps
