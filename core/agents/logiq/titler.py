"""LOGIQ's Titler: one structured reply on ``fast``, no tools and no sub-agents. It
reads the request as data and names the change in a short title. Code checks the title
(``problem``) and the runtime gives one retry; ``core/cr/titling.py`` runs it."""

import json
import re
from collections.abc import Callable

from core.agents import prompts
from core.agents.logiq.agent import VERSION
from core.agents.logiq.agent import message as request_message
from core.agents.logiq.schemas import NUMBER, TITLE_CHARS, TitlerOutput
from core.agents.runtime.run import AgentSpec

TITLER = AgentSpec(
    name="logiq_titler",
    version=VERSION,
    model="fast",
    output_schema=TitlerOutput,
)
MIN_WORDS = 2
MAX_WORDS = 8
"""The prompt asks for 3 to 8 words; code refuses fewer than 2 or more than 8."""
READ_CHARS = 4_000
"""The start of the request the Titler reads: a title needs no more, and a long ticket
costs nothing past it."""
_DANGLING = (".", ",", ";", ":", "-", "\u2013", "\u2014", "/", "&")  # en, em dash
_TAG = re.compile(r"</?[A-Za-z]")
"""Markup: a tag opening or closing. A lone ``<`` or ``>`` ("> 100% of quota") is text."""
_TITLE_CASE_WORDS = 3
"""Later words, all capitalised, that make a title Title Case rather than a name."""


def instruction() -> prompts.Prompt:
    return prompts.render(
        "logiq",
        "titler",
        max_chars=str(TITLE_CHARS),
        words=f"{MIN_WORDS + 1} to {MAX_WORDS}",
        schema=json.dumps(TitlerOutput.model_json_schema()),
    )


def _head(request_text: str) -> str:
    return request_text[:READ_CHARS]


def message(request_text: str) -> str:
    """The start of the request, delimited as data (PRD 14 §8), as the Clarifier
    reads it."""
    return request_message(_head(request_text))


def _title_case(words: list[str]) -> bool:
    """Every later word capitalised, acronyms and figures aside: "Pay 8% Commission
    On Closed Deals"."""
    later = [w for w in words[1:] if w[0].isalpha() and not w.isupper()]
    return len(later) >= _TITLE_CASE_WORDS and all(w[0].isupper() for w in later)


def _shape(title: str) -> str | None:
    if not title.strip() or "\n" in title:
        return "write the title on one line"
    if len(title) > TITLE_CHARS:
        return f"write at most {TITLE_CHARS} characters"
    if _TAG.search(title) or title[0] in "\"'":
        return "write plain text, with no markup or quotes around it"
    if "…" in title or "..." in title:
        return "write no ellipsis: leave words out instead"
    if title.endswith(_DANGLING):
        return "end on a whole word, with no full stop or dangling punctuation"
    return None


def problem(title: str, request_text: str) -> str | None:
    """What breaks the title rules, or None: one line of plain text, at most
    ``TITLE_CHARS``, 2 to 8 whole words, sentence case, no ellipsis or full stop, and no
    figure the request (its start, as the Titler reads it) doesn't write."""
    if (wrong := _shape(title)) is not None:
        return wrong
    words = title.split()
    if not MIN_WORDS <= len(words) <= MAX_WORDS:
        return f"write {MIN_WORDS + 1} to {MAX_WORDS} words"
    if title[0].isalpha() and not title[0].isupper():
        return "start with a capital letter (sentence case)"
    if _title_case(words):
        return "write in sentence case: capitals only for the first word and names"
    made_up = set(NUMBER.findall(title)) - set(NUMBER.findall(_head(request_text)))
    if made_up:
        return f"these numbers aren't in the request: {sorted(made_up)}"
    return None


def check(request_text: str) -> Callable[[TitlerOutput], str | None]:
    """``problem`` as the runtime's check."""
    return lambda output: problem(output.title, request_text)
