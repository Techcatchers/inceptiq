"""The explore stage (ADR 0007 §2), a queue job on the worker, keyed ``explore:<cr_id>``:
sync the project's code repos, wait for them, map where the change lands, let LOGIQ's
Explorer read it (``explore_read``), then re-score and move the CR on.

1. **Start** (one transaction): ``ready_to_explore → exploring`` and a new
   ``exploration`` row; then each usable code connection's repos go through
   ``sync_queue.enqueue_syncs`` (ADR 0007 names it ``sync_project``, never built).
2. **Wait:** a short read every ``POLL_S`` until no repo is queued or running, for at
   most ``WAIT_S``; no transaction is held. The states are stored as they change.
2b. **Link** (``explore_link``, ADR 0016): LOGIQ's Linker turns the request's words
   into areas and the repo's own words, from a map of each ``done`` repo; no
   transaction is open while it answers.
3. **Map** (one transaction): ``what_it_touches`` per ``done`` repo, fused with the
   Linker's inputs, stored without source, so it shows whatever happens next.
4. **Read:** the Explorer, with no transaction open: the chosen functions and the
   linked planning line items' formulas (``Linked.items``), for its premise check.
5. **Finish** (one transaction, the CR locked): notes, questions, the ``explored``
   event, the re-score, then ``impact_mapped → risk_assessed → in_business_review``,
   or ``needs_clarification`` for a blocking question from the code. A CR no longer
   ``exploring`` (a dispute, or a Retry from business review) stores it all and stays.

A failed or blocked repo never stops the CR: it goes on with what was readable, its
level raised one step. The job itself failing records ``run_failed`` and leaves the CR
in ``exploring``; Retry queues it again.

Note: a waiting CR holds one of ``IQ_WORKER_CONCURRENCY`` slots, so four CRs behind
a 30-minute first sync stall intake. The upgrade is ``enqueue(..., delay_s=…)`` with a
key per attempt; one demo project with one repo never reaches it.
"""

import asyncio
from dataclasses import dataclass

from pydantic import JsonValue

from core import llm, queue, tracing
from core.agents.logiq import agent as logiq
from core.cr import (
    areas,
    asking,
    authors,
    coverage,
    explore_link,
    explore_map,
    explore_read,
    prototype,
)
from core.cr.bundle import LOGIQ, Bundle, load
from core.cr.explore_link import Linked
from core.cr.explore_map import Mapped
from core.cr.explore_read import Reading
from core.cr.loop import current_fingerprint, move, score
from core.cr.question_states import SETTLED
from core.cr.snapshot import EXPLORABLE, chosen_refs, tried_of
from core.db import Session, session_scope
from core.db.cr_rows import CrRow, ExplorationRow, NewEvent
from core.db.repos import connections, crs, explorations
from core.db.rows import ConnectionRow
from core.integrations import sync_queue
from core.integrations.service import in_scope
from core.logging import bound, get_logger

MARGIN_S = 120
"""The steps around the wait and the read: start, map and finish, a few seconds each."""
EXPLORER_S = 2 * llm.worst_case_s(logiq.EXPLORER.model)
"""The Explorer's longest read: the reply and its one retry (14 §4), each its alias's
timeout times every try."""
TIMEOUT_S = explore_map.READY_S + explore_link.LINKER_S + EXPLORER_S + MARGIN_S
"""So a sync that takes the whole wait still leaves the link and the read their time."""
HEARTBEAT_S = 60
REOPENS = frozenset({"exploring", "in_business_review"})
"""Where a finished run moves the CR; anywhere else it stores its results and stays."""
NO_CODE = "No code system is connected, so the impact isn't mapped"
log = get_logger("core.cr.explore")


async def enqueue(
    cr_id: str, *, request_id: str | None = None, traceparent: str | None = None
) -> bool:
    """Queue the stage for ``cr_id``; false when it is already queued or running."""
    return await queue.enqueue(
        explore,
        key=f"explore:{cr_id}",
        timeout_s=TIMEOUT_S,
        heartbeat_s=HEARTBEAT_S,
        cr_id=cr_id,
        request_id=request_id,
        traceparent=traceparent,
    )


@dataclass(frozen=True)
class _Run:
    cr: CrRow
    exploration: ExplorationRow
    trace_id: str
    usable: list[ConnectionRow]
    """The code connections to sync: switched on and not needing a reconnect."""


async def _start(cr_id: str, trace_id: str) -> _Run | None:
    """Move to ``exploring``, open the run and find the usable code connections; None
    for a CR outside the stage's statuses, or archived."""
    registry = explore_map.registry()
    usable: list[ConnectionRow] = []
    async with session_scope() as session:
        cr = await crs.get_cr(session, cr_id, for_update=True)
        if cr is None or cr.status not in EXPLORABLE or cr.archived_at is not None:
            return None
        if cr.status == "ready_to_explore":
            cr = await move(session, cr, "exploring", actor=LOGIQ)
        row = await explorations.start(session, cr.org_id, cr.id)
        for found in await connections.list_connections(session, cr.project_id):
            on = found.enabled and found.health != "needs_reconnect"
            # Note: code connections only (ADR 0007 §2); plan_facts joins later.
            if on and sync_queue.is_code(registry, found.plugin_id):
                usable.append(found)
    return _Run(cr, row, trace_id, usable)


async def _sync(run: _Run, trace: dict[str, str | None]) -> None:
    """Each usable code repo through ``enqueue_syncs``, one transaction per connection
    (it commits, then queues)."""
    for found in run.usable:
        async with session_scope() as session:
            await sync_queue.enqueue_syncs(session, found, in_scope(found), **trace)


def _plural(count: int, one: str, many: str) -> str:
    return f"{count} {one if count == 1 else many}"


def _planning_only(found: Mapped, reading: Reading) -> bool:
    """No code repo, but the Explorer read a planning model's line items (CR-1065):
    the impact is mapped from the model, so ``NO_CODE`` would be wrong."""
    return not found.systems and bool(reading.items or reading.reused)


def _no_code_text(reading: Reading) -> str:
    if reading.reused:
        return "I read the planning model, and my earlier reading still holds."
    if reading.items:
        items = _plural(reading.items, "line item", "line items")
        return f"I read {items} of the planning model."
    return NO_CODE


def explored_text(found: Mapped, reading: Reading, linked: Linked | None = None) -> str:
    """LOGIQ's message in the conversation, written by code from the counts."""
    if not found.systems:
        return _no_code_text(reading)
    if (
        linked is not None
        and explore_link.final_state(linked, found, reading) == "not_linked"
    ):
        return explore_link.not_linked_text(linked)
    done = [s for s, _ in found.found]
    files = sum(len(i.files) for _, i in found.found)
    chosen = sum(len(i.symbols) for _, i in found.found)
    text = (
        f"I explored {_plural(len(done), 'repo', 'repos')} of "
        f"{len(found.systems)}: {_plural(files, 'file', 'files')} ranked, "
        f"{_plural(chosen, 'function', 'functions')} chosen"
    )
    if reading.reused:
        return text + ", and my earlier reading still holds."
    if reading.sent:
        return text + f", {reading.sent} read."
    return text + "."


def _counts(found: Mapped, reading: Reading, linked: Linked) -> dict[str, JsonValue]:
    looked = tried_of(linked.stored, "code") if linked.stored else None
    return {
        "text": explored_text(found, reading, linked),
        "link_state": explore_link.final_state(linked, found, reading)
        if linked.stored
        else None,
        "areas": list(looked.areas) if looked else [],
        "terms": list(looked.terms) if looked else [],
        "systems": [
            {"object": s.object, "state": s.state, "error": s.error}
            for s in found.systems
        ],
        "files": sum(len(i.files) for _, i in found.found),
        "functions": sum(len(i.symbols) for _, i in found.found),
        "touches": sum(len(i.touches) for _, i in found.found),
        "slices_read": reading.sent,
        "line_items_read": reading.items,
        "slices_dropped": reading.dropped,
        "questions_already_asked": reading.already_asked,
    }


async def _record_reading(session: Session, run: _Run, reading: Reading) -> None:
    if reading.run is not None:
        started, result = reading.run
        recorded = await explorations.record_run(
            session,
            org_id=run.cr.org_id,
            cr_id=run.cr.id,
            agent="LOGIQ",
            version=logiq.VERSION,
            model=logiq.EXPLORER.model,
            started_at=started,
            result=result,
        )
        await explorations.update_exploration(
            session, run.exploration.id, agent_run_id=recorded.id
        )
    if reading.notes is not None:
        await explorations.update_exploration(
            session,
            run.exploration.id,
            notes=[n.model_dump(mode="json") for n in reading.notes],
        )


def unasked_text(settled: dict[str, JsonValue]) -> str:
    """A held question the code settled, in the Conversation: nobody is asked it."""
    why = str(settled.get("why", "")).rstrip(".?! ")
    return f"I didn't ask \u201c{settled.get('question')}\u201d: the code settles it. {why}."


async def _findings(
    session: Session, cr: CrRow, found: Mapped, reading: Reading, linked: Linked
) -> None:
    texts = (
        [NO_CODE] if not found.systems and not _planning_only(found, reading) else []
    )
    texts += [
        f"I couldn't read {s.object}: {s.error}" for s in found.systems if s.error
    ]
    if linked.finding:
        texts.append(linked.finding)
    if (
        linked.stored
        and explore_link.final_state(linked, found, reading) == "not_linked"
    ):
        texts.append(explore_link.not_linked_text(linked))
    if reading.finding:
        texts.append(reading.finding)
    texts += [unasked_text(d) for d in reading.held_dropped if isinstance(d, dict)]
    for text in texts:
        await crs.add_event(
            session,
            cr.org_id,
            cr.id,
            NewEvent(type="finding", actor=LOGIQ, reason=text, data={"text": text}),
        )


async def _move_on(
    session: Session, cr: CrRow, before: set[str], asked: list[str]
) -> CrRow:
    """Out of ``exploring``, or of business review on a re-explore: a blocking question
    from the code waits for its answer (02 §2's moves, as a dispute's); otherwise an
    exploring CR goes on to business review, one status at a time."""
    bundle = await load(session, cr)
    new = [q for q in bundle.questions if q.id not in before]
    if any(q.blocking and q.status not in SETTLED for q in new):
        cr = await move(session, cr, "needs_clarification", actor=LOGIQ)
        if asked:
            cr = await move(session, cr, "awaiting_answers", actor=LOGIQ)
        return cr
    if cr.status != "exploring":
        return cr  # explored again from business review: it stays there
    for target in ("impact_mapped", "risk_assessed", "in_business_review"):
        cr = await move(session, cr, target, actor=LOGIQ)
    return cr


async def _open(session: Session, run: _Run) -> CrRow | None:
    """The CR, locked, while this run's exploration is still open: None once a cancel
    (ADR 0008 §6) closed it, so the job writes nothing more."""
    cr = await crs.get_cr(session, run.cr.id, for_update=True)
    rows = await explorations.list_explorations(session, run.cr.id)
    if cr is None or not any(
        r.id == run.exploration.id and r.ended_at is None for r in rows
    ):
        log.info(
            "agent.run_finished",
            cr_id=run.cr.id,
            outcome="skipped",
            error={"kind": "run_closed"},  # closed by someone else: a cancel
        )
        return None
    return cr


async def _store_state(
    session: Session, run: _Run, found: Mapped, reading: Reading, linked: Linked
) -> None:
    """The link's state once the Explorer has read: ``not_linked`` is known only now."""
    if linked.stored is None:
        return
    state = explore_link.final_state(linked, found, reading)
    if state != linked.stored.state:
        moved = linked.stored.model_copy(update={"state": state})
        await explorations.update_exploration(
            session, run.exploration.id, link=moved.model_dump(mode="json")
        )


async def _baselines(session: Session, run: _Run, bundle: Bundle) -> None:
    """ADR 0015 §3: the closed contracts this snapshot overlaps, by its chosen
    functions' exact refs, stored on it (``exploration.baselines``)."""
    row = next((e for e in bundle.explorations if e.id == run.exploration.id), None)
    found = coverage.baselines(bundle.cr, chosen_refs(row), bundle.closed)
    await explorations.update_exploration(
        session,
        run.exploration.id,
        baselines=[b.model_dump(mode="json") for b in found],
    )
    if found:
        log.info(
            "contract.overlap_found",
            cr_id=bundle.cr.id,
            outcome="ok",
            attrs={"baselines": len({(b.cr, b.version) for b in found})},
        )


async def _finish(run: _Run, found: Mapped, reading: Reading, linked: Linked) -> None:
    # intent and the premise are the requester's (``needs_authority`` false): no pick
    keys = [d.key for d in reading.drafts if d.needs_authority] + [authors.KEY]
    await areas.resolve(  # the Matcher's calls, before the ask transaction
        run.cr.org_id, run.cr.project_id, asking.keys_areas(keys)
    )
    async with session_scope() as session:
        cr = await _open(session, run)
        if cr is None:
            return  # Note: a cancelled reading's spend isn't recorded
        await _record_reading(session, run, reading)
        await _store_state(session, run, found, reading, linked)
        await _findings(session, cr, found, reading, linked)
        bundle = await load(session, cr)
        await _baselines(session, run, bundle)
        before = {q.id for q in bundle.questions}
        drafts = [
            *reading.drafts,
            *authors.drafts(bundle, explore_map.registry().line_url),
        ]
        asked = await asking.ask(session, cr, drafts) if drafts else []
        await explorations.finish(session, run.exploration.id, outcome="ok")
        # the questions this run wrote: Conversation shows them on this entry (CR-1060)
        written: list[JsonValue] = [
            q.id for q in (await load(session, cr)).questions if q.id not in before
        ]
        data: dict[str, JsonValue] = {
            **_counts(found, reading, linked),
            "question_ids": written,
            explore_read.HELD_DROPPED: reading.held_dropped,
        }
        await crs.add_event(
            session,
            cr.org_id,
            cr.id,
            NewEvent(type="explored", actor=LOGIQ, data=data),
        )
        bundle = await load(session, cr)
        await score(session, bundle, cr.fingerprint or current_fingerprint(bundle))
        if cr.status in REOPENS:
            await _move_on(session, cr, before, asked)
    await prototype.enqueue_if_needed(run.cr)  # after the commit (ADR 0012 §8.5)
    log.info(
        "cr.explored",
        cr_id=run.cr.id,
        outcome="ok",
        attrs={"systems": len(found.systems), "read": reading.sent},
    )


async def _fail(run: _Run, kind: str, reading: Reading | None = None) -> None:
    async with session_scope() as session:
        if await _open(session, run) is None:
            return
        if reading is not None:
            await _record_reading(session, run, reading)
        await explorations.finish(
            session, run.exploration.id, outcome="error", error_kind=kind
        )
        await crs.add_event(
            session,
            run.cr.org_id,
            run.cr.id,
            NewEvent(
                type="run_failed",
                actor=LOGIQ,
                reason="LOGIQ didn't finish exploring",
                data={"error_kind": kind, "stage": "explore"},
            ),
        )
    log.warning("cr.explored", cr_id=run.cr.id, outcome="error", error={"kind": kind})


async def _stage(run: _Run) -> None:
    states = await explore_map.wait(
        run.exploration.id, run.cr.org_id, run.cr.project_id
    )
    linked = await explore_link.link_repos(
        run.cr.id, run.exploration.id, states, run.trace_id
    )
    if linked.failed is not None:
        await _fail(run, linked.failed)
        return
    found = await explore_map.map_impact(
        run.cr.id, run.exploration.id, states, linked.repos
    )
    reading = await explore_read.read(
        found.card,
        found.found,
        current=found.current,
        prior=found.prior,
        events=found.events,
        trace_id=run.trace_id,
        items=linked.items,
        runs=found.runs,
    )
    if reading.failed is not None:
        await _fail(run, reading.failed, reading)
        return
    await _finish(run, found, reading, linked)


async def explore(
    *, cr_id: str, request_id: str | None = None, traceparent: str | None = None
) -> None:
    """The queue job. Safe to run twice: a CR outside the stage's statuses is left
    alone. Its logs carry the CR and the request that queued it (PRD 16)."""
    trace = {"request_id": request_id, "traceparent": traceparent}
    with (
        tracing.job("explore", traceparent, cr_id=cr_id) as trace_id,
        bound(cr_id=cr_id, request_id=request_id, trace_id=trace_id),
    ):
        run = await _start(cr_id, trace_id)
        if run is None:
            return
        try:
            await _sync(run, trace)  # inside: a Redis failure closes the run too
            await _stage(run)
        except asyncio.CancelledError:
            await asyncio.shield(_fail(run, "cancelled"))
            raise
        except Exception as error:
            await _fail(run, llm.failure_kind(error))
            raise
