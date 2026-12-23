"""One system's map for LOGIQ's Linker (ADR 0016 §1, §7 seam 1): a repo's
(``repo_map``) or a planning model's (``model_map``), built by code from the index
alone. ``entries`` are exactly what ``text`` shows, so every ref the Linker returns is
checked against what it was sent. Pure."""

from dataclasses import dataclass, field
from typing import Literal

type SystemKind = Literal["code", "planning"]


@dataclass(frozen=True, kw_only=True)
class SystemMap:
    kind: SystemKind
    object: str
    label: str
    """What the map tag calls it: a repo's ``owner/name``, a model's unique name."""
    version: str
    """A repo's commit, a model's version: what a stored link is reused at."""
    tier: str
    """The richest tier that fit the system's share of the budget."""
    text: str
    entries: frozenset[str]
    """Every entry the text shows: ``path#name``, ``path`` or ``dir/`` for code; a
    module or a module's line item for planning."""
    kinds: dict[str, str] = field(default_factory=dict[str, str])
    """Code only: a shown symbol's kind, by its ref (``resolve`` keeps functions
    apart)."""
