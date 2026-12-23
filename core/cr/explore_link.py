"""The explore job's step 2b (ADR 0016 §1, §4): LOGIQ's Linker, between the wait and the
map, with no transaction open while it answers. It reads the request, the card and
each ``done`` repo's map (built by code from the index), and returns areas and terms;
code checks every ref against the maps and every term against the repo's own index,
so the map step only ever ranks with inputs that exist.

A stored link is reused while ``input_hash`` (the query, the replies read and the
Linker's version and prompt) and every repo's commit match, so a re-explore that changes neither costs no call. Two invalid
replies are a finding and the step goes on with the request's own words; a provider
error fails the job (``linker:<kind>``), and Retry runs it again. It never asks.
The planning models' maps and their ranking (``link.plan``) are ``explore_plan``'s.
"""

import asyncio
import hashlib
import uuid
from collections.abc import Sequence
from contextlib import closing
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from core import index_store, llm
from core.agents.logiq import linker
from core.agents.logiq.agent import Slice
from core.agents.runtime.run import SchemaInvalidError, run
from core.blobs import BlobError
from core.codetext import TextIndex, terms
from core.cr import explore_map, explore_plan
from core.cr.explore_read import Card, Reading
from core.cr.impact_schemas import LinkState
from core.cr.snapshot import (
    Link,
    LinkedArea,
    LinkedSystem,
    Mapped,
    System,
    link,
    not_linked,
    tried_of,
)
from core.cr.stage_words import and_list
from core.db import session_scope
from core.db.cr_rows import ExplorationRow, RunResult
from core.db.repos import crs, explorations
from core.db.repos import plan as plan_repo
from core.db.rows import PlanGraph
from core.knowledge import repo_map
from core.knowledge.impact import LinkArea, RepoLink
from core.knowledge.repo_map import MAP_CHARS
from core.knowledge.system_map import SystemMap
from core.logging import get_logger

LINKER_S = 2 * llm.worst_case_s(linker.LINKER.model)
"""The Linker's longest call: the reply and its one retry, each its alias's timeout
times every try."""
QUERY_TERMS = 24
"""The request's words kept on the link, for ``tried``: as many as the Linker's terms."""
TEXT_ONLY = (
    "LOGIQ couldn't link your words to the code, so it searched with them as written"
)
log = get_logger("core.cr.explore")


@dataclass
class Linked:
    """What step 2b hands the map, and what the finish needs."""

    repos: dict[str, RepoLink] = field(default_factory=dict[str, RepoLink])
    """By repo: the checked areas and kept terms ``what_it_touches`` fuses."""
    stored: Link | None = None
    """None when no repo was ``done`` and indexed, so there was nothing to link."""
    query: str = ""
    finding: str | None = None
    failed: str | None = None
    """``linker:<kind>``: a provider error, so the job fails and Retry re-runs it."""
    reused: bool = False
    items: list[Slice] = field(default_factory=list[Slice])
    """The linked line items' formulas, for the Explorer (``explore_plan.line_items``)."""


@dataclass(frozen=True)
class _Inputs:
    org_id: uuid.UUID
    card: Card
    query: str
    maps: list[SystemMap]
    dbs: dict[str, Path]
    prior: list[ExplorationRow]
    project_id: uuid.UUID
    graph: PlanGraph


def input_hash(query: str, card: Card) -> str:
    """sha256 of the query (the request and the slot values), the replies read, and
    the Linker's version and prompt, so a prompt fix reaches a stored link."""
    agent = f"{linker.LINKER.version} {linker.instruction().prompt_hash}"
    replies = (f"{r.at.isoformat()} {r.text}" for r in card.replies)
    said = "\n".join([agent, query, *replies])
    return hashlib.sha256(said.encode()).hexdigest()


async def _inputs(cr_id: str, found: Sequence[System]) -> _Inputs:
    """The card, the query, each ``done``, indexed repo's map and each planning
    model's (after the code's, within what they leave), in one short read."""
    async with session_scope() as session:
        cr = await crs.get_cr(session, cr_id)
        assert cr is not None  # noqa: S101 - nothing deletes a CR
        card, query = await explore_map.card_query(session, cr)
        held: list[tuple[System, Path, list[repo_map.MapNode]]] = []
        for system in found:
            if system.state != "done":
                continue
            try:  # wait fetched it: a cache hit
                db = await explore_map.text_db(cr.org_id, cr.project_id, system)
            except index_store.IndexMissing, BlobError:
                continue  # gone since: map_impact fails it, with the stated text
            nodes = await repo_map.load(
                session, cr.project_id, system.connection_id, system.object
            )
            held.append((system, db, nodes))
        prior = await explorations.list_explorations(session, cr.id)
        graph = await plan_repo.plan_graph(session, cr.project_id)
    budget = MAP_CHARS // max(len(held), 1)
    # The index reads run off the event loop, as ``impact`` reads the same index.
    readmes = await asyncio.gather(
        *(asyncio.to_thread(repo_map.readme, db) for _, db, _ in held)
    )
    maps = [
        repo_map.render(s.object, s.commit or "", nodes, readme, budget)
        for (s, _, nodes), readme in zip(held, readmes, strict=True)
    ]
    maps += explore_plan.maps(graph, maps)
    dbs = {s.object: db for s, db, _ in held}
    return _Inputs(cr.org_id, card, query, maps, dbs, prior, cr.project_id, graph)


def reusable(
    prior: Sequence[ExplorationRow], digest: str, commits: dict[str, str]
) -> Link | None:
    """The newest stored link made from the same words at the same commits; a
    ``text_only`` one (two refused replies) is asked again, never reused."""
    for row in prior:
        stored = link(row)
        if stored and stored.input_hash == digest and stored.commits == commits:
            return stored if stored.state != "text_only" else None
    return None


def kept_terms(words: Sequence[str], db: Path) -> tuple[list[str], int]:
    """The Linker's terms, split as the index splits them, that this repo holds."""
    split = list(dict.fromkeys(w for t in words for w in terms(t)))
    with closing(TextIndex(db)) as ix:
        held = ix.vocabulary(split)
    kept = [w for w in split if w in held]
    return kept, len(split) - len(kept)


def repo_links(stored: Link, maps: Sequence[SystemMap]) -> dict[str, RepoLink]:
    """The stored areas, resolved against the maps sent, as ``what_it_touches`` reads
    them."""
    by_object = {m.object: m for m in maps}
    out: dict[str, RepoLink] = {}
    for repo in stored.code:
        found = by_object.get(repo.object)
        if found is None:
            continue
        areas: list[LinkArea] = []
        for a in repo.areas:
            r = repo_map.resolve(found, a.refs)
            areas.append(
                LinkArea(n=a.n, files=r.files, functions=r.functions, dirs=r.dirs)
            )
        out[repo.object] = RepoLink(areas=areas, terms=repo.terms)
    return out


def _stored(
    inputs: _Inputs,
    digest: str,
    output: linker.LinkerOutput | None,
    near: explore_plan.Near | None,
) -> Link:
    """The link to store, with the planning ranking; with no valid reply, each system
    with no area and no term."""
    split = linker.split(output, inputs.maps) if output else linker.Split()
    found: list[LinkedSystem] = []
    for m in (m for m in inputs.maps if m.kind == "code"):
        kept, dropped = (
            kept_terms(output.terms, inputs.dbs[m.object]) if output else ([], 0)
        )
        areas = [
            LinkedArea(n=a.n, label=a.label, refs=a.refs, why=a.why)
            for a in split.areas.get(m.object, [])
        ]
        found.append(
            LinkedSystem(
                kind="code",
                object=m.object,
                tier=m.tier,
                areas=areas,
                terms=kept,
                terms_dropped=dropped,
                refs_dropped=0,
            )
        )
    found += explore_plan.systems(inputs.graph, inputs.maps, split, output)
    if found:  # counted on the first
        found[0] = found[0].model_copy(update={"refs_dropped": split.refs_dropped})
    made = Link(
        input_hash=digest,
        commits=explore_plan.pinned(inputs.maps, inputs.graph),
        agent_run_id=None,
        systems=found,
        state="linked" if output else "text_only",
        at=datetime.now(UTC),
        query_terms=list(dict.fromkeys(terms(inputs.query)))[:QUERY_TERMS],
    )
    return explore_plan.ranked(made, inputs.graph, inputs.query, near)


def _result(
    outcome: str, kind: str | None, meter: llm.Meter | None, trace: str
) -> RunResult:
    return RunResult(
        outcome=outcome,
        error_kind=kind,
        trace_id=trace,
        prompt_hash=linker.instruction().prompt_hash,
        purpose="link",
        **(meter or llm.Meter()).spent(),
    )


async def _ask(
    inputs: _Inputs, trace_id: str
) -> tuple[linker.LinkerOutput | None, RunResult]:
    """One Linker call: its output, or None for two invalid replies. A provider error
    raises, with the run to record attached."""
    card = inputs.card
    check, last = linker.checks(card.request, card.text, card.replies, inputs.maps)
    log.info("agent.run_started", outcome="ok", attrs={"agent": crs.LINKER})
    try:
        done = await run(
            linker.LINKER,
            linker.instruction().text,
            linker.message(card.request, card.text, card.replies, inputs.maps),
            check=check,
            last=last,
        )
    except SchemaInvalidError as error:
        log.warning(
            "agent.schema_invalid", outcome="error", attrs={"agent": crs.LINKER}
        )
        return None, _result("schema_invalid", "schema_invalid", error.meter, trace_id)
    log.info(
        "agent.run_finished",
        outcome="ok",
        attrs={"agent": crs.LINKER, "attempts": done.attempts},
    )
    return done.output, _result("ok", None, done.meter, trace_id)


async def _save(
    inputs: _Inputs,
    exploration_id: int,
    cr_id: str,
    stored: Link | None,
    ran: tuple[datetime, RunResult] | None,
) -> Link | None:
    """The run (for its spend) and the link, in one transaction. A failed call stores
    no link, so Retry asks again rather than reusing nothing."""
    async with session_scope() as session:
        if ran is not None:
            recorded = await explorations.record_run(
                session,
                org_id=inputs.org_id,
                cr_id=cr_id,
                agent=crs.LINKER,
                version=linker.LINKER.version,
                model=linker.LINKER.model,
                started_at=ran[0],
                result=ran[1],
            )
            if stored is not None:
                stored = stored.model_copy(update={"agent_run_id": recorded.id})
        if stored is not None:
            await explorations.update_exploration(
                session, exploration_id, link=stored.model_dump(mode="json")
            )
    return stored


def _log(stored: Link, reused: bool) -> None:
    log.info(
        "cr.linked",
        outcome="ok",
        attrs={
            "state": stored.state,
            "reused": reused,
            "systems": len(stored.systems),
            "tiers": sorted({r.tier for r in stored.systems}),
            "areas": sum(len(r.areas) for r in stored.systems),
            "terms": sum(len(r.terms) for r in stored.systems),
            "terms_dropped": sum(r.terms_dropped for r in stored.systems),
            "refs_dropped": sum(r.refs_dropped for r in stored.systems),
            "plan": stored.plan.chosen_by if stored.plan else None,
        },
    )


async def link_repos(
    cr_id: str, exploration_id: int, found: Sequence[System], trace_id: str
) -> Linked:
    """Step 2b. Never raises for the model: a provider error is ``failed``, two
    invalid replies a finding."""
    inputs = await _inputs(cr_id, found)
    if not inputs.maps:
        return Linked(query=inputs.query)
    digest = input_hash(inputs.query, inputs.card)
    commits = explore_plan.pinned(inputs.maps, inputs.graph)
    if (kept := reusable(inputs.prior, digest, commits)) is not None:
        await _save(inputs, exploration_id, cr_id, kept, None)
        _log(kept, reused=True)
        return Linked(
            repo_links(kept, inputs.maps),
            kept,
            inputs.query,
            reused=True,
            items=explore_plan.line_items(inputs.graph, kept.plan),
        )
    near = await explore_plan.nearest(inputs.graph, inputs.project_id, inputs.query)
    started = datetime.now(UTC)
    with llm.metered() as meter:  # a failed call's tries too
        try:
            output, result = await _ask(inputs, trace_id)
        except asyncio.CancelledError:
            raise
        except Exception as error:  # noqa: BLE001 - a provider failure is a ledger fact
            kind = llm.failure_kind(error)
            failed = _result("error", kind, meter, trace_id)
            await _save(inputs, exploration_id, cr_id, None, (started, failed))
            log.warning("cr.linked", outcome="error", error={"kind": kind})
            return Linked(query=inputs.query, failed=f"linker:{kind}")
    made = await asyncio.to_thread(_stored, inputs, digest, output, near)
    stored = await _save(inputs, exploration_id, cr_id, made, (started, result)) or made
    _log(stored, reused=False)
    return Linked(
        repo_links(stored, inputs.maps),
        stored,
        inputs.query,
        finding=None if output else TEXT_ONLY,
        items=explore_plan.line_items(inputs.graph, stored.plan),
    )


# -- the finish (ADR 0016 §3): linked or not, and what code says when it isn't ------

_SHOWN = 6
"""The words the not-linked message names, at most, of each kind."""


def final_state(
    linked: Linked, found: explore_map.Mapped, reading: Reading
) -> LinkState:
    """``not_linked`` when a repo was read but no chosen function survived LOGIQ's
    reading; else ``text_only`` when the Linker's replies were refused; else
    ``linked``."""
    out = frozenset(n.ref for n in reading.notes or () if n.changes == "unlikely")
    read = [Mapped(connection_id=s.connection_id, impact=i) for s, i in found.found]
    if not_linked(read, out):
        return "not_linked"
    return (
        linked.stored.state
        if linked.stored and linked.stored.state != "not_linked"
        else "linked"
    )


def not_linked_text(linked: Linked) -> str:
    """Written by code, never a question: what INCEPTIQ searched and looked at."""
    text = "INCEPTIQ couldn't link this to the connected code."
    if linked.stored is None:
        return text
    found = tried_of(linked.stored, "code")
    repos = [r.object for r in linked.stored.code]
    searched = f" It searched {and_list(repos)}"
    if found.query_terms:
        searched += f" for your words ({', '.join(found.query_terms[:_SHOWN])})"
    if found.terms:
        searched += f" and for the code's ({', '.join(found.terms[:_SHOWN])})"
    labels = and_list(found.areas)
    return text + searched + (f", and looked at {labels}." if labels else ".")
