"""Trace one scenario: each picked cell's traces as ordered
steps, so a node visited twice keeps both (SIM-0027's shape); emptiness reads one way;
a trace's last step takes its output's unit; a refused cell has no trace."""

from pydantic import JsonValue

from core.agents.protolab.schemas import Execution, Frame, RunCell
from core.agents.protolab.tests.world import frame_dict
from core.cr import flow_path, flow_trace
from core.cr.conformance import Pinned
from core.cr.tests.flow_world import ENTRY, LINKS, SYS, code_draft, pinned

SIM27_TO_BE: list[JsonValue] = [
    {"step": 1, "label": "user location", "node": "user_location_country",
     "value": "Germany", "uses": ["user_location_country"]},
    {"step": 2, "label": "first result priority", "node": "song_languages.language",
     "value": 0, "uses": ["first_result_language", "user_location_country"]},
    {"step": 3, "label": "second result priority", "node": "song_languages.language",
     "value": 0, "uses": ["second_result_language", "user_location_country"]},
    {"step": 4, "label": "primary result has lyrics", "node": ENTRY, "value": True,
     "uses": [3]},
]  # fmt: skip
WHY = {"why": "No system records a result's language.", "decisions": ["D4"]}


def sim27_frame() -> Frame:
    """SIM-0027's shape: a proposed column the to-be trace visits twice."""
    fields = [
        {"name": n, "type": "str"}
        for n in (
            "user_location_country",
            "first_result_language",
            "second_result_language",
        )
    ]
    scenario: dict[str, object] = {
        "id": "s5",
        "kind": "normal",
        "title": "Germany",
        "record_id": "R5",
        "exercises": [],
    }
    column = {"table": "song_languages", "name": "language", "type": "text", **WHY}
    return Frame.model_validate(
        frame_dict(
            record_schema={"entity": "lyrics_search", "fields": fields},
            outputs=[
                {"name": "returned_song_language", "type": "str"},
                {"name": "no_result", "type": "bool"},
            ],
            params=[],
            records=[{"id": "R5"}],
            scenarios=[scenario],
            proposed={
                "database": {
                    "tables": [{"name": "song_languages", **WHY}],
                    "columns": [column],
                }
            },
        )
    )


def sim27(draft: dict[str, object] | None = None, *, refused: bool = False) -> Pinned:
    as_is: list[JsonValue] = [
        {"step": 1, "label": "first result has lyrics", "node": ENTRY, "value": True,
         "uses": []},
    ]  # fmt: skip
    cell = RunCell(
        scenario="s5",
        system=SYS,
        as_is=Execution(
            outputs={"returned_song_language": "", "no_result": None}, trace=as_is
        ),
        to_be=Execution(
            outputs={"returned_song_language": "german"}, trace=SIM27_TO_BE
        ),
        refused=refused,
    )
    return pinned(cells=[cell], f=sim27_frame(), cites=[ENTRY], draft=draft)


def test_the_trace_keeps_every_step_of_a_node_visited_twice() -> None:
    (one,) = flow_trace.trace(sim27())
    assert (one.scenario, one.system_id) == ("s5", SYS)
    assert [(s.step, s.label, s.node, s.value) for s in one.after] == [
        (1, "user location", "user_location_country", "Germany"),
        (2, "first result priority", "song_languages.language", "0"),
        (3, "second result priority", "song_languages.language", "0"),
        (4, "primary result has lyrics", ENTRY, "Yes"),
    ]
    assert one.after[3].uses == [3]
    assert [(s.step, s.value) for s in one.today] == [(1, "Yes")]


def test_no_value_and_an_empty_text_both_read_not_set() -> None:
    (one,) = flow_trace.trace(sim27())
    assert [o.model_dump() for o in one.outputs] == [
        {"name": "returned_song_language", "today": "Not set", "after": "german"},
        {"name": "no_result", "today": "Not set", "after": "Not computed"},
    ]


def test_a_refused_cell_has_no_trace() -> None:
    assert flow_trace.trace(sim27(refused=True)) == []


def test_the_last_step_takes_the_unit_of_the_output_it_returned() -> None:
    """The world's commission: today's trace ends on the function, whose value is the
    ``USD cents`` output, so it reads as money; a step before it keeps its own."""
    ends: list[JsonValue] = [
        {"step": 1, "label": "Deal amount", "node": "amount_cents",
         "value": 8_000_000, "uses": []},
        {"step": 2, "label": "Commission", "node": ENTRY, "value": 192_000,
         "uses": [1]},
    ]  # fmt: skip
    cell = RunCell(
        scenario="S2",
        system=SYS,
        as_is=Execution(outputs={"commission_cents": 192_000}, trace=ends),
        to_be=Execution(outputs={"commission_cents": 1}, trace=ends),
    )
    (one,) = flow_trace.trace(pinned(cells=[cell]))
    assert [s.value for s in one.today] == ["$80,000.00", "$1,920.00"]
    assert [s.value for s in one.after] == ["$80,000.00", "192000"]  # not its output


def test_a_new_step_reads_the_proposed_objects_the_to_be_traces_name() -> None:
    (path,) = flow_path.paths(sim27(code_draft()))
    assert path.reads == ["song_languages.language"]
    assert path.rows[-1].name == "by_region"
    assert path.rows[-1].reads == ["song_languages.language"]


def test_flow_of_carries_the_graph_the_path_and_the_trace() -> None:
    got = flow_path.flow_of(sim27(), LINKS)
    assert got.nodes  # the old graph, until need 6 retires it
    assert [x.system_id for x in got.paths] == [SYS]
    assert len(got.trace) == 1
