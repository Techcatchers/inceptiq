"""The explore stage's stored results, parsed (ADR 0007 §4): each repo's state, the impact
snapshot, LOGIQ's notes, and what they add up to for risk, owners and the author
question. Pure: the rows and the file facts come in, nothing is read or written.

The snapshot is the CR's latest exploration with a stored impact (so a run that failed
after mapping still shows it); the latest row says whether a run is going on.
"""

import uuid
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from core.agents.logiq.schemas import FunctionNote
from core.cr.impact_schemas import LinkState, StaleRepo, SystemState
from core.cr.schemas import ImpactUnavailable
from core.db.cr_rows import ExplorationRow
from core.db.rows import AuthorFact, FileFacts
from core.knowledge.impact import Impact
from core.knowledge.plan import ChosenBy, Variant
from core.knowledge.system_map import SystemKind
from core.risk.raci import CodeOwner
from core.risk.rubric import CodeEvidence

UNREAD = frozenset({"failed", "blocked_on_access"})
EXPLORABLE = frozenset(
    {
        "ready_to_explore",
        "exploring",
        "impact_mapped",
        "risk_assessed",
        "in_business_review",
    }
)
"""Where the explore stage runs, and Retry may explore again; anywhere else, nothing."""
NEVER = datetime.min.replace(tzinfo=UTC)
"""Orders facts with no measured time before any that have one."""
type Where = tuple[str, str]
"""A file: ``(object, path)``."""


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class System(_Model):
    """One code repo's state in a run (02 §2)."""

    connection_id: uuid.UUID
    system: str
    object: str
    state: SystemState
    commit: str | None
    error: str | None
    synced_at: AwareDatetime | None = None
    """The repo's last sync, copied when the snapshot is taken; absent on older rows."""


class Mapped(_Model):
    """One ``done`` repo's impact, ``source`` always null."""

    connection_id: uuid.UUID
    impact: Impact


class LinkedArea(_Model):
    """One of the Linker's areas in one system: ``n`` is its index in the reply."""

    n: int
    label: str
    refs: list[str]
    why: str
    resolved: list[str] = Field(default_factory=list[str])
    """Planning: the line items' node refs ``refs`` resolve to, stored so no later
    reader resolves them again (ADR 0016 §7 P1); empty for code."""


class LinkedSystem(_Model):
    """One linked system: a repo (``code``) or a planning model (``planning``, ADR
    0016 §7 P3)."""

    kind: SystemKind
    object: str
    label: str | None = None
    """Planning: the model's name as its map tag said it; null for code."""
    version: str | None = None
    """Planning: the model's version read; null for code (``Link.commits`` holds
    each system's)."""
    tier: str
    """Its map's tier: a repo's ``full``, ``symbols``, ``files`` or ``dirs``, a
    model's ``full``, ``names`` or ``modules``."""
    areas: list[LinkedArea]
    terms: list[str]
    """Its kept terms: those this system's index holds."""
    terms_dropped: int
    refs_dropped: int


class PlanChoice(_Model):
    """``exploration.link.plan`` (ADR 0016 §7 P3): the planning ranking code made at
    explore time, which PROTOLAB reads back by ref (``plan.by_ref``)."""

    chosen_by: ChosenBy
    variant: Variant | None
    """The variant in force when a valid reply kept no planning area; else null."""
    models: list[str]
    """The models' objects, in order."""
    items: list[str]
    """The top ``K_ITEMS`` line items' refs, in rank order."""


class Link(_Model):
    """``exploration.link`` (ADR 0016 §4, migration 0026). Reused while ``input_hash``
    (the query and the replies read) and every system's version match."""

    input_hash: str
    commits: dict[str, str]
    """Each system's object → its version: a repo's commit, a planning model's
    version."""
    agent_run_id: uuid.UUID | None
    systems: list[LinkedSystem]
    state: LinkState
    at: AwareDatetime
    """When it was made; a reused link keeps it."""
    query_terms: list[str]
    """The request's own words searched with, as the index splits them."""
    plan: PlanChoice | None = None
    """Null when the project has no stored planning model, or on a row before it."""

    @property
    def code(self) -> list[LinkedSystem]:
        """The code repos' systems: what ``ImpactOut.link.repos`` shows."""
        return [s for s in self.systems if s.kind == "code"]


def link(row: ExplorationRow | None) -> Link | None:
    return Link.model_validate(row.link) if row and row.link is not None else None


class Tried(_Model):
    """What INCEPTIQ searched with and looked at (ADR 0016 §3)."""

    query_terms: list[str]
    terms: list[str]
    areas: list[str]


def tried_of(stored: Link, kind: SystemKind | None = None) -> Tried:
    """Every system's terms and area labels, or only ``kind``'s."""
    held = [r for r in stored.systems if kind is None or r.kind == kind]
    areas = sorted((a for r in held for a in r.areas), key=lambda a: a.n)
    return Tried(
        query_terms=stored.query_terms,
        terms=list(dict.fromkeys(t for r in held for t in r.terms)),
        areas=list(dict.fromkeys(a.label for a in areas)),
    )


def systems(row: ExplorationRow) -> list[System]:
    return [System.model_validate(s) for s in row.systems]


def mapped(row: ExplorationRow) -> list[Mapped]:
    return [Mapped.model_validate(m) for m in row.impact or ()]


def notes(row: ExplorationRow) -> dict[str, FunctionNote]:
    found = [FunctionNote.model_validate(n) for n in row.notes or ()]
    return {n.ref: n for n in found}


def snapshot(explorations: Sequence[ExplorationRow]) -> ExplorationRow | None:
    """The newest row with a stored impact; ``explorations`` is newest first."""
    return next((e for e in explorations if e.impact is not None), None)


def current(explorations: Sequence[ExplorationRow]) -> ExplorationRow | None:
    """The row whose link Impact shows: while a run is on, its own (null until step 2b
    stores it), never the last run's; else the snapshot."""
    if explorations and explorations[0].ended_at is None:
        return explorations[0]
    return snapshot(explorations)


def planned(row: ExplorationRow | None) -> PlanChoice | None:
    """The planning line items the row's exploration chose (ADR 0016 §7 P3); None
    with none, or on a row from before ``link.plan``."""
    stored = link(row)
    return stored.plan if stored and stored.plan and stored.plan.items else None


def object_of(ref: str) -> str:
    """``<object>:<path>#<name>`` → its object."""
    return ref.partition(":")[0]


def path_of(ref: str) -> str:
    """``<object>:<path>#<name>`` → its path."""
    return ref.partition(":")[2].partition("#")[0]


def ruled_out(row: ExplorationRow | None) -> frozenset[str]:
    """The chosen functions LOGIQ's Explorer read as ``unlikely`` to change: out of
    the impact set, so out of risk and owners (ADR 0016 §3)."""
    found = notes(row) if row else {}
    return frozenset(ref for ref, n in found.items() if n.changes == "unlikely")


def chosen_refs(row: ExplorationRow | None) -> dict[str, list[str]]:
    """The snapshot's chosen function refs by system (``code:<repo>``), the Explorer's
    ``unlikely`` ones left out: what ``coverage.baselines`` reads at exploration (ADR
    0015 §3)."""
    if row is None:
        return {}
    out = ruled_out(row)
    found: dict[str, list[str]] = {}
    for m in mapped(row):
        for s in m.impact.symbols:
            if s.ref not in out:
                found.setdefault(f"code:{object_of(s.ref)}", []).append(s.ref)
    return found


def impact_set(
    found: Sequence[Mapped], out: frozenset[str] = frozenset()
) -> set[Where]:
    """The files that hold a chosen function not in ``out`` (``ruled_out``): only
    these feed risk and owners."""
    return {
        (object_of(s.ref), s.path)
        for m in found
        for s in m.impact.symbols
        if s.ref not in out
    }


def chosen_ids(found: Sequence[Mapped], out: frozenset[str] = frozenset()) -> list[int]:
    return [
        s.node_id
        for m in found
        for s in m.impact.symbols
        if s.node_id is not None and s.ref not in out
    ]


def not_linked(found: Sequence[Mapped], out: frozenset[str]) -> bool:
    """ADR 0016 §3: a repo was read, but no function was chosen, or LOGIQ ruled every
    one out. A chosen function it didn't read counts as linked."""
    return bool(found) and all(s.ref in out for m in found for s in m.impact.symbols)


def failed_reads(row: ExplorationRow | None) -> int:
    """The repos that raise the level a step: each one unread, and each one read when
    nothing linked (ADR 0016 §3: an unknown impact never reads as a low one)."""
    if row is None:
        return 0
    unread = sum(s.state in UNREAD for s in systems(row))
    found = mapped(row)
    return unread + (len(found) if not_linked(found, ruled_out(row)) else 0)


def _in_set(row: ExplorationRow | None, facts: Sequence[FileFacts]) -> list[FileFacts]:
    held = impact_set(mapped(row), ruled_out(row)) if row else set[Where]()
    return [f for f in facts if (f.object, f.path) in held]


def code_evidence(
    row: ExplorationRow | None, facts: Sequence[FileFacts]
) -> CodeEvidence:
    """The five code factors' raw counts over the impact set; each ``None`` when
    nothing measured it."""
    found = mapped(row) if row else []
    files = _in_set(row, facts)
    if not files:
        return CodeEvidence()
    out = ruled_out(row)
    ids = set(chosen_ids(found, out))
    churn = [f.churn_365d for f in files if f.churn_365d is not None]
    sites = [
        s.call_sites
        for f in files
        for s in f.symbols
        if s.node_id in ids and s.call_sites is not None
    ]
    tested = [f.test_files for f in files if f.test_files is not None]
    fixes = [f.fix_commits_365d for f in files if f.fix_commits_365d is not None]
    teams = {t for f in files for t in f.owner_teams or ()}
    owned = [f for f in files if f.owner_teams is not None]
    return CodeEvidence(
        systems=len(
            {
                m.connection_id
                for m in found
                if any(s.ref not in out for s in m.impact.symbols)
            }
        ),
        churn_365d=max(churn) if churn else None,
        call_sites=max(sites) if sites else None,
        test_gap=100 * sum(not t for t in tested) // len(tested) if tested else None,
        defect_history=sum(fixes) if fixes else None,
        coordination=len(teams) if owned else None,
    )


def code_owners(
    row: ExplorationRow | None,
    facts: Sequence[FileFacts],
    logins: Mapping[uuid.UUID, str],
) -> list[CodeOwner]:
    """The impact set's owners: each ``member`` author's person, each accountable
    outside author, and each owning team that isn't one of those authors' names."""
    paths: dict[tuple[str, str, uuid.UUID | None], list[str]] = {}
    for f in _in_set(row, facts):
        names: set[str] = set()
        for a in f.authors:
            if a.status in {"member", "external_accountable"}:
                key = (a.status, a.display_name, a.person_id)
                paths.setdefault(key, []).append(f.path)
                names |= {
                    a.display_name,
                    logins.get(a.person_id or uuid.UUID(int=0), ""),
                }
        for team in f.owner_teams or ():
            if team not in names:
                paths.setdefault(("team", team, None), []).append(f.path)
    return [
        CodeOwner(kind=kind, name=name, person=person, paths=tuple(where))  # pyright: ignore[reportArgumentType] - the kinds above
        for (kind, name, person), where in paths.items()
    ]


def unknown_authors(
    row: ExplorationRow | None, facts: Sequence[FileFacts]
) -> list[tuple[AuthorFact, list[Where]]]:
    """Each ``unknown`` author of the impact set once, with the files they wrote,
    highest-ranked first."""
    found = mapped(row) if row else []
    rank = {(f.object, f.path): f.rank for m in found for f in m.impact.files}
    seen: dict[int, tuple[AuthorFact, list[Where]]] = {}
    held = sorted(
        _in_set(row, facts),
        key=lambda f: (rank.get((f.object, f.path), 0), f.object, f.path),
    )
    for f in held:
        for a in f.authors:
            if a.status == "unknown":
                seen.setdefault(a.author_id, (a, []))[1].append((f.object, f.path))
    return list(seen.values())


def stale_repos(
    row: ExplorationRow | None, facts: Sequence[FileFacts]
) -> list[StaleRepo]:
    """Each repo whose files' facts are at another commit than the snapshot read (a
    newer sync), with the commit of its most recently measured such file."""
    if row is None:
        return []
    commits = {
        s.object: s.commit for s in systems(row) if s.state == "done" and s.commit
    }
    newest: dict[str, FileFacts] = {}
    for f in facts:
        if f.commit is None or commits.get(f.object, f.commit) == f.commit:
            continue
        held = newest.get(f.object)
        if held is None or (f.measured_at or NEVER) > (held.measured_at or NEVER):
            newest[f.object] = f
    return [
        StaleRepo(object=o, read_commit=commits[o], latest_commit=f.commit or "")
        for o, f in sorted(newest.items())
    ]


def stale(row: ExplorationRow | None, facts: Sequence[FileFacts]) -> bool:
    """A file's facts are at another commit than the snapshot read: a newer sync."""
    return bool(stale_repos(row, facts))


def unavailable(
    explorations: Sequence[ExplorationRow], *, planning: bool = False
) -> ImpactUnavailable:
    """Why Impact and Responsible can't be shown yet; null once a repo was read, or,
    with ``planning`` (Impact, ADR 0016 §7 as amended 25 Nov), once the snapshot chose
    a planning model's line items: then it says nothing about code, whose repos'
    states ``systems`` holds."""
    if not explorations:
        return "not_explored"
    snap = snapshot(explorations)
    if snap is None:
        return "exploring" if explorations[0].outcome is None else "read_failed"
    if planning and planned(snap):
        return None
    found = systems(snap)
    if not found:
        return "no_code_connection"
    return None if any(s.state == "done" for s in found) else "read_failed"
