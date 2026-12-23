"""LOGIQ's stage (ADR 0004 §4), a queue job on the worker: read the CR, call the
Clarifier with no transaction open, then write everything it found in one transaction.

- First, while the CR's title is provisional, LOGIQ's Titler names it
  (``titling.retitle``); its failure keeps the provisional title and never stops LOGIQ.
- A provider error, a timeout or a cancellation writes ``agent_run.outcome = error``
  and a ``run_failed`` event; the CR stays in ``understanding`` and Retry re-queues it.
- A reply that fails the schema twice moves the CR to ``needs_clarification`` with a
  finding (06 §2 rule 3).
- Otherwise: the card's slots, the questions (reused, asked or waiting for a role),
  the risk, and the CR's next status. Every figure is code's, never the model's.
- A re-read (ADR 0008 §1): a CR the owner's reply reopened waits ``REPLY_WAIT_S``, is
  read with every owner reply and the questions it has, and loops while replies come
  in, at most ``MAX_PASSES`` times in one job.
"""

import asyncio
import time
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, replace

from pydantic import JsonValue

from core import llm
from core.agents.logiq import agent as logiq
from core.agents.logiq.agent import Asked, Reply
from core.agents.logiq.schemas import ClarifierOutput
from core.agents.runtime.run import Result, SchemaInvalidError, run
from core.cr import (
    areas,
    asking,
    explore,
    explore_read,
    prototype,
    reread,
    titling,
)
from core.cr.bundle import LOGIQ, load
from core.cr.loop import move, settle
from core.cr.question_states import SETTLED, WAITING
from core.db import Session, session_scope
from core.db.cr_rows import (
    CrRow,
    NewEvent,
    QuestionRow,
    RunResult,
    SlotRow,
)
from core.db.repos import crs, decisions, profile
from core.logging import bound, get_logger

HOLD = True
"""The Clarifier's questions wait for the code (LOGIQ 0.12.0): the explore job's
Explorer asks only what the code doesn't settle. The ``asks_at_understand`` fixture
turns it off for a test of who is asked rather than when."""
MIN_CONFIDENCE = 0.5
"""Below it LOGIQ's change type is a guess, and the CR stops in needs_clarification."""
log = get_logger("core.cr.understand")
_sleep = asyncio.sleep
_clock = time.monotonic
"""The re-read's wait and the job's clock: a test runs its own instead."""
_retitle = titling.retitle
"""The Titler, before the Clarifier: tests that script only the Clarifier skip it."""


@dataclass(frozen=True)
class _Context:
    cr: CrRow
    run_id: uuid.UUID
    glossary: dict[str, str]
    keys: list[str]
    trace_id: str
    reopened: bool = False
    """A reply reopened it: wait for the rest of the burst before reading."""
    replies: tuple[Reply, ...] = ()
    asked: tuple[Asked, ...] = ()
    read_through: int | None = None
    """The newest owner reply's event ID read; a newer one means read again."""
    dropped: int = 0


async def _begin(cr_id: str, trace_id: str) -> _Context | None:
    """Move a received or reopened CR to ``understanding`` and find its open run."""
    async with session_scope() as session:
        cr = await crs.get_cr(session, cr_id, for_update=True)
        run_row = await crs.latest_run(session, cr_id)
        if cr is None or run_row is None or run_row.ended_at is not None:
            return None  # nothing asked for: a duplicate or a finished run
        if cr.archived_at is not None:
            return None  # archived: LOGIQ reads nothing until it is unarchived
        reopened = cr.status == "reopened"
        if cr.status in {"received", "reopened"}:
            cr = await move(session, cr, "understanding", actor=LOGIQ)
        settings = await profile.project_settings(session, cr.project_id)
        raw = settings.get("glossary")
        glossary = (
            {str(k): str(v) for k, v in raw.items()} if isinstance(raw, dict) else {}
        )
        keys = await decisions.keys(session, cr.org_id)
        return _Context(cr, run_row.id, glossary, keys, trace_id, reopened)


async def _read(context: _Context) -> _Context:
    """What LOGIQ reads beside the request: the owner's replies (capped) and the
    questions the CR already has."""
    async with session_scope() as session:
        bundle = await load(session, context.cr)
    pairs = reread.owner_replies(context.cr, bundle.events)
    kept, dropped = logiq.kept([r for _, r in pairs])
    return replace(
        context,
        replies=tuple(kept),
        asked=tuple(reread.asked(bundle)),
        read_through=pairs[-1][0] if pairs else None,
        dropped=dropped,
    )


async def _open(session: Session, context: _Context) -> CrRow | None:
    """The CR, locked, while this job's run is still open: None once a cancel (ADR 0008
    §6) closed it, so the job writes nothing more."""
    cr = await crs.get_cr(session, context.cr.id, for_update=True)
    latest = await crs.latest_run(session, context.cr.id)
    if cr is None or latest is None or latest.id != context.run_id or latest.ended_at:
        log.info(
            "agent.run_finished",
            cr_id=context.cr.id,
            outcome="skipped",
            error={"kind": "run_closed"},  # closed by someone else: a cancel
        )
        return None
    return cr


async def _still_open(context: _Context) -> bool:
    async with session_scope() as session:
        return await _open(session, context) is not None


async def _fail(context: _Context, kind: str, meter: llm.Meter | None = None) -> None:
    spent = (meter or llm.Meter()).spent()
    async with session_scope() as session:
        if await _open(session, context) is None:
            return
        await crs.finish_run(
            session,
            context.run_id,
            RunResult(
                outcome="error",
                error_kind=kind,
                trace_id=context.trace_id,
                purpose=reread.READ,
                **spent,
            ),
        )
        await crs.add_event(
            session,
            context.cr.org_id,
            context.cr.id,
            NewEvent(
                type="run_failed",
                actor=LOGIQ,
                reason="LOGIQ didn't finish",
                data={"error_kind": kind},
            ),
        )
    log.warning(
        "agent.run_finished", cr_id=context.cr.id, outcome="error", error={"kind": kind}
    )


async def _invalid(context: _Context, error: SchemaInvalidError) -> None:
    async with session_scope() as session:
        cr = await _open(session, context)
        if cr is None:
            return
        meter = error.meter
        await crs.finish_run(
            session,
            context.run_id,
            RunResult(
                outcome="schema_invalid",
                error_kind="schema_invalid",
                trace_id=context.trace_id,
                purpose=reread.READ,
                **meter.spent(),
            ),
        )
        text = "LOGIQ couldn't produce a valid reading of the request"
        await crs.add_event(
            session,
            cr.org_id,
            cr.id,
            NewEvent(type="finding", actor=LOGIQ, reason=text, data={"text": text}),
        )
        await move(session, cr, "needs_clarification", actor=LOGIQ, reason=text)
    log.warning("agent.schema_invalid", cr_id=context.cr.id, outcome="error")


def _slots(output: ClarifierOutput) -> list[SlotRow]:
    return [
        SlotRow(
            slot=s.slot,
            state=s.state,
            value=s.value,
            label="stated" if s.quote else "inferred",
            confidence=s.confidence,
            sources=[s.quote] if s.quote else [],
        )
        for s in output.slots
    ]


def _blocked(output: ClarifierOutput, questions: Sequence[QuestionRow]) -> bool:
    """The type is a guess, or one of the CR's blocking questions isn't settled: its
    questions, not this reply's, since a re-read never closes one."""
    return unsure(output) or any(
        q.blocking and q.status not in SETTLED for q in questions
    )


def _plural(count: int, one: str, many: str) -> str:
    return f"{count} {one if count == 1 else many}"


NOT_A_CHANGE = (
    "This isn't a change request, so INCEPTIQ won't act on it. Describe a change to"
    " how the business or a system works: what happens today and what should happen."
)
"""Code's words when LOGIQ reads a request that asks for no change (
CR-1070's "List all models and formulas" is no change request, so it's refused, never
asked about or explored)."""


def unsure(output: ClarifierOutput) -> bool:
    """The change type is a guess: the request can't go on to the code until it's
    clear."""
    return (
        output.change_type == "unknown"
        or output.change_type_confidence < MIN_CONFIDENCE
    )


def finding_text(output: ClarifierOutput, asked: int, *, held: bool = False) -> str:
    """LOGIQ's finding in words, written by code from the counts. ``held``: its
    questions wait for the code to be read (LOGIQ 0.12.0)."""
    gaps = len(output.ambiguities)
    if output.change_type == "not_a_change":
        return NOT_A_CHANGE
    if output.change_type == "unknown":
        return "I can't tell what kind of change this is, so I won't guess."
    if not gaps:
        return "The request is complete: nothing to ask."
    phrases = _plural(gaps, "phrase can", "phrases can")
    if held:
        return (
            f"{phrases} be read more than one way. I'll read the connected systems"
            " first, and ask only what they don't settle."
        )
    return f"{phrases} be read more than one way. I asked {_plural(asked, 'question', 'questions')}."


async def _apply(
    context: _Context, result: Result[ClarifierOutput], prompt_hash: str
) -> str | None:
    """Store the reading in one transaction; returns the CR's status after it, or None
    when the run was cancelled meanwhile."""
    output = logiq.asked(result.output)  # a what-if's rollout is never asked
    refused = output.change_type == "not_a_change"  # no questions, nothing explored
    found = () if refused else output.ambiguities
    # read the code before asking: the questions wait on
    # the finding for the Explorer; only a request too unclear to explore asks now
    hold = HOLD and not unsure(output)
    ask_now = () if hold else found
    keys = [a.key for a in ask_now if a.decides == "rule"]  # intent: no pick
    await areas.resolve(  # the Matcher's calls, before the ask transaction
        context.cr.org_id, context.cr.project_id, asking.keys_areas(keys)
    )
    async with session_scope() as session:
        cr = await _open(session, context)
        if cr is None:
            return None  # cancelled while LOGIQ read: nothing is stored
        facts = {name: fact.model_dump() for name, fact in output.facts}
        cr = await crs.update_cr(
            session, cr.id, change_type=output.change_type, facts=facts
        )
        await crs.put_slots(session, cr.org_id, cr.id, _slots(output))
        drafts = [asking.draft(item) for item in ask_now]
        asked = await asking.ask(session, cr, drafts)
        bundle = await load(session, cr)
        blocked = _blocked(output, bundle.questions)
        known = {q.key for q in context.asked}
        waiting = any(q.status in WAITING for q in bundle.questions)
        status = (
            "rejected"
            if refused
            else "needs_clarification"
            if blocked
            else "ready_to_explore"
        )
        data: dict[str, JsonValue] = {
            "text": finding_text(output, len(asked), held=hold and bool(found)),
            "understood": output.understood,
            "cant_tell": list(output.cant_tell),
            "slots": [s.model_dump(mode="json") for s in _slots(output)],
            "question_ids": [q.id for q in bundle.questions],
            "status": status,
            "already_asked": sum(a.key in known for a in output.ambiguities),
            "replies": len(context.replies),
            "replies_dropped": context.dropped,
            "read_through": context.read_through,
            explore_read.HELD_QUESTIONS: [a.model_dump(mode="json") for a in found]
            if hold
            else [],
        }
        await crs.add_event(
            session, cr.org_id, cr.id, NewEvent(type="finding", actor=LOGIQ, data=data)
        )
        if refused:
            cr = await move(session, cr, "rejected", actor=LOGIQ, reason=NOT_A_CHANGE)
        elif blocked:
            cr = await move(session, cr, "needs_clarification", actor=LOGIQ)
            if waiting:
                cr = await move(session, cr, "awaiting_answers", actor=LOGIQ)
        else:
            cr = await move(session, cr, "ready_to_explore", actor=LOGIQ)
        if not refused:  # a rejected CR is closed: nothing settles or re-reads
            cr = await settle(session, cr, actor=LOGIQ)
        meter = result.meter
        await crs.finish_run(
            session,
            context.run_id,
            RunResult(
                outcome="ok",
                prompt_hash=prompt_hash,
                trace_id=context.trace_id,
                purpose=reread.READ,
                **meter.spent(),
            ),
        )
        events = await crs.list_events(session, cr.id)
        if not refused and reread.newer(cr, events, context.read_through):
            cr = await reread.request(session, cr) or cr  # a reply came in meanwhile
    log.info(
        "agent.run_finished",
        cr_id=context.cr.id,
        outcome="ok",
        attrs={"attempts": result.attempts},
    )
    return cr.status


def _trace_id(traceparent: str | None) -> str:
    """The W3C trace ID when the request carried one, else a new one."""
    return traceparent.split("-")[1] if traceparent else uuid.uuid4().hex


async def understand(
    *, cr_id: str, request_id: str | None = None, traceparent: str | None = None
) -> None:
    """The queue job. Safe to run twice: a run that already finished does nothing.
    Its logs carry the CR, the run and the request that queued it (PRD 16)."""
    status: str | None = None
    cr: CrRow | None = None
    started = _clock()
    with bound(cr_id=cr_id, request_id=request_id):
        for n in range(reread.MAX_PASSES):  # past it, recover takes the open run
            left = reread.JOB_TIMEOUT_S - (_clock() - started)
            if n and left < reread.PASS_S:
                break  # too little time for another pass: recover takes the open run
            context = await _begin(cr_id, _trace_id(traceparent))
            if context is None:
                break
            cr = context.cr
            if n == 0:  # once a job: a failed title never repeats or eats a pass
                await _retitle(cr_id, context.trace_id)  # a provisional title only
                if not await _still_open(context):
                    break  # cancelled while it titled: LOGIQ doesn't read
            if context.reopened:
                await _sleep(reread.REPLY_WAIT_S)
            with bound(run_id=str(context.run_id), trace_id=context.trace_id):
                status = await _run(await _read(context))
            if status is None:
                break  # failed: Retry, or a finding
        if status == "ready_to_explore":
            await explore.enqueue(cr_id, request_id=request_id, traceparent=traceparent)
        elif cr is not None and status in prototype.SIMULATES:
            await prototype.enqueue_if_needed(  # after the commit (ADR 0012 §8.5)
                cr, request_id=request_id, traceparent=traceparent
            )


async def _run(context: _Context) -> str | None:
    """LOGIQ's run; returns the CR's status after it, or None when it didn't finish."""
    prompt = logiq.instruction(context.glossary, context.keys)
    text = context.cr.text
    stated = "\n".join([text, *(r.text for r in context.replies)])
    log.info("agent.run_started", outcome="ok", attrs={"agent": "LOGIQ"})
    with llm.metered() as meter:  # a failed call's tries too
        try:
            result = await run(
                logiq.CLARIFIER,
                prompt.text,
                logiq.message(text, context.replies, context.asked),
                context={"request": stated},  # a fact may quote a reply
                check=logiq.check(text, context.glossary, context.replies),
            )
        except SchemaInvalidError as error:
            await _invalid(context, error)
            return None
        except asyncio.CancelledError:
            await asyncio.shield(_fail(context, "cancelled", meter))
            raise
        except Exception as error:  # noqa: BLE001 - a provider failure is a ledger fact
            await _fail(context, llm.failure_kind(error), meter)
            return None
    try:
        status = await _apply(context, result, prompt.prompt_hash)
    except asyncio.CancelledError:
        await asyncio.shield(_fail(context, "cancelled", meter))
        raise
    except Exception:
        await _fail(context, "apply_failed", meter)  # failed, so Retry works
        raise
    return status
