"""PACTIQ's contract, assembled by code from the ledger and the pinned simulation (ADR
0012 §4, §9): the decisions captured, each scenario's expected outputs (the cells'
shown to-be, what Simulate showed) or why it's left out, the drafts and systems touched
(``contract_drafts``) and one risk assessment with the contract's systems touched; the
signers are frozen on the version by ``approval`` at the same score (``signoff``). The
baselines the pinned simulation inherited, on the systems this contract changes, are
its ``inherits`` (ADR 0015 §5): their cases are among its outcomes already. Pure:
no I/O and no model. Every figure is a run figure, and every number in the text code
renders is checked (rule 3).
"""

from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass

from core.agents.protolab import cells, pick
from core.agents.protolab.figures import (
    Sources,
    allowed_figures,
    displayed,
    figures_problems,
    stated,
)
from core.agents.protolab.schemas import FromDecision, Outputs
from core.cr import coverage
from core.cr.bundle import CODE_KEY, Bundle, current, evidence, label
from core.cr.conformance import Pinned, pinned
from core.cr.contract_drafts import (
    assertion_problems,
    drafts,
    pins,
    same_outputs,
    systems,
)
from core.cr.contract_schemas import (
    Behaviour,
    ContractDraft,
    DecisionCapture,
    ExcludedScenario,
    Outcome,
    OutputUnit,
    TouchedSystem,
    Untouched,
)
from core.cr.question_states import IN_FORCE
from core.db.cr_rows import NewContract, SimulationRow
from core.risk.rubric import Assessment, assess

MODEL_DRAFTS = frozenset({"code", "planning_formula"})
"""Draft kinds the model writes, check 6's to read; code renders the others."""


@dataclass(frozen=True)
class Built:
    """A contract version to store and the risk it was scored at, or the problems."""

    new: NewContract | None
    risk: Assessment | None
    problems: list[str]


def capture(
    bundle: Bundle,
    scenarios: Sequence[tuple[str, Sequence[str]]],
    binds: dict[str, str],
) -> list[DecisionCapture]:
    """Every decision in force (code facts aside), with the answers it rests on and
    the scenarios that exercise it. ``scenarios`` are ``(id, exercises)``; ``binds``
    maps a param name to the decision label it is bound to."""
    out: list[DecisionCapture] = []
    for q in bundle.questions:
        d = bundle.decisions.get(q.decision_id or "")
        if d is None or d.status not in IN_FORCE or q.key.startswith(CODE_KEY):
            continue
        mark = label(q)
        reused = d.cr_id if d.cr_id != bundle.cr.id else None
        answers = current(bundle.answers.get(q.id, ())).values()
        out.append(
            DecisionCapture(
                id=d.id,
                label=mark,
                key=q.key,
                question=q.text,
                value=d.value,
                decided_by=d.decided_by,
                decided_at=d.decided_at,
                status=d.status,
                reused_from=reused,
                sources=[] if reused else [str(a.id) for a in answers],
                exercised_by=[
                    sid
                    for sid, claims in scenarios
                    if any(binds.get(c, c) == mark for c in claims)
                ],
            )
        )
    return out


def contract_risk(bundle: Bundle, touched: int) -> Assessment:
    """The CR's evidence scored with systems touched = the contract's (03 §2.3)."""
    found = evidence(bundle)
    code = found.code.model_copy(update={"systems": touched})
    return assess(found.model_copy(update={"code": code}))


def _close_call(named: str, calls: Sequence[str], again: Collection[str]) -> str:
    if all(x in again for x in calls):
        return (
            f"Close call on {named}: answered, but the re-run read it differently again"
        )
    return (
        f"Close call: the two runs read {named} differently, and nobody decided which "
        "is right"
    )


def _judge(p: Pinned, scenario: str, again: Collection[str]) -> Outputs | str:
    """A scenario's expected outputs, the cells' shown to-be, or why it has none."""
    labels = {s.id: s.label for s in p.matrix.systems}
    mine = [c for c in p.matrix.cells if c.scenario == scenario]
    if not mine:
        return "No system ran it"
    calls = [c.system for c in mine if c.agreement == cells.CLOSE_CALL]
    if calls:  # §12.8: still a close call after the CR's one round, never blocking
        return _close_call(", ".join(labels.get(x, x) for x in calls), calls, again)
    apart = [labels.get(c.system, c.system) for c in mine if cells.split(c)]
    if apart:
        return f"The runs disagree on {', '.join(apart)}"
    missing = [labels.get(c.system, c.system) for c in mine if c.to_be is None]
    if missing:
        return f"No run has a result on {', '.join(missing)}"
    shown = [c.to_be for c in mine if c.to_be is not None]
    if any(not same_outputs(shown[0], o) for o in shown[1:]):
        return "The systems' results after the change differ"
    return dict(shown[0])


def outcomes(
    p: Pinned, again: Collection[str] = ()
) -> tuple[list[Outcome], list[ExcludedScenario]]:
    """Each scenario's expected outputs, or why it's left out; ``again``, the systems
    whose answered close call a re-run didn't reproduce (``Pick.read_again``)."""
    kept: list[Outcome] = []
    left: list[ExcludedScenario] = []
    for s in p.frame.scenarios:
        found = _judge(p, s.id, again)
        if isinstance(found, str):
            left.append(ExcludedScenario(scenario=s.id, reason=found))
        else:
            kept.append(Outcome(scenario=s.id, outputs=found))
    return kept, left


def _allowed(
    p: Pinned, bundle: Bundle, decisions: Sequence[DecisionCapture]
) -> set[str]:
    """What rendered text may state: check 8's set (params, the request, decisions),
    plus run figures and the inputs, names and sent sources the text quotes."""
    sources = Sources(
        request=bundle.cr.text,
        decisions={d.label: f"{d.question}: {d.value}" for d in decisions},
    )
    allowed = allowed_figures(p.frame, sources)
    values = [
        v for r in p.runs for c in r.cells for o in (c.as_is, c.to_be)
        for v in (o.outputs or {}).values()
    ] + [v for r in p.records.values() for v in r.values.values()]  # fmt: skip
    allowed |= {f for v in values if (f := displayed(v)) is not None}
    quoted = [r.id for r in p.records.values()]
    quoted += [f.name for f in p.frame.record_schema.fields]
    quoted += [o.name for o in p.frame.outputs]
    quoted += [
        t for s in p.matrix.systems for x in s.sources for t in (x.ref, x.path, x.text)
    ]
    for text in quoted:
        allowed |= stated(text)
    return allowed


def _texts(
    behaviour: Behaviour,
    found: Sequence[ContractDraft],
    touched: Sequence[TouchedSystem],
) -> Iterable[tuple[str, str]]:
    yield "the statement", behaviour.statement
    for d in found:
        # a model's patch or formula passed check 6 on its own grammar; read as prose,
        # a hunk header's line numbers (@@ -80,5 +80,9 @@) are figures (CR-1081)
        if d.kind not in MODEL_DRAFTS:
            yield f"{d.system}'s {d.kind} changes", d.changes
        yield f"{d.system}'s {d.kind} target", d.target
        yield f"{d.system}'s {d.kind} why", d.why
        yield from ((f"{d.system} {a.scenario}", a.text) for a in d.assertions)
    for s in touched:
        yield from ((f"{s.id} {a.scenario}", a.text) for a in s.assertions)


def _problems(
    p: Pinned,
    found: Sequence[ContractDraft],
    touched: Sequence[TouchedSystem],
    texts: Iterable[tuple[str, str]],
    allowed: set[str],
) -> list[str]:
    problems = [q for d in found for q in assertion_problems(d.assertions, d.system, p)]
    problems += [q for s in touched for q in assertion_problems(s.assertions, s.id, p)]
    return problems + [q for w, t in texts for q in figures_problems(w, t, allowed)]


def assemble(
    simulation: SimulationRow, bundle: Bundle, untouched: Sequence[Untouched]
) -> Built:
    """The contract version to store and its risk, or the problems that refuse it.
    The systems come first: the risk counts them."""
    p = pinned(simulation)
    if isinstance(p, str):
        return Built(None, None, [p])
    again = {x.system for x in pick.stored(simulation) if x.read_again}
    kept, left = outcomes(p, again)
    found = drafts(p, kept)
    touched = systems(p, found, kept)
    binds = {
        param.name: param.source.decision
        for param in p.frame.params
        if isinstance(param.source, FromDecision)
    }
    claims = [(s.id, s.exercises) for s in p.frame.scenarios]
    decisions = capture(bundle, claims, binds)
    behaviour = Behaviour(
        statement=p.frame.statement,
        outcomes=kept,
        excluded=left,
        outputs=[
            OutputUnit(name=o.name, unit=o.unit, currency=o.currency)
            for o in p.frame.outputs
        ],
    )
    allowed = _allowed(p, bundle, decisions)
    problems = _problems(p, found, touched, _texts(behaviour, found, touched), allowed)
    if problems:
        return Built(None, None, problems)
    risk = contract_risk(bundle, len(touched))
    changes = {s.id for s in touched if "change_target" in s.roles}
    inherits = [b for b in coverage.stored(simulation.baselines) if b.system in changes]
    new = NewContract(
        fingerprint=simulation.fingerprint,
        simulation_id=simulation.id,
        code_hash=p.code_hash(),
        behaviour=behaviour.model_dump(mode="json"),
        params=[x.model_dump(mode="json") for x in p.frame.params],
        decisions=[d.model_dump(mode="json") for d in decisions],
        drafts=[d.model_dump(mode="json") for d in found],
        proposed=[x.model_dump(mode="json") for x in pins(p)],
        systems=[s.model_dump(mode="json") for s in touched],
        untouched=[u.model_dump(mode="json") for u in untouched],
        inherits=[b.model_dump(mode="json") for b in inherits],
    )
    return Built(new, risk, [])
