"""Requests' lists: ``mine`` and ``involved`` hold the open
requests, ``completed`` the ones approved for dev or closed (``DONE``) that the
caller raised or is involved in, and ``archived`` the archived ones the caller raised
or is involved in. An archived request is on no other list, Home's Recent (``all``)
included. A row someone else raised says who raised it and its departments
(``views.involved_summary``). Since 26 Nov (the approved requests-list design) one
flat page: searched, filtered, counted, sorted and cut here, from the rows
``request_page`` loads. Pure."""

import uuid
from collections import Counter
from dataclasses import dataclass
from typing import Literal

from core.cr.list_schemas import (
    CrList,
    CrSummary,
    Facets,
    ListSort,
    RaisedByFacet,
    TabCounts,
    WaitingFacet,
)
from core.cr.question_states import DONE
from core.cr.schema_base import PersonRef
from core.cr.schemas import WaitsOn

type Scope = Literal["all", "mine", "involved", "completed", "archived"]


def placed(
    status: str, raised_by_caller: bool, scope: Scope, *, archived: bool
) -> str | None:
    """Pure: ``"row"`` (a plain row), ``"theirs"`` (listed if it involves the caller,
    with who raised it) or ``None`` (not on this list)."""
    if archived != (scope == "archived"):
        return None
    if scope == "archived":
        return "row" if raised_by_caller else "theirs"
    if scope == "all":
        return "row"
    if (status in DONE) != (scope == "completed"):
        return None
    if raised_by_caller:
        return None if scope == "involved" else "row"
    return None if scope == "mine" else "theirs"


TABS: tuple[Scope, ...] = ("mine", "involved", "completed", "archived")
AGENT_LABEL = "An agent working"


@dataclass(frozen=True)
class Filters:
    """``list_crs``'s query, checked at the API."""

    scope: Scope = "all"
    q: str | None = None
    needs_you: bool = False
    """True: only the rows that need the caller."""
    waiting: str | None = None
    """A waiting facet's ``id``."""
    raised_by: uuid.UUID | None = None
    sort: ListSort = "updated"
    limit: int = 25
    offset: int = 0


@dataclass(frozen=True)
class Listed:
    """A row on the tab, and who raised it (a row carries ``raised_by`` only when it's
    someone else's)."""

    row: CrSummary
    owner: PersonRef


def _key(w: WaitsOn) -> str | None:
    """The waiting facet's ``id``; none for ``you``, which is the toggle."""
    if w.kind == "agent":
        return "agent"
    return None if w.kind == "you" else f"{w.kind}:{w.id}"


def _waits(row: CrSummary) -> set[str]:
    return {k for w in row.stage.waiting_on if (k := _key(w))}


def _number(cr_id: str) -> int:
    return int(cr_id.removeprefix("CR-"))


def ordered(rows: list[CrSummary], sort: ListSort) -> list[CrSummary]:
    """The whole list in ``sort``'s order; ties by ID, newest first."""
    if sort == "updated_asc":
        return sorted(rows, key=lambda r: (r.updated_at, -_number(r.id)))
    if sort == "created":
        return sorted(rows, key=lambda r: (r.created_at, _number(r.id)), reverse=True)
    if sort == "risk":
        return sorted(
            rows,
            key=lambda r: (r.risk.level if r.risk else 0, r.updated_at, _number(r.id)),
            reverse=True,
        )
    return sorted(rows, key=lambda r: (r.updated_at, _number(r.id)), reverse=True)


def _waiting_facet(listed: list[Listed]) -> list[WaitingFacet]:
    counts: Counter[str] = Counter()
    labels: dict[str, str] = {}
    for x in listed:
        for w in x.row.stage.waiting_on:
            if (k := _key(w)) and k not in labels:
                labels[k] = AGENT_LABEL if k == "agent" else w.name
        counts.update(_waits(x.row))
    keys = sorted(counts, key=lambda k: (k != "agent", labels[k].casefold(), k))
    return [WaitingFacet(id=k, label=labels[k], count=counts[k]) for k in keys]


def _raised_facet(listed: list[Listed]) -> list[RaisedByFacet]:
    counts = Counter(x.owner for x in listed)
    people = sorted(counts, key=lambda p: (p.display_name.casefold(), str(p.id)))
    return [
        RaisedByFacet(id=p.id, name=p.display_name, count=counts[p]) for p in people
    ]


def page(listed: list[Listed], counts: TabCounts, f: Filters) -> CrList:
    """Pure: the tab's searched rows (``listed``) filtered, counted, sorted and cut.
    The toggle's count is before every filter; each facet's is after the others."""
    toggled = [x for x in listed if x.row.needs_you or not f.needs_you]
    waiting = [x for x in toggled if f.waiting is None or f.waiting in _waits(x.row)]
    raised = [x for x in toggled if f.raised_by in (None, x.owner.id)]
    shown = [x.row for x in waiting if f.raised_by in (None, x.owner.id)]
    return CrList(
        rows=ordered(shown, f.sort)[f.offset : f.offset + f.limit],
        total=len(shown),
        counts=counts,
        needs_you=sum(x.row.needs_you for x in listed),
        facets=Facets(waiting=_waiting_facet(raised), raised_by=_raised_facet(waiting)),
    )
