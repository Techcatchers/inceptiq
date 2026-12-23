"""A scripted evaluator for tests (synthetic, no model): it reads code's ``EvalInput``
from the message it was sent and replies with an ``Evaluation`` code accepts, each side
scored by a callable, so a test scores runs by what they do, whatever their label.

    given_of(messages) -> EvalInput
    reply(given, score) -> str            a valid reply's JSON
    judge(score) -> Callable[[messages], str]
"""

import json
from collections.abc import Callable, Sequence
from typing import Any, cast

from core.agents.protolab.eval_schemas import (
    Coverage,
    EvalInput,
    Evaluation,
    Overall,
    RunSystemIn,
    SectionScore,
    SideScore,
    SystemScore,
    pick_for,
)

type Score = Callable[[str, RunSystemIn, str], int]
"""``(label, the run's system, section) -> 0..4``."""
OPEN, CLOSE = "<evaluation_input>\n", "\n</evaluation_input>"


def _text(messages: Sequence[Any]) -> str:
    parts: list[str] = []
    for m in cast("Sequence[dict[str, Any]]", messages):
        content: Any = m.get("content")
        if isinstance(content, str):
            parts.append(content)
        elif isinstance(content, list):
            items = cast("list[dict[str, Any]]", content)
            parts += [str(p.get("text", "")) for p in items]
    return "\n".join(parts)


def given_of(messages: Sequence[Any]) -> EvalInput:
    text = _text(messages)
    body = text[text.index(OPEN) + len(OPEN) : text.index(CLOSE)]
    return EvalInput.model_validate(json.loads(body))


def _side(score: int) -> SideScore:
    return SideScore(score=score, reasons=["Follows the request as written"])


def _four(*_: object) -> int:
    return 4


def reply(given: EvalInput, score: Score = _four) -> str:
    runs = {r.label: {s.system: s for s in r.systems} for r in given.runs}
    systems: list[SystemScore] = []
    total = {"a": 0, "b": 0}
    for system in given.systems:
        sections: list[SectionScore] = []
        for name in system.sections:
            a, b = (score(x, runs[x][system.system], name) for x in ("a", "b"))
            total["a"], total["b"] = total["a"] + a, total["b"] + b
            sections.append(
                SectionScore(section=name, a=_side(a), b=_side(b), pick=pick_for(a, b))
            )
        systems.append(SystemScore(system=system.system, sections=sections))
    count = sum(len(s.sections) for s in given.systems)
    return Evaluation(
        systems=systems,
        coverage=[Coverage(scenario=s.id, verdict="keep") for s in given.scenarios],
        overall=Overall(
            pick=pick_for(total["a"], total["b"], count),
            reasons=["Both read the request the same way"],
        ),
    ).model_dump_json()


def judge(score: Score = _four) -> Callable[[Sequence[Any]], str]:
    return lambda messages: reply(given_of(messages), score)
