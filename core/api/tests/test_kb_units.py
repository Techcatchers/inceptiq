"""The Knowledge base's pure parts (ADR 0017 §2, §3, §5): the cursor, findings, the
neighbour groups, the contract row, "Used in", a resource's drift and checks, and a
decision's row and open holders."""

import uuid
from datetime import UTC, datetime

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import JsonValue, TypeAdapter

from core.cr import kb_decisions
from core.cr.tests.simulation_factory import new_contract
from core.db.cr_rows import ContractRow, DecisionRow
from core.db.kb_rows import (
    Holder,
    LinkCount,
    Linked,
    ListedDecision,
    ObjectKinds,
    ObjectVersion,
    StoredNode,
)
from core.db.repos.kb import contains
from core.integrations import kb_health
from core.knowledge import browse, used_in

AT = datetime(2026, 11, 19, 9, tzinfo=UTC)
KEY = TypeAdapter(tuple[str, int])
CONNECTION = uuid.uuid4()


def stored(ref: str, name: str) -> StoredNode:
    return StoredNode(
        id=hash(ref) % 10_000,
        connection_id=CONNECTION,
        system="toy",
        object="acme/billing",
        kind="symbol",
        ref=ref,
        name=name,
        symbol_kind="function",
        path="a.py",
        start_line=1,
        end_line=9,
        signature="def calc()",
        docstring=None,
        language="python",
        is_test=False,
        attrs={},
        source_version="s1",
        observed_at=AT,
    )


@given(st.text(max_size=40), st.integers(min_value=0, max_value=2**62))
def test_a_cursor_round_trips(name: str, node_id: int) -> None:
    assert browse.decode(browse.encode(name, node_id), KEY) == (name, node_id)


@pytest.mark.parametrize("bad", ["", "!!!", "e30", "WzFd", browse.encode("a")])
def test_a_cursor_it_didnt_give_is_refused(bad: str) -> None:
    with pytest.raises(browse.BadCursorError):
        browse.decode(bad, KEY)


def test_like_patterns_escape_their_wildcards() -> None:
    assert contains("50%_a\\b") == "%50\\%\\_a\\\\b%"


def test_findings_count_calls_only_each_way() -> None:
    links = [
        LinkCount(
            direction="out", kind="calls", total=4, heuristic=4, cross_language=3
        ),
        LinkCount(direction="in", kind="calls", total=2, heuristic=0, cross_language=0),
        LinkCount(
            direction="in", kind="contains", total=1, heuristic=1, cross_language=1
        ),
    ]
    assert [(f.kind, f.direction, f.count, f.of) for f in browse.findings(links)] == [
        ("name_only", "out", 4, 4),
        ("cross_language", "out", 3, 4),
    ]


def test_neighbours_group_in_the_order_read() -> None:
    rows = [
        Linked(
            direction="in",
            kind="calls",
            total=30,
            heuristic=True,
            node=stored("a", "a"),
        ),
        Linked(
            direction="in",
            kind="calls",
            total=30,
            heuristic=False,
            node=stored("b", "b"),
        ),
        Linked(
            direction="out",
            kind="calls",
            total=1,
            heuristic=False,
            node=stored("c", "c"),
        ),
    ]
    got = browse.neighbours(rows).groups
    assert [(g.direction, g.total, [n.ref for n in g.nodes]) for g in got] == [
        ("in", 30, ["a", "b"]),
        ("out", 1, ["c"]),
    ]
    assert got[0].nodes[0].heuristic is True


def test_an_entry_sends_no_body_and_links_its_lines() -> None:
    node = stored("acme/billing:a.py#calc", "calc")
    empty = used_in.UsedIn(contracts=[], explorations=[])
    got = browse.entry(
        node, links=[], chunk=None, used_in=empty, url="https://x/a.py#L1"
    )
    assert (got.source.lines, got.source.url, got.chunk) == (
        [1, 9],
        "https://x/a.py#L1",
        None,
    )
    assert "body" not in got.model_dump()


def _contract(touched: str) -> ContractRow:
    new = new_contract("sim-1").model_copy(
        update={
            "systems": [
                {"id": "code", "label": "Billing", "roles": ["change_target"],
                 "touched": [{"ref": touched, "kind": "function"}]}
            ]
        }
    )  # fmt: skip
    return ContractRow(
        **new.model_dump(),
        cr_id="CR-1061",
        version=2,
        org_id=uuid.uuid4(),
        status="signed",
        conformance=None,
        conformance_at=None,
        created_at=AT,
        signed_at=AT,
    )


def test_a_contract_row_and_used_in_read_the_touched_refs() -> None:
    row = _contract("acme/billing:a.py#calc")
    out = browse.contract_out(row, "Pay 8%")
    assert (out.version, out.decisions, out.scenarios, out.signers) == (2, 1, 2, 0)
    assert out.systems[0].refs == ["acme/billing:a.py#calc"]
    impact: list[JsonValue] = [
        {
            "connection_id": "c",
            "impact": {"symbols": [{"ref": "acme/billing:a.py#calc"}]},
        }
    ]
    found = used_in.used_in(
        "acme/billing:a.py#calc", [row], [("CR-1060", "Lyrics", impact)]
    )
    assert [(c.cr, c.version, c.system) for c in found.contracts] == [
        ("CR-1061", 2, "Billing")
    ]
    assert [(e.cr, e.title) for e in found.explorations] == [("CR-1060", "Lyrics")]
    none = used_in.used_in("acme/billing:b.py#other", [row], [("CR-1060", "L", impact)])
    assert (none.contracts, none.explorations) == ([], [])


def _version(version: str) -> ObjectVersion:
    return ObjectVersion(
        connection_id=CONNECTION, object="o", version=version, nodes=3, observed_at=AT
    )


def test_only_a_repo_or_model_drifts() -> None:
    one, two = [_version("s1")], [_version("s1"), _version("s2")]
    assert kb_health._drift("repo", "s1", one) is False  # pyright: ignore[reportPrivateUsage]
    assert kb_health._drift("repo", "s2", one) is True  # pyright: ignore[reportPrivateUsage]
    assert kb_health._drift("model", None, two) is True  # pyright: ignore[reportPrivateUsage]
    assert kb_health._drift("model", None, one) is False  # pyright: ignore[reportPrivateUsage]
    assert kb_health._drift("tickets", "x", two) is False  # pyright: ignore[reportPrivateUsage]
    assert kb_health._drift("repo", "s1", []) is False  # pyright: ignore[reportPrivateUsage]


def test_checks_follow_the_kind() -> None:
    edges = [
        ObjectKinds(connection_id=CONNECTION, object="o", kind="calls", count=9,
                    heuristic=4, cross_language=3),
        ObjectKinds(connection_id=CONNECTION, object="o", kind="contains", count=2,
                    heuristic=1),
    ]  # fmt: skip
    code = kb_health._checks("repo", {"indexer": "codegraph@1"}, edges)  # pyright: ignore[reportPrivateUsage]
    assert (code.indexer, code.name_only, code.cross_language, code.refs) == (
        "codegraph@1",
        5,
        3,
        None,
    )
    status: dict[str, JsonValue] = {
        "refs": {"matched": 2, "unresolved": 1},
        "embedded": 7,
    }
    model = kb_health._checks("model", status, [])  # pyright: ignore[reportPrivateUsage]
    assert (model.name_only, model.refs, model.embedded) == (
        None,
        {"matched": 2, "unresolved": 1},
        7,
    )


def test_a_decision_row_names_only_what_it_can() -> None:
    project = uuid.uuid4()
    decision = DecisionRow(
        id="D-0142",
        key="comp.basis",
        scope={},
        value="net",
        department_id=uuid.uuid4(),
        decided_by=None,
        cr_id="CR-0991",
        decided_at=AT,
        valid_from=None,
        superseded_by=None,
    )
    listed = ListedDecision(
        decision=decision,
        by_name=None,
        department_name="Finance",
        project_id=project,
        project_name="Comp",
        reuses=2,
    )
    row = kb_decisions._row(listed)  # pyright: ignore[reportPrivateUsage]
    assert (row.by, row.department and row.department.name) == (None, "Finance")
    assert (row.project and row.project.id, row.reuses, row.cr) == (
        project,
        2,
        "CR-0991",
    )
    held = [
        Holder(cr_id=c, title="T", cr_status=s, question_id="Q", seq=1, at=AT)
        for c, s in (("CR-2", "awaiting_answers"), ("CR-1", "approved_for_dev"),
                     ("CR-2", "awaiting_answers"), ("CR-3", "rejected"))
    ]  # fmt: skip
    assert kb_decisions._open(held) == ["CR-2"]  # pyright: ignore[reportPrivateUsage]
