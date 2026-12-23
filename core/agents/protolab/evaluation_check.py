"""What code checks on an ``Evaluation`` (ADR 0012 §12.6), pure: each problem one
line, for the one retry's ``<problems>`` block; empty when code accepts the reply.

- **Structure:** every system sent, exactly once, with exactly its sections in order.
- **Scenarios:** every ID named exists in the union; coverage lists each scenario once,
  a ``duplicate``'s ``of`` another one, a ``keep`` none.
- **Picks agree with the scores** (``pick_for``), ``overall`` over the summed scores.
- **Reasons:** check 8 (no figure but a displayed param value, the request's or a
  decision's, the rubric's "one" pointed at the guidance); no scenario ID written out
  (one with a digit or a hyphen); no run named by its label (``a`` and ``b`` mean
  different runs in each order); no code fence and no line of the sent code that
  holds code.
"""

import re
from collections import Counter
from collections.abc import Iterator

from core.agents.protolab import agent
from core.agents.protolab.eval_schemas import (
    EvalInput,
    Evaluation,
    SectionPick,
    pick_for,
)
from core.agents.protolab.figures import (
    Sources,
    allowed_from,
    figures_problems,
    word_problem,
)

FENCE = "```"
LABELLED = re.compile(r"\b(?:run|side|program)\s+[\"'(`]?[ab]\b", re.I)
"""A run named by its label: "run a", "Program B", "side (a)". Note: singular
nouns only, so "runs a check" passes; a rarer "run a check" costs one retry."""
POSSESSIVE = re.compile(
    r"\b(?:[AB]|b)['\u2019]s\b"
)  # re reads \u2019, the curly apostrophe
"""A label's possessive: "A's lines", "b's figure" ("a's" is too rare to need)."""
BARE = re.compile(
    r"\b(?i:than|unlike|like|versus|vs\.?|and|or)\s+"
    r"(?:[bB]\b|A\b(?!\s+[a-z])|a(?=\s*(?:[.,;:!?)]|$)))"
)
"""A bare label after a comparison: "than b", "unlike A", "or a." The article "a"
counts only when no word follows it, so "than a gross reading" is prose."""
CODE_CHAR = re.compile(r"[()\[\]{}=*+/<>]|[A-Za-z]\w*[_.]\w")
"""A line is code when it holds an operator or bracket, or an identifier with ``_`` or
``.`` (``deal.amount_cents``): prose quoting a plain sentence of a slice passes."""
MIN_CODE_LINE = 8
SHOWN_LINE = 60
"""The matched line, truncated, named in the problem."""
ONE = "one"
_NUMBERED = re.compile(r"^\d+: ")
_DIFF_MARK = re.compile(r"^[-+ ]")
_ID_LIKE = re.compile(r"[\d-]")


def _squeezed(text: str) -> str:
    return " ".join(text.split())


def _code_lines(given: EvalInput) -> set[str]:
    """Every sent source and draft line that holds code, whitespace collapsed."""
    lines = [
        _NUMBERED.sub("", line)
        for source in given.sources
        for piece in source.pieces
        for line in piece.text.splitlines()
    ]
    lines += [
        _DIFF_MARK.sub("", line)
        for run in given.runs
        for system in run.systems
        if system.draft is not None
        for line in system.draft.text.splitlines()
        if not line.startswith(("---", "+++", "@@"))
    ]
    return {
        s
        for line in lines
        if len(s := _squeezed(line)) >= MIN_CODE_LINE and CODE_CHAR.search(s)
    }


def _labelled(text: str) -> bool:
    return bool(LABELLED.search(text) or POSSESSIVE.search(text) or BARE.search(text))


def _figure_problems(where: str, text: str, allowed: set[str]) -> list[str]:
    """Check 8, with the rubric's own "one" pointed at the guidance: the levels say
    "one boundary", and a reason echoing them states a number word."""
    word = word_problem(where, ONE)
    return [
        f"{where}: remove the number word '{ONE}': don't repeat a level's 'one', write"
        " 'a boundary' or 'a single exception'"
        if p == word
        else p
        for p in figures_problems(where, text, allowed)
    ]


def _reasons(ev: Evaluation) -> Iterator[tuple[str, str]]:
    """Every reason, with where it is."""
    for system in ev.systems:
        for section in system.sections:
            for side in ("a", "b"):
                for text in getattr(section, side).reasons:
                    yield f"{system.system} {section.section} {side}", text
    for c in ev.coverage:
        for text in c.reasons:
            yield f"coverage of {c.scenario}", text
    for text in ev.overall.reasons:
        yield "overall", text


def _reason_problems(ev: Evaluation, given: EvalInput) -> list[str]:
    sources = Sources(
        request=given.request,
        decisions={d.label: f"{d.question}: {d.value}" for d in given.decisions},
    )
    allowed = allowed_from((p.value for p in given.params), sources)
    code = _code_lines(given)
    ids = [  # an ID without a digit or hyphen ("normal") reads as a word
        (s.id, re.compile(rf"(?<![\w-]){re.escape(s.id)}(?![\w-])"))
        for s in given.scenarios
        if _ID_LIKE.search(s.id)
    ]
    out: list[str] = []
    for where, text in _reasons(ev):
        if FENCE in text:
            out.append(f"{where}: a reason holds a code fence: describe it in words")
        squeezed = _squeezed(text)
        quoted = next((line for line in sorted(code) if line in squeezed), None)
        if quoted is not None:
            shown = agent.data(quoted[:SHOWN_LINE])
            out.append(
                f"{where}: a reason quotes the sent code ({shown}): describe it in words"
            )
        if _labelled(text):
            out.append(
                f"{where}: a reason names a run by its label: each reason sits under"
                " its side already, so say what the program does"
            )
        out += [
            f"{where}: a reason writes scenario {sid}: name it in scenarios instead"
            for sid, pattern in ids
            if pattern.search(text)
        ]
        out += _figure_problems(where, text, allowed)
    return out


def _structure_problems(ev: Evaluation, given: EvalInput) -> list[str]:
    want = {s.system: s.sections for s in given.systems}
    seen = Counter(s.system for s in ev.systems)
    out = [f"system {s} is missing" for s in want if s not in seen]
    out += [f"system {s} wasn't sent: leave it out" for s in seen if s not in want]
    out += [
        f"system {s} appears {n} times: once only" for s, n in seen.items() if n > 1
    ]
    for system in ev.systems:
        got = [s.section for s in system.sections]
        if system.system in want and got != want[system.system]:
            sections = ", ".join(want[system.system])
            out.append(
                f"system {system.system}: its sections must be exactly {sections},"
                " in that order"
            )
    return out


def _scenario_problems(ev: Evaluation, given: EvalInput) -> list[str]:
    ids = {s.id for s in given.scenarios}
    out = [
        f"{system.system} {section.section} {side}: scenario {sid} isn't in scenarios"
        for system in ev.systems
        for section in system.sections
        for side in ("a", "b")
        for sid in getattr(section, side).scenarios
        if sid not in ids
    ]
    listed = Counter(c.scenario for c in ev.coverage)
    out += [f"coverage: scenario {s} is missing" for s in sorted(ids - set(listed))]
    out += [
        f"coverage: scenario {s} isn't in scenarios" for s in listed if s not in ids
    ]
    out += [
        f"coverage: scenario {s} is listed {n} times"
        for s, n in listed.items()
        if n > 1
    ]
    for c in ev.coverage:
        if c.verdict == "keep" and c.of is not None:
            out.append(f"coverage of {c.scenario}: a keep has no of")
        if c.verdict == "duplicate" and (c.of not in ids or c.of == c.scenario):
            out.append(
                f"coverage of {c.scenario}: of must be another scenario in scenarios"
            )
    return out


def _pick_problems(ev: Evaluation) -> list[str]:
    out: list[str] = []
    a = b = 0
    count = 0
    for system in ev.systems:
        for s in system.sections:
            want: SectionPick = pick_for(s.a.score, s.b.score)
            if s.pick != want:
                out.append(
                    f"{system.system} {s.section}: pick {s.pick} contradicts its"
                    f" scores ({s.a.score} and {s.b.score}): it must be {want}"
                )
            a, b, count = a + s.a.score, b + s.b.score, count + 1
    if count and ev.overall.pick != (want := pick_for(a, b, count)):
        out.append(
            f"overall: pick {ev.overall.pick} contradicts the summed scores"
            f" ({a} and {b}): it must be {want}"
        )
    return out


def problems(ev: Evaluation, given: EvalInput) -> list[str]:
    """Every rule ``ev`` breaks against the input it scored."""
    return [
        *_structure_problems(ev, given),
        *_scenario_problems(ev, given),
        *_pick_problems(ev),
        *_reason_problems(ev, given),
    ]
