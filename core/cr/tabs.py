"""The CR page's tabs (ADR 0004 §7): Conversation, People, Risk and Timeline, built from
the events and rows a ``Bundle`` holds. Nothing here writes, and no figure comes from a
model."""

import uuid

from pydantic import JsonValue

from core.cr.bundle import Bundle, actor, as_person, department_ref, label, ref
from core.cr.involved import as_id, involved, mentioned
from core.cr.question_view import question_out
from core.cr.run_state import IN_RUN, TRIGGERS
from core.cr.schemas import DepartmentRef, EventType
from core.cr.tab_schemas import (
    AnsweredLine,
    Driver,
    Entry,
    EventOut,
    Floor,
    MentionOut,
    PersonOnCr,
    RiskOut,
    SlotOut,
)
from core.db.cr_rows import EventRow
from core.lifecycle.machine import Status
from core.risk.rubric import (
    IMPACT,
    LABELS,
    LIKELIHOOD,
    Assessment,
    Factor,
    Label,
)

SHOWN = frozenset(
    {
        "message",
        "finding",
        "run_failed",
        "behaviour_approved",
        "explored",
        "run_cancelled",
        "edited",
        "department_asked",
    }
)
FACTORS: tuple[Factor, ...] = (*IMPACT, *LIKELIHOOD)


def _status(value: str | None) -> Status | None:
    status: Status | None = value  # pyright: ignore[reportAssignmentType]
    return status


def _type(event: EventRow) -> EventType:
    kind: EventType = event.type  # pyright: ignore[reportAssignmentType]
    return kind


def _texts(value: JsonValue) -> list[str]:
    return [str(item) for item in value] if isinstance(value, list) else []


def _labels(bundle: Bundle, ids: list[str]) -> list[str]:
    return [label(q) for q in bundle.questions if q.id in ids]


def _slots(value: JsonValue) -> list[SlotOut]:
    return [SlotOut.model_validate(s) for s in value] if isinstance(value, list) else []


def _answer_line(bundle: Bundle, event: EventRow) -> AnsweredLine | None:
    answer = event.data.get("answer")
    by = ref(bundle, uuid.UUID(event.actor.partition(":")[2]))
    if not isinstance(answer, dict) or by is None:
        return None
    return AnsweredLine(
        label=str(answer.get("label", "")),
        text=str(answer.get("text", "")),
        by=by,
        at=event.at,
    )


def _read(bundle: Bundle, event: EventRow) -> bool | None:
    """Whether LOGIQ reads an owner reply (a ``message`` with text), as
    ``replies.post`` recorded it; null for anyone else's (LOGIQ never reads it) and for
    any other entry. An owner reply stored before it was recorded reads as the status
    then says (ADR 0008 §1). Note: that ignores the re-read cap, which only such a
    CR's eleventh reply could meet."""
    owner = event.actor == as_person(bundle.cr.owner_id)
    if event.type != "message" or "text" not in event.data or not owner:
        return None
    if isinstance(stored := event.data.get("read"), bool):
        return stored
    then = next(
        (
            e.to_status
            for e in reversed(bundle.events)
            if e.id < event.id and e.to_status
        ),
        None,
    )
    return then in IN_RUN | TRIGGERS


def entry(bundle: Bundle, event: EventRow, caller: uuid.UUID) -> Entry:
    data = event.data
    wanted = set(_texts(data.get("question_ids")))
    if isinstance(asked := data.get("question_id"), str):
        wanted.add(asked)  # ``department_asked``: the question it sent (ADR 0010 §2)
    understood = data.get("understood")
    return Entry(
        id=event.id,
        type=_type(event),
        at=event.at,
        actor=actor(bundle, event.actor),
        status=_status(event.to_status or _str(data.get("status"))),
        # An edit shows the wording it replaced: the ledger keeps every version.
        text=str(
            data.get("text")
            or (data.get("from") if event.type == "edited" else None)
            or event.reason
            or ""
        ),
        understood=understood if isinstance(understood, str) else None,
        cant_tell=_texts(data.get("cant_tell")),
        slots=_slots(data.get("slots")),
        questions=[
            question_out(bundle, q, caller) for q in bundle.questions if q.id in wanted
        ],
        answers=[],
        mentions=[
            MentionOut(
                department=department_ref(bundle, m.department_id),
                person=ref(bundle, m.person_id),
                roles=m.roles,
                asked=_labels(bundle, m.asked),
            )
            for m in mentioned(data.get("mentions"))
        ],
        source_system=_str(data.get("source_system")),
        read=_read(bundle, event),
    )


def _str(value: JsonValue) -> str | None:
    return value if isinstance(value, str) else None


def _shown(event: EventRow) -> bool:
    if event.type == "status_changed":
        # The request itself, and moves that carry a reason (the agents' "why").
        return event.to_status == "received" or bool(event.reason)
    return event.type in SHOWN


def _with_unnamed(bundle: Bundle, out: list[Entry], caller: uuid.UUID) -> list[Entry]:
    """Each asked question no shown entry holds (an exploration's before it named them,
    CR-1060's D5) on the newest entry at or before its asking, so every decision a
    screen cites has its question. Read from the entries built, never from every event:
    an assign or a reminder names a question but is never shown. ``asked_at`` (the
    worker's clock) against ``at`` (the database's) can differ by a moment; Note:
    good enough to place it, compare event IDs if a question ever lands one entry off."""
    named = {q.id for e in out for q in e.questions}
    for q in bundle.questions:
        if q.id in named or q.asked_at is None:
            continue
        at = [i for i, e in enumerate(out) if e.at <= q.asked_at and not e.answers]
        if at:
            e = out[at[-1]]
            shown = [*e.questions, question_out(bundle, q, caller)]
            out[at[-1]] = e.model_copy(update={"questions": shown})
    return out


def conversation(bundle: Bundle, caller: uuid.UUID) -> list[Entry]:
    """Oldest first. Consecutive answers fold into one entry, as the screen shows."""
    out: list[Entry] = []
    for event in filter(_shown, bundle.events):
        if event.type == "status_changed" and event.to_status == "received":
            first = entry(bundle, event, caller).model_copy(
                update={
                    "text": bundle.cr.text,
                    "source_system": bundle.cr.external_system,
                    "read": True,
                }
            )
            out.append(first)
            continue
        line = _answer_line(bundle, event) if "answer" in event.data else None
        if line is not None:
            if out and out[-1].answers:
                out[-1] = out[-1].model_copy(
                    update={"answers": [*out[-1].answers, line]}
                )
            else:
                round_ = entry(bundle, event, caller)
                out.append(round_.model_copy(update={"text": "", "answers": [line]}))
            continue
        out.append(entry(bundle, event, caller))
    return _with_unnamed(bundle, out, caller)


def people(bundle: Bundle, assessment: Assessment | None = None) -> list[PersonOnCr]:
    """The RACI (ADR 0014 §6's ``Involvement``). ``assessment`` overrides the one read
    from the evidence: the contract's build passes the one it scored with its systems
    touched (ADR 0012 §9)."""
    contract = bundle.contract
    out: list[PersonOnCr] = []
    for i in involved(bundle, assessment):
        signer = contract is not None and (
            (
                i.department is not None
                and i.department.id in contract.signer_departments
            )
            or (i.kind == "tagged" and i.person in contract.signer_people)
        )
        out.append(
            PersonOnCr(
                person=ref(bundle, i.person),
                kind=i.kind,
                department=DepartmentRef(id=i.department.id, name=i.department.name)
                if i.department
                else None,
                signs_off=i.signs_off,
                raci=i.raci,
                reason=i.reason,
                signs=i.signs,
                involved=i.involved,
                signs_contract=contract.version if contract and signer else None,
            )
        )
    return out


def _floor(raw: dict[str, JsonValue]) -> Floor:
    """A stored floor; one from before ADR 0014 names roles, which aren't read."""
    return Floor.model_validate(
        {k: v for k, v in raw.items() if k in Floor.model_fields}
    )


def risk(bundle: Bundle) -> RiskOut | None:
    row = bundle.risk
    if row is None:
        return None
    level: Label = row.level  # pyright: ignore[reportAssignmentType]
    return RiskOut(
        level=LABELS.index(level) + 1,
        label=level,
        phase="final" if row.phase == "final" else "provisional",
        impact=row.impact,
        likelihood=row.likelihood,
        score=row.impact * row.likelihood,
        drivers=[Driver.model_validate(d) for d in row.drivers],
        floors=[_floor(f) for f in row.floors if isinstance(f, dict)],
        unmeasured=[f for f in FACTORS if f in row.unmeasured],
        duration_estimate=row.duration_estimate,
        at=row.at,
    )


CONTRACT_EVENTS = frozenset(
    {
        "contract_built",
        "contract_signed",
        "contract_superseded",
        "conformance_run",
        "contract_replaced",
    }
)


def _signed_as(e: EventRow) -> list[str] | None:
    role = e.data.get("role")
    return [role] if e.type == "contract_signed" and isinstance(role, str) else None


def _words(event: EventRow) -> str | None:
    """A finding's words: its reason, else the text it stored."""
    text = event.data.get("text")
    if event.reason or event.type != "finding" or not isinstance(text, str):
        return event.reason
    return text or None


def _on_timeline(event: EventRow) -> bool:
    """``explored`` and a finding with no words say nothing the step row doesn't
    ("LOGIQ read the code"), so the Timeline leaves them out."""
    return event.type != "explored" and (event.type != "finding" or bool(_words(event)))


def timeline(bundle: Bundle) -> list[EventOut]:
    """Newest first; ``explored`` and wordless findings left out (``_on_timeline``)."""
    return [
        EventOut(
            id=e.id,
            type=_type(e),
            at=e.at,
            actor=actor(bundle, e.actor),
            reason=_words(e),
            evidence=e.evidence,
            from_status=_status(e.from_status),
            to_status=_status(e.to_status),
            roles=_texts(e.data["roles"]) if "roles" in e.data else _signed_as(e),
            department=department_ref(bundle, as_id(e.data.get("department_id"))),
            person=ref(
                bundle, as_id(e.data.get("person_id") or e.data.get("assignee"))
            ),
            version=v
            if e.type in CONTRACT_EVENTS and isinstance(v := e.data.get("version"), int)
            else None,
            question_label=next(iter(_labels(bundle, [qid])), None)
            if isinstance(qid := e.data.get("question_id"), str)
            else None,
        )
        for e in reversed(bundle.events)
        if _on_timeline(e)
    ]
