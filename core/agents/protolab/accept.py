"""Whether code accepts a frame or a logic (ADR 0012 §3), as one list of problems for
the model's one retry. Pure: the AST lint is passed in (``core.sandbox.check``), since
only the simulate job may import the sandbox. Checks 4's trace and 5's exercises need
the sandbox's results; :func:`trace_problems` takes them, and ``cells.py`` holds 5.
"""

import ast
import re
from collections.abc import Callable

from pydantic import TypeAdapter, ValidationError

from core.agents.number_words import words
from core.agents.protolab import constants_check, no_change, rounding, signed_check
from core.agents.protolab.cells import alternatives
from core.agents.protolab.checks import (
    bound_problems,
    boundary_problems,
    idle_decision_problems,
    param_problems,
    record_problems,
)
from core.agents.protolab.draft_check import DRAFT_REFUSED
from core.agents.protolab.figures import (
    allowed_figures,
    check_figures,
    displayed,
    figures_problems,
    refused,
    stated,
)
from core.agents.protolab.frame_clean import (
    FRAME_CLEANED,
    digit_value_problems,
    said,
    sentences_kept,
    stripped,
)
from core.agents.protolab.inputs import Inputs, Piece, SystemIn
from core.agents.protolab.output_checks import (
    currency_problems,
    money_codes,
    money_problems,
    output_problems,
    text_output_problems,
)
from core.agents.protolab.schemas import (
    INHERITED_ID,
    MAX_TRACE,
    READ_ID,
    Cite,
    Frame,
    FromCite,
    FromContract,
    FromDecision,
    Line,
    Logic,
    Param,
    TraceStep,
)
from core.agents.protolab.structure_check import Known, data_model, structure_problems

type Lint = Callable[[str, str], list[str]]
"""``(code, entry)`` → why the sandbox mustn't run it: ``core.sandbox.check``."""
ENTRY = "run"
_TRACE = TypeAdapter(list[TraceStep])
MAX_SHAPE = 3
"""Shape problems per trace: a few lines the retry can act on (19 Nov, SIM-0026)."""
_STEP = "{step, label, node, value, uses}"
_FIELDS = frozenset(TraceStep.model_fields)
LINE_DROPPED = "line_dropped"
"""A run's failure kind when a today or after line still states a number word on the
last reply (0.6.1, CR-1061's "one", twice): the line is dropped and recorded, the run
stands."""
PROSE_CLIPPED = "prose_clipped"
"""A run's failure kind when the logic's display prose (``change.why``, a line's text
or ``when``) was over its cap and clipped at a word (0.6.1, CR-1062): recorded by field
name, the run stands."""
WAIVED = frozenset({DRAFT_REFUSED, LINE_DROPPED, PROSE_CLIPPED, FRAME_CLEANED})
"""Failure kinds that don't count against a run: what was dropped, recorded."""


def known(inputs: Inputs) -> Known:
    """What was sent: a connected database's tables (by ref), the planning structure,
    and whether a system has a data model: the code index's (``SystemIn.data_model``),
    else a slice that reads as one (``structure_check.data_model``, secondary)."""
    plan = [p for s in inputs.systems for p in s.pieces if p.module and p.name]
    return Known(
        tables={t.ref: frozenset(c.name for c in t.columns) for t in inputs.tables},
        models=frozenset(p.model for p in plan if p.model),
        modules=frozenset(p.module for p in plan if p.module),
        line_items=frozenset(f"{p.module}.{p.name}" for p in plan),
        lists=frozenset(x for p in plan for x in p.applies_to),
        data_model=any(s.data_model for s in inputs.systems)
        or data_model(p for s in inputs.systems for p in s.pieces),
    )


def _inside(piece: Piece | None, lines: list[int]) -> bool:
    return piece is not None and all(
        piece.start_line <= n <= piece.end_line for n in lines
    )


def _cite_problems(
    where: str, cites: list[Cite], pieces: dict[str, Piece]
) -> list[str]:
    return [
        f"{where}: {c.ref} lines {c.lines} weren't sent"
        for c in cites
        if not _inside(pieces.get(c.ref), c.lines)
    ]


def _pinned(param: Param, bound: tuple[Param, ...]) -> bool:
    """A param exactly as code bound it from a decision in force (check 7: same name,
    value and decision): its value is the decision's stored one, never the model's, so
    check 1's reading of the decision's text is moot (0.7.2, CR-1065: D11's answer
    "2" to PROTOLAB's own guess question is no "2 decimal places" construct)."""
    src = param.source
    return isinstance(src, FromDecision) and any(
        b.name == param.name
        and b.value == param.value
        and isinstance(b.source, FromDecision)
        and b.source.decision == src.decision
        for b in bound
    )


def frame_problems(frame: Frame, inputs: Inputs, *, last: bool = False) -> list[str]:
    """Checks 1, 2, 3, 7, 8, 9, 10 and 11 on a frame; empty when code accepts it. A
    connected database's map is ``mapping.map_problems``, which the frame's call adds.
    ``last=True`` leaves checks 10 (ADR 0015 §4) and 11 (the code's constants), a
    text output's missing values and figures as values out: the last reply's rule, so
    the frame stands after its one retry, and the Cases' (their skeleton is the
    accepted frame's). ``derive.frame`` checks a last reply once ``frame_clean`` has
    cleaned its display and claims (0.6.3). Check 1 on a ``{contract}`` source
    always holds."""
    pieces = inputs.pieces()
    sources = inputs.sources()
    problems = [f"cite {c} wasn't sent" for c in frame.cites if c not in pieces]
    names = [p.name for p in frame.params]
    problems += [f"param {n} is given twice" for n in set(names) if names.count(n) > 1]
    codes = money_codes(frame)
    roles = rounding.roles(frame)
    for p in frame.params:
        if _pinned(p, inputs.bound):
            continue  # check 7 holds it to the decision's own stored value
        cited: dict[str, str] = {}
        if isinstance(p.source, FromCite) and _inside(
            piece := pieces.get(p.source.cite), p.source.lines
        ):
            assert piece is not None  # noqa: S101 - _inside checked it
            cited[p.source.cite] = piece.cited(p.source.lines)
        problems += param_problems(p, sources, cited, codes, roles.get(p.name))
    problems += signed_check.source_problems(frame, inputs.signed)
    claimable = set(names) | inputs.labels()
    for s in frame.scenarios:
        for c in s.exercises:
            if c not in claimable:
                problems.append(
                    f"scenario {s.id} claims {c}, which is no param, decision or question"
                )
            elif not alternatives(frame, c):
                problems.append(
                    f"scenario {s.id} claims {c}: claim only a param with options"
                    " or alternatives, since code checks a claim by trying them"
                )
    if frame.record_query is not None and not inputs.tables:
        problems.append("no database is connected: leave record_query null")
    problems += [
        f"record {r.get('id')}: an id starting {prefix!r} is code's"
        for r in frame.records
        for prefix in (READ_ID, INHERITED_ID)
        if str(r.get("id")).startswith(prefix)
    ]
    problems += [
        f"scenario {s.id}: an id starting {INHERITED_ID!r} is code's"
        for s in frame.scenarios
        if s.id.startswith(INHERITED_ID)
    ]
    problems += record_problems(frame, inputs.kept)
    problems += boundary_problems(frame)
    problems += bound_problems(frame, inputs.bound)
    problems += check_figures(frame, sources, last=last, names=inputs.names())
    problems += money_problems(frame)
    problems += output_problems(frame) + currency_problems(frame)
    problems += no_change.problems(frame, sources)
    problems += structure_problems(frame, known(inputs))
    if last:
        return problems
    return [
        *problems,
        *signed_check.problems(frame, inputs),
        *constants_check.problems(frame, pieces),
        *text_output_problems(frame),
        *digit_value_problems(frame),
        *rounding.problems(frame),  # waived too: kept as the refusals (0.7.0)
    ]


def proposed_fields(frame: Frame) -> dict[str, str]:
    """Each proposed record field and the proposed object it reads."""
    return {f.name: f.proposed for f in frame.record_schema.fields if f.proposed}


def reads(code: str, frame: Frame) -> set[str]:
    """The proposed objects ``code`` names, by their fields: a string constant equal to
    a proposed field's name. Note: read from the code, not from execution; the
    sandbox's per-call ``reads`` (§2) replaces it once the service records them."""
    fields = proposed_fields(frame)
    try:
        tree = ast.parse(code)
    except SyntaxError, ValueError, RecursionError, MemoryError:
        return set()
    return {
        fields[node.value]
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and node.value in fields
    }


_LITERAL = re.compile(
    r"(?:numeric literal |number ')(-?[\d.]+)'?(?: in a string)?: make it a parameter"
)


def hinted(problem: str, frame: Frame) -> str:
    """The lint's "numeric literal 3: make it a parameter" names the frame's param that
    holds 3 (sign kept) when exactly one ``cite`` or ``contract`` param does: today's
    figure, since the Logic can't add a param (check 11). Else the text is the lint's."""
    m = _LITERAL.search(problem)
    value = displayed(m.group(1)) if m else None
    holders = [
        p
        for p in frame.params
        if isinstance(p.source, FromCite | FromContract)
        and value is not None
        and displayed(p.value) == value
    ]
    if len(holders) != 1:
        return problem
    held, src = holders[0], holders[0].source
    match src:
        case FromCite(cite=ref, lines=lines):
            where = f"{ref} lines {lines}"
        case FromContract(contract=label):
            where = label
        case _:
            return problem
    use = f'read params["{held.name}"], the frame\'s param that holds {value} ({where})'
    return problem.replace("make it a parameter", use)


def logic_problems(
    logic: Logic,
    system: SystemIn,
    frame: Frame,
    inputs: Inputs,
    lint: Lint,
    *,
    last: bool = False,
) -> list[str]:
    """Checks 1, 2 (the AST), 8, the as-is rule (§3b) and a decided param the to-be
    reads and never uses (0.6.2) on one system's logic. Its draft is check 6,
    ``draft_check.draft_problems``, which the caller adds, since a draft still refused
    on the last reply is dropped rather than the logic. ``last=True`` leaves a today or
    after line's number words out (on the last reply such a line is dropped,
    ``lines_dropped``, never the logic) and the idle decided param (the logic stands)."""
    pieces = {p.ref: p for p in system.pieces}
    problems = (
        []
        if logic.system == system.ref.id
        else [f"system must be {system.ref.id!r}, not {logic.system!r}"]
    )
    for part, code in (("as_is", logic.as_is), ("to_be", logic.to_be)):
        problems += [f"{part}: {hinted(p, frame)}" for p in lint(code.code, ENTRY)]
        problems += _cite_problems(part, code.cites, pieces)
    problems += [
        f"as_is reads proposed {o}: today's logic can't see it"
        for o in sorted(reads(logic.as_is.code, frame))
    ]
    if not last:
        problems += idle_decision_problems(logic.to_be.code, frame)
    labels = inputs.labels()
    allowed = allowed_figures(frame, inputs.sources())
    said = [*logic.today, *logic.after]
    for n, line in enumerate(said, 1):
        problems += _cite_problems(f"line {n}", line.cites, pieces)
        problems += figures_problems(
            f"line {n}", line.text, allowed, number_words=not last
        )
    problems += figures_problems("change's why", logic.change.why, allowed)
    decided = [*logic.change.decisions, *(d for line in said for d in line.decisions)]
    problems += [f"decision {d} wasn't sent" for d in decided if d not in labels]
    return problems


def _kept_line(line: Line, params: set[str], allowed: set[str]) -> Line:
    when = line.when
    if when is not None and figures_problems("when", when, allowed):
        when = None
    return line.model_copy(
        update={"when": when, "params": [x for x in line.params if x in params]}
    )


def lines_kept(logic: Logic, frame: Frame, inputs: Inputs) -> Logic:
    """A line's ``when`` and ``params`` are waived, never refused (21 Nov, as a draft
    is dropped rather than the run): a ``when`` that states a figure check 8 refuses is
    dropped, and a ``params`` name that is no param of the frame is left out."""
    params = {p.name for p in frame.params}
    allowed = allowed_figures(frame, inputs.sources())
    return logic.model_copy(
        update={
            "today": [_kept_line(x, params, allowed) for x in logic.today],
            "after": [_kept_line(x, params, allowed) for x in logic.after],
        }
    )


def refused_in(text: str, allowed: set[str]) -> str:
    """What a display text states that check 8 refuses, its figures then its number
    words (``3, 'one'``); empty when nothing."""
    found, words_said = refused(text, allowed)
    return ", ".join([*found, *(f"'{w}'" for w in words_said)])


def lines_dropped(
    logic: Logic, frame: Frame, inputs: Inputs
) -> tuple[Logic, list[str]]:
    """The logic without any today or after line that still states a figure or a
    number word check 8 refuses, its change's why without such a sentence (or, when
    each states one, without its number words), and what was dropped, for the run's
    failures (``LINE_DROPPED``). Both are display text, never a result, which comes
    from execution: the last reply keeps its run (0.6.1, CR-1061's "one"; 23 Nov, the
    why's "one" in CR-1060 and a line's digit in ``pricing-rule``). A reply that passed
    check 8 in full drops nothing."""
    allowed = allowed_figures(frame, inputs.sources())
    kept: dict[str, list[Line]] = {"today": [], "after": []}
    dropped: list[str] = []
    for part, lines in (("today", logic.today), ("after", logic.after)):
        for n, line in enumerate(lines, 1):
            if wrong := refused_in(line.text, allowed):
                dropped.append(f"{part} line {n} dropped: it states {wrong}")
            else:
                kept[part].append(line)
    why, gone = sentences_kept(
        logic.change.why, allowed, "change's why", lambda s: refused_in(s, allowed)
    )
    if (wrong := words(why) - allowed) and (out := stripped(why, wrong)) is not None:
        why, gone = out, [f"change's why: {said(wrong)} removed"]
    dropped += gone
    change = logic.change.model_copy(update={"why": why})
    update = {**kept, "change": change}
    return (logic.model_copy(update=update) if dropped else logic), dropped


def trace_problems(
    trace: object, *, nodes: set[str], names: set[str], allowed: set[str]
) -> list[str]:
    """Check 4's trace: at most ``MAX_TRACE`` steps numbered from 1; every node is
    something sent, a record field, a proposed object or an output (``nodes``); every
    use an earlier step, a field or a param (``names``); and no label states a figure
    (check 8). The problems never quote the trace: it is sandbox output, and these
    go back to a model."""
    try:
        steps = _TRACE.validate_python(trace)
    except ValidationError as e:
        return shape_problems(e)
    problems = [] if len(steps) <= MAX_TRACE else [f"at most {MAX_TRACE} steps"]
    for n, s in enumerate(steps, 1):
        if s.step != n:
            problems.append("number the trace's steps 1, 2, 3 in order")
            break
        if s.node not in nodes:
            problems.append(f"step {n}: its node wasn't sent or declared")
        if any((u >= n if isinstance(u, int) else u not in names) for u in s.uses):
            problems.append(f"step {n}: a use names no earlier step, field or param")
        if stated(s.label) - allowed:
            problems.append(f"step {n}'s label states a figure: keep values in value")
    return problems


def _shape(loc: tuple[int | str, ...], kind: str, limit: object) -> str:  # noqa: PLR0911 - a line per shape
    """One validation error as a line from its location and type, never its input:
    a key outside the step's fields isn't named either, since the code wrote it."""
    if not loc:
        return f"the trace isn't a list: return a list of {_STEP}"
    n = int(loc[0]) + 1
    field = str(loc[1]) if len(loc) > 1 else None
    if field is None:
        return f"step {n} isn't an object {_STEP}"
    if kind == "extra_forbidden" or field not in _FIELDS:
        return f"step {n} has a field beyond {_STEP}"
    if kind == "missing":
        return f"step {n} has no `{field}`"
    if field == "value":
        return (
            f"step {n}'s value must be a number, text, true/false or empty, not a list"
            " or object: trace a list as its length or its first item"
        )
    if kind == "string_too_long":
        return f"step {n}'s {field} is too long (at most {limit} characters)"
    if kind == "string_too_short":
        return f"step {n}'s {field} is empty"
    if field == "step":
        return f"step {n}'s step must be its number, counting from 1"
    if field == "uses":
        return (
            f"step {n}'s uses must be a list of earlier step numbers, record fields"
            " or param names"
        )
    return f"step {n}'s {field} must be text"


def shape_problems(error: ValidationError) -> list[str]:
    """A trace that isn't ``list[TraceStep]``: de-duplicated, at most ``MAX_SHAPE``."""
    lines = dict.fromkeys(
        _shape(e["loc"], e["type"], (e.get("ctx") or {}).get("max_length"))
        for e in error.errors(include_input=False)
    )
    return list(lines)[:MAX_SHAPE]
