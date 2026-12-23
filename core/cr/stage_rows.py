"""The stage's middle rows: the
questions (and those held back, 19 Nov), PROTOLAB's simulation and the owner's approval
(again, when no contract was built from it). Pure; ``core.cr.stage``
runs the rows in order."""

from core.agents.protolab import agent as protolab
from core.agents.protolab.schemas import Frame
from core.cr import pricing, sim_phase, simulate, stage_words
from core.cr.asked_of import mine, waiting_open
from core.cr.bundle import Bundle
from core.cr.contract import SIGNING
from core.cr.involved import involved, signing_departments
from core.cr.kept import KEPT_EVENT, REMOVED_EVENT
from core.cr.prototype.store import SIMULATES
from core.cr.question_states import DONE, SETTLED, WAITING
from core.cr.schemas import CrStage, StageAction, WaitsOn
from core.cr.snapshot import link, snapshot, systems
from core.cr.stage_base import (
    Ctx,
    button,
    is_involved,
    make,
    on_departments,
    on_owner,
    on_people,
)
from core.cr.stage_contract import stated_first
from core.cr.stage_words import PROTOLAB_WHY, and_list, count, name_of, why
from core.cr.tab_schemas import SimulatedBehaviourOut
from core.db.cr_rows import QuestionRow, SimulationRow
from core.risk.routing import PER_PERSON

RUNS = 2 if protolab.TWO_RUNS else len(protolab.LOGIC_MODELS)
"""How many runs PROTOLAB makes in the sandbox, for "2 runs in the sandbox" (k = 3's 3 with the switch off)."""
RERUNS = frozenset({KEPT_EVENT, REMOVED_EVENT, "contract_superseded"})
"""What makes PROTOLAB run again at a new fingerprint (row 10's "running again")."""
PROGRESS = RERUNS | {"behaviour_approved", "explored", "contract_built"}


def _who(ctx: Ctx, q: QuestionRow) -> list[str]:
    """Whose answer ``q`` waits on: its department, else the people asked."""
    named = ctx.bundle.departments.get(q.department_id) if q.department_id else None
    if named is not None:
        return [named.name]
    return [name_of(ctx.bundle, p, ctx.caller) for p in q.routed_to]


def _on(ctx: Ctx, asked: list[QuestionRow]) -> list[WaitsOn]:
    """``_who``'s departments and people, by ID."""
    b = ctx.bundle
    named = [q.department_id for q in asked if q.department_id in b.departments]
    rest = [
        p for q in asked if q.department_id not in b.departments for p in q.routed_to
    ]
    return on_departments(b, named) + on_people(ctx, rest)


def _asked(ctx: Ctx, asked: list[QuestionRow]) -> CrStage:
    """Row 8: the caller's own questions."""
    b, first = ctx.bundle, asked[0]
    named = b.departments.get(first.department_id) if first.department_id else None
    n = count(len(asked), "question")
    label = f"LOGIQ has {n} for you"
    if not ctx.owner and named is not None:
        label = f"LOGIQ asks {named.name} {n}"
    parts: list[str] = []
    me = b.people.get(ctx.caller)
    others = [q for q in waiting_open(b) if q not in asked]
    if ctx.owner and others:
        names = list(dict.fromkeys(w for q in others for w in _who(ctx, q)))
        verb = "is" if len(others) == 1 else "are"
        parts.append(f"{len(others)} more {verb} with {and_list(names)}")
    elif named is not None and me is not None and named.id in me.signs_off:
        parts.append(f"You sign off for {named.name}")
    times = [q.asked_at for q in asked if q.asked_at]
    return make(
        "understand",
        "action",
        label,
        detail=" · ".join(parts) or None,
        since=min(times) if times else None,
        lead="asked",
        agent="LOGIQ",
        action=button(
            f"Answer {n}", tab="foryou", at=f"question:{first.id}", primary=True
        ),
    )


def _waiting(ctx: Ctx) -> CrStage:
    """Row 9: a blocking question waits on someone else."""
    b = ctx.bundle
    waiting = waiting_open(b)
    names = list(dict.fromkeys(w for q in waiting for w in _who(ctx, q)))
    answered = sum(q.status in SETTLED for q in b.questions)
    parts = [f"{answered} of {len(b.questions)} answered"]
    if ctx.owner:
        parts.append("you can answer it yourself")
    people = list(dict.fromkeys(p for q in waiting for p in q.routed_to))
    since, lead = None, None
    if len(people) == 1:
        lead = f"{name_of(b, people[0], ctx.caller)} was asked"
        since = next((q.asked_at for q in waiting if q.asked_at), None)
    see = None
    if ctx.owner and waiting:
        see = button("See the question", tab="foryou", at=f"question:{waiting[0].id}")
    edit = button("Edit request", "edit") if ctx.run.can_edit else None  # 9b's rule
    return make(
        "understand",
        "waiting",
        f"Waiting on answers from {and_list(names) or 'someone'}",
        detail=" · ".join(parts),
        since=since,
        lead=lead,
        waits=_on(ctx, waiting),
        action=see or edit,
        secondary=edit if see else None,
    )


def questions(ctx: Ctx) -> CrStage | None:
    """Rows 8 and 9: while a blocking question is open."""
    b = ctx.bundle
    if not any(q.blocking and q.status in WAITING for q in b.questions):
        return None
    asked = [q for q in mine(b, ctx.caller) if q.status in WAITING]
    return _asked(ctx, asked) if asked else _waiting(ctx)


def held(ctx: Ctx) -> CrStage | None:
    """Row 9a: a blocking question held in ``routed`` while none waits: nobody in the
    project signs off for its department, or the per-person cap holds it.
    ``loop.reroute`` asks it once someone signs off or its people have room."""
    b = ctx.bundle
    kept = [q for q in b.questions if q.blocking and q.status == "routed"]
    if not kept or b.cr.status in DONE:
        return None
    nobody = [q for q in kept if not q.routed_to]
    if nobody:
        names = list(dict.fromkeys(w for q in nobody for w in _who(ctx, q)))
        waits = "waits" if len(nobody) == 1 else "wait"
        see = button("See what's waiting", tab="foryou") if ctx.owner else None
        return make(
            "understand",
            "waiting",
            f"Nobody signs off for {and_list(names) or 'its department'} yet",
            detail=f"{count(len(nobody), 'question')} {waits} until someone does",
            action=see,
            waits=_on(ctx, nobody),
        )
    people = dict.fromkeys(p for q in kept for p in q.routed_to)
    names = [name_of(b, p, ctx.caller) for p in people]
    has = "have" if len(names) > 1 or names == ["you"] else "has"
    return make(
        "understand",
        "waiting",
        f"Questions are queued until {and_list(names)} {has} room",
        detail=f"At most {PER_PERSON} are open per person at a time",
        waits=on_people(ctx, people),
    )


def _rerun_cause(b: Bundle) -> str | None:
    """Why PROTOLAB runs again, when the newest progress on the CR is a keep, a remove
    or a superseded contract."""
    latest = next((e for e in reversed(b.events) if e.type in PROGRESS), None)
    if latest is None or latest.type not in RERUNS:
        return None
    if latest.type == "contract_superseded":
        return f"contract v{latest.data.get('version')} was replaced"
    if latest.type == REMOVED_EVENT:
        return "a kept record was removed"
    kept = next((e for e in b.examples if e.id == latest.data.get("example_id")), None)
    return f"“{kept.title}” was added" if kept else "a record was added"


def _scenarios(b: Bundle) -> str:
    """ "on 4 scenarios of DL-4471", from the last ``ok`` run at this fingerprint (Run
    again); empty before one: a running row has no frame until it finishes."""
    if b.simulation is None or b.simulation.frame is None:
        return ""
    frame = Frame.model_validate(b.simulation.frame)
    hero = pricing.hero(frame)
    record = next((s.record_id for s in frame.scenarios if s.id == hero), None)
    tail = f" of {record}" if record else ""
    return f", on {count(len(frame.scenarios), 'scenario')}{tail}"


def _simulating(ctx: Ctx, sim: SimulationRow | None) -> CrStage:
    """Row 10; while the evaluator scores, its words (§12.15 j), timed from the run's
    start, with no button."""
    cause = _rerun_cause(ctx.bundle)
    if sim is not None and sim_phase.phase(sim) == "evaluating":
        again = [f"Running again: {cause}"] if cause else []
        return make(
            "simulate",
            "running",
            stage_words.EVALUATING,
            detail=" · ".join([*again, stage_words.evaluating(sim)]),
            since=sim.started_at,
            agent="PROTOLAB",
        )
    return make(
        "simulate",
        "running",
        f"PROTOLAB is running again: {cause}" if cause else "PROTOLAB is simulating",
        detail=f"{RUNS} runs in the sandbox{_scenarios(ctx.bundle)}",
        since=sim.started_at if sim else None,
        agent="PROTOLAB",
    )


def _sim_failed(ctx: Ctx, sim: SimulationRow) -> CrStage:
    """Row 11: also a run stopped by Archive (the archived event names it)."""
    b = ctx.bundle
    archived = any(
        e.type == "archived" and e.data.get("simulation_id") == sim.id for e in b.events
    )
    owner = name_of(b, b.cr.owner_id, ctx.caller)
    parts = [
        f"It stopped when {owner} archived this"
        if archived
        else why(PROTOLAB_WHY, sim.error_kind)
    ]
    if b.simulation is not None and simulate.unheld(b) is None:  # results that held
        parts.append("the last results stay on Simulate")
    if not ctx.steer:
        parts.append(f"{owner} can run it again")
    action = None
    if ctx.steer:
        action = button("Try again", "retry", primary=True)
    elif is_involved(ctx):
        action = button("View simulation", tab="simulate")
    return make(
        "simulate",
        "failed",
        "PROTOLAB's run didn't finish",
        detail=" · ".join(parts),
        since=sim.ended_at,
        action=action,
    )


UNLINKED = "INCEPTIQ couldn't link this to the connected code"
UNLINKED_HINT = (
    "Say what people should see change: what a customer gets, what a report shows"
)


def _unlinked(ctx: Ctx, sim: SimulationRow) -> CrStage:
    """Row 12, when a repo was read but nothing in it linked (ADR 0016 §3): the
    requester edits the request in outcome words; nobody is asked where the code is."""
    edit = button("Edit request", "edit", primary=True) if ctx.run.can_edit else None
    if ctx.owner:
        return make(
            "simulate",
            "action",
            UNLINKED,
            detail=UNLINKED_HINT,
            since=sim.ended_at,
            agent="LOGIQ",
            action=edit,
        )
    return make(
        "simulate",
        "waiting",
        UNLINKED,
        detail=f"{ctx.owner_name} can say what should change",
        since=sim.ended_at,
        waits=on_owner(ctx),
        action=button("View simulation", tab="simulate") if is_involved(ctx) else None,
    )


def _no_logic(ctx: Ctx, sim: SimulationRow) -> CrStage:
    """Row 12. "Connect the system" only for a CR with no code connection."""
    row = snapshot(ctx.bundle.explorations)
    stored = link(row)
    if stored is not None and stored.state == "not_linked":
        return _unlinked(ctx, sim)
    read = and_list([s.object for s in systems(row)] if row else [])
    if ctx.owner:
        connect = "connect the system that holds this logic"
        return make(
            "simulate",
            "action",
            "PROTOLAB found no logic for this request",
            detail=f"It read {read}" if read else connect.capitalize(),
            since=sim.ended_at,
            agent="PROTOLAB",
            action=button(
                "See what PROTOLAB read", tab="simulate", at="nologic", primary=True
            ),
        )
    return make(
        "simulate",
        "waiting",
        "PROTOLAB found no logic for this request",
        detail=f"{ctx.owner_name} decides what to connect",
        since=sim.ended_at,
        waits=on_owner(ctx),
        action=button("View simulation", tab="simulate") if is_involved(ctx) else None,
    )


def simulation(ctx: Ctx) -> CrStage | None:
    """Rows 10 to 12, in business review: PROTOLAB running or due, failed, or with no
    logic. A seeded CR waits for PROTOLAB's run too: its contract is built from it."""
    b = ctx.bundle
    if b.cr.status not in SIMULATES:
        return None
    sim = b.newest
    seeded = simulate.hero(b.examples) is not None and ctx.approvable is not None
    due = sim is None and (simulate.simulating(b) or seeded)
    if due or (sim is not None and sim.outcome is None):
        return _simulating(ctx, sim)
    if b.simulation_queued:  # Try again pressed: the worker hasn't opened its row yet
        return _simulating(ctx, None)
    if sim is not None and sim.outcome in {"error", "schema_invalid"}:
        return _sim_failed(ctx, sim)
    if sim is not None and sim.outcome == "no_logic":
        return _no_logic(ctx, sim)
    return None


def _future_signer(ctx: Ctx) -> str | None:
    """The department the caller signs off for that will sign the contract."""
    me = ctx.bundle.people.get(ctx.caller)
    if me is None:
        return None
    for d in signing_departments(involved(ctx.bundle, None)):
        if d in me.signs_off and (named := ctx.bundle.departments.get(d)):
            return named.name
    return None


def _again(ctx: Ctx) -> CrStage:
    """Row 14a: approved, but no contract is live: a version superseded with the
    fingerprint unchanged (a signer joined, ADR 0014 §4), or an approval from before
    Approve built contracts. Only a second Approve builds the next version."""
    b = ctx.bundle
    replaced = next(
        (e for e in reversed(b.events) if e.type == "contract_superseded"), None
    )
    detail = replaced.reason if replaced else None
    since = replaced.at if replaced else None
    if ctx.owner:
        return make(
            "approve",
            "action",
            "The behaviour needs your approval again",
            detail=detail or "No contract was built from your approval",
            since=since,
            agent="PACTIQ",
            action=button(
                "Approve the behaviour", tab="simulate", at="approve", primary=True
            ),
        )
    return make(
        "approve",
        "waiting",
        f"Waiting on {ctx.owner_name} to approve the behaviour again",
        detail=detail,
        since=since,
        waits=on_owner(ctx),
    )


def _rerun(ctx: Ctx) -> StageAction | None:
    """PROTOLAB's Re-run in the header, beside Approve: the owner's
    or an admin's, while the CR is in business review, where it runs."""
    if ctx.steer and ctx.bundle.cr.status in SIMULATES:
        return button("Re-run", "rerun_simulation")
    return None


def approve(ctx: Ctx) -> CrStage | None:
    """Rows 13, 14 and 14a: the behaviour is ready, in business review or in
    ``awaiting_approvals`` with no version in sign-off, and not approved, or approved
    with no contract built from it."""
    b = ctx.bundle
    live = b.contract is not None and b.contract.status == SIGNING
    status = b.cr.status
    here = status == "in_business_review" or (
        status == "awaiting_approvals" and not live
    )
    found = ctx.approvable if here else None
    if found is None:
        return None
    if (waits := stated_first(ctx)) is not None:
        return waits  # no contract until every stated rule is approved
    if found.approval is not None:
        return _again(ctx)
    finished = b.simulation.ended_at if b.simulation else None
    if ctx.owner:
        if isinstance(found, SimulatedBehaviourOut):
            n = len(found.outcomes) + len(found.excluded)
            agree = f"Results agree on {len(found.outcomes)} of {n} scenarios"
        else:
            hero = simulate.hero(b.examples)
            readings = len(hero.readings) if hero else 0
            agree = f"{count(readings, 'reading')} of {found.example_id}"
        return make(
            "approve",
            "action",
            "PROTOLAB's results are ready for you to approve",
            detail=agree,
            since=finished,
            lead="finished",
            agent="PROTOLAB",
            action=button(
                "Approve the behaviour", tab="simulate", at="approve", primary=True
            ),
            secondary=_rerun(ctx),
        )
    signs = _future_signer(ctx)
    asked = any(ctx.caller in q.routed_to for q in b.questions)
    return make(
        "approve",
        "waiting",
        f"Waiting on {ctx.owner_name} to approve the behaviour",
        detail=f"{signs} signs the contract after" if signs else None,
        since=None if signs else finished,
        lead="PROTOLAB finished",
        action=button("Review the simulation", tab="simulate")
        if signs or asked
        else None,
        secondary=_rerun(ctx),  # an admin's, beside the wait
        waits=on_owner(ctx),
    )
