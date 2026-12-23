"""Asking questions (ADR 0004 §5, ADR 0007 §3, §5, ADR 0010 §1, ADR 0014 §3): every
question a stage raises takes this one path. Don't ask a rule twice (``routing.reuse``;
intent is this request's own, never answered by another CR's decision), plan
who it goes to (``routing.plan``: the requester first; a rule question to the
department the Matcher picked for the key's area, read from the cache only: the job
ran ``areas.resolve`` before its transaction; intent always the requester's), store it with ``seq`` continuing the CR's, then ask this
round's within the per-person cap: a proposal is ``proposed`` to the requester,
anything else ``asked``."""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime

from pydantic import JsonValue

from core.agents.logiq.schemas import Ambiguity
from core.cr import areas, pricing
from core.cr.members import holders
from core.cr.question_states import SUPERSEDED, WAITING
from core.db import Session
from core.db.cr_rows import CrRow, DecisionRow, NewQuestion
from core.db.repos import business_users, questions
from core.knowledge import ledger
from core.logging import get_logger
from core.risk import routing

log = get_logger("core.cr")

PREMISE: str = "premise_conflict"
PREMISE_KEY = "request.premise"
"""The Explorer's premise question (LOGIQ 0.9.0), one per CR: a re-read never asks it
again (02 §6). Reserved: any other question with it is ``INTENT_KEY``'s."""
INTENT_KEY = "request.intent"


@dataclass(frozen=True)
class Draft:
    """A question before it is routed."""

    key: str
    scope: dict[str, JsonValue]
    text: str
    detector: str
    why: str
    blocking: bool
    options: list[JsonValue]
    needs_authority: bool
    """A rule question (LOGIQ's ``decides``): its area's department's when the Matcher
    picked one, so it is proposed or sent to the department; false (intent, the
    premise) keeps it the requester's whatever the pick (ADR 0010 §1)."""
    given_against: dict[str, JsonValue] = field(default_factory=dict[str, JsonValue])


def draft(item: Ambiguity, given_against: dict[str, JsonValue] | None = None) -> Draft:
    """A model's ambiguity as a draft: a department's only when LOGIQ says it
    ``decides`` a ``rule``, intent staying the requester's (ADR 0010 decision 2). Its
    options are stored as ``{id, text, rules, consequence}`` with the last two null:
    LOGIQ's options set no engine rule (0.10.0), so none is priced until a simulation
    sweeps it (ADR 0012 §8.7). ``detail`` is the Explorer's words on what each one
    means; a held question's come from its verdict (``explore_read.judged``)."""
    scope: dict[str, JsonValue] = item.model_dump(mode="json")["scope"]
    stored: list[JsonValue] = [
        {
            "id": o.id,
            "text": o.text,
            "detail": getattr(o, "detail", None),  # the Explorer's options only
            "rules": None,
            "consequence": None,
        }
        for o in item.options
    ]
    key = item.key
    if key == PREMISE_KEY and item.detector != PREMISE:
        # CR-1063, CR-1066, CR-1070: the Clarifier named its intent question with the
        # premise's key, so the Explorer's premise question would be skipped as asked
        key = INTENT_KEY
    return Draft(
        key=key,
        scope=scope,
        text=item.question,
        detector=item.detector,
        why=item.why,
        blocking=item.blocking,
        options=stored,
        needs_authority=item.decides == "rule",
        given_against=given_against or {},
    )


def keys_areas(keys: Sequence[str]) -> set[str]:
    """The areas of the given question keys, for ``areas.resolve``."""
    return {routing.area_of(k) for k in keys}


def _known(rows: list[DecisionRow]) -> list[routing.Known]:
    return [
        routing.Known(
            id=r.id,
            key=r.key,
            scope=r.scope,
            status=r.status,
            valid_until=r.valid_until,
        )
        for r in rows
    ]


async def ask(session: Session, cr: CrRow, drafts: Sequence[Draft]) -> list[str]:
    """Write one question per draft whose key the CR doesn't have yet (02 §6: ask
    once; a re-read never re-asks); returns the IDs asked now."""
    people = holders(
        await business_users.list_members(session, cr.org_id, cr.project_id)
    )
    picked = await areas.read(
        session, cr.project_id, keys_areas([d.key for d in drafts])
    )
    existing = await questions.list_questions(session, cr.id, superseded=True)
    open_now = Counter(p for q in existing if q.status in WAITING for p in q.routed_to)
    seq = max((q.seq for q in existing), default=0)
    now = datetime.now(UTC)
    pending: list[routing.Pending] = []
    proposals: set[str] = set()
    keys = {q.key for q in existing if q.status != SUPERSEDED}
    for item in drafts:
        if item.key in keys:
            continue  # already asked on this CR: its answer, if any, stands
        keys.add(item.key)
        seq += 1
        verdict, match = "new", None
        if item.needs_authority:  # intent is the requester's, for this CR alone
            known = _known(await ledger.on_key(session, cr.org_id, item.key))
            verdict, match = routing.reuse(item.key, item.scope, known, now)
        route = routing.plan(
            item.key,
            item.needs_authority,
            people,
            cr.owner_id,
            picked.get(routing.area_of(item.key)),
            cr.auto_route_departments,
            mentioned=cr.auto_route_people,
        )
        row = await questions.add_question(
            session,
            cr.org_id,
            cr.id,
            NewQuestion(
                seq=seq,
                key=item.key,
                scope=item.scope,
                text=item.text,
                detector=item.detector,
                why=item.why,
                blocking=item.blocking,
                options=item.options,
                department_id=route.department.id if route.department else None,
                routed_to=list(route.routed_to),
                routing_reason=route.reason,
                status="reused" if verdict == "reused" else "routed",
                decision_id=match.id if verdict == "reused" and match else None,
                given_against=item.given_against,
            ),
        )
        log.info(
            "question.reused" if verdict == "reused" else "question.routed",
            cr_id=cr.id,
            outcome="ok",
        )
        if verdict != "reused" and route.routed_to:
            if route.proposal:
                proposals.add(row.id)
            pending.append(
                routing.Pending(
                    id=row.id,
                    routed_to=route.routed_to,
                    money_at_stake_cents=pricing.money(item.options),
                    blocking=item.blocking,
                    rank=pricing.rank(item.options, cr.fingerprint),
                )
            )
    asked = routing.this_round(pending, asked=open_now)
    for qid in asked:
        proposed = qid in proposals
        await questions.update_question(
            session, qid, status="proposed" if proposed else "asked", asked_at=now
        )
        event = "question.proposed" if proposed else "question.asked"
        log.info(event, cr_id=cr.id, outcome="ok")
    return asked
