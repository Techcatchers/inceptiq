"""Home's Recent and Requests' list:
``list_crs``'s page, its rows, the tab counts and the filters' options. Every count is
over the whole result, never the page."""

import uuid
from typing import Literal

from pydantic import AwareDatetime, NonNegativeInt

from core.cr.schema_base import CrId, PersonRef
from core.cr.schemas import CrStage, DepartmentRef, ExternalOut, RiskBadge, Schema
from core.lifecycle.machine import Status

type ListSort = Literal["updated", "updated_asc", "created", "risk"]
"""``updated``: newest ``updated_at`` first; ``risk``: highest first, then
``updated``. Ties go by ID, newest first, so the order is total and stable: a page is
``offset``..``offset + limit`` of the whole list as it is when asked. Offset paging,
so a request that moves or arrives between pages can repeat or shift a row; the
client de-duplicates by ID."""

UUID = r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
WAITING = rf"^(agent|(department|person):{UUID})$"
"""A ``waiting`` filter, as a waiting facet's ``id``. No ``you``: the ``needs_you``
toggle is that (revision 2)."""


class Match(Schema):
    """Where a search hit that the title doesn't show: the request's own words (with
    ``snippet``), the ticket key, or who raised it."""

    field: Literal["text", "external_key", "owner"]
    snippet: str | None
    """About 120 characters of ``text`` round the first hit, cut on word boundaries,
    with "…" where it was cut; with ``text`` only."""


class CrSummary(Schema):
    id: CrId
    title: str
    status: Status
    status_at: AwareDatetime
    created_at: AwareDatetime
    """Raised: the time a ``created`` sort shows."""
    updated_at: AwareDatetime
    """When it entered its current stage (``stage.since``, else ``status_at``): the
    order and the row's time."""
    risk: RiskBadge | None
    raised_by: PersonRef | None = None
    """Who raised it: on a row someone else raised (Involved, Completed and Archived)."""
    departments: list[DepartmentRef] = []  # noqa: RUF012 - pydantic copies it
    """The departments it involves, in the People tab's order: with ``raised_by``."""
    stage: CrStage
    """Where it is, for the caller: the row's stage cell."""
    needs_you: bool
    """The next step is the caller's: a primary button that isn't Stop."""
    external: ExternalOut | None
    match: Match | None = None
    """With a search only."""


class TabCounts(Schema):
    """Each tab's rows for the search alone: no other filter counts."""

    mine: NonNegativeInt
    involved: NonNegativeInt
    completed: NonNegativeInt
    archived: NonNegativeInt


class WaitingFacet(Schema):
    id: str
    """The ``waiting`` value: ``agent``, ``department:<id>`` or ``person:<id>``."""
    label: str
    count: NonNegativeInt


class RaisedByFacet(Schema):
    id: uuid.UUID
    """The ``raised_by`` value."""
    name: str
    count: NonNegativeInt


class Facets(Schema):
    """Each option's count under the search, the tab, the toggle and the other filter;
    options with no row are left out."""

    waiting: list[WaitingFacet]
    """``agent`` first, then departments and people by name."""
    raised_by: list[RaisedByFacet]
    """By name."""


class CrList(Schema):
    rows: list[CrSummary]
    """The page."""
    total: NonNegativeInt
    """Every row the tab, the search and the filters hold."""
    counts: TabCounts
    """All zero with ``scope=all`` (Home's Recent), which never shows tabs."""
    needs_you: NonNegativeInt
    """The ``needs_you`` toggle's count: the tab as searched, before ``waiting``,
    ``raised_by`` and the toggle itself."""
    facets: Facets
