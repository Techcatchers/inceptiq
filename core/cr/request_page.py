"""``list_crs``'s page: the search
narrows the rows in SQL, then each row's bundle gives its stage, its tabs and its row
as the caller sees it; ``request_lists.page`` does the rest. Visibility is the tabs'
as before (``request_lists.placed``): Home's Recent (``all``) holds every request not
archived, the other tabs the caller's own or the ones involving them."""

import uuid

from core.cr import request_search, views
from core.cr.bundle import load, person_ref
from core.cr.involved import involved, involves
from core.cr.list_schemas import CrList, TabCounts
from core.cr.request_lists import TABS, Filters, Listed, Scope, page, placed
from core.db import Session
from core.db.cr_rows import CrRow
from core.db.repos import crs


def _where(cr: CrRow, scope: Scope, caller: uuid.UUID, theirs: bool) -> str | None:
    """``placed``, with someone else's request kept only when it involves the caller."""
    where = placed(
        cr.status, cr.owner_id == caller, scope, archived=cr.archived_at is not None
    )
    return None if where == "theirs" and not theirs else where


async def list_page(
    session: Session, project_id: uuid.UUID, caller: uuid.UUID, f: Filters
) -> CrList:
    ws = request_search.words(f.q)
    counts = dict.fromkeys(TABS, 0)
    counting = f.scope != "all"  # Home's Recent reads only its rows: no tab counts
    listed: list[Listed] = []
    # Note: a bundle per searched row, then the sort and the cut in Python: fine
    # at tens of requests a project. Past a few hundred, loop.settle stores enough for
    # SQL to sort, filter and page: the stage time per person (or one stage time for
    # everyone), ``needs_you_for`` and each request's involvement set, since
    # ``updated_at``, the toggle and tab membership all vary by caller.
    for cr in await crs.list_crs(session, project_id, ws):
        if not counting and cr.archived_at is not None:
            continue  # on no row of Recent's, and nothing counts it
        bundle = await load(session, cr)
        theirs = (
            counting
            and cr.owner_id != caller
            and involves(involved(bundle, None), caller)
        )
        for tab in TABS if counting else ():
            counts[tab] += _where(cr, tab, caller, theirs) is not None
        where = _where(cr, f.scope, caller, theirs)
        if where is None:
            continue
        row = (
            views.summary(bundle, caller)
            if where == "row"
            else views.involved_summary(bundle, caller)
        )
        if row is not None:
            found = request_search.match(cr, bundle.owner.display_name, ws)
            row = row.model_copy(update={"match": found})
            listed.append(Listed(row=row, owner=person_ref(bundle.owner)))
    return page(listed, TabCounts(**counts), f)
