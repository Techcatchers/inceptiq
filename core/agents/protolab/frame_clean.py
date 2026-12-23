"""The frame's last reply, cleaned where only its display or a claim is wrong (0.6.3,
CR-1061 on 23 Nov: both models' frames were refused twice, so nothing ran, on number
words in the statement, the entity and scenario titles, a claim nothing can test, and
an enum coded in digits). The first reply is refused for each as before, with the one
retry; on the last (``derive.frame``) code cleans these rather than lose the
simulation, and returns every cleaning for the runs' waived failures
(``FRAME_CLEANED``), never silently:

- a ``statement`` sentence stating a number word check 8 refuses is dropped (when every
  sentence states one, nothing is dropped and check 8 refuses it);
- the entity loses its number words when each stands alone and words remain, else it
  reads ``record``;
- a scenario title stating one reads as the scenario's id;
- a claim (``exercises``) on no param, decision or question, or on one with no options
  or alternatives to try, is dropped;
- an enum's or a text's values written as figures (``1``, ``2``) are kept as its codes.

A digit in a statement, the entity or a title still refuses: a figure is never cleaned
away. Pure."""

import re
from collections.abc import Callable

from core.agents.number_words import WORD, WORDS, words
from core.agents.protolab.cells import alternatives
from core.agents.protolab.figures import allowed_figures, figure_values
from core.agents.protolab.inputs import Inputs
from core.agents.protolab.schemas import Frame, Scenario

FRAME_CLEANED = "frame_cleaned"
"""A run's waived failure kind: what the frame's last reply had cleaned (0.6.3)."""
ENTITY = "record"
"""The entity when its number words can't be removed soundly."""
_SENTENCE = re.compile(r"(?<=[.!?])\s+")
_LETTER = re.compile(r"[^\W\d_]")


def digit_value_problems(frame: Frame) -> list[str]:
    """An enum's or a text's values written as figures, on the first reply: check 8
    leaves them to this, so the retry is told to use words (the last reply keeps them
    as codes)."""
    return [
        f"{f.name}'s values {', '.join(found)} are figures: give each value a word code"
        " that says what it means, never a digit"
        for f in [*frame.record_schema.fields, *frame.outputs]
        if (found := figure_values(f.values))
    ]


def said(refused: set[str]) -> str:
    return ", ".join(f"'{w}'" for w in sorted(refused))


def sentences_kept(
    text: str,
    allowed: set[str],
    where: str = "statement",
    stated: Callable[[str], str] | None = None,
) -> tuple[str, list[str]]:
    """``text`` without its sentences that state what check 8 refuses, and what was
    dropped; unchanged when every sentence states some. ``stated`` says what a sentence
    states (number words alone by default: a figure in the frame is never cleaned
    away)."""

    def says(sentence: str) -> str:
        if stated is not None:
            return stated(sentence)
        return said(words(sentence) - allowed)

    sentences = [s for s in _SENTENCE.split(text.strip()) if s]
    kept = [s for s in sentences if not says(s)]
    if not kept or len(kept) == len(sentences):
        return text, []
    dropped = [
        f"{where} sentence {n} dropped: it states {says(s)}"
        for n, s in enumerate(sentences, 1)
        if says(s)
    ]
    return " ".join(kept), dropped


def stripped(text: str, refused: set[str]) -> str | None:
    """``text`` without its ``refused`` number words, when each stands alone (no
    hyphen joins it to a word) and a word is left; else None."""
    hits = [m for m in WORD.finditer(text) if WORDS[m.group(1).casefold()] in refused]
    if any("-" in text[max(m.start() - 1, 0) : m.end() + 1] for m in hits):
        return None
    out = " ".join(
        WORD.sub(
            lambda m: "" if WORDS[m.group(1).casefold()] in refused else m.group(0),
            text,
        ).split()
    )
    return out if _LETTER.search(out) else None


def cleaned(frame: Frame, inputs: Inputs) -> tuple[Frame, list[str]]:
    """The frame with its display and claims cleaned, and what was cleaned; a frame
    with nothing to clean comes back as it is, with an empty list."""
    allowed = allowed_figures(frame, inputs.sources())
    statement, done = sentences_kept(frame.statement, allowed)
    schema = frame.record_schema
    if refused := words(schema.entity) - allowed:
        entity = stripped(schema.entity, refused) or ENTITY
        done.append(f"the entity reads {entity!r}: it stated {said(refused)}")
        schema = schema.model_copy(update={"entity": entity})
    claimable = {p.name for p in frame.params} | inputs.labels()
    scenarios: list[Scenario] = []
    for s in frame.scenarios:
        update: dict[str, object] = {}
        if refused := words(s.title) - allowed:
            update["title"] = s.id
            done.append(f"scenario {s.id}'s title is its id: it stated {said(refused)}")
        claims = [c for c in s.exercises if c in claimable and alternatives(frame, c)]
        done += [
            f"scenario {s.id}'s claim {c} dropped: no param, decision or question"
            " with options or alternatives to try"
            for c in s.exercises
            if c not in claims
        ]
        if claims != s.exercises:
            update["exercises"] = claims
        scenarios.append(s.model_copy(update=update) if update else s)
    done += [
        f"{f.name}'s values {', '.join(found)} kept as codes: they are figures"
        for f in [*schema.fields, *frame.outputs]
        if (found := figure_values(f.values))
    ]
    if not done:
        return frame, []
    changed = {"statement": statement, "record_schema": schema, "scenarios": scenarios}
    return frame.model_copy(update=changed), done
