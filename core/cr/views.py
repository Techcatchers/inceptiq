"""The CR's read models (ADR 0004 §7): the header, For you, Home's Recent and the inbox.
The tabs are in ``tabs.py``. Each is computed per caller from routing; nothing here
writes."""

import uuid
from collections.abc import Sequence
from datetime import datetime

from core.agents.protolab.schemas import Frame
from core.cr import contract_cards, coverage, expense, pricing, signed_view, simulate
from core.cr.approved import approval, seeded
from core.cr.asked_of import answered_by, mine, waiting_open
from core.cr.bundle import (
    CODE_KEY,
    Bundle,
    badge,
    department_ref,
    evidence,
    label,
    person_ref,
    ref,
)
from core.cr.department_cards import (
    approved_alone,
    department_cards,
    mine_mentions,
    no_sign_off,
)
from core.cr.for_you import (
    AnsweredCard,
    ApproveBehaviourCard,
    Asked,
    Card,
    DecidedCard,
    ForYou,
    NoSignOffCard,
    NothingCard,
    QuestionCard,
    RiskCard,
    RunFailedCard,
    StaleCard,
    UnheldCard,
    WaitingCard,
)
from core.cr.involved import involved, involves, signing_departments
from core.cr.lineage_schemas import Baseline, CrLineage
from core.cr.list_schemas import CrSummary
from core.cr.notice_schemas import NoticeCard
from core.cr.prototype.store import SIMULATES
from core.cr.question_states import DONE, SETTLED
from core.cr.question_view import question_out
from core.cr.ratify import unapproved
from core.cr.run_state import exploring, may_steer, run_of
from core.cr.schemas import (
    Availability,
    Counts,
    CrOut,
    ExternalOut,
    Stamp,
)
from core.cr.snapshot import unavailable
from core.cr.stage import stage_of
from core.cr.stage_base import needs_you
from core.cr.tab_schemas import InboxItem
from core.db.cr_rows import CrRow, QuestionRow, RiskRow, SimulationRow
from core.lifecycle.machine import Status


def status_of(cr: CrRow) -> Status:
    status: Status = cr.status  # pyright: ignore[reportAssignmentType]
    return status


def _failed_at(bundle: Bundle) -> datetime | None:
    explored = exploring(bundle)
    if explored is not None:
        return explored.ended_at
    return bundle.run.ended_at if bundle.run else None


def _hero_record(row: SimulationRow) -> str | None:
    """The record of the simulation's hero scenario: what the card points at."""
    if row.frame is None:
        return None
    frame = Frame.model_validate(row.frame)
    hero = pricing.hero(frame)
    return next(s.record_id for s in frame.scenarios if s.id == hero)


def _approve_card(bundle: Bundle) -> ApproveBehaviourCard | None:
    """In business review: the engine's on a seeded project, else once the current
    simulation is ``ok``, pointing at Simulate (ADR 0012 §8.7); never while that
    simulation didn't hold (``simulate.unheld``), nor while one is open."""
    if (
        bundle.cr.status != "in_business_review"
        or simulate.unheld(bundle) is not None
        or simulate.is_open(bundle)  # Approve would 409 (§12.15 f)
    ):
        return None
    normal = seeded(bundle)
    sim = None if normal else bundle.simulation
    example_id = normal[0].id if normal else (_hero_record(sim) if sim else None)
    if example_id is None:
        return None
    behaviour = [q for q in bundle.questions if not q.key.startswith(CODE_KEY)]
    return ApproveBehaviourCard(
        decided=sum(q.status in SETTLED for q in behaviour),
        total=len(behaviour),
        example_id=example_id,
        simulation_id=sim.id if sim else None,
        approval=approval(bundle),
    )


def _asked(bundle: Bundle, q: QuestionRow) -> Asked:
    return Asked(
        question_id=q.id,
        label=label(q),
        text=q.text,
        department=department_ref(bundle, q.department_id),
        asked=[person_ref(p) for i in q.routed_to if (p := bundle.people.get(i))],
        asked_at=q.asked_at,
        waiting_for="approval" if q.status == "stated" else "answer",
    )


def _unheld_card(bundle: Bundle) -> UnheldCard | None:
    """The simulation finished but didn't hold: nothing to approve yet. Only while it
    is still the newest run: once PROTOLAB runs again, the stage shows that run (and a
    newer one that fails has its own card), so the old verdict is never shown."""
    found, sim = simulate.unheld(bundle), bundle.simulation
    if found is None or found.reason is None or sim is None or sim.ended_at is None:
        return None
    if bundle.newest is not None and bundle.newest.id != sim.id:
        return None
    if bundle.cr.status not in SIMULATES:
        return None
    runs = sim.runs
    return UnheldCard(
        simulation_id=sim.id,
        at=sim.ended_at,
        reason=found.reason,
        finished=sum(1 for r in runs if isinstance(r, dict) and r.get("ok") is True),
        runs=len(runs),
    )


def _owner_cards(bundle: Bundle) -> list[Card]:
    cards: list[Card] = []
    run = run_of(bundle)
    if run.state == "failed" and (at := _failed_at(bundle)) is not None:
        cards.append(RunFailedCard(error_kind=run.error_kind or "error", at=at))
    if card := _unheld_card(bundle):
        cards.append(card)
    waiting = waiting_open(bundle)
    cards += no_sign_off(bundle)
    unsigned = contract_cards.unsigned(bundle)
    if waiting or unsigned:
        cards.append(
            WaitingCard(
                answered=sum(q.status in SETTLED for q in bundle.questions),
                total=len(bundle.questions),
                open=[_asked(bundle, q) for q in waiting],
                unsigned=unsigned,
            )
        )
    if card := _approve_card(bundle):
        cards.append(card)
    if bundle.risk is not None and (risk := badge(bundle.risk)):
        cards.append(RiskCard(risk=risk, reason=_risk_reason(bundle.risk)))
    return cards


def _risk_reason(risk: RiskRow) -> str:
    for floor in risk.floors:
        if isinstance(floor, dict) and floor.get("at_least") == risk.level:
            return str(floor.get("reason", ""))
    top = next((d for d in risk.drivers if isinstance(d, dict)), None)
    return str(top.get("evidence", "")) if top else ""


def for_you(
    bundle: Bundle, caller: uuid.UUID, notices: Sequence[NoticeCard] = ()
) -> ForYou:
    """The caller's cards, what they can act on first: their questions, then a
    signature the contract waits on from them; for the owner, what the request waits
    on (Approve among it); for anyone else, what's decided; the contract for its
    owner and signers; last, what they answered (a card asking for
    an action never sits below the history). The caller's follow-up ``notices``
    (``notice_read``, ADR 0015 §13) come before all of it: the parent is closed, so
    they are its focus card. They are read-only and ``_needs`` never counts them."""
    asked = mine(bundle, caller)
    cards: list[Card] = [
        QuestionCard(question=question_out(bundle, q, caller)) for q in asked
    ]
    sign = contract_cards.sign_card(bundle, caller)
    if sign is not None:
        cards.append(sign)
    cards += department_cards(bundle, caller)
    cards += mine_mentions(bundle, caller)
    answered = [q for q in bundle.questions if caller in answered_by(bundle, q)]
    owner = caller == bundle.cr.owner_id
    if owner:
        cards += _owner_cards(bundle)
    elif not asked and not answered:
        for q in bundle.questions:
            decision = bundle.decisions.get(q.decision_id or "")
            if decision is not None:
                out = question_out(bundle, q, caller).decision
                if out is not None:
                    cards.append(DecidedCard(label=label(q), decision=out))
    if sign is None and (card := contract_cards.contract_card(bundle, caller)):
        cards.append(card)
    cards += [AnsweredCard(question=question_out(bundle, q, caller)) for q in answered]
    if (owner or sign is not None) and (card := _stale_card(bundle, caller)):
        cards.insert(0, card)  # ADR 0015 §3: what Approve and the close wait on, first
    cards[:0] = notices
    return ForYou(acting_as=_acting_as(bundle, caller), cards=cards or [NothingCard()])


def _stale_card(bundle: Bundle, caller: uuid.UUID) -> StaleCard | None:
    held = signed_view.stale(bundle)
    owner = ref(bundle, bundle.cr.owner_id)
    if not held or owner is None:
        return None
    return StaleCard(
        baselines=[
            Baseline(**c.model_dump()) for c in coverage.cards(held, bundle.closed)
        ],
        owner=owner,
        yours=may_steer(bundle, caller),  # Run again is theirs, as the stage offers
    )


def _acting_as(bundle: Bundle, caller: uuid.UUID) -> str | None:
    """ "requirement owner", or the department of what's asked of the caller."""
    if caller == bundle.cr.owner_id:
        return "requirement owner"
    names = {
        named.name
        for q in bundle.questions
        if caller in q.routed_to and (named := department_ref(bundle, q.department_id))
    }
    return next(iter(sorted(names)), None)


def _needs(cards: list[Card]) -> int:
    # Note: SignCard joins these once it is drawn; the web hides it until then.
    actionable = (QuestionCard, RunFailedCard, NoSignOffCard, UnheldCard)
    count = sum(isinstance(card, actionable) for card in cards)
    count += sum(isinstance(card, StaleCard) and card.yours for card in cards)
    return count + sum(
        isinstance(card, ApproveBehaviourCard) and card.approval is None
        for card in cards
    )


def _external(cr: CrRow) -> ExternalOut | None:
    if cr.external_system and cr.external_key and cr.external_url:
        return ExternalOut(
            system=cr.external_system, key=cr.external_key, url=cr.external_url
        )
    return None


def _archived(bundle: Bundle) -> Stamp | None:
    cr = bundle.cr
    if cr.archived_at is None:
        return None
    by = ref(bundle, cr.archived_by)
    assert by is not None  # noqa: S101 - only the requester archives; the bundle holds them
    return Stamp(by=by, at=cr.archived_at)


NO_LINEAGE = CrLineage(
    follows=None,
    followed_by=[],
    can_change=False,
    change_prefill=None,
    replaced=None,
    overlaps=0,
    stale_baselines=[],
)
"""For a pure test's bundle; the routes go through ``lineage.page``."""


def cr_out(bundle: Bundle, caller: uuid.UUID, lineage: CrLineage = NO_LINEAGE) -> CrOut:
    cr = bundle.cr
    return CrOut(
        **dict(lineage),
        id=cr.id,
        project_id=cr.project_id,
        title=cr.title,
        text=cr.text,
        owner=person_ref(bundle.owner),
        created_at=cr.created_at,
        status=status_of(cr),
        status_at=cr.status_at,
        change_type=evidence(bundle).change_type if cr.change_type else None,
        card_version=cr.card_version,
        fingerprint=cr.fingerprint,
        risk=badge(bundle.risk),
        counts=Counts(
            questions=len(bundle.questions),
            answered=sum(q.status in SETTLED for q in bundle.questions),
            needs_you=_needs(for_you(bundle, caller).cards),
        ),
        run=run_of(bundle, caller),
        unavailable=Availability(
            impact=unavailable(bundle.explorations, planning=True),
            change="no_code_graph",
            responsible=unavailable(bundle.explorations),
        ),
        behaviour_approval=approval(bundle),
        auto_route_departments=[
            r
            for d in cr.auto_route_departments
            if (r := department_ref(bundle, d)) is not None
        ],
        auto_route_people=[
            r for p in cr.auto_route_people if (r := ref(bundle, p)) is not None
        ],
        unapproved=unapproved(bundle),
        external=_external(cr),
        contract_version=bundle.contract.version if bundle.contract else None,
        approved_alone=approved_alone(bundle),
        sees_expense=expense.visible_to(bundle, caller),
        archived=_archived(bundle),
        can_archive=caller == cr.owner_id
        and cr.archived_at is None
        and cr.status not in DONE,
        can_unarchive=caller == cr.owner_id and cr.archived_at is not None,
        stage=stage_of(bundle, caller),
    )


def summary(bundle: Bundle, caller: uuid.UUID) -> CrSummary:
    """A Requests or Recent row, with its stage as ``caller`` sees it."""
    cr, stage = bundle.cr, stage_of(bundle, caller)
    return CrSummary(
        id=cr.id,
        title=cr.title,
        status=status_of(cr),
        status_at=cr.status_at,
        created_at=cr.created_at,
        updated_at=stage.since or cr.status_at,
        risk=badge(bundle.risk),
        stage=stage,
        needs_you=needs_you(stage.action),
        external=_external(cr),
    )


def involved_summary(bundle: Bundle, caller: uuid.UUID) -> CrSummary | None:
    """Requests' Involved row: who raised it and the departments it
    involves, or ``None`` when it doesn't involve ``caller``."""
    rows = involved(bundle, None)
    if not involves(rows, caller):
        return None
    named = [department_ref(bundle, d) for d in signing_departments(rows)]
    return summary(bundle, caller).model_copy(
        update={
            "raised_by": person_ref(bundle.owner),
            "departments": [d for d in named if d],
        }
    )


def inbox_item(
    bundle: Bundle, question: QuestionRow, caller: uuid.UUID, *, can_answer: bool = True
) -> InboxItem:
    return InboxItem(
        can_answer=can_answer,
        cr_id=bundle.cr.id,
        project_id=bundle.cr.project_id,
        cr_title=bundle.cr.title,
        cr_text=bundle.cr.text,
        raised_by=person_ref(bundle.owner),
        raised_at=bundle.cr.created_at,
        question=question_out(bundle, question, caller),
    )


def waiting_on(bundle: Bundle, caller: uuid.UUID) -> list[QuestionRow]:
    """The inbox's share of this CR: what For you asks the caller."""
    return mine(bundle, caller)
