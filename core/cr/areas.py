"""Area → department (ADR 0014 §2): LOGIQ's Matcher picks the project's department for
an area of the business, and the pick is cached per ``(project, area)`` while the
project's candidate departments stay the same (``names_hash``). Adding or removing a
department on any business user changes the hash, so the next ``resolve`` asks again:
no invalidation code.

Note: a change to the Matcher's prompt doesn't change the hash, so picks made before
it stand until the departments change: clear ``area_department`` once after such a
release (LOGIQ 0.11.3, 26 Nov). Store the prompt hash beside each pick if that ever
recurs.

``resolve`` makes the model calls, for cache misses only, before a job's ask
transaction (``understand``, ``explore``, the guess check); every ``resolve`` covers the
risk floors' areas too. ``read`` is the cache alone, for ``asking.ask`` and the views:
a miss reads as no department, so the requester.
"""

import asyncio
import uuid
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

from core import llm
from core.agents.logiq import matcher
from core.agents.runtime.run import SchemaInvalidError, run
from core.db import Session, session_scope
from core.db.cr_rows import RunResult
from core.db.people_rows import AreaPick, Department, Verdict
from core.db.repos import areas as cache
from core.db.repos import crs, explorations
from core.db.repos.areas import names_hash
from core.logging import get_logger
from core.risk.routing import FLOOR_AREAS, Dept, describe

TIMEOUT_S = 20
"""One pick's whole call, retry included: past it the area reads as no department."""
log = get_logger("core.cr.areas")


@dataclass(frozen=True)
class Picked:
    """An area's cached pick: its department, or why none (``unknown``: never picked
    at the project's current departments)."""

    department: Dept | None
    verdict: Literal["department", "none", "ambiguous", "unknown"]


async def picks(
    session: Session, project_id: uuid.UUID, areas: Collection[str]
) -> dict[str, Picked]:
    """Each area's cached pick, read as the project's departments stand now."""
    candidates = await cache.candidates(session, project_id)
    valid = names_hash(c.name for c in candidates)
    by_id = {c.id: c for c in candidates}
    stored = await cache.cached(session, project_id, areas)
    out: dict[str, Picked] = {}
    for area in areas:
        pick = stored.get(area)
        if pick is None or pick.names_hash != valid:
            out[area] = Picked(None, "unknown")
            continue
        found = by_id.get(pick.department_id) if pick.department_id else None
        named = Dept(id=found.id, name=found.name) if found else None
        out[area] = Picked(
            named, pick.verdict if named or pick.verdict != "department" else "none"
        )
    return out


async def read(
    session: Session, project_id: uuid.UUID, areas: Collection[str]
) -> dict[str, Dept | None]:
    """Each area's cached department, or ``None`` (no pick yet, ``none``, ``ambiguous``,
    or a pick made from other names)."""
    found = await picks(session, project_id, areas)
    return {area: pick.department for area, pick in found.items()}


def _result(
    outcome: str, meter: llm.Meter | None, prompt_hash: str, kind: str
) -> RunResult:
    return RunResult(
        outcome=outcome,
        error_kind=kind or None,
        prompt_hash=prompt_hash,
        purpose="match",
        **(meter or llm.Meter()).spent(),
    )


def _pick(
    verdict: str, candidates: Sequence[Department], valid: str, area: str
) -> AreaPick:
    found = next((c for c in candidates if c.name == verdict), None)
    kind: Verdict = (
        "department"
        if found
        else "ambiguous"
        if verdict == matcher.AMBIGUOUS
        else "none"
    )
    return AreaPick(
        area=area,
        names_hash=valid,
        verdict=kind,
        department_id=found.id if found else None,
    )


async def _ask(
    area: str, names: Sequence[str], prompt_text: str
) -> tuple[str, RunResult]:
    """The Matcher's verdict and its run; a pick refused twice is ``none``."""
    prompt_hash = matcher.instruction().prompt_hash
    try:
        async with asyncio.timeout(TIMEOUT_S):
            done = await run(
                matcher.MATCHER,
                prompt_text,
                matcher.message(area, describe(area), names),
                check=matcher.check(names),
            )
    except SchemaInvalidError as refused:
        log.warning(
            "department.match_refused",
            outcome="error",
            error={"kind": "schema_invalid"},
        )
        failed = _result("schema_invalid", refused.meter, prompt_hash, "schema_invalid")
        return matcher.NONE, failed
    picked = matcher.verdict(done.output.pick, names) or matcher.NONE
    return picked, _result("ok", done.meter, prompt_hash, "")


async def _match(
    org_id: uuid.UUID,
    project_id: uuid.UUID,
    area: str,
    candidates: Sequence[Department],
) -> None:
    """One cache miss: the Matcher's pick, stored with its run. A provider error or the
    timeout stores nothing, so the next ``resolve`` asks again."""
    names = [c.name for c in candidates]
    prompt = matcher.instruction()
    started = datetime.now(UTC)
    with llm.metered() as meter:  # a failed call's tries too
        try:
            verdict, result = await _ask(area, names, prompt.text)
        except Exception as error:  # noqa: BLE001 - a provider error or the timeout: logged, never raised
            kind = llm.failure_kind(error)
            log.warning(
                "department.match_refused", outcome="error", error={"kind": kind}
            )
            result, verdict = _result("error", meter, prompt.prompt_hash, kind), None
    async with session_scope() as session:
        ran = await explorations.record_run(
            session,
            org_id=org_id,
            cr_id=None,
            project_id=project_id,
            agent=crs.MATCHER,
            version=matcher.MATCHER.version,
            model=matcher.MATCHER.model,
            started_at=started,
            result=result,
        )
        if verdict is not None:
            pick = _pick(verdict, candidates, names_hash(names), area)
            await cache.put(session, project_id, pick, ran.id)
            log.info(
                "department.matched",
                outcome="ok",
                attrs={"verdict": pick.verdict, "cached": False},
            )


async def resolve(
    org_id: uuid.UUID, project_id: uuid.UUID, areas: Collection[str]
) -> None:
    """Pick a department for every area not cached at the current names, and for the
    risk floors' areas: one ``fast`` call per miss, none on a hit, and none at all for
    a project with no departments. In sessions of its own: no transaction is held
    while the model answers. It never fails its caller's job: anything that goes
    wrong is logged ``areas.resolve_failed`` (its kind only), and a miss reads as no
    department, so the requester."""
    try:
        await _resolve(org_id, project_id, areas)
    except Exception as error:  # noqa: BLE001 - logged, never raised: routing falls back to the requester
        kind = llm.failure_kind(error)
        log.warning("areas.resolve_failed", outcome="error", attrs={"kind": kind})


async def _resolve(
    org_id: uuid.UUID, project_id: uuid.UUID, areas: Collection[str]
) -> None:
    wanted = sorted(set(areas) | set(FLOOR_AREAS))
    async with session_scope() as session:
        candidates = await cache.candidates(session, project_id)
        picks = await cache.cached(session, project_id, wanted)
    if not candidates:
        return
    valid = names_hash(c.name for c in candidates)
    for area in wanted:
        hit = picks.get(area)
        if hit is not None and hit.names_hash == valid:
            log.info(
                "department.matched",
                outcome="ok",
                attrs={"verdict": hit.verdict, "cached": True},
            )
            continue
        await _match(org_id, project_id, area, candidates)
