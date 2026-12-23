"""A question's answers and its decision as the API shows them (ADR 0004 §7, ADR 0010
§3, ADR 0017 §5). Moved out of ``schemas.py`` as they are, to keep it short."""

from pydantic import AwareDatetime, NonNegativeInt

from core.cr.schemas import CrId, DepartmentRef, PersonRef, Schema


class AnswerOut(Schema):
    person: PersonRef
    option_id: str | None
    other_text: str | None
    at: AwareDatetime
    card_version: NonNegativeInt
    """The card version the answer was given against ("pinned to card v3")."""


class RetiredNote(Schema):
    """An admin retired the decision (ADR 0017 §5): when, and the later decision that
    replaces it, if one does."""

    at: AwareDatetime
    superseded_by: str | None


class DecisionOut(Schema):
    id: str
    """``D-0143``."""
    value: str
    by: PersonRef | None
    """Null for a decision recorded before INCEPTIQ (a seeded one)."""
    at: AwareDatetime
    reused_from: CrId | None
    """The CR that first decided it, when this CR reuses the decision."""
    awaiting: DepartmentRef | None
    """The department whose approval a decision the requester stated still needs; null
    once approved, or for one an authority made (ADR 0010 §3)."""
    retired: RetiredNote | None = None
    """Set once an admin retired it: still in force on this CR, never reused by a new
    question. The card adds a quiet "Retired" note beside "Decided"."""
