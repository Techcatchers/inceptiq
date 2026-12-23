"""Impact's planning side (ADR 0016 §7, amended 25 Nov), pure: each chosen planning model
with its line items read by ref in the stored order, the planning areas beside code's
by the Linker's ``n``, the counts from the graph, the code-only boxes only when neither
code nor planning was read, and never a list item, a cell or a note past its first
line."""

import uuid

from pydantic import JsonValue

from core.agents.logiq.schemas import FunctionNote
from core.cr import impact_view, snapshot
from core.cr.impact_plan import Planning
from core.cr.impact_plan_schemas import UNMEASURED
from core.cr.impact_schemas import ImpactOut
from core.cr.snapshot import Link, LinkedArea, LinkedSystem, PlanChoice
from core.cr.tests.fixture import AT, bundle
from core.cr.tests.test_explore_units import DONE, REPO, row
from core.db.cr_rows import ExplorationRow
from core.db.rows import PlanGraph
from core.tests.planning import A, B, graph

CONN_A, CONN_B = uuid.uuid4(), uuid.uuid4()
SOURCES = {A: (CONN_A, "toy"), B: (CONN_B, "toy")}


def li(id_: str, model: str = A) -> str:
    return f"{model}:line_item/{id_}"


I3, I4, I5, X = li("i3"), li("i4"), li("i5"), li("x", B)
NET = f"{REPO}:app/rates.py#net"


def area_of(n: int, label: str, resolved: list[str], refs: list[str]) -> LinkedArea:
    return LinkedArea(n=n, label=label, refs=refs, why="It pays.", resolved=resolved)


def model_system(
    obj: str, label: str, version: str, *areas: LinkedArea
) -> LinkedSystem:
    return LinkedSystem(
        kind="planning",
        object=obj,
        label=label,
        version=version,
        tier="full",
        areas=list(areas),
        terms=["credit"],
        terms_dropped=1,
        refs_dropped=0,
    )


def code_system(*areas: LinkedArea) -> LinkedSystem:
    return LinkedSystem(
        kind="code",
        tier="full",
        object=REPO,
        areas=list(areas),
        terms=["net"],
        terms_dropped=0,
        refs_dropped=0,
    )


PLANNING = [
    model_system(
        A, "Comp Model", "v1", area_of(0, "Netting credits", [I3, I4, I5], ["m"])
    ),
    model_system(
        B, "Budget Model", "v9", area_of(1, "Budget credit notes", [X], ["b"])
    ),
]
CHOICE = PlanChoice(
    chosen_by="areas", variant=None, models=[A, B], items=[I5, I3, X, I4]
)


def link_of(systems: list[LinkedSystem], plan: PlanChoice | None = CHOICE) -> JsonValue:
    return Link(
        input_hash="h",
        commits={A: "v1", B: "v9"},
        agent_run_id=None,
        systems=systems,
        state="linked",
        at=AT,
        query_terms=["credit"],
        plan=plan,
    ).model_dump(mode="json")


def note_of(ref: str, changes: str) -> JsonValue:
    note = FunctionNote(ref=ref, changes=changes, why="Reads the credit.", lines=[1])  # pyright: ignore[reportArgumentType]
    return note.model_dump(mode="json")


NOTES = [note_of(I5, "likely"), note_of(I3, "unlikely")]


def planning_row(**changes: object) -> ExplorationRow:
    """CR-1067's shape: no code system, two models chosen."""
    values: dict[str, object] = {
        "systems": [],
        "impact": [],
        "link": link_of(PLANNING),
        "notes": NOTES,
    }
    return row(1, **(values | changes))


def impact_of(found: ExplorationRow, on: PlanGraph | None = None) -> ImpactOut:
    held = Planning(["planning"], on or graph(), SOURCES)
    return impact_view.impact(bundle(explorations=[found]), planning=held)


def test_a_planning_only_snapshot_shows_both_models_in_the_stored_order() -> None:
    out = impact_of(planning_row())
    assert out.unavailable is None  # nothing said about code
    assert (out.systems, out.files, out.size) == ([], [], None)
    comp, budget = out.planning
    assert (comp.object, comp.label, comp.version, comp.state) == (
        A,
        "Comp Model",
        "v1",
        "done",
    )
    assert (comp.connection_id, comp.system) == (CONN_A, "toy")
    assert [i.ref for i in comp.items] == [I5, I3, I4]  # stored order, per model
    assert [i.rank for i in comp.items] == [1, 2, 3]
    assert [i.ref for i in budget.items] == [X]
    assert comp.unmeasured == list(UNMEASURED)  # not measured, never failed
    payout, basis, rate = comp.items
    assert (payout.formula, payout.notes, payout.areas) == ("Basis * Rate", None, [0])
    assert (payout.reads, payout.read_by) == (2, 1)
    assert (payout.downstream, payout.downstream_modules) == (2, 1)  # Paid, Headline
    assert payout.note is not None
    assert payout.note.changes == "likely"
    assert (basis.in_impact_set, rate.in_impact_set) == (False, True)
    assert (rate.formula, rate.notes, rate.note) == (None, "set by finance", None)
    assert {t.ref for t in comp.touches} == {li("i1"), li("i2"), li("i6"), li("i7")}
    assert comp.size is not None
    assert comp.size.model_dump() == {
        "line_items": 2,  # Basis was read as unlikely
        "line_items_unread": 1,
        "modules": 1,
        "readers": 1,  # Paid reads Payout; Payout reading Rate is inside the set
        "reader_modules": ["REP Totals"],
        "downstream": 2,
    }


def test_planning_areas_sit_beside_codes_by_the_linkers_n() -> None:
    out = impact_of(planning_row())
    assert [(a.n, a.label, a.kinds) for a in out.areas] == [
        (0, "Netting credits", ["planning"]),
        (1, "Budget credit notes", ["planning"]),
    ]
    netting, budget = out.areas
    assert netting.line_items == [I5, I3, I4]
    assert (netting.state, budget.state) == ("not_read", "not_read")  # code's: none
    comp, other = out.planning
    assert [(a.n, a.state) for a in comp.areas] == [(0, "likely")]  # the model's own
    assert [(a.n, a.state) for a in other.areas] == [(1, "not_read")]
    assert (netting.files, netting.functions) == ([], [])
    assert out.link is not None
    assert [(m.label, m.tier, m.terms) for m in out.link.models] == [
        ("Comp Model", "full", ["credit"]),
        ("Budget Model", "full", ["credit"]),
    ]


def test_code_and_planning_show_together() -> None:
    systems = [code_system(area_of(0, "Netting credits", [], [NET])), *PLANNING]
    found = row(link=link_of(systems), notes=[*NOTES, note_of(NET, "likely")])
    out = impact_of(found)
    assert out.unavailable is None
    assert [s.object for s in out.systems] == [REPO]
    assert [f.path for f in out.files] == ["app/rates.py"]
    assert out.size is not None  # code's size, over code's impact set
    assert [m.object for m in out.planning] == [A, B]
    assert [(a.n, a.kinds) for a in out.areas] == [
        (0, ["code", "planning"]),  # one area, named in both
        (1, ["planning"]),
    ]


def test_an_exploration_before_link_plan_keeps_todays_response() -> None:
    old = row(
        link=link_of([code_system(area_of(0, "Netting credits", [], [NET]))], plan=None)
    )
    out = impact_of(old)
    assert out.planning == []
    assert [(a.n, a.kinds, a.line_items) for a in out.areas] == [(0, ["code"], [])]
    assert out.link is not None
    assert out.link.models == []
    bare = row(systems=[], impact=[])  # no link at all, no code
    assert impact_of(bare).unavailable == "no_code_connection"
    assert impact_of(bare).planning == []


def test_the_code_only_boxes_show_only_when_neither_was_read() -> None:
    nothing = PlanChoice(chosen_by="none", variant="A", models=[], items=[])
    unread = planning_row(link=link_of(PLANNING, plan=nothing))
    assert impact_of(unread).unavailable == "no_code_connection"
    assert impact_of(planning_row()).unavailable is None
    broken = DONE.model_copy(update={"state": "failed", "commit": None})
    failed = planning_row(systems=[broken.model_dump(mode="json")])
    assert impact_of(failed).unavailable is None  # the repo's state says it failed
    # Responsible is code's owners: it still says no code was read.
    assert snapshot.unavailable([planning_row()]) == "no_code_connection"


def test_a_resynced_model_is_stale_and_a_dropped_one_removed() -> None:
    now = graph()
    moved = now.model_copy(
        update={
            "models": [m.model_copy(update={"version": "v2"}) for m in now.models[:1]],
            "items": [i for i in now.items if i.object == A],
        }
    )
    comp, budget = impact_of(planning_row(), moved).planning
    assert (comp.state, comp.version, comp.latest_version) == ("stale", "v1", "v2")
    assert (budget.state, budget.items, budget.connection_id) == ("removed", [], None)
    assert budget.label == "Budget Model"


def test_no_list_item_cell_or_second_note_line_reaches_the_response() -> None:
    now = graph()
    items = [
        i.model_copy(update={"formula": "SELECT: Employees.'Ana Ruiz' * 2"})
        if i.ref == I5
        else i.model_copy(update={"notes": "first line\nsecret plan"})
        if i.ref == I4
        else i
        for i in now.items
    ]
    out = impact_of(planning_row(), now.model_copy(update={"items": items}))
    text = out.model_dump_json()
    assert "Ana Ruiz" not in text
    assert "secret plan" not in text
    payout = out.planning[0].items[0]
    assert payout.formula == "SELECT: Employees * 2"
    assert out.planning[0].items[2].notes == "first line"
    long = [i.model_copy(update={"formula": "Basis " * 40}) for i in now.items]
    held = impact_of(planning_row(), now.model_copy(update={"items": long}))
    assert all(len(i.formula or "") <= 80 for m in held.planning for i in m.items)


def test_without_the_graph_planning_is_empty_and_still_says_nothing_of_code() -> None:
    out = impact_view.impact(bundle(explorations=[planning_row()]))
    assert (out.planning, out.unavailable) == ([], None)
