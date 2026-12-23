"""Impact's planning states (the 26 Nov review): an area's state per kind and per model,
Explore again for a model synced since or gone, the last run's planning while Explore
again runs, the connected kinds before any exploration, a removed model with no
connection, and ``downstream`` stopping at ten hops."""

from core.cr import impact_view
from core.cr.impact_plan import Planning
from core.cr.impact_schemas import ImpactOut
from core.cr.snapshot import Mapped, PlanChoice
from core.cr.tests.fixture import CR, bundle
from core.cr.tests.test_explore_units import CONN, impact, row, symbol
from core.cr.tests.test_impact_plan import (
    I3,
    I5,
    NET,
    NOTES,
    PLANNING,
    SOURCES,
    X,
    area_of,
    code_system,
    impact_of,
    link_of,
    model_system,
    note_of,
    planning_row,
)
from core.db.cr_rows import ExplorationRow
from core.db.rows import PlanGraph, PlanItemRow, PlanModelRow
from core.knowledge.impact import Why, WhyKind
from core.tests.planning import A, B, graph

REVIEW = CR.model_copy(update={"status": "in_business_review"})


def test_an_areas_state_is_codes_alone_and_each_models_its_own() -> None:
    both = [
        code_system(area_of(0, "Netting credits", [], [NET])),
        model_system(
            A, "Comp Model", "v1", area_of(0, "Netting credits", [I3, I5], ["m"])
        ),
        model_system(
            B, "Budget Model", "v9", area_of(0, "Netting credits", [X], ["b"])
        ),
    ]
    net = symbol("net", 1).model_copy(
        update={"why": [Why(kind=WhyKind.CONCEPT, area=0)], "source": None}
    )
    mapped = Mapped(connection_id=CONN, impact=impact(net)).model_dump(mode="json")
    found = row(
        impact=[mapped], link=link_of(both), notes=[*NOTES, note_of(NET, "unlikely")]
    )
    out = impact_of(found)
    (area,) = out.areas
    assert (area.kinds, area.state) == (["code", "planning"], "unlikely")  # code's
    comp, budget = out.planning
    assert [(a.n, a.state) for a in comp.areas] == [(0, "likely")]  # Payout
    assert [(a.n, a.state) for a in budget.areas] == [(0, "not_read")]  # not A's


def _moved(version: str = "v2") -> PlanGraph:
    now = graph()
    models = [m.model_copy(update={"version": version}) for m in now.models[:1]]
    return now.model_copy(update={"models": [*models, now.models[1]]})


def test_a_model_synced_since_or_gone_offers_explore_again() -> None:
    def again(on: PlanGraph | None) -> bool:
        held = Planning(["planning"], on, SOURCES) if on else None
        return impact_view.can_explore_again(
            bundle(cr=REVIEW, explorations=[planning_row()]), held
        )

    assert not again(graph())  # read at the versions held
    assert not again(None)  # nothing read: nothing to compare
    assert again(_moved())
    gone = graph().model_copy(update={"models": graph().models[:1]})
    assert again(gone)


def test_the_last_runs_planning_shows_while_explore_again_runs() -> None:
    running = row(
        2, ended_at=None, outcome=None, systems=[], impact=None, link=None, notes=None
    )
    out = _impact_rows([running, planning_row()])
    assert [m.object for m in out.planning] == [A, B]
    assert all(m.rereading for m in out.planning)
    assert out.areas == []  # the running row's link isn't stored yet
    own = PlanChoice(chosen_by="areas", variant=None, models=[B], items=[X])
    linked = running.model_copy(update={"link": link_of(PLANNING, plan=own)})
    fresh = _impact_rows([linked, planning_row()])
    assert [(m.object, m.rereading) for m in fresh.planning] == [(B, False)]


def _impact_rows(rows: list[ExplorationRow]) -> ImpactOut:
    held = Planning(["planning"], graph(), SOURCES)
    return impact_view.impact(bundle(explorations=rows), planning=held)


def test_the_connected_kinds_are_known_before_any_exploration() -> None:
    held = Planning(["code", "planning"])
    out = impact_view.impact(bundle(explorations=[]), planning=held)
    assert (out.state, out.kinds_connected, out.planning) == (
        "not_started",
        ["code", "planning"],
        [],
    )


def test_removed_with_the_model_still_held_names_no_connection() -> None:
    now = graph()
    kept = [i for i in now.items if i.object != B]  # B held, its line item gone
    _, budget = impact_of(
        planning_row(), now.model_copy(update={"items": kept})
    ).planning
    assert (budget.state, budget.items) == ("removed", [])
    assert (budget.connection_id, budget.system, budget.latest_version) == (
        None,
        None,
        None,
    )


def test_an_unpinned_version_reads_done() -> None:
    stored = link_of(PLANNING)
    assert isinstance(stored, dict)
    found = planning_row(link={**stored, "commits": {}})
    comp, _ = impact_of(found, _moved()).planning
    assert (comp.version, comp.state) == (None, "done")


def test_downstream_stops_at_ten_hops() -> None:
    chain = [
        PlanItemRow(
            node_id=n,
            ref=f"{A}:line_item/c{n}",
            object=A,
            module=f"M{n}",
            name=f"Step {n}",
            format="Number",
            applies_to=[],
            formula=None if n == 0 else f"M{n - 1}.Step {n - 1}",
            notes=None,
        )
        for n in range(13)  # c1 reads c0, … c12 reads c11: twelve hops from c0
    ]
    on = PlanGraph(
        models=[PlanModelRow(object=A, name="Chain", version="v1")],
        items=chain,
        reads=[(n, n - 1) for n in range(1, 13)],
    )
    root = PlanChoice(
        chosen_by="text", variant=None, models=[A], items=[f"{A}:line_item/c0"]
    )
    found = planning_row(link=link_of(PLANNING, plan=root), notes=[])
    (model,) = impact_of(found, on).planning
    (item,) = model.items
    assert (item.read_by, item.downstream, item.downstream_modules) == (1, 10, 10)
    assert model.size is not None
    assert model.size.downstream == 10
