"""Check 6, a logic's draft (ADR 0012 §3, §3b): the suggested change, never applied.
A ``code`` draft is a unified-diff patch against a sent slice; a ``planning_formula``
is a sent line item's whole new formula. Owners only, no number of the model's own
(rule 3). Pure: no model, no sandbox; ``core.cr.prototype.derive`` refuses a failing
draft for the one retry, then drops only the draft (``DRAFT_REFUSED``).
"""

import re
from collections.abc import Collection
from decimal import Decimal

from core.agents.protolab import patch, rounding
from core.agents.protolab.figures import Sources, allowed_figures, displayed
from core.agents.protolab.inputs import SystemIn
from core.agents.protolab.pieces import Piece
from core.agents.protolab.schemas import MAX_DRAFT, Frame, FromCite, FromContract, Logic

DRAFT_REFUSED = "draft_refused"
"""A run's failure kind when its draft still fails check 6 after the retry: only the
draft is dropped; the run, its cells and its figures stand."""
TRIVIAL = frozenset({"0", "1"})
"""Numbers a draft may use freely, either sign: they state no figure."""
_STRING = re.compile(r'"[^"]*"')


def _patch(text: str, piece: Piece) -> tuple[list[str], str, str]:
    """A unified diff against ``piece`` (``patch.parse``'s grammar): every ``-`` and
    kept line copies one of its lines as sent (indentation kept, no line number). The
    problems, what rule 3 reads (added lines, text after a hunk header) and the code
    of the removed lines, where it may take a number: never a kept line or a comment,
    so a planted comment can't lend a figure."""
    found = patch.parse(text, piece.path)
    sent = {line.rstrip() for line in piece.lines}
    problems = list(found.problems)
    for mark, lines in (("-", found.removed), (" ", found.kept)):
        problems += [
            f"draft: a {mark!r} line must copy a line of {piece.ref} exactly,"
            " without its line number"
            for line in dict.fromkeys(lines)
            if line.strip() and line.rstrip() not in sent
        ]
    carried = "\n".join(patch.code_part(line) for line in found.removed)
    return problems, "\n".join(found.added), carried


def _plan_names(system: SystemIn, frame: Frame) -> set[str]:
    """Every sent or proposed planning name: line items, modules, lists, properties."""
    names = {
        x
        for p in system.pieces
        for x in (p.name, p.module, *p.applies_to)
        if x is not None
    }
    planning = frame.proposed.planning if frame.proposed else None
    if planning:
        found = [*planning.line_items, *planning.modules, *planning.lists]
        names |= {o.name for o in [*found, *planning.properties]}
        names |= {i.module for i in planning.line_items}
        names |= {x.list for x in planning.properties}
    return names


def _formula(text: str, system: SystemIn, frame: Frame) -> list[str]:
    """A planning formula names only sent or proposed objects: each word, quoted or
    bare, is part of a sent or proposed name or of a sent formula, or a function in
    capitals (``IF``, ``SUM``); a double-quoted text is a literal. Note: words,
    not a formula grammar (core holds none); a plugin's reference parser is the
    upgrade, when one exists."""
    sent = [p.lines[0] for p in system.pieces if p.module and p.lines]
    known = {
        w.casefold()
        for n in [*_plan_names(system, frame), *sent]
        for w in patch.IDENT.findall(n)
    }
    unknown = [
        w
        for w in patch.IDENT.findall(_STRING.sub(" ", text))
        if not w.isupper() and w.casefold() not in known
    ]
    return [
        f"draft names {w}, which is in no sent or proposed line item"
        for w in dict.fromkeys(unknown)
    ]


def allowed_numbers(frame: Frame, sources: Sources, carried: set[str]) -> set[str]:
    """Rule 3's sources for a draft, unsigned: each param's value (and it times 100, a
    cents conversion, as check 3), the request's and the decisions' figures (as check
    8), the ``carried`` numbers of the code it replaces, and 0 and 1 (as §2's AST
    rule). A rounding places param's quantum too (0.7.0: places 2 is ``0.01``): the
    draft applies the rounding the contract signs (``quantize(Decimal("0.01"))``)."""
    shown = [d for p in frame.params if (d := displayed(p.value)) is not None]
    allowed = allowed_figures(frame, sources) | set(shown) | carried | TRIVIAL
    allowed |= {format((Decimal(d) * 100).normalize(), "f") for d in shown}
    allowed |= rounding.quanta(frame)
    return {a.removeprefix("-") for a in allowed}


def figure_problems(text: str, known: Collection[str], allowed: set[str]) -> list[str]:
    """Rule 3 on a draft's text: no number but an ``allowed`` one, and none built from
    two joined by an operator."""
    problems = [
        f"draft: {f} isn't a param, in the request, in a decision or in the lines the"
        " draft replaces"
        for f in sorted(patch.numbers(text, known) - allowed)
    ]
    if patch.composed(text):
        problems.append(
            "draft: two numbers joined by an operator: make the result a param"
        )
    return problems


def _change_params(frame: Frame) -> set[str]:
    """Params the change brings: from a decision, a question, the request or an
    assumption (a cited one is today's value, a signed contract's is already signed)."""
    return {
        p.name
        for p in frame.params
        if not isinstance(p.source, FromCite | FromContract)
    }


def _computes(logic: Logic, frame: Frame) -> bool:
    """The to-be names a param the change brings (a string constant equal to its
    name), or the frame has none to name. A rounding param is the change's too, but
    the to-be's program never reads it (code rounds its cells, 0.7.0): only the draft
    applies it, so it isn't looked for in the program."""
    wanted = _change_params(frame) - set(rounding.roles(frame))
    return not wanted or any(
        f"'{n}'" in logic.to_be.code or f'"{n}"' in logic.to_be.code for n in wanted
    )


def draft_problems(
    logic: Logic, system: SystemIn, frame: Frame, sources: Sources
) -> list[str]:
    """Check 6 on one system's draft (§3, §3b); empty when there is none or it holds.
    **Owners only:** the logic says a change is needed, the draft targets a piece of
    this system that the to-be cites, and the to-be computes with a param the change
    brings. ``code`` is a patch whose ``-`` and context lines are the slice's own;
    ``planning_formula`` is a sent line item's whole new formula, naming only sent or
    proposed objects. Either states no number of its own (rule 3)."""
    draft = logic.draft
    if draft is None:
        return []
    if not logic.change.needed:
        return ["leave draft null: this system's logic doesn't change"]
    if len(draft.text) > MAX_DRAFT:
        return [
            f"draft: keep it under {MAX_DRAFT} characters, only the lines that change"
        ]
    piece = next((p for p in system.pieces if p.ref == draft.target_ref), None)
    planning = draft.kind == "planning_formula"
    if piece is None or (piece.module is not None) != planning:
        what = "line item" if planning else "slice"
        return [f"draft: target_ref must be a {what} of {system.ref.id} you were sent"]
    problems: list[str] = []
    if piece.ref not in {c.ref for c in logic.to_be.cites}:
        problems.append(f"draft: to_be must cite {piece.ref}, the draft's target")
    if not _computes(logic, frame):
        problems.append(
            "leave draft null: this system's to-be doesn't compute with the change's"
            " params, so it owns no decision"
        )
    known = {w for line in piece.lines for w in patch.IDENT.findall(line)}
    if planning:
        problems += _formula(draft.text, system, frame)
        checked, carried = draft.text, "\n".join(piece.lines)
    else:
        found, checked, carried = _patch(draft.text, piece)
        problems += found
    allowed = allowed_numbers(frame, sources, patch.numbers(carried, known))
    return problems + figure_problems(checked, known, allowed)
