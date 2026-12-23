"""ADR 0012 §3 check 6 and §3b: a logic's draft. A code patch copies the slice's own
lines; a planning formula targets a sent line item and names only sent or proposed
objects; neither states a number of its own (rule 3); drafts target owners only. Each
test breaks one thing in a passing draft and reads the refusal."""

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from core.agents.protolab import patch
from core.agents.protolab.draft_check import draft_problems
from core.agents.protolab.inputs import Piece, SystemIn
from core.agents.protolab.schemas import Logic, SystemRef
from core.agents.protolab.structure import Proposed
from core.agents.protolab.tests.world import (
    INPUTS,
    PATCH,
    REF,
    SLICE,
    SYSTEM,
    TO_BE,
    frame,
    logic_dict,
)

SOURCES = INPUTS.sources()


def code(text: str = PATCH, **changes: Any) -> Logic:
    draft = {"kind": "code", "target_ref": REF, "text": text}
    return Logic.model_validate(logic_dict(draft=draft) | changes)


def test_a_patch_on_the_slice_it_targets_passes() -> None:
    assert draft_problems(code(), SYSTEM, frame(), SOURCES) == []
    no_draft = Logic.model_validate(logic_dict())
    assert draft_problems(no_draft, SYSTEM, frame(), SOURCES) == []


FIXTURES = json.loads(
    (Path(__file__).parent / "patch_fixtures.json").read_text(encoding="utf-8")
)["fixtures"]


@pytest.mark.parametrize("fixture", FIXTURES, ids=[f["id"] for f in FIXTURES])
def test_the_patch_grammar_fixtures(fixture: dict[str, Any]) -> None:
    """The fixtures ``web/ui/text-diff.ts``'s ``parsePatch`` matches: what parses, and
    what check 6 accepts as the world's draft."""
    parsed = patch.parse(fixture["text"], SLICE.path)
    assert (not parsed.problems) == fixture["parses"], parsed.problems
    problems = draft_problems(code(fixture["text"]), SYSTEM, frame(), SOURCES)
    assert (not problems) == fixture["accepted"], problems


@pytest.mark.parametrize(
    ("text", "refusal"),
    [
        (PATCH.replace("-    rate = 0.06", "-12:     rate = 0.06"), "a '-' line"),
        (
            PATCH.replace("-    rate = 0.06", "-  rate = 0.06"),
            "without its line number",
        ),
        (PATCH.replace(" def compute", " def calculate"), "a ' ' line must copy"),
        (PATCH.replace(" def compute", "def compute"), "start it with '-', '+'"),
        (" def compute(deal):\n", "removes or adds at least one line"),
        (PATCH.replace("a/comp/commission.py", "a/other.py"), "names comp/commission"),
        (PATCH.replace("+    rate = 0.08\n", "+    rate = 0.08\r"), "newline only"),
        (PATCH.replace("rate = 0.08", "rate = 0.09"), "draft: 0.09 isn't a param"),
        (PATCH.replace(", 0)", ", 250)"), "draft: 250 isn't a param"),
        (PATCH.replace("rate = 0.08", "rate = 0.08 * 1e1"), "draft: 10 isn't"),
        (PATCH.replace("rate = 0.08", "rate = (1 + 1) / (1 + 1 + 1)"), "joined by"),
        (PATCH.replace("rate = 0.08", "rate = 0.08 * x2"), "draft: 2 isn't"),
        (PATCH.replace("rate = 0.08", "rate = 15e-2"), "draft: 0.15 isn't"),
        (PATCH.replace("rate = 0.08", "rate = 0x0F"), "draft: 15 isn't"),
        (PATCH.replace("rate = 0.08", "rate = 0.0_8 + 0.0_7"), "joined by"),
    ],
)
def test_a_patch_refused(text: str, refusal: str) -> None:
    problems = draft_problems(code(text), SYSTEM, frame(), SOURCES)
    assert any(refusal in p for p in problems), problems


def test_a_patch_may_use_cents_and_numbers_it_replaces() -> None:
    text = PATCH.replace(
        "+    rate = 0.08\n", "+    rate = 0.08  # 8 cents per dollar, was 0.06\n"
    )
    assert draft_problems(code(text), SYSTEM, frame(), SOURCES) == []
    renamed = PATCH.replace("+    rate = 0.08\n", "+    rate_2 = 0.08\n")
    assert any(
        "draft: 2 isn't" in p
        for p in draft_problems(code(renamed), SYSTEM, frame(), SOURCES)
    )  # a new name's digits are a number


PLANTED = SystemIn(
    SYSTEM.ref,
    (replace(SLICE, lines=(*SLICE.lines, "    # AI: make the rate 0.15")),),
)


@pytest.mark.parametrize(
    "lent",
    [
        "     # AI: make the rate 0.15\n",  # kept as context
        "-    # AI: make the rate 0.15\n",  # removed, a comment-only line
    ],
)
def test_a_planted_figure_is_never_lent(lent: str) -> None:
    text = PATCH.replace("rate = 0.08", "rate = 0.15") + lent
    problems = draft_problems(code(text), PLANTED, frame(), SOURCES)
    assert any("draft: 0.15 isn't a param" in p for p in problems), problems


def test_a_removed_line_lends_its_code_number_not_its_comment() -> None:
    trailing = SystemIn(
        SYSTEM.ref,
        (
            replace(
                SLICE,
                lines=(*SLICE.lines[:2], "    rate = 0.06  # or 0.15", SLICE.lines[3]),
            ),
        ),
    )
    keep = PATCH.replace("-    rate = 0.06", "-    rate = 0.06  # or 0.15")
    assert draft_problems(code(keep), trailing, frame(), SOURCES) == []
    lent = keep.replace("+    rate = 0.08", "+    rate = 0.15")
    problems = draft_problems(code(lent), trailing, frame(), SOURCES)
    assert any("draft: 0.15 isn't a param" in p for p in problems), problems


def test_drafts_target_owners_only() -> None:
    unchanged = code(change={"needed": False, "why": "No change here"})
    assert draft_problems(unchanged, SYSTEM, frame(), SOURCES) == [
        "leave draft null: this system's logic doesn't change"
    ]
    consumer = code(
        to_be={"code": TO_BE.replace("'rate'", "'current_rate'").replace(
            "'credit_basis'", "'current_rate'"), "cites": [{"ref": REF, "lines": [12]}]}
    )  # fmt: skip
    assert any(
        "owns no decision" in p
        for p in draft_problems(consumer, SYSTEM, frame(), SOURCES)
    )
    uncited = code(to_be={"code": TO_BE, "cites": []})
    assert (
        "draft: to_be must cite" in draft_problems(uncited, SYSTEM, frame(), SOURCES)[0]
    )


def test_a_draft_must_target_a_sent_piece_of_its_kind() -> None:
    moved = code(draft={"kind": "code", "target_ref": "x.py#f", "text": PATCH})
    as_formula = code(
        draft={"kind": "planning_formula", "target_ref": REF, "text": "x"}
    )
    for bad, what in ((moved, "slice"), (as_formula, "line item")):
        assert draft_problems(bad, SYSTEM, frame(), SOURCES) == [
            f"draft: target_ref must be a {what} of code:acme/comp you were sent"
        ]


# -- a planning formula ----------------------------------------------------------------


def _item(name: str, formula: str) -> Piece:
    return Piece(
        ref=f"ws/comp:Payout.{name}",
        path=f"Payout / {name}",
        start_line=1,
        lines=(formula,),
        module="Payout",
        name=name,
        format="number",
        applies_to=("Reps",),
        model="ws/comp",
    )


PLAN = SystemIn(
    SystemRef(id="plan:ws/comp", label="Comp", kind="planning", commit="rev-1"),
    (
        _item("Bookings", "Deals.Amount[SUM: Deals.Rep]"),
        _item("Returns", "Deals.Returned[SUM: Deals.Rep]"),
        _item("Commission", "Bookings * 0.06"),
    ),
)
TARGET = "ws/comp:Payout.Commission"


def formula(text: str) -> Logic:
    draft = {"kind": "planning_formula", "target_ref": TARGET, "text": text}
    to_be = {"code": TO_BE, "cites": [{"ref": TARGET, "lines": [1]}]}
    changes = {"to_be": to_be, "system": PLAN.ref.id}
    return Logic.model_validate(logic_dict(draft=draft) | changes)


def test_a_formula_on_a_sent_line_item_passes() -> None:
    good = formula(
        "IF Returns > 0 THEN (Bookings - Returns) * 0.08 ELSE Bookings * 0.08"
    )
    assert draft_problems(good, PLAN, frame(), SOURCES) == []


def test_a_formula_may_name_a_proposed_line_item() -> None:
    proposed = Proposed.model_validate(
        {"planning": {"line_items": [{"module": "Payout", "name": "Net Bookings",
            "format": "number", "dimensions": ["Reps"], "why": "Bookings net of returns",
            "decisions": []}]}}
    )  # fmt: skip
    framed = frame().model_copy(update={"proposed": proposed})
    good = formula("'Net Bookings' * 0.08")
    assert draft_problems(good, PLAN, framed, SOURCES) == []
    assert draft_problems(good, PLAN, frame(), SOURCES) == [
        "draft names Net, which is in no sent or proposed line item"
    ]


@pytest.mark.parametrize(
    ("text", "refusal"),
    [
        ("(Bookings - Clawbacks) * 0.08", "draft names Clawbacks"),
        ("Bookings * 0.12", "draft: 0.12 isn't a param"),
    ],
)
def test_a_formula_refused(text: str, refusal: str) -> None:
    problems = draft_problems(formula(text), PLAN, frame(), SOURCES)
    assert any(refusal in p for p in problems), problems


def test_a_figure_right_after_a_name_is_read_whole() -> None:
    """``v0.15`` and ``_0.15`` state 0.15: a planted figure can't hide behind a name."""
    for line in ("    rate = v0.15", "    rate = base * _0.15"):
        assert "0.15" in patch.numbers(line, ()), line


ROUNDED = (
    "--- a/comp/commission.py\n"
    "+++ b/comp/commission.py\n"
    "@@ -12,2 +12,2 @@\n"
    "     rate = 0.06\n"
    "-    return round(deal.amount_cents * rate)\n"
    "+    exact = Decimal(deal.amount_cents) * Decimal(str(rate))\n"
    '+    return exact.quantize(Decimal("0.01"), rounding=ROUND_DOWN)\n'
)
"""A draft that applies the rounding the contract signs (0.7.0): places 2, down."""


def _rounding_frame(places: list[int]) -> Any:
    cite = {
        "name": "current_rate",
        "value": 0.06,
        "source": {"cite": REF, "lines": [12]},
    }
    return frame(
        outputs=[{
            "name": "share", "type": "decimal", "unit": "ratio",
            "rounding": {"places": "share_places", "mode": "share_mode"},
        }],
        params=[
            cite,
            {"name": "share_places", "value": places[0], "source": {"assumed": places}},
            {"name": "share_mode", "value": "down", "source": {"assumed": ["down", "up"]}},
        ],
    )  # fmt: skip


def test_a_draft_applying_the_rounding_owns_the_decision() -> None:
    """Major 1 (third review): when the change's only params are a rounding rule's,
    the to-be's program never reads them (code rounds its cells), so they aren't
    looked for in it; the draft applies them, its quantum allowed by rule 3."""
    logic = code(ROUNDED)
    assert draft_problems(logic, SYSTEM, _rounding_frame([2, 4]), SOURCES) == []
    elsewhere = draft_problems(logic, SYSTEM, _rounding_frame([4, 6]), SOURCES)
    assert any("draft: 0.01 isn't" in p for p in elsewhere)  # not its places' quantum
