"""A pinned simulation for the code path and trace tests (synthetic): one repo's
``Pay`` class, ``entry`` calling ``credit`` (line 11) and then ``gross`` (line 12), a
two-hunk draft on ``entry``, and ``pin`` for several systems at once."""

from typing import Any

from core.agents.protolab.schemas import (
    Frame,
    Logic,
    Matrix,
    Run,
    RunCell,
    RunLogic,
    SystemRef,
)
from core.agents.protolab.structure import SourceSlice
from core.agents.protolab.tests.world import frame, logic_dict
from core.cr.conformance import Pinned

HASH = "0" * 64
SYS = "code:acme/comp"
FILE = "comp/pay.py"
ENTRY, GROSS, CREDIT = (
    f"acme/comp:{FILE}#Pay::{n}" for n in ("entry", "gross", "credit")
)
SOURCES = [
    SourceSlice(
        ref=ENTRY,
        path=FILE,
        start_line=10,
        text="def entry(self, deal):\n"
        "    credits = self.credit(deal)\n"
        "    amount = self.gross(deal)\n"
        "    return amount - credits",
    ),
    SourceSlice(
        ref=GROSS,
        path=FILE,
        start_line=20,
        text="def gross(self, deal):\n    return deal.amount_cents",
    ),
    SourceSlice(
        ref=CREDIT,
        path=FILE,
        start_line=30,
        text="def credit(self, deal):\n    total = sum(deal.credits)\n    return total",
    ),
]
DRAFT = (
    f"--- a/{FILE}\n+++ b/{FILE}\n"
    "@@ -10,3 +10,4 @@\n"
    "-def entry(self, deal):\n"
    "+def entry(self, deal, region: dict[str, int] = {}, *, cap=(1, 2)):\n"
    "     credits = self.credit(deal)\n"
    "+    credits = self.by_region(credits, len(region), Decimal(1))\n"
    "     amount = self.gross(deal)\n"
    "@@ -13 +14 @@\n"
    "-    return amount - credits\n"
    "+    return max(amount - credits, 0)\n"
)
"""Two hunks on ``entry``: the second's after-file line shifts by the first's added
line. The def line adds ``region`` and ``cap`` (commas inside brackets don't split).
``by_region`` is a new step; ``len``, ``max`` and ``Decimal`` aren't."""
LINKS = [(ENTRY, GROSS), (ENTRY, CREDIT), (ENTRY, "acme/comp:x.py#elsewhere")]


def cite(ref: str) -> dict[str, Any]:
    return {"ref": ref, "lines": [1]}


def code_draft(text: str = DRAFT, target: str = ENTRY) -> dict[str, Any]:
    return {"kind": "code", "target_ref": target, "text": text}


def system(
    *,
    sid: str = SYS,
    kind: str = "code",
    sources: list[SourceSlice] | None = None,
    cites: list[str] | None = None,
    draft: dict[str, Any] | None = None,
    lines: dict[str, Any] | None = None,
    links: list[tuple[str, str]] | None = None,
) -> tuple[SystemRef, Logic]:
    """One system and its picked logic: as-is cites every ref, to-be the first."""
    refs = cites or [ENTRY, GROSS, CREDIT]
    lg = logic_dict(system=sid, draft=draft) | {
        "as_is": {"code": "x", "cites": [cite(r) for r in refs]},
        "to_be": {"code": "x", "cites": [cite(refs[0])]},
        **(lines or {"today": [], "after": []}),
    }
    ref = SystemRef.model_validate(
        {
            "id": sid,
            "label": sid.partition(":")[2],
            "kind": kind,
            "commit": "a" * 40,
            "sources": [s.model_dump() for s in sources or SOURCES],
            "today": lg["today"],
            "after": lg["after"],
            "links": links,
        }
    )
    return ref, Logic.model_validate(lg)


def pin(
    systems: list[tuple[SystemRef, Logic]],
    cells: list[RunCell] | None = None,
    f: Frame | None = None,
) -> Pinned:
    """``systems`` in matrix order, every one picked from the one run."""
    run = Run(
        model="workhorse",
        ok=True,
        code_hash=HASH,
        logic=[RunLogic(logic=lg, code_hash=HASH) for _, lg in systems],
        cells=cells or [],
    )
    return Pinned(
        frame=f or frame(),
        matrix=Matrix(systems=[ref for ref, _ in systems], cells=[]),
        runs=[run],
        picks={ref.id: 0 for ref, _ in systems},
        records={},
    )


def pinned(**parts: Any) -> Pinned:
    """One code system (``system``'s parts), plus ``cells`` and ``f``."""
    cells, f = parts.pop("cells", None), parts.pop("f", None)
    return pin([system(**parts)], cells, f)
