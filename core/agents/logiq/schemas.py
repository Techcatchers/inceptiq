"""LOGIQ's Clarifier contract (ADR 0004 §4, PRD 14 §4): what it reads and the one reply
it returns. It returns no figures: every figure is code's, computed afterwards."""

import re
from typing import Annotated, Literal, cast

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationInfo,
    model_validator,
)

from core.risk.rubric import ChangeType

SCHEMA_VERSION = "3"
NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
"""A figure as it appears in text: 8, 2027, 300,000, 1.5."""
Key = Annotated[
    str, StringConstraints(pattern=r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$")
]
Short = Annotated[str, StringConstraints(min_length=1, max_length=600)]


class Out(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Slot(Out):
    slot: str
    state: Literal["filled", "missing", "vague"]
    value: str | None
    quote: str | None
    """The words in the request it comes from; null when missing."""
    confidence: float = Field(ge=0, le=1)


class Fact(Out):
    value: bool
    quote: str | None
    """Required when ``value`` is true: a fact without a quote isn't evidence."""

    @model_validator(mode="after")
    def _quoted(self, info: ValidationInfo) -> Fact:
        """A true fact quotes the request word for word; validated with the request
        as ``context={"request": …}``, the quote must be in it."""
        if not self.value:
            return self
        if not (self.quote and self.quote.strip()):
            msg = "a true fact needs a quote from the request"
            raise ValueError(msg)
        context = cast("dict[str, object]", info.context or {})
        request = context.get("request")
        if isinstance(request, str) and self.quote not in request:
            msg = f"the quote {self.quote!r} isn't in the request"
            raise ValueError(msg)
        return self


class Facts(Out):
    employee_pay: Fact
    financial_reporting: Fact
    """Stored as ``commission_expense`` before 0.10.0; readers take either key."""
    customer_visible: Fact
    sensitive_attribute: Fact


# An option is words only since 0.10.0 (no engine rule): nothing prices it at ask time,
# only a simulation's sweep (ADR 0012 §8.7). A comment, not a docstring: the model reads
# docstrings in the schema.
class Option(Out):
    id: Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,30}$")]
    text: Short


class Ambiguity(Out):
    detector: Literal[
        "missing_slot", "unknown_term", "vague_quantity", "several_readings", "conflict"
    ]
    phrase: Short
    """The quoted words that can be read more than one way."""
    key: Key
    scope: dict[str, str | list[str]]
    question: Short
    why: Short
    blocking: bool
    decides: Literal["intent", "rule"] = Field(
        description="Who answers: intent is what the requester wants the change to do;"
        " rule is how an existing business policy or system rule works, decided by"
        " the department that owns it."
    )
    options: Annotated[list[Option], Field(min_length=2, max_length=4)]


class ClarifierOutput(Out):
    change_type: ChangeType
    change_type_confidence: float = Field(ge=0, le=1)
    what_if: bool = False
    """The request asks what a change would affect or do, not to make it yet (LOGIQ
    0.11.2): code then asks nothing on when or how it would roll out (``agent.asked``)."""
    understood: Short
    cant_tell: list[Short]
    slots: list[Slot]
    facts: Facts
    ambiguities: list[Ambiguity]


def texts(output: ClarifierOutput) -> list[str]:
    """Everything LOGIQ wrote in words, where a computed figure would show."""
    found = [output.understood, *output.cant_tell]
    for ambiguity in output.ambiguities:
        found += [
            ambiguity.question,
            ambiguity.why,
            *(o.text for o in ambiguity.options),
        ]
    return found


def figures(output: ClarifierOutput, request: str) -> set[str]:
    """The numbers LOGIQ wrote that the request doesn't state: figures it made up."""
    stated = set(NUMBER.findall(request))
    return {n for text in texts(output) for n in NUMBER.findall(text)} - stated


# -- the Explorer (ADR 0007 §3) ------------------------------------------------------

Lines = Annotated[list[int], Field(min_length=1, max_length=5)]
"""File line numbers inside the slice the note or question is about."""


class FunctionNote(Out):
    ref: str
    """A slice that was sent."""
    changes: Literal["likely", "unlikely", "unclear"]
    why: Short
    lines: Lines


# An option as the Explorer writes it, with ``detail``: one or two sentences on what
# picking it means, shown under it (LOGIQ 0.12.0). The Clarifier's
# options have none: asking for them cost its gap recall (0.967 to about 0.89, 27 Nov).
class ExplainedOption(Option):
    detail: Short | None = None


class OptionDetail(Out):
    id: str
    detail: Short


class CodeAmbiguity(Ambiguity):
    """A question the source raises: it disagrees with the card, leaves a gap, or
    contradicts what the request says happens today (``premise_conflict``)."""

    detector: Literal["code_conflict", "code_gap", "premise_conflict"]  # pyright: ignore[reportIncompatibleVariableOverride] - the Explorer's own detectors
    options: Annotated[list[ExplainedOption], Field(min_length=2, max_length=4)]  # pyright: ignore[reportIncompatibleVariableOverride] - with each option's line
    ref: str
    lines: Lines


# A question LOGIQ held back until the code was read (LOGIQ 0.12.0): ``ask`` it, or not,
# because the cited lines leave its choice no room; code asks it unless the verdict says
# otherwise and cites a sent slice. A comment, not a docstring: a class docstring is the
# schema's description, which the model reads.
class HeldVerdict(Out):
    key: str
    ask: bool
    why: Short
    ref: str | None = None
    lines: Annotated[list[int], Field(max_length=5)] = Field(default_factory=list[int])
    details: list[OptionDetail] = Field(default_factory=list[OptionDetail])


class ExplorerOutput(Out):
    notes: list[FunctionNote]
    """At most one per slice."""
    ambiguities: Annotated[list[CodeAmbiguity], Field(max_length=3)]
    held: list[HeldVerdict] = Field(default_factory=list[HeldVerdict])
    """One per held question on the card; none when the card holds none."""


def explorer_texts(output: ExplorerOutput) -> list[str]:
    """Everything the Explorer wrote in words, where a computed figure would show."""
    found = [note.why for note in output.notes]
    for ambiguity in output.ambiguities:
        found += [
            ambiguity.phrase,
            ambiguity.question,
            ambiguity.why,
            *(o.text for o in ambiguity.options),
            *(o.detail for o in ambiguity.options if o.detail),
        ]
    for verdict in output.held:
        found += [verdict.why, *(d.detail for d in verdict.details)]
    return found


# -- the Suggester (ADR 0009 §3) -----------------------------------------------------


class Suggestion(Out):
    """One example request, citing the digest entries it would change."""

    text: Annotated[str, StringConstraints(min_length=1, max_length=200)]
    change_type: Literal["config_value", "logic_change", "new_capability"]
    cites: Annotated[
        list[Annotated[str, StringConstraints(max_length=16)]],
        Field(min_length=1, max_length=4),
    ]
    """Digest handles (``n1``…)."""
    why: Annotated[str, StringConstraints(min_length=1, max_length=160)]


class SuggesterOutput(Out):
    suggestions: Annotated[list[Suggestion], Field(min_length=3, max_length=5)]


# -- the Titler ----------------------------------------------------------------------


TITLE_CHARS = 60


class TitlerOutput(Out):
    """A CR's short title, stripped of surrounding whitespace. The schema caps its
    length; ``titler.problem`` checks the rest."""

    title: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=TITLE_CHARS),
    ]


class MatcherOutput(Out):
    """The Matcher's pick (ADR 0014 §2): one of the candidate departments, word for
    word, or ``none`` or ``ambiguous``; ``matcher.problem`` checks it against the list."""

    pick: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
    ]


# -- the Linker (ADR 0016 §1) --------------------------------------------------------

LABEL_CHARS = 60


class LinkArea(Out):
    """One area of the change, in the business's words, with the map entries that
    hold it."""

    label: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=LABEL_CHARS),
    ]
    """"Choosing which fee applies to a shipment": no code, no figure."""
    refs: Annotated[list[str], Field(min_length=1, max_length=8)]
    """Map entries: ``path#name``, ``path`` or a directory, copied from a ``<map>``."""
    why: Short


class LinkerOutput(Out):
    areas: Annotated[list[LinkArea], Field(max_length=5)]
    terms: Annotated[list[str], Field(max_length=24)]
    """Words to search with, in the repo's own vocabulary."""
