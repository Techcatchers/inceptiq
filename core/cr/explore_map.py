"""The explore job's sync wait and map steps (ADR 0007 §2 steps 2 and 3): the code
repos' states, read in short transactions, each ``done`` repo's code index fetched at
its commit (ADR 0018 §4), and where the change lands in each, stored without source.
``explore`` runs them."""

import asyncio
import time
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import JsonValue

from core import index_store
from core.agents.logiq.schemas import Ambiguity
from core.blobs import BlobError
from core.cr import asking, explore_read, reread
from core.cr.bundle import CODE_KEY, Bundle, load
from core.cr.explore_read import Card
from core.cr.question_states import IN_FORCE
from core.cr.snapshot import System
from core.db import Session, session_scope
from core.db.cr_rows import AgentRunRow, CrRow, EventRow, ExplorationRow, SlotRow
from core.db.repos import connections, crs, explorations
from core.db.rows import RepoSync
from core.integrations import sync, sync_queue
from core.integrations.registry import Registry
from core.knowledge import impact

_clock = time.monotonic
_sleep = asyncio.sleep
"""The wait's clock and sleep: a test advances its own instead of waiting."""
POLL_S = 2.0
WAIT_S = sync.TIMEOUT_S + 60
READY_S = WAIT_S + index_store.FETCH_S
"""``wait`` at its longest: the syncs, then the repos' fetches, run at once (ADR 0018
§4), so one fetch's limit."""


MISSING = "the code index for this commit is missing; Sync now rebuilds it"


@dataclass(frozen=True)
class _Env:
    registry: Registry
    plan_embeddings: bool = False


_state: dict[str, _Env] = {}


def configure(registry: Registry, *, plan_embeddings: bool = False) -> None:
    """The worker's boot: the registry (which plugins hold code), and whether step 2b
    embeds the query for the planning ranking (ADR 0016 §7 P3)."""
    _state["env"] = _Env(registry, plan_embeddings)


def _env() -> _Env:
    try:
        return _state["env"]
    except KeyError:
        msg = "explore.configure() hasn't run: the worker configures it at boot"
        raise RuntimeError(msg) from None


def registry() -> Registry:
    return _env().registry


def plan_embeddings() -> bool:
    return _env().plan_embeddings


def repo_state(repo: RepoSync) -> System:
    state, error = "failed", repo.error or "the sync failed"
    if not repo.enabled:
        state, error = "blocked_on_access", "the connection is switched off"
    elif repo.health == "needs_reconnect":
        state, error = "blocked_on_access", "the connection needs a reconnect"
    elif repo.status in sync_queue.BUSY:
        state, error = repo.status, None
    elif repo.status in {"ok", "unchanged"} and repo.sha:
        state, error = "done", None
    elif repo.status is None:
        error = "the repo hasn't been synced"
    return System(
        connection_id=repo.connection_id,
        system=repo.plugin_id,
        object=repo.ref,
        state=state,
        commit=repo.sha if state == "done" else None,
        error=error,
        synced_at=repo.finished_at,
    )


async def _systems(project_id: uuid.UUID) -> list[System]:
    registry = _env().registry
    async with session_scope() as session:
        state = await connections.project_sync_state(session, project_id)
    # Note: code connections only (ADR 0007 §2); plan_facts joins later.
    return [repo_state(r) for r in state if sync_queue.is_code(registry, r.plugin_id)]


async def _store_systems(exploration_id: int, found: list[System]) -> None:
    async with session_scope() as session:
        await explorations.update_exploration(
            session,
            exploration_id,
            systems=[s.model_dump(mode="json") for s in found],
        )


async def text_db(org_id: uuid.UUID, project_id: uuid.UUID, system: System) -> Path:
    """``system``'s code index at its commit, from this worker's cache or the bucket
    (under ``org_id``'s prefix, ADR 0018 P.5).

    Raises:
        index_store.IndexMissing: No index for that commit.
        BlobError: Storage failed.
    """
    return await index_store.fetch(
        str(org_id),
        str(project_id),
        str(system.connection_id),
        system.object,
        system.commit or "",
    )


def unindexed(system: System, exc: Exception) -> System:
    """``system`` failed for its index, with the stated text (ADR 0018 §4)."""
    error = MISSING
    if isinstance(exc, BlobError):
        error = f"the code index couldn't be read from storage ({exc.kind})"
    return system.model_copy(update={"state": "failed", "commit": None, "error": error})


async def _indexed_one(
    org_id: uuid.UUID, project_id: uuid.UUID, system: System
) -> System:
    if system.state != "done":
        return system
    try:
        await text_db(org_id, project_id, system)
    except (index_store.IndexMissing, BlobError) as exc:
        return unindexed(system, exc)
    return system


async def _indexed(
    org_id: uuid.UUID, project_id: uuid.UUID, found: list[System]
) -> list[System]:
    """Each ``done`` repo's index fetched once, all at once (each within
    ``FETCH_S``), before the Linker and the map read it; one that can't be is failed."""
    fetched = (_indexed_one(org_id, project_id, s) for s in found)
    return list(await asyncio.gather(*fetched))


async def wait(
    exploration_id: int, org_id: uuid.UUID, project_id: uuid.UUID
) -> list[System]:
    """Until no repo is queued or running; one still busy at ``WAIT_S`` is failed.
    Then each ``done`` repo's code index is fetched; one missing is failed."""
    deadline = _clock() + WAIT_S
    last: list[System] | None = None
    while True:
        found = await _systems(project_id)
        busy = any(s.state in sync_queue.BUSY for s in found)
        if busy and _clock() >= deadline:
            late = "the sync didn't finish in time"
            found = [
                s.model_copy(update={"state": "failed", "error": late})
                if s.state in sync_queue.BUSY
                else s
                for s in found
            ]
            busy = False
        if not busy:
            found = await _indexed(org_id, project_id, found)
        if found != last:
            await _store_systems(exploration_id, found)
            last = found
        if not busy:
            return found
        await _sleep(POLL_S)


@dataclass(frozen=True)
class Mapped:
    systems: list[System]
    found: list[tuple[System, impact.Impact]]
    """With source, for the read step only."""
    card: Card
    current: ExplorationRow
    prior: list[ExplorationRow]
    events: list[EventRow]
    runs: list[AgentRunRow] = field(default_factory=list[AgentRunRow])
    """The CR's agent runs: which Explorer read each prior reading."""


def _listed(value: JsonValue) -> list[JsonValue]:
    return value if isinstance(value, list) else []


def held_questions(bundle: Bundle) -> tuple[Ambiguity, ...]:
    """The newest Clarifier finding's questions still to judge against the code (LOGIQ
    0.12.0): none the CR has already, nor one an explore since that finding settled;
    each under the key it is asked by (``asking.draft``: never ``request.premise``,
    the Explorer's own). The newest finding wins: a re-read that no longer raises a
    question has read it as settled."""
    finding = next(
        (
            e
            for e in reversed(bundle.events)
            if e.type == "finding" and explore_read.HELD_QUESTIONS in e.data
        ),
        None,
    )
    if finding is None:
        return ()
    has = {q.key for q in bundle.questions}
    settled = {
        str(d.get("key"))
        for e in bundle.events
        if e.type == "explored" and e.id > finding.id
        for d in _listed(e.data.get(explore_read.HELD_DROPPED, []))
        if isinstance(d, dict)
    }
    found = [
        a.model_copy(update={"key": asking.draft(a).key})
        for h in _listed(finding.data[explore_read.HELD_QUESTIONS])
        if (a := Ambiguity.model_validate(h))
    ]
    return tuple(a for a in found if a.key not in has and a.key not in settled)


def explorer_card(bundle: Bundle, slots: Sequence[SlotRow]) -> Card:
    """The card the Explorer reads. Questions about the code (``code.*``, such as an
    author's membership) are left out, so no git author's name reaches the model."""
    understood = next(
        (
            str(e.data["understood"])
            for e in reversed(bundle.events)
            if e.type == "finding" and isinstance(e.data.get("understood"), str)
        ),
        None,
    )
    behaviour = [q for q in bundle.questions if not q.key.startswith(CODE_KEY)]
    in_force = [
        (q.key, d)
        for q in behaviour
        if (d := bundle.decisions.get(q.decision_id or "")) and d.status in IN_FORCE
    ]
    decided = [(k, d.value) for k, d in in_force]
    # A premise question answered (LOGIQ 0.9.0): the request's claim about today was
    # wrong, so its echoes (the understood text, ``change.from``) leave the card; the
    # requester's answer, in the decisions, says what changes (CR-1062, 23 Nov).
    if any(k == explore_read.PREMISE_KEY for k, _ in decided):
        understood = None
        slots = [s for s in slots if s.slot != "change.from"]
    waiting = held_questions(bundle)
    text = explore_read.card_text(
        understood,
        [(s.slot, s.value) for s in slots],
        decided,
        [(q.key, q.text) for q in behaviour],
    )
    asked = frozenset(q.key for q in behaviour)
    through = reread.read_through(bundle.events)
    replies = tuple(
        r for i, r in reread.owner_replies(bundle.cr, bundle.events) if i <= through
    )
    return Card(
        request=bundle.cr.text,
        text=text,
        asked=asked,
        replies=replies,
        held=waiting,
        since=max((d.decided_at for _, d in in_force), default=None),
    )


async def card_query(session: Session, cr: CrRow) -> tuple[Card, str]:
    """The Explorer's card, and the query that ranks the code: the request and the
    card's filled slots."""
    slots = await crs.list_slots(session, cr.id)
    card = explorer_card(await load(session, cr), slots)
    query = " ".join([cr.text, *(s.value for s in slots if s.value)])
    return card, query


def _stored(found: impact.Impact) -> impact.Impact:
    """The impact as Postgres keeps it: no function body (ADR 0005)."""
    bare = [s.model_copy(update={"source": None}) for s in found.symbols]
    return found.model_copy(update={"symbols": bare})


async def map_impact(
    cr_id: str,
    exploration_id: int,
    found: list[System],
    links: Mapping[str, impact.RepoLink] | None = None,
) -> Mapped:
    """Rank each ``done`` repo, with LOGIQ's Linker's areas and terms for it when
    ``links`` holds them (by repo, ADR 0016 §2), and store the snapshot. ``wait``
    fetched every ``done`` repo's index; one that is gone now is failed here too."""
    out: list[System] = []
    mapped: list[tuple[System, impact.Impact]] = []
    async with session_scope() as session:
        cr = await crs.get_cr(session, cr_id)
        assert cr is not None  # noqa: S101 - nothing deletes a CR
        card, query = await card_query(session, cr)
        hop = impact.stored_graph(session, cr.project_id)
        for system in found:
            db = None
            if system.state == "done":
                try:
                    db = await text_db(cr.org_id, cr.project_id, system)
                except (index_store.IndexMissing, BlobError) as exc:
                    system = unindexed(system, exc)  # noqa: PLW2901 - the stored state
            out.append(system)
            if db is None:
                continue
            touched = await impact.what_it_touches(
                db,
                query,
                hop,
                repo=system.object,
                commit=system.commit or "",
                link=(links or {}).get(system.object),
            )
            ids = await explorations.node_ids(
                session, cr.project_id, [s.ref for s in touched.symbols]
            )
            symbols = [
                s.model_copy(update={"node_id": ids.get(s.ref)})
                for s in touched.symbols
            ]
            tests = await explorations.test_calls(
                session, cr.project_id, [s.ref for s in touched.symbols]
            )
            calls = [impact.CallInTest(ref=r, path=p, via=v) for r, p, v in tests]
            done = touched.model_copy(update={"symbols": symbols, "test_calls": calls})
            mapped.append((system, done))
        stored = [
            {
                "connection_id": str(s.connection_id),
                "impact": _stored(i).model_dump(mode="json"),
            }
            for s, i in mapped
        ]
        await explorations.update_exploration(
            session,
            exploration_id,
            systems=[s.model_dump(mode="json") for s in out],
            impact=stored,  # pyright: ignore[reportArgumentType] - JSON
        )
        prior = await explorations.list_explorations(session, cr.id)
        current = next(r for r in prior if r.id == exploration_id)
        events = await crs.list_events(session, cr.id)
        runs = await crs.list_runs(session, cr.id)
    return Mapped(out, mapped, card, current, prior, events, runs)
