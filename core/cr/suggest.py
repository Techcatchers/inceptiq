"""Grounded starter suggestions (ADR 0009): a queue job on the ``inceptiq`` queue,
keyed ``suggest:<project_id>``, so a project never runs two at once.

1. **Trigger:** ``sync`` calls :func:`on_synced` after a resource settles ``ok``; the
   API calls :func:`enqueue` after a scope drops a resource, and with ``force`` on
   Refresh. Never on page load, never by the worker's ``recover``.
2. **Coalesce:** the job polls every ``POLL_S`` until none of the project's resources
   is queued or running, for at most ``WAIT_S``; at the limit it exits, and the next
   settle enqueues again. Six models finishing together make one run.
3. **Unchanged:** the graph version (``{<connection_id>:<ref>: sha}`` of every in-scope
   resource that is ``ok`` or ``unchanged``) equal to the stored rows' ``snapshot``
   exits with no model call, unless forced.
4. **Run:** the digest (``core.knowledge.digest``), LOGIQ's Suggester, the grounding
   check (:func:`grounded`) per suggestion, then one transaction: the ``agent_run``
   row, the live-node check, and ``suggestions.replace``.
5. **Moved:** if the version moved during the run, one more pass (at most two), which
   closes the window where a settle's enqueue was refused by this job's key.

``suggest.run`` is logged per pass with counts only, never a suggestion's text, a
name or a formula (PRD 16).
"""

import asyncio
import re
import time
import unicodedata
import uuid
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime

from core import llm, queue, tracing
from core.agents.logiq import suggester
from core.agents.logiq.agent import VERSION
from core.agents.logiq.schemas import Suggestion
from core.agents.runtime.run import SchemaInvalidError, run
from core.db import Session, session_scope
from core.db.cr_rows import Json, NewSuggestion, RunResult
from core.db.repos import connections, explorations, profile, suggestions
from core.db.repos import plan as plan_repo
from core.db.rows import RepoSync
from core.integrations import sync_queue
from core.knowledge import digest
from core.knowledge.digest import Digest
from core.logging import bound, get_logger

POLL_S = 5.0
WAIT_S = 240.0
PASSES = 2
MARGIN_S = 30
TIMEOUT_S = (
    PASSES * (int(WAIT_S) + 2 * llm.worst_case_s(suggester.SUGGESTER.model)) + MARGIN_S
)
"""Each pass's wait, then its reply and its one retry at the alias's worst case."""
AGENT = "LOGIQ.suggester"
"""``agent_run.agent`` of the Suggester's runs, which ``suggestions.last_run`` reads."""
HEARTBEAT_S = 60
SETTLED = ("ok", "unchanged")
_clock = time.monotonic
_sleep = asyncio.sleep
"""The wait's clock and sleep: a test advances its own instead of waiting."""
log = get_logger("core.cr.suggest")


def key(project_id: uuid.UUID | str) -> str:
    return f"suggest:{project_id}"


def version(state: Sequence[RepoSync]) -> Json:
    """The graph version: each in-scope resource of a switched-on connection that is
    ``ok`` or ``unchanged``."""
    return {
        f"{r.connection_id}:{r.ref}": r.sha
        for r in state
        if r.enabled and r.status in SETTLED and r.sha
    }


async def _state(project_id: uuid.UUID) -> list[RepoSync]:
    async with session_scope() as session:
        return await connections.project_sync_state(session, project_id)


async def wait(project_id: uuid.UUID) -> Json | None:
    """The version once no resource is queued or running; ``None`` at ``WAIT_S``."""
    deadline = _clock() + WAIT_S
    while True:
        state = await _state(project_id)
        if not any(r.status in sync_queue.BUSY for r in state):
            return version(state)
        if _clock() >= deadline:
            return None
        await _sleep(POLL_S)


_FIGURE = re.compile(r"\w*\d[\w.,]*")
"""A whole token holding a digit: 8, 1.5, 300,000, Q2, FY27, v2."""


def figures(text: str) -> set[str]:
    """The tokens of ``text`` that hold a digit, NFKC-normalised (so ``²``, ``½`` and a
    fullwidth digit read as the digits they are) and casefolded. ``Q2`` must be quoted
    as ``Q2``: a bare ``2`` doesn't vouch for it, nor ``Q2`` for a bare ``2``."""
    plain = unicodedata.normalize("NFKC", text).casefold()
    return {t.rstrip(".,") for t in _FIGURE.findall(plain)}


def grounded(suggestion: Suggestion, found: Digest) -> str | None:
    """ADR 0009 §4, in code: ``None`` when the suggestion holds, else why it is dropped:
    ``refs`` (a handle the digest didn't send), ``numbers`` (a token with a digit that
    no cited entry's name, formula excerpt, signature or parent writes) or ``other``
    (a tag character)."""
    cited = [found.entries.get(h) for h in suggestion.cites]
    if any(e is None for e in cited):
        return "refs"
    allowed = {
        n for e in cited if e for n in figures(f"{e.quotable}\n{e.parent or ''}")
    }
    words = (suggestion.text, suggestion.why)
    if set().union(*(figures(t) for t in words)) - allowed:
        return "numbers"
    if any(c in t for t in words for c in "<>"):
        return "other"
    return None


@dataclass
class Counts:
    generated: int = 0
    kept: int = 0
    dropped_refs: int = 0
    dropped_numbers: int = 0
    dropped_dismissed: int = 0
    dropped_other: int = 0
    forced: bool = False


def screen(
    suggested: Sequence[Suggestion], found: Digest, counts: Counts
) -> list[NewSuggestion]:
    """The suggestions that pass :func:`grounded`, the second of two with the same text
    dropped, each with its cites as Home shows them; counts the drops."""
    kept: list[NewSuggestion] = []
    seen: set[str] = set()
    counts.generated += len(suggested)
    for s in suggested:
        reason = grounded(s, found)
        same = " ".join(s.text.casefold().split())
        if reason is None and same in seen:
            reason = "other"
        if reason is not None:
            field = f"dropped_{reason}"
            setattr(counts, field, getattr(counts, field) + 1)
            continue
        seen.add(same)
        entries = [found.entries[h] for h in dict.fromkeys(s.cites)]
        cites: list[Json] = [
            {"ref": e.ref, "kind": e.kind, "label": e.label, "parent": e.parent}
            for e in entries
        ]
        kept.append(
            NewSuggestion(
                text=s.text, change_type=s.change_type, why=s.why, cites=cites
            )
        )
    return kept


async def _read(project_id: uuid.UUID) -> tuple[uuid.UUID, Digest | None] | None:
    """The org and the project's digest; ``None`` when the org or project is gone."""
    async with session_scope() as session:
        org = await profile.get_org(session)
        if (
            org is None
            or await profile.get_project(session, org.id, project_id) is None
        ):
            return None
        on = [
            c.id
            for c in await connections.list_connections(session, project_id)
            if c.enabled
        ]  # a switched-off connection keeps its graph, but isn't suggested from
        plan = await plan_repo.plan_graph(session, project_id, connections=on)
        files = await suggestions.code_files(session, project_id, connections=on)
    return org.id, await asyncio.to_thread(digest.build, plan, files)


def _result(
    outcome: str,
    meter: llm.Meter | None,
    trace_id: str,
    *,
    error_kind: str | None = None,
    prompt_hash: str | None = None,
) -> RunResult:
    return RunResult(
        outcome=outcome,
        trace_id=trace_id,
        error_kind=error_kind,
        prompt_hash=prompt_hash,
        purpose="suggest",
        **(meter or llm.Meter()).spent(),
    )


@dataclass(frozen=True)
class _Pass:
    project_id: uuid.UUID
    org_id: uuid.UUID
    snapshot: Json
    trace_id: str
    started: datetime


async def _record_in(session: Session, p: _Pass, result: RunResult) -> uuid.UUID:
    recorded = await explorations.record_run(
        session,
        org_id=p.org_id,
        cr_id=None,
        project_id=p.project_id,
        agent=AGENT,
        version=VERSION,
        model=suggester.SUGGESTER.model,
        started_at=p.started,
        result=result,
    )
    return recorded.id


async def _record(p: _Pass, result: RunResult) -> uuid.UUID:
    async with session_scope() as session:
        return await _record_in(session, p, result)


async def _store(
    p: _Pass, result: RunResult, kept: list[NewSuggestion], counts: Counts
) -> None:
    """One transaction: the run, the live-node check, the replace."""
    async with session_scope() as session:
        run_id = await _record_in(session, p, result)
        refs = {str(c["ref"]) for s in kept for c in s.cites}
        live = await suggestions.live_refs(session, p.project_id, refs)
        alive = [s for s in kept if suggestions.cited_refs(s.cites) <= live]
        counts.dropped_refs += len(kept) - len(alive)
        counts.dropped_dismissed += await suggestions.replace(
            session,
            org_id=p.org_id,
            project_id=p.project_id,
            agent_run_id=run_id,
            snapshot=p.snapshot,
            new=alive,
        )
        counts.kept = len(alive) - counts.dropped_dismissed


async def _generate(p: _Pass, found: Digest, counts: Counts) -> None:
    """The Suggester's one run (with the runtime's one retry) and the store. A twice
    invalid reply is recorded and leaves the stored suggestions as they were; a
    provider error is recorded and raised."""
    prompt = suggester.instruction()
    with llm.metered() as meter:  # a failed call's tries too
        try:
            result = await run(
                suggester.SUGGESTER, prompt.text, suggester.message(found.text)
            )
        except SchemaInvalidError as error:
            log.warning("agent.schema_invalid", outcome="error", attrs={"agent": AGENT})
            await _record(
                p,
                _result(
                    "schema_invalid",
                    error.meter,
                    p.trace_id,
                    error_kind="schema_invalid",
                    prompt_hash=prompt.prompt_hash,
                ),
            )
            raise
        except BaseException as error:  # a provider error, or the job's timeout or stop
            failed = _result(
                "error", meter, p.trace_id, error_kind=llm.failure_kind(error)
            )
            await asyncio.shield(_record(p, failed))
            raise
    kept = screen(result.output.suggestions, found, counts)
    ok = _result("ok", result.meter, p.trace_id, prompt_hash=prompt.prompt_hash)
    await _store(p, ok, kept, counts)


def _log(
    outcome: str, counts: Counts, reason: str | None = None, error: str | None = None
) -> None:
    """One ``suggest.run``: counts and a fixed reason or error kind, nothing else."""
    attrs: dict[str, object] = asdict(counts)
    if reason:
        attrs["reason"] = reason
    if error is None:
        log.info("suggest.run", outcome=outcome, attrs=attrs)
    else:
        log.error("suggest.run", outcome=outcome, attrs=attrs, error={"kind": error})


async def _pass(
    project_id: uuid.UUID, snapshot: Json, *, forced: bool, trace_id: str
) -> None:
    counts = Counts(forced=forced)
    read = await _read(project_id)
    org_id, found = read if read else (None, None)
    if org_id is None or found is None:
        _log("skipped", counts, reason="too_small" if read else "no_project")
        return
    p = _Pass(project_id, org_id, snapshot, trace_id, datetime.now(UTC))
    try:
        await _generate(p, found, counts)
    except SchemaInvalidError:
        _log("error", counts, error="schema_invalid")
        return
    except BaseException as error:  # a cancel or timeout too: Home then shows failed
        _log("error", counts, error=type(error).__name__)
        raise
    _log("ok", counts)


async def suggest(
    *,
    project_id: str,
    force: bool = False,
    request_id: str | None = None,
    traceparent: str | None = None,
) -> None:
    """The queue job. Safe to run twice: an unchanged graph makes no model call."""
    pid = uuid.UUID(project_id)
    with (
        tracing.job("suggest", traceparent) as trace_id,
        bound(project_id=project_id, request_id=request_id, trace_id=trace_id),
    ):
        for _ in range(PASSES):
            snapshot = await wait(pid)
            if snapshot is None:
                _log("skipped", Counts(forced=force), reason="syncs_busy")
                return
            async with session_scope() as session:
                stored = await suggestions.stored_snapshot(session, pid)
            if not force and snapshot == stored:
                _log("skipped", Counts(), reason="unchanged")
                return
            await _pass(pid, snapshot, forced=force, trace_id=trace_id)
            force = False
            if version(await _state(pid)) == snapshot:
                return


async def enqueue(
    project_id: uuid.UUID | str,
    *,
    force: bool = False,
    request_id: str | None = None,
    traceparent: str | None = None,
) -> bool:
    """Queue the job for the project; false when one is already queued or running."""
    return await queue.enqueue(
        suggest,
        key=key(project_id),
        timeout_s=TIMEOUT_S,
        heartbeat_s=HEARTBEAT_S,
        project_id=str(project_id),
        force=force,
        request_id=request_id,
        traceparent=traceparent,
    )


async def on_synced(
    project_id: uuid.UUID, request_id: str | None, traceparent: str | None
) -> None:
    """``sync``'s hook (injected at the worker's boot, so ``core.integrations`` never
    imports ``core.cr``), with the sync's request and trace. A refused key is fine:
    the job already queued or running waits for this settle anyway."""
    await enqueue(project_id, request_id=request_id, traceparent=traceparent)
