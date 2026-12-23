"""ADR 0016 §3 over the stored snapshot, pure: the impact set leaves out what LOGIQ
ruled out, not linked raises the level a step, the Impact view's areas roll up LOGIQ's
notes per area, what was tried, and how much of a change, counted by code."""

from core.agents.logiq.schemas import FunctionNote
from core.cr import explore_link, impact_areas, impact_view, snapshot
from core.cr.tests.fixture import AT, bundle
from core.cr.tests.test_explore_units import CONN, REPO, facts, impact, row, symbol
from core.db.cr_rows import ExplorationRow
from core.knowledge.impact import CallInTest, Impact, Why, WhyKind

NET, CAP = f"{REPO}:app/rates.py#net", f"{REPO}:app/caps.py#cap"


def note(ref: str, changes: str) -> dict[str, object]:
    return {"ref": ref, "changes": changes, "why": "It nets.", "lines": [2]}


def two() -> Impact:
    """``net`` by the text and the Linker's area 0; ``cap`` by area 1 alone."""
    net = symbol("net", 1).model_copy(
        update={
            "why": [
                Why(kind=WhyKind.TEXT_HIT, terms=["credits"]),
                Why(kind=WhyKind.CONCEPT, area=0),
            ]
        }
    )
    cap = symbol("cap", 2, path="app/caps.py").model_copy(
        update={"why": [Why(kind=WhyKind.CONCEPT, area=1)]}
    )
    found = impact(net, cap)
    files = [
        f.model_copy(update={"why": [Why(kind=WhyKind.CONCEPT, area=1)]})
        if f.path == "app/caps.py"
        else f
        for f in found.files
    ]
    return found.model_copy(update={"files": files})


def stored(state: str = "linked") -> dict[str, object]:
    return snapshot.Link(
        input_hash="h",
        commits={REPO: "a" * 40},
        agent_run_id=None,
        systems=[
            snapshot.LinkedSystem(
                kind="code",
                object=REPO,
                tier="full",
                areas=[
                    snapshot.LinkedArea(
                        n=0,
                        label="Netting credits",
                        refs=["app/rates.py#net"],
                        why="Nets.",
                    ),
                    snapshot.LinkedArea(
                        n=1, label="Capping pay", refs=["app/caps.py#cap"], why="Caps."
                    ),
                    snapshot.LinkedArea(
                        n=2, label="Paying out", refs=["app/pay.py"], why="Pays."
                    ),
                ],
                terms=["credit"],
                terms_dropped=2,
                refs_dropped=0,
            )
        ],
        state=state,  # pyright: ignore[reportArgumentType]
        at=AT,
        query_terms=["pay", "credits"],
    ).model_dump(mode="json")


def with_two(**changes: object) -> ExplorationRow:
    data = {"connection_id": str(CONN), "impact": two().model_dump(mode="json")}
    return row(1, impact=[data], **changes)


def test_the_impact_set_drops_what_logiq_ruled_out() -> None:
    snap = with_two(notes=[note(NET, "unlikely"), note(CAP, "likely")])
    assert snapshot.ruled_out(snap) == {NET}
    found = snapshot.mapped(snap)
    assert snapshot.impact_set(found) == {(REPO, "app/rates.py"), (REPO, "app/caps.py")}
    assert snapshot.impact_set(found, snapshot.ruled_out(snap)) == {
        (REPO, "app/caps.py")
    }
    code = snapshot.code_evidence(snap, [facts(), facts("app/caps.py", churn_365d=2)])
    assert code.churn_365d == 2  # rates.py's 14 no longer counts


def test_not_linked_counts_as_a_failed_read() -> None:
    assert snapshot.failed_reads(with_two()) == 0  # unread functions count as linked
    unlikely = [note(NET, "unlikely"), note(CAP, "unlikely")]
    assert snapshot.failed_reads(with_two(notes=unlikely)) == 1
    empty = {"connection_id": str(CONN), "impact": impact().model_dump(mode="json")}
    assert snapshot.failed_reads(row(impact=[empty])) == 1  # nothing chosen
    assert snapshot.failed_reads(row(impact=[], systems=[])) == 0  # no repo read
    partly = [note(NET, "unlikely"), note(CAP, "unclear")]
    assert snapshot.failed_reads(with_two(notes=partly)) == 0


def test_impact_shows_the_link_and_each_areas_state() -> None:
    snap = with_two(notes=[note(NET, "unlikely"), note(CAP, "likely")], link=stored())
    out = impact_view.impact(bundle(explorations=[snap]))
    assert out.link is not None
    assert (
        out.link.state,
        out.link.repos[0].terms,
        out.link.repos[0].terms_dropped,
    ) == ("linked", ["credit"], 2)
    assert [(a.n, a.label, a.state) for a in out.areas] == [
        (0, "Netting credits", "unlikely"),
        (1, "Capping pay", "likely"),
        (2, "Paying out", "not_read"),  # named, but nothing of it ranked
    ]
    assert [(f.object, f.path) for f in out.areas[1].files] == [(REPO, "app/caps.py")]
    assert out.areas[1].functions == [CAP]
    assert [f.path for f in out.areas[0].files] == ["app/rates.py"]  # its function's
    assert (out.link.at, out.link.query_terms) == (AT, ["pay", "credits"])
    assert snapshot.tried_of(snapshot.Link.model_validate(stored())).model_dump() == {
        "query_terms": ["pay", "credits"],
        "terms": ["credit"],
        "areas": ["Netting credits", "Capping pay", "Paying out"],
    }
    rates = next(f for f in out.files if f.path == "app/rates.py")
    assert not rates.in_impact_set  # ruled out
    whys = [(w.kind, w.area) for w in rates.symbols[0].why]
    assert whys == [("text_hit", None), ("concept", 0)]


def test_an_older_snapshot_has_no_link_and_no_areas() -> None:
    out = impact_view.impact(bundle(explorations=[with_two()]))
    assert (out.link, out.areas) == (None, [])
    assert snapshot.link(with_two()) is None


def test_a_rerun_shows_its_own_link_never_the_last_runs() -> None:
    """Explore again: the last run's link, areas and size stay off while the new run
    syncs, so the tab says syncing, not reading (the review, 20 Nov)."""
    done = with_two(notes=[note(NET, "likely")], link=stored())
    running = row(2, ended_at=None, outcome=None, impact=None)
    out = impact_view.impact(bundle(explorations=[running, done]))
    assert (out.state, out.link, out.areas, out.size) == ("exploring", None, [], None)
    linked = running.model_copy(update={"link": stored()})
    out = impact_view.impact(bundle(explorations=[linked, done]))
    assert out.link is not None
    assert {a.state for a in out.areas} == {"not_read"}  # no note of its own yet


def test_no_size_until_logiq_has_read_nor_when_nothing_linked() -> None:
    """The counts never shrink in view; while LOGIQ reads, its areas are not read yet
    (``ImpactOut.reading`` says it is running)."""
    open_run = with_two(link=stored(), ended_at=None, outcome=None)
    out = impact_view.impact(bundle(explorations=[open_run]))
    assert {a.state for a in out.areas} == {"not_read"}
    assert (out.reading, out.size) == ("running", None)
    unlinked = with_two(link=stored("not_linked"), notes=[note(NET, "unlikely")])
    assert impact_view.impact(bundle(explorations=[unlinked])).size is None
    read = with_two(link=stored(), notes=[note(NET, "likely")])
    assert impact_view.impact(bundle(explorations=[read])).size is not None


def test_the_size_counts_the_impact_set() -> None:
    """A caller from outside the set is a call site; a call inside it isn't. A
    function LOGIQ didn't read stays in, counted as unread; one it ruled out leaves."""
    caller = symbol("pay", 3, path="app/pay.py").model_copy(
        update={
            "rank": None,
            "source": None,
            "why": [Why(kind=WhyKind.CALLED_BY, via=CAP)],
        }
    )
    inside = symbol("net", 1).model_copy(
        update={"rank": None, "why": [Why(kind=WhyKind.CALLED_BY, via=CAP)]}
    )
    found = two().model_copy(update={"touches": [caller, inside]})
    data = {"connection_id": str(CONN), "impact": found.model_dump(mode="json")}
    held = [facts(), facts("app/caps.py", test_files=["t.py"]), facts("app/pay.py")]

    snap = row(1, impact=[data], notes=[note(CAP, "likely")])
    size = impact_view.impact(bundle(explorations=[snap], facts=held)).size
    assert size is not None
    assert (size.files, size.functions, size.functions_unread) == (2, 2, 1)
    assert (size.call_sites, size.call_site_files) == (1, ["app/pay.py"])
    assert (size.untested_files, size.untested_paths) == (1, ["app/rates.py"])
    assert [(o.name, o.person_id) for o in size.owners_known] == [
        ("@acme/payroll", None)
    ]
    assert (size.owners, size.owners_unknown, size.call_sites_in_tests) == (1, 0, 0)
    assert size.commits == {REPO: "aaaaaaa"}

    ruled = row(1, impact=[data], notes=[note(CAP, "likely"), note(NET, "unlikely")])
    size = impact_view.impact(bundle(explorations=[ruled], facts=held)).size
    assert size is not None
    assert (size.files, size.functions, size.functions_unread) == (1, 1, 0)
    assert size.call_sites == 2  # net is outside the set now
    assert size.call_site_files == ["app/pay.py", "app/rates.py"]
    assert size.untested_files == 0  # caps.py has its test


def test_an_area_rolls_up_likely_then_unclear_then_unlikely() -> None:
    read = {
        r: FunctionNote.model_validate(note(r, c))
        for r, c in (("a", "unlikely"), ("b", "unclear"), ("c", "likely"))
    }
    assert impact_areas.rolled_up(["a", "b", "c"], read) == "likely"
    assert impact_areas.rolled_up(["a", "b"], read) == "unclear"
    assert impact_areas.rolled_up(["a"], read) == "unlikely"
    assert impact_areas.rolled_up(["x"], read) == "not_read"
    assert impact_areas.rolled_up([], read) == "not_read"


def test_a_test_calling_into_the_set_is_a_call_site_in_tests() -> None:
    calls = [
        CallInTest(
            ref=f"{REPO}:tests/test_caps.py#test_cap",
            path="tests/test_caps.py",
            via=CAP,
        ),
        CallInTest(
            ref=f"{REPO}:tests/test_net.py#test_net", path="tests/test_net.py", via=NET
        ),
    ]
    found = two().model_copy(update={"test_calls": calls})
    data = {"connection_id": str(CONN), "impact": found.model_dump(mode="json")}
    snap = row(1, impact=[data], notes=[note(CAP, "likely"), note(NET, "unlikely")])
    size = impact_view.impact(bundle(explorations=[snap])).size
    assert size is not None
    assert (size.call_sites, size.call_sites_in_tests) == (1, 1)  # net's is out
    assert size.call_site_files == ["tests/test_caps.py"]


def test_a_link_is_reused_only_when_linked() -> None:
    """Two refused replies (``text_only``) are asked again on the next explore."""
    commits = {REPO: "a" * 40}
    linked = with_two(link=stored())
    assert explore_link.reusable([linked], "h", commits) is not None
    assert (
        explore_link.reusable([with_two(link=stored("text_only"))], "h", commits)
        is None
    )
    assert explore_link.reusable([linked], "other", commits) is None


def test_a_link_holds_a_planning_system_beside_a_repo() -> None:
    """ADR 0016 §7 P3's shape; a row stored before it validates unchanged."""
    code = snapshot.Link.model_validate(stored())
    plan = snapshot.LinkedSystem(
        kind="planning",
        object="m-1",
        label="IQ Comp Plan",
        version="v7",
        tier="names",
        areas=[
            snapshot.LinkedArea(
                n=0,
                label="Netting credits",
                refs=["IQ Comp Plan / Net"],
                why="Nets.",
                resolved=["m-1:item/7"],
            )
        ],
        terms=["net"],
        terms_dropped=0,
        refs_dropped=0,
    )
    both = code.model_copy(update={"systems": [*code.systems, plan]})
    got = snapshot.Link.model_validate(both.model_dump(mode="json"))
    assert [s.kind for s in got.systems] == ["code", "planning"]
    assert [s.object for s in got.code] == [REPO]
    assert got.systems[1].areas[0].resolved == ["m-1:item/7"]
    assert (code.systems[0].label, code.systems[0].areas[0].resolved) == (None, [])
