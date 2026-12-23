"""What Home reads of the starter suggestions (ADR 0009 §6): the stored set, every cited
node checked live, and the state of the project's last run, derived from the queue
and the latest Suggester ``agent_run`` row, with nothing stored for it. A GET reads
rows and the queue and nothing else: it never generates."""

import uuid
from typing import Literal

from pydantic import AwareDatetime

from core import queue
from core.cr import suggest
from core.cr.schemas import Schema
from core.db import Session
from core.db.repos import suggestions

type State = Literal["ready", "preparing", "failed"]


class Touch(Schema):
    kind: str
    """``model``, ``module``, ``line_item``, ``file`` or ``function``."""
    label: str
    parent: str | None
    """The model, repo or file it sits in; Home shows ``parent · label``."""


class SuggestionOut(Schema):
    id: uuid.UUID
    text: str
    change_type: Literal["config_value", "logic_change", "new_capability"]
    why: str
    touches: list[Touch]


class SuggestionsOut(Schema):
    state: State
    """``preparing`` while the job is queued or running; ``failed`` when the last run
    stored nothing (a provider error, a twice-invalid reply, or every suggestion
    dropped); else ``ready``. With no items, Home shows its static examples."""
    generated_at: AwareDatetime | None
    """When the stored set was made; null when there is none."""
    failed_at: AwareDatetime | None
    """When the last run ended, if it stored nothing; else null."""
    items: list[SuggestionOut]


async def listing(session: Session, project_id: uuid.UUID) -> SuggestionsOut:
    rows = await suggestions.listed(session, project_id)
    last = await suggestions.last_run(session, project_id, suggest.AGENT)
    failed_at = None
    if last is not None and not last[1]:
        failed_at = last[0].ended_at or last[0].started_at
    state: State = "failed" if failed_at else "ready"
    if await queue.pending(suggest.key(project_id)):
        state = "preparing"
    return SuggestionsOut(
        state=state,
        generated_at=max((r.created_at for r in rows), default=None),
        failed_at=failed_at,
        items=[
            SuggestionOut(
                id=r.id,
                text=r.text,
                change_type=r.change_type,  # pyright: ignore[reportArgumentType] - the CHECK holds it
                why=r.why,
                touches=[
                    Touch.model_validate(
                        {k: c.get(k) for k in ("kind", "label", "parent")}
                    )
                    for c in r.cites
                ],
            )
            for r in rows
        ],
    )
