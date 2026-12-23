"""The Impact tab's read model (ADR 0007 §6): the latest exploration's snapshot, LOGIQ's
reading of it, and the files' owners, tests and churn. No source text ever: the
functions are named and located, and LOGIQ's note cites their file line numbers."""

import uuid
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, NonNegativeInt, PositiveInt

from core.cr.impact_plan_schemas import AreaState, LinkModelOut, PlanSystemOut
from core.cr.lineage_schemas import SignedOut
from core.cr.schemas import ImpactUnavailable, PersonRef, QuestionId, Schema
from core.db.rows import AuthorStatus
from core.knowledge.system_map import SystemKind

type SystemState = Literal["queued", "running", "done", "failed", "blocked_on_access"]
type WhyKind = Literal[
    "text_hit",
    "contains",
    "calls",
    "called_by",
    "reads",
    "read_by",
    "semantic",
    "concept",
]
type ReadingReason = Literal[
    "provider_error", "timeout", "cancelled", "reply_invalid", "model_auth"
]
type Lines = Annotated[list[PositiveInt], Field(min_length=1, max_length=5)]


class WhyOut(Schema):
    """Why code ranked or listed it: the request's terms it matched, or a graph hop."""

    kind: WhyKind
    via: str | None
    """The chosen function's ref, for a graph hop."""
    terms: list[str]
    heuristic: bool
    """The hop was inferred from a name, not resolved."""
    area: int | None
    """``concept``: the ``AreaOut.n`` of the area LOGIQ's Linker named it in (not a
    position: code drops an area left with no known ref); null for a hit by the
    Linker's terms alone, and for every other kind."""


class SystemOut(Schema):
    """One code connection's repo (02 §2's per-system state)."""

    connection_id: uuid.UUID
    system: str
    """The plugin's ID."""
    object: str
    """The repo, ``owner/name``."""
    state: SystemState
    commit: str | None
    """The commit explored; null unless ``done``."""
    error: str | None
    """Why it wasn't read, for ``failed`` and ``blocked_on_access``."""
    synced_at: AwareDatetime | None
    """When the repo's last sync finished, as the snapshot was taken; null for a
    snapshot stored before this was kept."""


class NoteOut(Schema):
    """LOGIQ's reading of one function: ``unlikely`` is the design's "Read, no change"."""

    changes: Literal["likely", "unlikely", "unclear"]
    why: str
    lines: Lines
    """File line numbers inside the function, shown as ``path`` L42-L44."""
    url: str | None
    """The cited lines in the code system at the snapshot's commit; null when the
    plugin can't link them."""


class SymbolOut(Schema):
    """A function code chose in the file, by rank."""

    ref: str
    """``<object>:<path>#<qualified_name>``."""
    name: str
    symbol_kind: str
    start_line: PositiveInt
    end_line: PositiveInt
    signature: str | None
    rank: PositiveInt
    why: list[WhyOut]
    call_sites: NonNegativeInt | None
    """Null when unmeasured."""
    note: NoteOut | None
    """Null when LOGIQ hasn't read it: not run yet, failed, or beyond the cap."""


class OwnerOut(Schema):
    """A team from CODEOWNERS, or one of the file's top authors."""

    kind: Literal["team", "author"]
    name: str
    status: AuthorStatus | None
    """An author's membership; null for a team."""
    person: PersonRef | None
    """The profile person, for a ``member`` author."""


class DecisionTag(Schema):
    """A question of this CR that LOGIQ raised from a function in the file."""

    key: str
    label: str
    """``D4``."""
    question_id: QuestionId


class FileOut(Schema):
    object: str
    path: str
    url: str | None
    """The file in the code system at the snapshot's commit; null when the plugin
    can't link it."""
    rank: PositiveInt
    why: list[WhyOut]
    in_impact_set: bool
    """It holds a chosen function: only these feed risk, owners and author questions."""
    owners: list[OwnerOut]
    churn_365d: NonNegativeInt | None
    fix_commits_365d: NonNegativeInt | None
    test_files: list[str] | None
    """Null when unmeasured; empty when no test touches it."""
    symbols: list[SymbolOut]
    decisions: list[DecisionTag]
    """From the code refs only: empty when no question came from this file."""


class TouchOut(Schema):
    """One graph hop from a chosen function: listed beside the ranking, never in it."""

    ref: str
    name: str
    symbol_kind: str
    path: str
    start_line: PositiveInt
    end_line: PositiveInt
    why: list[WhyOut]


class DataModelOut(Schema):
    object: str
    path: str
    url: str | None
    """The file in the code system at the snapshot's commit; null when the plugin
    can't link it."""
    rank: PositiveInt
    why: list[WhyOut]


class StaleRepo(Schema):
    """A repo synced past the commit the snapshot read."""

    object: str
    read_commit: str
    latest_commit: str


type LinkState = Literal["linked", "text_only", "not_linked"]


class LinkRepoOut(Schema):
    """What LOGIQ's Linker searched one repo with (ADR 0016 §1)."""

    object: str
    tier: Literal["full", "symbols", "files", "dirs"]
    """How much of the repo's map fit: symbols with docstrings, symbols, files, or
    directories with file counts."""
    terms: list[str]
    """The repo's own words the Linker searched with, each found in its index."""
    terms_dropped: NonNegativeInt
    """The Linker's words this repo's index doesn't hold, so dropped."""


class LinkOut(Schema):
    """How the request's words were linked to the code (ADR 0016 §3): ``linked`` (a
    chosen function LOGIQ didn't rule out), ``text_only`` (the Linker's replies were
    refused twice, so the request's own words alone ranked), ``not_linked`` (a repo was
    read, but no chosen function, or every one ruled out)."""

    state: LinkState
    at: AwareDatetime | None
    """When the Linker finished (a reused link keeps its first time)."""
    query_terms: list[str]
    """The request's own words searched, as the index splits them ("Your words")."""
    repos: list[LinkRepoOut]
    models: list[LinkModelOut]
    """The planning models whose maps the Linker read; empty with none, and on a
    snapshot from before ``link.plan``."""


class AreaFileOut(Schema):
    object: str
    path: str


class AreaOut(Schema):
    """One area of the change in business words (ADR 0016 §3's "What changes behind the
    scenes"), with the code that maps to it."""

    n: int
    """The Linker's number for the area, unique in the response: what ``WhyOut.area``
    names."""
    label: str
    why: str
    state: AreaState
    """Code's state, over its ``functions`` only (each model has its own in
    ``PlanSystemOut.areas``). Rolled up by code from LOGIQ's notes on its functions: ``likely`` if any note
    is, else ``unclear`` if any is, else ``unlikely`` (Read, no change); ``not_read``
    when none of its functions was read (so while LOGIQ reads, before any note
    exists: ``ImpactOut.reading`` says it is running)."""
    files: list[AreaFileOut]
    """Each a ``FileOut`` of this response (``object`` and ``path``)."""
    functions: list[str]
    """Refs of ``SymbolOut`` in this response's files."""
    kinds: list[SystemKind]
    """The kinds of system the Linker named it in: ``code``, ``planning`` or both."""
    line_items: list[str]
    """Refs of ``PlanItemOut`` in this response's ``planning``."""


class OwnerRefOut(Schema):
    name: str
    """As named in the profile, or a team's or an outside author's own name."""
    person_id: uuid.UUID | None
    """A member author's profile person; null for a team or an outside author."""


class SizeOut(Schema):
    """How much of a change (ADR 0016 §3), every figure counted by code over the impact
    set: the files holding a chosen function LOGIQ didn't rule out."""

    files: NonNegativeInt
    functions: NonNegativeInt
    """The chosen functions in the set, read or not."""
    functions_unread: NonNegativeInt
    """Of ``functions``, those LOGIQ ranked but didn't read: never counted as likely."""
    call_sites: NonNegativeInt
    """Calls into a function of the set from a function outside it, tests included;
    calls inside the set don't count."""
    call_site_files: list[str]
    """The paths of those calling functions' files."""
    call_sites_in_tests: NonNegativeInt
    """Of ``call_sites``, those from a test."""
    untested_files: NonNegativeInt
    untested_paths: list[str]
    """Files of the set no test touches (measured: an unmeasured file isn't one)."""
    owners: NonNegativeInt
    """``owners_known`` and ``owners_unknown`` together."""
    owners_known: list[OwnerRefOut]
    owners_unknown: NonNegativeInt
    """Authors of the set nobody has said who they are yet."""
    commits: dict[str, str]
    """Each repo (``owner/name``) → the short commit the counts are from."""


class ImpactOut(Schema):
    """Poll every 2 s while ``state`` is ``exploring``."""

    state: Literal["not_started", "exploring", "done", "failed"]
    reading: Literal["not_run", "running", "done", "failed", "unreadable"]
    """LOGIQ's Explorer: ``failed`` is a provider error (Retry), ``unreadable`` a reply
    refused twice (the snapshot shows without notes)."""
    reading_reason: ReadingReason | None
    """Why the reading is ``failed`` or ``unreadable``, as a code (the web owns the
    words); null otherwise."""
    at: AwareDatetime | None
    """When the snapshot was taken; null before the first one."""
    stale: bool
    """A file's facts are at another commit than the snapshot: offer Explore again."""
    stale_repos: list[StaleRepo]
    """Which repos make it ``stale``: empty when it isn't."""
    unavailable: ImpactUnavailable
    systems: list[SystemOut]
    files: list[FileOut]
    touches: list[TouchOut]
    data_models: list[DataModelOut]
    link: LinkOut | None
    """Null before the Linker ran, or for a snapshot from before it existed."""
    areas: list[AreaOut]
    """The Linker's areas, in its order; empty when it named none."""
    size: SizeOut | None
    """Null until LOGIQ's notes on the snapshot exist (so never while it links or
    reads: the counts never shrink in view), when nothing linked, and when no code
    repo was read (each planning model has its own ``size``)."""
    kinds_connected: list[SystemKind]
    """The kinds of system the project's connections hold (every connection,
    switched on or not), known before any exploration: the tab's shape follows
    this, so it doesn't shift from code's to planning's once the link is stored."""
    planning: list[PlanSystemOut]
    """Each planning model the exploration chose (ADR 0016 §7, amended 25 Nov), in
    the stored order; empty with none, and on a snapshot from before ``link.plan``."""
    signed: list[SignedOut]
    """The closed contracts this CR overlaps (ADR 0015 §3), newest first; empty when
    none."""


NOT_STARTED = ImpactOut(
    state="not_started",
    reading="not_run",
    reading_reason=None,
    at=None,
    stale=False,
    stale_repos=[],
    unavailable="not_explored",
    systems=[],
    files=[],
    touches=[],
    data_models=[],
    link=None,
    areas=[],
    size=None,
    kinds_connected=[],
    planning=[],
    signed=[],
)
