"""Conformance's shapes (ADR 0012 §6, ADR 0015 §6): a contract's cells as stored and as
the Contract page reads them. Split from ``contract_schemas``, which re-exports them."""

from typing import Literal

from pydantic import AwareDatetime, Field

from core.agents.protolab.schemas import Cite, Outputs, Sha256, Traces
from core.cr.schemas import Schema


class ConformanceCell(Schema):
    """A scenario-by-system: that system's as-is, as Simulate showed it, against the
    contract's expected outputs (§6)."""

    scenario: str
    system: str
    status: Literal["pass", "fail", "not_run", "waits_structure"]
    """``waits_structure``: the to-be reads a proposed object that doesn't exist yet
    (§6), named in ``waits_for``; ``not_run``: see ``reason``."""
    reason: (
        Literal[
            "disagree",
            "close_call",
            "failed",
            "left_out",
            "refused",
            "refs_gone",
            "replaced",
        ]
        | None
    ) = None
    """Why it didn't run, set only for ``not_run``: the runs disagree (k = 3), the two
    runs are a close call still undecided after the CR's round (§12.8), no run's call
    returned, the scenario was left out of the expected outcomes, act 6's
    re-derivation refused every run's logic (its checks failed after the retry), or
    the symbols or line items the contract cites are gone at the newer commit, or a
    later contract replaced the system (ADR 0015 §6, ``replaced_by``)."""
    waits_for: list[str] = Field(default_factory=list[str])
    diff: list[str] = Field(default_factory=list[str])
    """Act 6 (§6): a proposed object that now exists but differs from what was
    proposed, one line per difference (``<object>: format number, found text``); the
    cell fails on it."""
    breaks: list[str]
    """The decision labels whose params differ, for a fail."""
    as_is: Outputs | None
    to_be: Outputs | None
    cites: list[Cite]
    traces: Traces


class Rederivation(Schema):
    """Act 6's re-derivation of one system at a newer commit."""

    system: str
    commit: str
    code_hashes: list[Sha256]
    at: AwareDatetime


class StoredConformance(Schema):
    """The ``conformance`` column."""

    cells: list[ConformanceCell]
    rederived: list[Rederivation] = Field(default_factory=list[Rederivation])
    """Act 6's re-derivations, oldest first; a system's last one is the commit its
    cells were read at."""


class ConformanceCount(Schema):
    passed: int = Field(ge=0, alias="pass")
    fail: int = Field(ge=0)
    not_run: int = Field(ge=0)
    """``not_run`` and ``waits_structure`` cells."""


class Rederiving(Schema):
    """A re-derivation queued or running: the system and the commit (or revision) it
    reads."""

    system: str
    commit: str


class Conformance(StoredConformance):
    """The stored cells and re-derivations as the Contract page reads them."""

    rederiving: list[Rederiving]
    """The contract's systems whose re-derivation is queued or running now, each
    with the commit its job reads (read from the queue, never stored). The page
    polls ``get_contract`` while it isn't empty."""
