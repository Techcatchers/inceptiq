"""What each option of a question pays, once a simulation finishes (ADR 0012 §8.7):
``price`` stores the sweep's figures on the open questions' options, and a close
call's the two runs' (§12.8). Nothing is priced at ask time: LOGIQ's options set no
engine rule (0.10.0). An option stored before that keeps its engine ``consequence``,
read as stored."""

from collections.abc import Sequence

from pydantic import JsonValue

from core.agents.protolab import cells
from core.cr import pricing
from core.cr.bundle import CODE_KEY, label
from core.cr.pricing import Swept, consequences
from core.cr.question_states import SETTLED, SUPERSEDED
from core.db import Session
from core.db.cr_rows import CrRow, QuestionRow, SimulationRow
from core.db.repos import questions

GUESS_CHECK = "guess_check"
"""The guess check's detector (ADR 0012 §5): its blocking questions are priced."""
CLOSE_CALL = cells.CLOSE_CALL
"""The close call's detector (ADR 0012 §12.8): its blocking question picks a run's
reading of one system, and is priced from the two runs' figures."""
PROTOLAB_ROUND = frozenset({GUESS_CHECK, CLOSE_CALL})
"""The detectors of the CR's one PROTOLAB question round (§5, §12.8)."""
READING = "reading."
"""A close call's key prefix: ``reading.<system id>``."""


def _priceable(question: QuestionRow) -> bool:
    """Open (not settled, nor closed by an edit), about the behaviour, and not one of
    the Clarifier's or the Explorer's blocking questions: those settle before any
    simulation runs (§8.7)."""
    return (
        question.status not in SETTLED
        and question.status != SUPERSEDED
        and not question.key.startswith(CODE_KEY)
        and (not question.blocking or question.detector in PROTOLAB_ROUND)
    )


async def price(
    session: Session, cr: CrRow, simulation: SimulationRow, swept: Sequence[Swept]
) -> list[str]:
    """``prototype`` calls it in the job's transaction when a run finishes: each open
    question's swept options get ``priced``; returns the IDs it wrote. An option left
    unswept keeps what it had, hidden once the fingerprint moves. Nothing for a
    simulation that isn't ``ok`` or isn't at the CR's fingerprint."""
    if simulation.outcome != "ok" or simulation.fingerprint != cr.fingerprint:
        return []
    written: list[str] = []
    for question in await questions.list_questions(session, cr.id):
        if not _priceable(question):
            continue
        found = (
            pricing.readings(simulation, question.key.removeprefix(READING))
            if question.detector == CLOSE_CALL
            else consequences(simulation, label(question), swept)
        )
        if not found:
            continue
        stored: list[JsonValue] = []
        for raw in question.options:
            got = found.get(str(raw.get("id"))) if isinstance(raw, dict) else None
            if isinstance(raw, dict) and got is not None:
                priced: JsonValue = got.model_dump(mode="json")
                stored.append({**raw, "priced": priced})
            else:
                stored.append(raw)
        await questions.update_question(session, question.id, options=stored)
        written.append(question.id)
    return written
