"""LOGIQ's Clarifier and Explorer (PRD 14 §1), each one structured reply on
``workhorse`` with no tools and no sub-agents: the Clarifier (ADR 0004 §4) reads the
request; the Explorer (ADR 0007 §3) reads the functions and linked planning line items
code chose and says what they mean for it, a premise they contradict included. The
Suggester (ADR 0009 §3) is in ``suggester.py``. No ADK import: the runtime builds
them."""

import html
import json
import re
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

from core.agents import prompts
from core.agents.logiq.schemas import (
    NUMBER,
    ClarifierOutput,
    ExplorerOutput,
    explorer_texts,
    figures,
)
from core.agents.runtime.run import AgentSpec

VERSION = "0.12.0"
CLARIFIER = AgentSpec(
    name="logiq_clarifier",
    version=VERSION,
    model="workhorse",
    output_schema=ClarifierOutput,
)
SLOTS = (
    "change.from",
    "change.to",
    "applies_to",
    "requested_by",
    "why",
    "effective_from",
    "in_flight",
    "constraints",
    "examples",
    "exceptions",
    "success_measure",
    "out_of_scope",
)
"""The request template's slots (PRD 02 §4)."""
BLOCKING_SLOTS = frozenset(
    {
        "change.from",
        "change.to",
        "applies_to",
        "effective_from",
        "in_flight",
        "constraints",
        "examples",
    }
)
"""PRD 02 §4's blocking slots. The others are recorded on the card, never asked."""
CONFIG_BLOCKING_SLOTS = frozenset({"change.from", "change.to", "effective_from"})
"""A ``config_value`` change replaces one value; the plan's other slots stay as they are,
so only these can hold it up."""


def instruction(glossary: dict[str, str], decision_keys: list[str]) -> prompts.Prompt:
    return prompts.render(
        "logiq",
        "clarifier",
        slots=", ".join(f"{s} (blocking)" if s in BLOCKING_SLOTS else s for s in SLOTS),
        config_slots=", ".join(s for s in SLOTS if s in CONFIG_BLOCKING_SLOTS),
        glossary=json.dumps(glossary, sort_keys=True, ensure_ascii=False),
        decision_keys=json.dumps(sorted(decision_keys)),
        schema=json.dumps(ClarifierOutput.model_json_schema()),
    )


_ROLLOUT_WORDS = re.compile(
    r"effective|in_?flight|roll_?out|go_?live|start_date|constraint|example"
)
"""A what-if asks what a change would do, not to make it yet: when it would apply, what
happens in flight, its constraints and examples are decided if it goes ahead, so only
what it changes (``change.from``, ``change.to``) can hold it up. A question on one of the
others, by its key: every one of 0.11.1's eight what-if questions on 25 Nov was keyed
``…effective_from``. Note: key words, not the slot; give ``Ambiguity`` a ``slot`` if a
key ever hides it."""


def asked(output: ClarifierOutput) -> ClarifierOutput:
    """The reply as code asks it: on a what-if, no question on its rollout
    (``_ROLLOUT_WORDS``; the slot stays ``missing`` on the card). In code, not in
    the prompt: 0.11.2's first try said it there, and gap recall fell from 0.92 to 0.83
    over three runs each."""
    if not output.what_if:
        return output
    kept = [a for a in output.ambiguities if not _ROLLOUT_WORDS.search(a.key)]
    return output.model_copy(update={"ambiguities": kept})


MAX_REPLIES = 10
MAX_REPLY_CHARS = 8_000
"""The owner's replies LOGIQ reads: the newest ten, 8,000 characters in all (ADR 0008)."""
_TAG = re.compile(r"<(/?)(request|reply|asked|card|slice|map)", re.IGNORECASE)


@dataclass(frozen=True)
class Reply:
    """One of the requirement owner's replies on the CR: their words, like the request."""

    text: str
    at: datetime


@dataclass(frozen=True)
class Asked:
    """A question the CR already has, so LOGIQ doesn't raise its key again."""

    key: str
    question: str
    status: str
    answer: str | None


def _data(text: str) -> str:
    """Text from a request, a reply, a card or a repo: no tag in it can open or close
    one of ours."""
    return _TAG.sub(r"&lt;\1\2", text)


def as_data(text: str) -> str:
    """``_data`` for the Linker's message, which shares these delimiters."""
    return _data(text)


def kept(replies: Sequence[Reply]) -> tuple[list[Reply], int]:
    """The replies LOGIQ reads, oldest first, and how many older ones were dropped: the
    newest ``MAX_REPLIES`` within ``MAX_REPLY_CHARS``. The newest is always kept, cut to
    the cap when it alone is longer."""
    keep = list(replies[-MAX_REPLIES:])
    while len(keep) > 1 and sum(len(r.text) for r in keep) > MAX_REPLY_CHARS:
        keep.pop(0)
    if keep and len(keep[0].text) > MAX_REPLY_CHARS:
        keep = [Reply(text=keep[0].text[:MAX_REPLY_CHARS], at=keep[0].at)]
    return keep, len(replies) - len(keep)


def _at(when: datetime) -> str:
    return when.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def message(
    request_text: str, replies: Sequence[Reply] = (), asked: Sequence[Asked] = ()
) -> str:
    """The request, then the owner's replies and the questions already asked, each
    delimited as data with its source (PRD 14 §8). A tag inside any of them is escaped,
    so it can't close a delimiter early. With no reply and nothing asked, it is the
    request alone."""
    parts = [f"<request>\n{_data(request_text)}\n</request>"]
    parts += [
        f'<reply n="{n}" at="{_at(r.at)}">\n{_data(r.text)}\n</reply>'
        for n, r in enumerate(kept(replies)[0], 1)
    ]
    if asked:
        listed = [
            {
                "key": a.key,
                "question": a.question,
                "status": a.status,
                "answer": a.answer,
            }
            for a in asked
        ]
        parts.append(
            f"<asked>\n{_data(json.dumps(listed, ensure_ascii=False))}\n</asked>"
        )
    return "\n".join(parts)


# -- the Explorer (ADR 0007 §3) ------------------------------------------------------

EXPLORER = AgentSpec(
    name="logiq_explorer",
    version=VERSION,
    model="workhorse",
    output_schema=ExplorerOutput,
    max_output_tokens=4000,
)


@dataclass(frozen=True)
class Slice:
    """One chosen function's lines, as sent: ``lines[0]`` is file line ``start_line``.
    A ``planning`` slice is a linked line item's formula: ``path`` is ``<model> /
    <module> / <line item>``, ``commit`` the model's version, its lines from 1."""

    ref: str
    path: str
    commit: str
    start_line: int
    lines: tuple[str, ...]
    kind: Literal["code", "planning"] = "code"

    @property
    def end_line(self) -> int:
        return self.start_line + len(self.lines) - 1

    def text(self) -> str:
        return "\n".join(
            f"{self.start_line + i}: {line}" for i, line in enumerate(self.lines)
        )


def explorer_instruction() -> prompts.Prompt:
    return prompts.render(
        "logiq", "explorer", schema=json.dumps(ExplorerOutput.model_json_schema())
    )


def explorer_message(
    request_text: str,
    card: str,
    slices: Sequence[Slice],
    replies: Sequence[Reply] = (),
) -> str:
    """The request with the owner's replies (as the Clarifier reads them), the card and
    each slice, every one delimited as data with its source (PRD 14 §8); a planning
    slice says so (``kind="planning"``), a function's message is as before."""
    parts = [message(request_text, replies), f"<card>\n{_data(card)}\n</card>"]
    for s in slices:
        named = [("ref", s.ref), ("path", s.path), ("commit", s.commit)]
        if s.kind != "code":
            named.insert(0, ("kind", s.kind))
        attrs = " ".join(
            f'{name}="{html.escape(value, quote=True)}"' for name, value in named
        )
        parts.append(f"<slice {attrs}>\n{_data(s.text())}\n</slice>")
    return "\n\n".join(parts)


def _lines_inside(lines: Sequence[int], piece: Slice) -> bool:
    return all(piece.start_line <= n <= piece.end_line for n in lines)


def _cited(output: ExplorerOutput, sent: dict[str, Slice]) -> str | None:
    refs = [n.ref for n in output.notes]
    if len(refs) != len(set(refs)):
        return "write at most one note per slice"
    for ref, lines in [(n.ref, n.lines) for n in output.notes] + [
        (a.ref, a.lines) for a in output.ambiguities
    ]:
        if ref not in sent:
            return f"{ref!r} isn't one of the slices sent"
        if not _lines_inside(lines, sent[ref]):
            piece = sent[ref]
            return f"lines {lines} aren't inside {ref!r} ({piece.start_line}-{piece.end_line})"
    return None


def _verdicts(
    output: ExplorerOutput, held: Collection[str], sent: dict[str, Slice]
) -> str | None:
    """Each held question's verdict: at most one per key the card holds (a key with
    none is asked), and one that doesn't ask cites the sent lines that settle it. An
    asking verdict's citation is never refused: ``judged`` drops a bad one."""
    keys = [v.key for v in output.held]
    if len(keys) != len(set(keys)):
        return "give one held verdict per held question"
    if raised := sorted({a.key for a in output.ambiguities} & set(held)):
        return (
            f"{raised} are held questions: give each a held verdict, not an ambiguity"
        )
    for v in output.held:
        if v.key not in held:
            return f"{v.key!r} isn't a held question on the card"
        if v.ask:
            continue
        if v.ref is None or v.ref not in sent or not v.lines:
            return f"held {v.key!r}: not asking it needs the ref and lines of a sent slice that settle it"
        if not _lines_inside(v.lines, sent[v.ref]):
            piece = sent[v.ref]
            return f"held {v.key!r}: lines {v.lines} aren't inside {v.ref!r} ({piece.start_line}-{piece.end_line})"
    return None


def _stated(request_text: str, replies: Sequence[Reply]) -> str:
    """The owner's words: the request and the replies LOGIQ was sent."""
    return " ".join([request_text, *(r.text for r in kept(replies)[0])])


def explorer_check(
    request_text: str,
    card: str,
    slices: Sequence[Slice],
    replies: Sequence[Reply] = (),
    held: Collection[str] = (),
) -> Callable[[ExplorerOutput], str | None]:
    """The rules the schema can't state: every ref was sent, every cited line is inside
    its slice, one note per slice, a held question's verdict (``_verdicts``), and no
    figure the request, its replies, the card or the code doesn't hold."""
    sent = {s.ref: s for s in slices}
    stated = set(NUMBER.findall(_stated(request_text, replies)))
    stated |= set(NUMBER.findall(card))
    for s in slices:
        stated |= set(NUMBER.findall("\n".join(s.lines)))  # the code, not our prefixes

    def rules(output: ExplorerOutput) -> str | None:
        if (
            problem := _cited(output, sent) or _verdicts(output, held, sent)
        ) is not None:
            return problem
        made_up = {
            n for t in explorer_texts(output) for n in NUMBER.findall(t)
        } - stated
        if made_up:
            return f"these numbers aren't in the request, the card or the code; code computes figures: {sorted(made_up)}"
        return None

    return rules


def check(
    request_text: str,
    glossary: Mapping[str, str] | None = None,
    replies: Sequence[Reply] = (),
) -> Callable[[ClarifierOutput], str | None]:
    """The rule the schema can't state: LOGIQ writes no figure that neither the owner's
    words (the request and its replies) nor the glossary it was given states ("next
    quarter" may be defined with a date)."""
    stated = " ".join(
        [
            _stated(request_text, replies),
            *(glossary or {}).keys(),
            *(glossary or {}).values(),
        ]
    )

    def figures_free(output: ClarifierOutput) -> str | None:
        made_up = figures(output, stated)
        if not made_up:
            return None
        return f"these numbers aren't in the request or the glossary; code computes figures: {sorted(made_up)}"

    return figures_free
