"""A frame's params and where each comes from (ADR 0012 §3, check 1 and 7): a decision
in force, an open question priced by option, cited lines, the request's words, a
signed contract this CR overlaps (ADR 0015 §4), or alternatives nobody decided.
``schemas.py`` re-exports them."""

from typing import Annotated

from pydantic import Field, PositiveInt, StringConstraints

from core.agents.protolab.structure import Name, Out, Scalar

Lines = Annotated[list[PositiveInt], Field(min_length=1)]


class FromDecision(Out):
    """A decision in force: a bound param (§3 check 7) carries no ``by_option``."""

    decision: str
    """Its label, ``D3``."""
    by_option: dict[str, Scalar] | None = None


class FromQuestion(Out):
    """An open question, priced by option (§8.7)."""

    question: str
    by_option: Annotated[dict[str, Scalar], Field(min_length=1)]


class FromCite(Out):
    """Lines of code or a formula that were sent; the value appears in them."""

    cite: str
    """The ref."""
    lines: Lines


class FromRequest(Out):
    request: Annotated[str, StringConstraints(min_length=1)]
    """The request's words, verbatim."""


CONTRACT_LABEL = r"^CR-\d{4,} v\d+$"
"""A signed contract version as a param cites it: ``CR-1042 v2``."""


def contract_label(cr: str, version: int) -> str:
    return f"{cr} v{version}"


class FromContract(Out):
    """A param a signed contract holds, with the same name and value (ADR 0015 §4,
    check 10): decided or set there, so never swept. ``signed_check`` holds it."""

    contract: Annotated[str, StringConstraints(pattern=CONTRACT_LABEL)]


class Assumed(Out):
    """Nobody decided it: the guess check (§5) sweeps the alternatives."""

    assumed: Annotated[list[Scalar], Field(min_length=2)]


type ParamSource = (
    FromDecision | FromQuestion | FromCite | FromRequest | FromContract | Assumed
)


class Param(Out):
    name: Name
    value: Scalar
    source: ParamSource


class Rounding(Out):
    """How code rounds a ``decimal`` output (0.7.0, CR-1063): the frame params that
    hold its decimal places (an ``int``) and its mode (``rounding.MODES``), so each is
    sourced, checked, swept and signed as any param is. The model never rounds."""

    places: Name
    mode: Name
