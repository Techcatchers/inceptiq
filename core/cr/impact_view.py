"""The Impact tab (ADR 0007 §6): the snapshot's structure, LOGIQ's reading of it, and each
file's owners, tests and churn read now. No source text ever reaches it.

Links come from the code plugin: the api passes ``registry.line_url`` to :func:`impact`.
Core never builds a vendor's URL (AGENTS.md rule 9).
"""

from collections.abc import Callable
from dataclasses import dataclass

from core.agents.logiq.schemas import FunctionNote
from core.cr import impact_areas, impact_plan, signed_view
from core.cr.bundle import Bundle, label, ref
from core.cr.impact_schemas import (
    NOT_STARTED,
    DataModelOut,
    DecisionTag,
    FileOut,
    ImpactOut,
    NoteOut,
    OwnerOut,
    ReadingReason,
    SymbolOut,
    SystemOut,
    TouchOut,
    WhyOut,
)
from core.cr.snapshot import (
    EXPLORABLE,
    UNREAD,
    Mapped,
    System,
    Where,
    current,
    impact_set,
    mapped,
    notes,
    object_of,
    path_of,
    ruled_out,
    snapshot,
    stale,
    stale_repos,
    systems,
    unavailable,
)
from core.db.cr_rows import ExplorationRow
from core.db.rows import FileFacts
from core.knowledge.impact import ImpactFile, ImpactSymbol, Why
from core.llm import MODEL_AUTH

type LineUrl = Callable[[str, str, str, str, int | None, int | None], str | None]
"""``Registry.line_url``: (plugin_id, ref, sha, path, start, end) → a link, or None."""

type Link = Callable[[str, int | None, int | None], str | None]
"""One repo's links at the snapshot's commit: (path, start, end) → a link, or None."""


def linker(system: System | None, line_url: LineUrl | None) -> Link:
    """Links into ``system`` at its commit; None with no commit or no plugin link."""

    def link(path: str, start: int | None = None, end: int | None = None) -> str | None:
        if line_url is None or system is None or system.commit is None:
            return None
        return line_url(system.system, system.object, system.commit, path, start, end)

    return link


def _why(found: list[Why]) -> list[WhyOut]:
    return [
        WhyOut(
            kind=w.kind.value,
            via=w.via,
            terms=w.terms,
            heuristic=w.heuristic,
            area=w.area,
        )
        for w in found
    ]


def _state(latest: ExplorationRow) -> str:
    if latest.ended_at is None:
        return "exploring"
    return "failed" if latest.outcome == "error" else "done"


def reading(latest: ExplorationRow) -> str:
    """LOGIQ in the latest run: ``failed`` a provider error (the run's ``error_kind``
    starts ``explorer`` or ``linker``) or a job cancelled once the impact was stored
    (so mid-reading), ``unreadable`` a reply refused twice."""
    if latest.ended_at is None:
        return "running" if latest.impact is not None else "not_run"
    if latest.outcome == "error":
        kind = latest.error_kind or ""
        mid_read = kind == "cancelled" and latest.impact is not None
        model = kind.startswith(("explorer", "linker"))
        return "failed" if model or mid_read else "not_run"
    if latest.notes is not None:
        return "done"
    return "unreadable" if latest.agent_run_id is not None else "not_run"


def reading_reason(latest: ExplorationRow) -> ReadingReason | None:
    """Why the reading is ``failed`` or ``unreadable``, from the stored error kinds:
    a code, never the model's text."""
    state = reading(latest)
    if state == "unreadable":
        return "reply_invalid"
    if state != "failed":
        return None
    kind = latest.error_kind or ""
    if kind == "cancelled":
        return "cancelled"
    if kind.endswith(MODEL_AUTH):
        return "model_auth"
    # Note: classed by the exception's name, as ``explorer:<Name>`` stores it
    return "timeout" if "Timeout" in kind else "provider_error"


def _tags(bundle: Bundle) -> dict[Where, list[DecisionTag]]:
    """This CR's questions raised from a function, by the file it is in: code refs
    only, never guessed (ADR 0008 §4)."""
    found: dict[Where, list[DecisionTag]] = {}
    for q in bundle.questions:
        raw = q.given_against.get("code")
        ref = raw.get("ref") if isinstance(raw, dict) else None
        if not isinstance(ref, str) or "#" not in ref:
            continue  # an author question names a file, not a decision in it
        where = (object_of(ref), path_of(ref))
        found.setdefault(where, []).append(
            DecisionTag(key=q.key, label=label(q), question_id=q.id)
        )
    return found


def _owners(bundle: Bundle, facts: FileFacts | None) -> list[OwnerOut]:
    """The file's top authors, after its teams that aren't one of those authors."""
    if facts is None:
        return []
    authors = [
        OwnerOut(
            kind="author",
            name=a.display_name,
            status=a.status,
            person=ref(bundle, a.person_id),
        )
        for a in facts.authors
    ]
    logins = {
        p.login
        for a in facts.authors
        if a.person_id and (p := bundle.people.get(a.person_id))
    }
    names = logins | {a.display_name for a in facts.authors}
    teams = [
        OwnerOut(kind="team", name=t, status=None, person=None)
        for t in facts.owner_teams or ()
        if t not in names
    ]
    return teams + authors


def _note(link: Link, found: ImpactSymbol, note: FunctionNote | None) -> NoteOut | None:
    if note is None:
        return None
    url = link(found.path, min(note.lines), max(note.lines))
    return NoteOut(changes=note.changes, why=note.why, lines=note.lines, url=url)


def _symbol(
    link: Link,
    found: ImpactSymbol,
    facts: FileFacts | None,
    read: dict[str, FunctionNote],
) -> SymbolOut:
    held = facts.symbols if facts else []
    sites = next((s.call_sites for s in held if s.node_id == found.node_id), None)
    return SymbolOut(
        ref=found.ref,
        name=found.name,
        symbol_kind=found.symbol_kind,
        start_line=found.start_line,
        end_line=found.end_line,
        signature=found.signature,
        rank=found.rank or 1,
        why=_why(found.why),
        call_sites=sites,
        note=_note(link, found, read.get(found.ref)),
    )


@dataclass(frozen=True)
class _Held:
    """What the tab looks each file up in, built once."""

    facts: dict[Where, FileFacts]
    read: dict[str, FunctionNote]
    tags: dict[Where, list[DecisionTag]]
    out: frozenset[str]
    """The functions LOGIQ ruled out, so out of the impact set."""


def _file(bundle: Bundle, link: Link, m: Mapped, f: ImpactFile, on: _Held) -> FileOut:
    held, read = on.facts.get((f.object, f.path)), on.read
    chosen = [s for s in m.impact.symbols if s.path == f.path]
    return FileOut(
        object=f.object,
        path=f.path,
        url=link(f.path, None, None),
        rank=f.rank,
        why=_why(f.why),
        in_impact_set=(f.object, f.path) in impact_set([m], on.out),
        owners=_owners(bundle, held),
        churn_365d=held.churn_365d if held else None,
        fix_commits_365d=held.fix_commits_365d if held else None,
        test_files=held.test_files if held else None,
        symbols=[_symbol(link, s, held, read) for s in chosen],
        decisions=on.tags.get((f.object, f.path), []),
    )


def impact(
    bundle: Bundle,
    line_url: LineUrl | None = None,
    planning: impact_plan.Planning | None = None,
) -> ImpactOut:
    """The tab; ``line_url`` (``Registry.line_url``) links files and cited lines, and
    ``planning`` (``impact_plan.read``) is the connected kinds and the graph the
    chosen line items are read from: without it, both are empty."""
    connected = planning.connected if planning else []
    if not bundle.explorations:
        return NOT_STARTED.model_copy(update={"kinds_connected": connected})
    latest, snap = bundle.explorations[0], snapshot(bundle.explorations)
    live = systems(latest) or (systems(snap) if snap else [])
    found = mapped(snap) if snap else []
    on = _Held(
        facts={(f.object, f.path): f for f in bundle.facts},
        read=notes(snap) if snap else {},
        tags=_tags(bundle),
        out=ruled_out(snap),
    )
    # While a run is on, its own link (null until step 2b stores it), never the last
    # run's: Explore again and the edit after a not-linked run start from syncing.
    now = current(bundle.explorations)
    now_found = mapped(now) if now is not None else []
    linked = impact_areas.link_out(now)
    shown, rereading = impact_plan.shown(bundle.explorations)
    plans = impact_plan.planning_out(shown, planning, rereading=rereading)
    areas = impact_areas.areas_out(
        now, now_found, notes(now) if now else {}, impact_plan.area_items(plans)
    )
    size = impact_areas.size_out(bundle, now)
    by_id = {s.connection_id: s for s in (systems(snap) if snap else [])}
    return ImpactOut(
        state=_state(latest),  # pyright: ignore[reportArgumentType] - the three above
        reading=reading(latest),  # pyright: ignore[reportArgumentType] - the five above
        reading_reason=reading_reason(latest),
        at=snap.started_at if snap else None,
        stale=stale(snap, bundle.facts),
        stale_repos=stale_repos(snap, bundle.facts),
        unavailable=unavailable(bundle.explorations, planning=True),
        systems=[SystemOut.model_validate(s.model_dump()) for s in live],
        files=[
            _file(bundle, linker(by_id.get(m.connection_id), line_url), m, f, on)
            for m in found
            for f in m.impact.files
        ],
        touches=[
            TouchOut(
                ref=t.ref,
                name=t.name,
                symbol_kind=t.symbol_kind,
                path=t.path,
                start_line=t.start_line,
                end_line=t.end_line,
                why=_why(t.why),
            )
            for m in found
            for t in m.impact.touches
        ],
        data_models=[
            DataModelOut(
                object=d.object,
                path=d.path,
                url=linker(by_id.get(m.connection_id), line_url)(d.path, None, None),
                rank=d.rank,
                why=_why(d.why),
            )
            for m in found
            for d in m.impact.data_models
        ],
        link=linked,
        areas=areas,
        size=size,
        kinds_connected=connected,
        planning=plans,
        signed=signed_view.signed(bundle),
    )


def can_explore_again(
    bundle: Bundle, planning: impact_plan.Planning | None = None
) -> bool:
    """Retry's widening: the last exploration failed, a repo couldn't be read, the
    snapshot is stale, a chosen planning model was synced since or is gone (read
    from ``planning``), or it read a system but holds no Linker result (ADR 0016: it
    ran before the Linker, or the Linker's call failed; CR-1060). Never while one is
    running, nor outside the stage's statuses."""
    if bundle.cr.status not in EXPLORABLE:
        return False
    if not bundle.explorations or bundle.explorations[0].ended_at is None:
        return False
    snap = snapshot(bundle.explorations)
    unread = any(s.state in UNREAD for s in systems(snap)) if snap else False
    failed = bundle.explorations[0].outcome == "error"
    unlinked = snap is not None and snap.link is None and bool(systems(snap))
    drifted = impact_plan.drifted(impact_plan.planning_out(snap, planning))
    return failed or unread or unlinked or drifted or stale(snap, bundle.facts)
