"""A CR's title. ``title_of`` writes a provisional one from the request's first sentence,
at submit and on an edit; LOGIQ's Titler (on ``fast``) renames it at the start of the
understand job, before the Clarifier reads. Only a provisional title is renamed, so a
title already written is never redone. A failed or refused title keeps the provisional
one, logged as ``cr.title_failed``: a title never holds LOGIQ up."""

import asyncio
import re
from datetime import UTC, datetime

from core import llm
from core.agents.logiq import titler
from core.agents.logiq.schemas import TitlerOutput
from core.agents.runtime.run import Result, SchemaInvalidError, run
from core.db import session_scope
from core.db.cr_rows import CrRow, RunResult
from core.db.repos import crs, explorations
from core.logging import bound, get_logger

TITLE_MAX = 80
TIMEOUT_S = 20
"""The Titler's whole call, retry included: past it the provisional title stays."""
log = get_logger("core.cr.titling")


def title_of(text: str) -> str:
    """The request's first sentence, without its full stop, at most ``TITLE_MAX``: a
    longer one is cut at its last whole word within the limit, with "…"."""
    first = re.split(r"(?<=[.!?])\s|\n", text.strip(), maxsplit=1)[0].rstrip(".")
    if len(first) <= TITLE_MAX:
        return first
    head = first[:TITLE_MAX]  # its last token is dropped: partial, or no room for "…"
    cut = re.sub(r"\s+\S*$", "", head).rstrip(" ,;:-")
    if cut == head or not any(c.isalnum() for c in cut):  # one token, or punctuation
        cut = head[: TITLE_MAX - 1]  # nothing whole to keep: cut at the limit
    return cut + "…"


def _result(
    outcome: str, meter: llm.Meter | None, trace_id: str, prompt_hash: str, kind: str
) -> RunResult:
    return RunResult(
        outcome=outcome,
        error_kind=kind or None,
        prompt_hash=prompt_hash,
        trace_id=trace_id,
        purpose="title",
        **(meter or llm.Meter()).spent(),
    )


async def _store(
    cr: CrRow, started: datetime, result: RunResult, title: str | None
) -> bool:
    """Record the run; rename only while the CR still has the text read and the
    provisional title. Returns whether it renamed."""
    async with session_scope() as session:
        await explorations.record_run(
            session,
            org_id=cr.org_id,
            cr_id=cr.id,
            agent=crs.TITLER,
            version=titler.VERSION,
            model=titler.TITLER.model,
            started_at=started,
            result=result,
        )
        if title is None:
            return False
        now = await crs.get_cr(session, cr.id, for_update=True)
        if now is None or (now.text, now.title) != (cr.text, cr.title):
            return False  # edited meanwhile: its own job titles the new text
        await crs.update_cr(session, cr.id, title=title)
        return True


async def _call(cr: CrRow, prompt_text: str) -> Result[TitlerOutput]:
    async with asyncio.timeout(TIMEOUT_S):
        return await run(
            titler.TITLER,
            prompt_text,
            titler.message(cr.text),
            check=titler.check(cr.text),
        )


async def retitle(cr_id: str, trace_id: str) -> None:
    """Name the CR with the Titler while its title is provisional. Raises nothing the
    model causes; its log lines carry ``trace_id``."""
    with bound(trace_id=trace_id):
        await _retitle(cr_id, trace_id)


async def _retitle(cr_id: str, trace_id: str) -> None:
    async with session_scope() as session:
        cr = await crs.get_cr(session, cr_id)
    if cr is None or cr.title != title_of(cr.text):
        return  # already titled
    prompt = titler.instruction()
    started = datetime.now(UTC)
    with llm.metered() as meter:  # a failed call's tries too
        try:
            result = await _call(cr, prompt.text)
        except SchemaInvalidError as error:
            failed = _result(
                "schema_invalid",
                error.meter,
                trace_id,
                prompt.prompt_hash,
                "schema_invalid",
            )
            await _store(cr, started, failed, None)
            log.warning(
                "cr.title_failed", outcome="error", error={"kind": "schema_invalid"}
            )
            return
        except Exception as error:  # noqa: BLE001 - a provider error or the timeout: logged, never raised
            kind = llm.failure_kind(error)
            await _store(
                cr,
                started,
                _result("error", meter, trace_id, prompt.prompt_hash, kind),
                None,
            )
            log.warning("cr.title_failed", outcome="error", error={"kind": kind})
            return
    ok = _result("ok", result.meter, trace_id, prompt.prompt_hash, "")
    renamed = await _store(cr, started, ok, result.output.title)
    log.info(
        "agent.run_finished",
        outcome="ok" if renamed else "skipped",
        attrs={"agent": crs.TITLER, "attempts": result.attempts},
    )
