"""The Suggester's digest (ADR 0009 §2), on in-memory graphs: what is sent, in which
order, what is tagged, and the caps."""

import json

from core.db.rows import (
    CodeFileRow,
    CodeSymbolRow,
    PlanGraph,
    PlanItemRow,
    PlanModelRow,
    PlanModuleRow,
)
from core.knowledge import digest

OBJ = "w/m"


def item(
    nid: int, name: str, *, module: str = "CALC", formula: str | None = None
) -> PlanItemRow:
    return PlanItemRow(
        node_id=nid,
        ref=f"{OBJ}:line_item/{nid}",
        object=OBJ,
        module=module,
        name=name,
        format="NUMBER",
        applies_to=[],
        formula=formula,
        notes="Ask Dana Smith before changing this",
    )


def plan(items: list[PlanItemRow], reads: list[tuple[int, int]]) -> PlanGraph:
    return PlanGraph(
        models=[PlanModelRow(object=OBJ, name="Comp Plan", version="v1")],
        items=items,
        reads=reads,
        modules=[
            PlanModuleRow(ref=f"{OBJ}:module/1", object=OBJ, name="CALC"),
            PlanModuleRow(ref=f"{OBJ}:module/2", object=OBJ, name="DAT"),
        ],
    )


def lines(found: digest.Digest) -> list[dict[str, object]]:
    return [json.loads(line) for line in found.text.splitlines()]


def test_entries_go_in_section_order_ranked_and_tagged_in_words() -> None:
    # 3 reads 2 reads 1: 1 has two downstream, 2 has one
    items = [item(1, "Base"), item(2, "Rate", formula="Base * 2"), item(3, "Payout")]
    files = [
        CodeFileRow(
            ref="a/r:x.py",
            object="a/r",
            path="x.py",
            churn_365d=37,
            fix_commits_365d=58,
            symbols=[
                CodeSymbolRow(
                    ref="a/r:x.py#pay", signature="def pay(deal)", call_sites=43
                )
            ],
        ),
        CodeFileRow(
            ref="a/r:y.py",
            object="a/r",
            path="y.py",
            churn_365d=None,
            fix_commits_365d=None,
            symbols=[],
        ),
    ]
    found = digest.build(plan(items, [(2, 1), (3, 2)]), files)
    assert found is not None
    got = lines(found)
    assert [g["kind"] for g in got] == [
        "planning model",
        "module",
        "module",
        "line item",
        "line item",
        "line item",
        "file",
        "file",
        "function",
    ]
    assert [g["h"] for g in got] == [f"n{i}" for i in range(1, 10)]
    assert [g["name"] for g in got if g["kind"] == "line item"] == [
        "Base",
        "Rate",
        "Payout",
    ]
    assert got[3]["tags"] == [digest.WIDELY_USED]
    assert "tags" not in got[4]
    assert got[6]["tags"] == [digest.OFTEN_CHANGED]
    assert "tags" not in got[7]
    assert got[8] == {
        "h": "n9",
        "kind": "function",
        "path": "x.py",
        "name": "pay",
        "signature": "def pay(deal)",
    }
    text = found.text
    assert "Dana" not in text  # notes are never sent
    for count in ("37", "43", "58"):  # churn, call sites, fixes: words, not figures
        assert count not in text
    rate = found.entries["n5"]
    assert (rate.ref, rate.kind, rate.label, rate.parent) == (
        f"{OBJ}:line_item/2",
        "line_item",
        "Rate",
        "Comp Plan",
    )
    assert "2" in rate.quotable
    assert digest.build(plan(items, [(2, 1), (3, 2)]), files) == found


def test_caps_cut_whole_entries_and_a_tiny_graph_gives_none() -> None:
    many = [item(i, f"Item {i}", formula="x" * 500) for i in range(1, 200)]
    found = digest.build(plan(many, []), [])
    assert found is not None
    items = [g for g in lines(found) if g["kind"] == "line item"]
    assert len(items) == digest.MAX_ITEMS
    assert all(len(str(g["formula"])) == digest.EXCERPT for g in items)
    assert len(found.text) <= digest.MAX_CHARS
    huge = [item(i, "y" * 3000) for i in range(1, 20)]
    cut = digest.build(plan(huge, []), [])
    assert cut is not None
    assert len(cut.text) <= digest.MAX_CHARS
    assert len(cut.entries) < 3 + 19  # some line items were left out whole
    small = PlanGraph(
        models=[PlanModelRow(object=OBJ, name="M", version="v")],
        items=[item(1, "A")],
        reads=[],
    )
    assert digest.build(small, []) is None
