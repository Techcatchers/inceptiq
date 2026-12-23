"""A request that changes nothing yet (PROTOLAB 0.7.1, CR-1065: "Only analyze what
would be impacted; don't change anything yet"): the frame cites where it says so, and
code holds every run to no draft and no change needed."""

from core.agents.protolab import no_change
from core.agents.protolab.accept import frame_problems
from core.agents.protolab.figures import Sources
from core.agents.protolab.params import FromDecision, FromRequest
from core.agents.protolab.schemas import Draft, Frame
from core.agents.protolab.tests.world import INPUTS, REQUEST, frame, frame_dict, logic

ONLY = "Only analyze what would be impacted; don't change anything yet."
SOURCES = Sources(request=REQUEST, decisions={"D1": ONLY})


def test_no_change_cites_a_decision_that_was_sent_or_the_requests_words() -> None:
    on_d1 = frame(no_change=FromDecision(decision="D1"))
    assert no_change.problems(on_d1, SOURCES) == []
    assert no_change.problems(
        frame(no_change=FromDecision(decision="D9")), SOURCES
    ) == [
        "no_change cites decision D9, which wasn't sent: cite the decision that says"
        " to change nothing, or quote the request"
    ]
    quoted = frame(no_change=FromRequest(request=REQUEST[:20]))
    assert no_change.problems(quoted, SOURCES) == []
    made_up = frame(no_change=FromRequest(request="change nothing"))
    assert no_change.problems(made_up, SOURCES) == [
        "no_change's request quote isn't the request's words: quote them"
    ]
    assert (
        no_change.problems(frame(), SOURCES) == []
    )  # a request that asks for a change


def test_the_frame_check_refuses_a_citation_that_wasnt_sent() -> None:
    bad = frame(no_change=FromDecision(decision="D9"))
    assert any("no_change cites decision D9" in p for p in frame_problems(bad, INPUTS))


def test_every_run_on_a_what_if_has_no_draft_and_no_change_needed() -> None:
    drafted = logic(draft=Draft(kind="planning_formula", target_ref="r", text="100"))
    assert drafted.draft is not None
    assert drafted.change.needed
    what_if = no_change.applied(drafted, frame(no_change=FromDecision(decision="D1")))
    assert (what_if.draft, what_if.change.needed) == (None, False)
    assert what_if.to_be == drafted.to_be  # the to-be still shows the what-if
    assert no_change.applied(drafted, frame()) is drafted  # a change: untouched


def test_a_frame_without_no_change_dumps_as_before() -> None:
    plain = Frame.model_validate(frame_dict())
    assert plain.no_change is None
    assert "no_change" not in plain.model_dump()
