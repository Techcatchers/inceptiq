"""The code path, derived by code: the call order from the
recorded edges (an old row's from the fallback), the draft's hunks placed as blocks and
mapped to functions with after-file lines, new steps, rule links, the planning path in
formula order, several systems in matrix order. Old rows still read."""

from typing import Any

from core.agents.protolab.structure import SourceSlice
from core.cr import flow_path
from core.cr.sim_schemas import Flow, PathRow
from core.cr.tests.flow_world import (
    CREDIT,
    ENTRY,
    FILE,
    GROSS,
    LINKS,
    SOURCES,
    cite,
    code_draft,
    pin,
    pinned,
    system,
)


def rows(**parts: Any) -> dict[str, PathRow]:
    (path,) = flow_path.paths(pinned(**parts), LINKS)
    return {r.name: r for r in path.rows}


def one_slice(text: str, start: int = 40) -> SourceSlice:
    return SourceSlice(
        ref=f"acme/comp:{FILE}#Pay::one", path=FILE, start_line=start, text=text
    )


def placed(text: str, draft: str) -> PathRow:
    src = one_slice(text)
    p = pinned(sources=[src], cites=[src.ref], draft=code_draft(draft, src.ref))
    (path,) = flow_path.paths(p)
    return path.rows[0]


def test_rows_follow_the_call_edges_in_call_order() -> None:
    (path,) = flow_path.paths(pinned(), LINKS)
    got = [(r.name, r.depth, r.today, r.called_at) for r in path.rows]
    assert got == [
        ("entry", 0, "entry", []),
        ("credit", 1, "called", [11]),  # called before gross, though cited after
        ("gross", 1, "called", [12]),
    ]
    assert path.rows[0].lines == [10, 13]
    assert (path.kind, path.commit, path.lands) == ("code", "a" * 40, None)


def test_recorded_links_win_over_the_fallback() -> None:
    """A row that recorded its edges never reads the index's now, even when it
    recorded none; a row from before them takes the fallback."""
    (path,) = flow_path.paths(pinned(links=[]), LINKS)
    assert [(r.name, r.depth) for r in path.rows] == [
        ("entry", 0),
        ("gross", 0),
        ("credit", 0),
    ]
    (path,) = flow_path.paths(pinned(links=[(ENTRY, GROSS)]), LINKS)
    assert [(r.name, r.depth) for r in path.rows] == [
        ("entry", 0),
        ("gross", 1),
        ("credit", 0),
    ]


def test_a_draft_marks_the_function_its_hunks_touch() -> None:
    got = rows(draft=code_draft())
    entry = got["entry"]
    assert (entry.after, entry.changed_at, entry.takes) == (
        "changed",
        [10, 12, 14],  # the def line, the added call, the return one line down
        ["region", "cap"],
    )
    assert got["gross"].after == got["credit"].after == "same"
    (path,) = flow_path.paths(pinned(draft=code_draft()), LINKS)
    assert path.lands is not None
    assert (path.lands.name, path.lands.file, path.lands.at) == (
        "entry",
        FILE,
        [10, 12, 14],
    )


def test_the_draft_target_is_a_row_though_nothing_cites_it() -> None:
    got = rows(cites=[GROSS], draft=code_draft())
    assert set(got) == {"gross", "entry", "by_region"}
    assert got["entry"].after == "changed"


def test_a_hunk_maps_to_the_innermost_cited_function_holding_it() -> None:
    inner = SourceSlice(
        ref=f"acme/comp:{FILE}#Pay::entry::tail",
        path=FILE,
        start_line=13,
        text="    return amount - credits",
    )
    tail = "@@ -13 +13 @@\n-    return amount - credits\n+    return 0\n"
    got = rows(
        draft=code_draft(tail), sources=[*SOURCES, inner], cites=[ENTRY, inner.ref]
    )
    assert (got["tail"].after, got["tail"].changed_at) == ("changed", [13])
    assert got["entry"].after == "same"


def test_a_blank_led_hunk_lands_at_its_block() -> None:
    """The hunk's blank kept line and its context are placed together: not at the
    slice's first blank line."""
    text = "def one():\n\n    a = 1\n\n    b = 2\n    return b"
    row = placed(text, "@@ -43,2 +43,3 @@\n \n+    log()\n     b = 2\n")
    assert row.changed_at == [44]  # after line 43, the second blank line


def test_a_repeated_line_lands_beside_its_context() -> None:
    text = "def one():\n    return total\n    x = 1\n    return total\n    y = 2"
    row = placed(text, "@@ -43,2 +43,3 @@\n     return total\n+    log()\n     y = 2\n")
    assert row.changed_at == [44]  # under the second ``return total``, line 43


def test_a_pure_deletion_marks_the_line_now_in_its_place() -> None:
    text = "def one():\n    a = 1\n    b = 2\n    return b"
    row = placed(text, "@@ -42,2 +42,1 @@\n-    b = 2\n     return b\n")
    assert row.changed_at == [42]


def test_a_call_to_a_name_no_slice_defines_is_a_new_step() -> None:
    (path,) = flow_path.paths(pinned(draft=code_draft()), LINKS)
    names = [(r.name, r.depth, r.today, r.after, r.defined) for r in path.rows]
    assert names == [
        ("entry", 0, "entry", "changed", True),
        ("credit", 1, "called", "same", True),
        ("gross", 1, "called", "same", True),
        ("by_region", 1, "absent", "new", False),  # after entry's callees
    ]
    new = path.rows[-1]
    assert (new.ref, new.file, new.lines, new.called_at) == (None, None, None, [12])


def new_steps(added: str, path: str = FILE) -> list[str]:
    src = SOURCES[0].model_copy(update={"path": path})
    draft = f"@@ -11 +11,2 @@\n     credits = self.credit(deal)\n+{added}\n"
    p = pinned(sources=[src, *SOURCES[1:]], draft=code_draft(draft))
    (found,) = flow_path.paths(p, LINKS)
    return [r.name for r in found.rows if r.after == "new"]


def test_only_bare_and_own_calls_are_new_steps() -> None:
    assert new_steps("    deal.notes.append(credits)") == []  # an attribute call
    assert new_steps('    log("rank_by(region)")') == ["log"]  # not the string's
    assert new_steps("    cls.rank(deal)") == ["rank"]
    assert new_steps("    total(deal)  # sum(x) in a comment") == ["total"]
    # ``total`` is a variable in ``credit``, never a function the slices call
    assert new_steps("    self.gross(deal)") == []  # a sent function


def test_new_steps_need_a_python_target() -> None:
    assert new_steps("    log(credits)", path="comp/pay.ts") == []


def test_rule_steps_link_each_row_to_the_lines_citing_it() -> None:
    lines = {
        "today": [
            {"text": "Takes the gross amount", "cites": [cite(GROSS)]},
            {"text": "Less the credits", "cites": [cite(CREDIT), cite(ENTRY)]},
        ],
        "after": [
            {"text": "Ranks by region"},
            {"text": "Less the credits", "cites": [cite(CREDIT)]},
        ],
    }
    got = rows(lines=lines)
    assert got["gross"].rule_steps.model_dump() == {"today": [1], "after": []}
    assert got["credit"].rule_steps.model_dump() == {"today": [2], "after": [2]}
    assert got["entry"].rule_steps.model_dump() == {"today": [2], "after": []}


REV, UNITS, PRICE, NOTE = (f"plan:m#{n}" for n in ("rev", "units", "price", "note"))
ITEMS = [
    SourceSlice(ref=REV, path="Sales / Revenue", start_line=1, text="Units * Price"),
    SourceSlice(ref=UNITS, path="Sales / Units", start_line=1, text=""),
    SourceSlice(ref=PRICE, path="Sales / Price", start_line=1, text=""),
]


def plan(**parts: Any) -> tuple[Any, Any]:
    return system(
        sid="plan:m", kind="planning", sources=ITEMS, cites=[PRICE, UNITS, REV], **parts
    )


def test_the_planning_path_is_its_line_items_in_formula_order() -> None:
    draft = {"kind": "planning_formula", "target_ref": REV, "text": "Units * Price * 2"}
    (path,) = flow_path.paths(pin([plan(draft=draft)]), [(REV, PRICE), (REV, UNITS)])
    got = [(r.name, r.file, r.depth, r.today, r.after) for r in path.rows]
    assert got == [
        ("Revenue", "Sales", 0, "entry", "changed"),  # the reader first
        ("Units", "Sales", 1, "called", "same"),  # named first in its formula
        ("Price", "Sales", 1, "called", "same"),
    ]
    head = path.rows[0]
    assert (head.formula_today, head.formula_after) == ("Units * Price", draft["text"])
    assert (head.lines, head.called_at, head.changed_at) == (None, [], [])
    assert (path.rows[1].formula_today, path.rows[1].formula_after) == (None, None)
    assert path.lands is not None
    assert (path.kind, path.lands.name, path.lands.at) == ("planning", "Revenue", [])


def test_systems_come_in_matrix_order_and_a_database_has_no_path() -> None:
    db = system(sid="database:erp", kind="database", sources=[], cites=[ENTRY])
    p = pin([plan(), db, system()])
    assert [x.system_id for x in flow_path.paths(p, LINKS)] == [
        "plan:m",
        "code:acme/comp",
    ]


def test_old_rows_still_read() -> None:
    """A flow sent before paths and trace validates, and a run with no lines, no draft
    and no traces still gives its path."""
    old = Flow.model_validate({"nodes": [], "edges": [], "steps": []})
    assert (old.paths, old.trace) == ([], [])
    (path,) = flow_path.paths(pinned(cites=[ENTRY]))
    assert [r.rule_steps.model_dump() for r in path.rows] == [
        {"today": [], "after": []}
    ]
    assert (path.lands, path.reads, path.today, path.after) == (None, [], [], [])
