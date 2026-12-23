"""The explore stage's pure parts (ADR 0007), with no database: the slice caps, reusing a
reading, each repo's state, the code factors' raw counts, the Impact tab's states and
the header's stage."""

import uuid
from datetime import timedelta

import pytest
from pydantic import JsonValue

from core import index_store, llm
from core.agents.logiq import agent as logiq
from core.cr import (
    authors,
    explore,
    explore_link,
    explore_map,
    explore_read,
    impact_view,
    snapshot,
    views,
)
from core.cr.tests.fixture import AT, CR, bundle, event, run
from core.db.cr_rows import AgentRunRow, EventRow, ExplorationRow
from core.db.rows import AuthorFact, FileFacts, RepoSync, SymbolFacts
from core.knowledge.impact import Impact, ImpactFile, ImpactSymbol, Why, WhyKind

CONN = uuid.uuid4()
REPO = "acme/billing"


def symbol(
    name: str, rank: int, lines: int = 10, path: str = "app/rates.py"
) -> ImpactSymbol:
    return ImpactSymbol(
        ref=f"{REPO}:{path}#{name}",
        node_id=rank,
        name=name,
        symbol_kind="function",
        path=path,
        start_line=1,
        end_line=lines,
        signature=None,
        rank=rank,
        why=[Why(kind=WhyKind.TEXT_HIT, terms=["credits"])],
        source="\n".join(f"line {i}" for i in range(lines)),
    )


def impact(*symbols: ImpactSymbol) -> Impact:
    paths = sorted({s.path for s in symbols})
    files = [
        ImpactFile(object=REPO, path=p, rank=i, why=[]) for i, p in enumerate(paths, 1)
    ]
    return Impact(
        commit="a" * 40, files=files, symbols=list(symbols), touches=[], data_models=[]
    )


DONE = snapshot.System(
    connection_id=CONN,
    system="toy",
    object=REPO,
    state="done",
    commit="a" * 40,
    error=None,
)


def row(rid: int = 1, **changes: object) -> ExplorationRow:
    values: dict[str, object] = {
        "id": rid,
        "cr_id": "CR-1042",
        "started_at": AT + timedelta(minutes=rid),
        "ended_at": AT + timedelta(minutes=rid + 1),
        "outcome": "ok",
        "error_kind": None,
        "systems": [DONE.model_dump(mode="json")],
        "impact": [
            {
                "connection_id": str(CONN),
                "impact": snapshot.Mapped(
                    connection_id=CONN, impact=impact(symbol("net", 1))
                ).impact.model_dump(mode="json"),
            }
        ],
        "agent_run_id": None,
        "notes": None,
    }
    return ExplorationRow.model_validate(values | changes)


def facts(path: str = "app/rates.py", **changes: object) -> FileFacts:
    values: dict[str, object] = {
        "object": REPO,
        "path": path,
        "churn_365d": 14,
        "fix_commits_365d": 3,
        "owner_teams": ["@acme/payroll"],
        "authors": [],
        "test_files": [],
        "measured_at": AT,
        "commit": "a" * 40,
        "symbols": [
            SymbolFacts(node_id=1, ref="x", name="net", call_sites=7, commit="a")
        ],
    }
    return FileFacts.model_validate(values | changes)


def test_the_caps_hold_at_twelve_functions_and_1200_lines() -> None:
    many = impact(*(symbol(f"f{i}", i) for i in range(1, 21)))
    pieces, dropped = explore_read.slices([(DONE, many)])
    assert ([p.ref.rpartition("#")[2] for p in pieces], dropped) == (
        [f"f{i}" for i in range(1, 13)],
        8,
    )
    long = impact(*(symbol(f"f{i}", i, lines=150) for i in range(1, 15)))
    pieces, dropped = explore_read.slices([(DONE, long)])
    assert all(len(p.lines) == 100 for p in pieces)  # SLICE_LINES each
    assert (len(pieces), dropped) == (12, 2)  # 12 x 100 = 1,200: the cap holds
    huge = impact(
        symbol("big", 1, lines=100), *(symbol(f"g{i}", i + 1, 100) for i in range(12))
    )
    pieces, _ = explore_read.slices([(DONE, huge)])
    assert sum(len(p.lines) for p in pieces) <= explore_read.MAX_LINES
    assert pieces[0].ref.endswith("#big")  # the lowest ranks go first


NOTED: list[JsonValue] = [
    {"ref": f"{REPO}:app/rates.py#net", "changes": "likely", "why": "x", "lines": [1]}
]


HASH = logiq.explorer_instruction().prompt_hash


def read_by(version: str = logiq.VERSION, prompt_hash: str = HASH) -> AgentRunRow:
    """The Explorer's run that wrote a reading."""
    return run(ended=True, outcome="ok").model_copy(
        update={"version": version, "prompt_hash": prompt_hash}
    )


def test_a_reading_is_reused_at_the_same_commits_unless_reopened() -> None:
    noted, ours = NOTED, read_by()
    old, current = row(1, notes=noted, agent_run_id=ours.id), row(2)

    def reusable(prior: list[ExplorationRow], events: list[EventRow]) -> object:
        return explore_read.reusable(current, prior, events, [ours], HASH)

    assert reusable([current, old], []) is not None
    moved = row(
        1,
        notes=noted,
        agent_run_id=ours.id,
        systems=[DONE.model_copy(update={"commit": "b" * 40}).model_dump(mode="json")],
    )
    assert reusable([current, moved], []) is None
    reopen = event(9, "status_changed", "person:x", to_status="reopened")
    late = reopen.model_copy(update={"at": old.started_at + timedelta(seconds=1)})
    assert reusable([current, old], [late]) is None
    # LOGIQ 0.12.0: an answer since the reading puts it on the card, so it's read again
    answered = old.started_at + timedelta(seconds=1)
    since = explore_read.reusable(current, [current, old], [], [ours], HASH, answered)
    assert since is None
    before = old.started_at - timedelta(seconds=1)
    kept = explore_read.reusable(current, [current, old], [], [ours], HASH, before)
    assert kept is not None


def test_a_reading_by_another_explorer_is_read_again() -> None:
    """LOGIQ's version and the Explorer prompt's hash are in the reuse key, so a CR
    explored before a new Explorer (0.9.0's premise check) is read again."""
    older, other = read_by(version="0.8.0"), read_by(prompt_hash="f" * 16)
    current = row(3)
    for by in (older, other):
        stored = row(1, notes=NOTED, agent_run_id=by.id)
        assert explore_read.reusable(current, [current, stored], [], [by], HASH) is None
    ours = read_by()
    original = row(1, notes=NOTED, agent_run_id=ours.id)
    reused = row(2, notes=NOTED)  # a reused reading records no run: found further on
    found = explore_read.reusable(
        current, [current, reused, original], [], [ours], HASH
    )
    assert found is not None


@pytest.mark.parametrize(
    ("changes", "state", "error"),
    [
        ({"status": "unchanged", "sha": "a"}, "done", None),
        ({"status": "running"}, "running", None),
        (
            {"status": "failed", "error": "git fetch failed (128)"},
            "failed",
            "git fetch failed (128)",
        ),
        ({"status": None}, "failed", "the repo hasn't been synced"),
        (
            {"enabled": False, "status": "ok", "sha": "a"},
            "blocked_on_access",
            "the connection is switched off",
        ),
        (
            {"health": "needs_reconnect"},
            "blocked_on_access",
            "the connection needs a reconnect",
        ),
    ],
)
def test_each_repo_state(
    changes: dict[str, object], state: str, error: str | None
) -> None:
    values: dict[str, object] = {
        "connection_id": CONN,
        "plugin_id": "toy",
        "enabled": True,
        "health": "ok",
        "ref": REPO,
        "status": "ok",
        "sha": None,
        "error": None,
        "finished_at": None,
    }
    found = explore_map.repo_state(RepoSync.model_validate(values | changes))
    assert (found.state, found.error) == (state, error)
    assert (found.commit is not None) == (state == "done")


def test_the_code_factors_count_only_the_impact_set() -> None:
    snap = row()
    outside = facts("app/other.py", churn_365d=99)
    code = snapshot.code_evidence(snap, [facts(), outside])
    assert code.model_dump() == {
        "systems": 1,
        "churn_365d": 14,
        "call_sites": 7,
        "test_gap": 100,
        "defect_history": 3,
        "coordination": 1,
    }
    blank = facts(
        churn_365d=None,
        fix_commits_365d=None,
        owner_teams=None,
        test_files=None,
        symbols=[],
    )
    assert snapshot.code_evidence(snap, [blank]).model_dump() == {
        "systems": 1,
        "churn_365d": None,
        "call_sites": None,
        "test_gap": None,
        "defect_history": None,
        "coordination": None,
    }
    assert snapshot.code_evidence(None, [facts()]).systems is None
    assert (
        snapshot.failed_reads(
            row(systems=[{**DONE.model_dump(mode="json"), "state": "failed"}])
        )
        == 1
    )


def test_owners_and_unknown_authors() -> None:
    kenji = uuid.uuid4()
    people = [
        AuthorFact(
            author_id=1,
            display_name="Kenji",
            status="member",
            person_id=kenji,
            commits=4,
        ),
        AuthorFact(
            author_id=2,
            display_name="Vendor",
            status="external_accountable",
            person_id=None,
            commits=2,
        ),
        AuthorFact(
            author_id=3, display_name="Who", status="unknown", person_id=None, commits=1
        ),
    ]
    held = [facts(authors=people, owner_teams=["kenji", "@acme/payroll"])]
    owners = snapshot.code_owners(row(), held, {kenji: "kenji"})
    assert [(o.kind, o.name) for o in owners] == [
        ("member", "Kenji"),
        ("external_accountable", "Vendor"),
        ("team", "@acme/payroll"),
    ]
    unknown = snapshot.unknown_authors(row(), held)
    assert [(a.author_id, paths) for a, paths in unknown] == [
        (3, [(REPO, "app/rates.py")])
    ]
    found = authors.drafts(bundle(explorations=[row()], facts=held))
    assert [d.key for d in found] == ["code.author_membership.3"]
    assert found[0].blocking is False
    ids = [o["id"] for o in found[0].options if isinstance(o, dict)]
    assert ids[-2:] == ["external_accountable", "external_not_accountable"]
    with pytest.raises(ValueError, match="isn't an author-membership option"):
        authors.status_of("other")


def test_the_impact_tabs_states() -> None:
    assert impact_view.impact(bundle()).state == "not_started"
    running = row(ended_at=None, outcome=None, impact=None)
    assert (impact_view.reading(running), snapshot.unavailable([running])) == (
        "not_run",
        "exploring",
    )
    assert impact_view.reading(row(ended_at=None, outcome=None)) == "running"
    assert (
        impact_view.reading(row(outcome="error", error_kind="explorer:TimeoutError"))
        == "failed"
    )
    assert impact_view.reading(row(agent_run_id=uuid.uuid4())) == "unreadable"
    assert snapshot.unavailable([row(systems=[], impact=[])]) == "no_code_connection"
    moved = facts(commit="b" * 40)
    assert impact_view.impact(bundle(explorations=[row()], facts=[moved])).stale
    review = CR.model_copy(update={"status": "in_business_review"})
    stale = bundle(cr=review, explorations=[row()], facts=[moved])
    assert impact_view.can_explore_again(stale)
    # test_link_snapshot imports this module, so its helper is read here
    from core.cr.tests.test_link_snapshot import stored  # noqa: PLC0415

    linked = row(link=stored())
    assert not impact_view.can_explore_again(
        bundle(cr=review, explorations=[linked], facts=[facts()])
    )
    # read before the Linker (or its call failed): no link, so explore again (CR-1060)
    assert impact_view.can_explore_again(
        bundle(cr=review, explorations=[row()], facts=[facts()])
    )
    # outside the stage's statuses (a CR waiting for answers), Retry doesn't explore
    waiting = CR.model_copy(update={"status": "awaiting_answers"})
    assert not impact_view.can_explore_again(
        bundle(cr=waiting, explorations=[row()], facts=[moved])
    )


def test_the_header_names_the_stage() -> None:
    assert views.run_of(bundle()).stage == "understand"
    failed = row(outcome="error", error_kind="TimeoutError")
    out = views.run_of(bundle(explorations=[failed]))
    assert (out.stage, out.state, out.error_kind) == (
        "explore",
        "failed",
        "TimeoutError",
    )
    retried = run(False, None).model_copy(
        update={"started_at": failed.started_at + timedelta(minutes=5)}
    )
    assert (
        views.run_of(bundle(explorations=[failed], run=retried)).stage == "understand"
    )


def test_the_job_outlasts_a_full_wait_the_link_and_the_explorers_read() -> None:
    """A sync that takes the whole wait still leaves the Linker (ADR 0016 §4), the read
    and each one's retry their time."""
    read = 2 * llm.worst_case_s(logiq.EXPLORER.model)
    link = 2 * llm.worst_case_s("fast")
    assert link == explore_link.LINKER_S
    fetch = explore_map.WAIT_S + index_store.FETCH_S  # ADR 0018: then the fetches
    assert fetch == explore_map.READY_S
    assert fetch + link + read + explore.MARGIN_S == explore.TIMEOUT_S
