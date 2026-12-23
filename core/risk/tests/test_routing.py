"""Routing (PRD 03 §1, ADR 0004 §5, ADR 0010 §1, ADR 0014 §2 and §3): the area is the
longest pattern (the fixed questions'), else two segments; the requester first, a
department's sign-off people only when the CR auto-routes it; nobody signing off asks
nobody else; don't ask twice; at most 5 per person, most money first."""

import uuid
from datetime import UTC, datetime, timedelta

from hypothesis import given
from hypothesis import strategies as st

from core.risk.routing import (
    AREAS,
    FLOOR_AREAS,
    Dept,
    Holder,
    Known,
    Pending,
    again,
    area_of,
    describe,
    overlaps,
    plan,
    reuse,
    signers,
    this_round,
)

NOW = datetime(2026, 11, 13, 10, 0, tzinfo=UTC)
OWNER, LENA, TOMAS, KAI = uuid.uuid4(), uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
FINANCE = Dept(id=uuid.uuid4(), name="Finance")
SALES = Dept(id=uuid.uuid4(), name="Sales Ops")
PEOPLE = [
    Holder(
        id=LENA, departments=frozenset({FINANCE.id}), signs_off=frozenset({FINANCE.id})
    ),
    Holder(
        id=TOMAS, departments=frozenset({FINANCE.id}), signs_off=frozenset({FINANCE.id})
    ),
    Holder(id=KAI, departments=frozenset({FINANCE.id, SALES.id})),
]
D_0142 = Known(
    id="D-0142",
    key="finance.credits.reduce_basis",
    scope={},
    status="confirmed",
    valid_until=None,
)


def test_the_area_is_the_longest_pattern_else_two_segments() -> None:
    """Only the fixed questions have a pattern: no business domain is built in, so an
    old seeded key falls to its first two segments and the Matcher picks for it."""
    assert set(AREAS) == {"code.author_membership.*"}
    assert area_of("code.author_membership.a-17") == "code.author_membership"
    assert area_of("code.author_memberships.x") == "code.author_memberships"
    assert area_of("comp.policy.by") == "comp.policy"
    assert area_of("finance.credits.on_account") == "finance.credits"
    assert area_of("comp") == "comp"
    assert area_of("rules.credits_basis") == "rules.credits_basis"
    assert describe("code.author_membership") == AREAS["code.author_membership.*"]
    assert describe("comp.policy") == "comp policy"
    assert describe("risk.employee_pay") == FLOOR_AREAS["risk.employee_pay"]
    assert describe("rules.credits_basis") == "rules credits basis"


def test_the_floor_lines_name_no_business_domain() -> None:
    lines = " ".join(FLOOR_AREAS.values()).lower()
    assert not {"commission", "deal", "quota", "payout"} & set(lines.split())


def test_an_auto_routed_department_goes_to_its_sign_off_people_or_nobody() -> None:
    """A department means its sign-off people: Kai is in Finance but doesn't sign off."""
    held = plan("comp.policy.by", True, PEOPLE, OWNER, FINANCE, {FINANCE.id})
    assert (held.department, held.routed_to, held.nobody, held.proposal) == (
        FINANCE,
        (LENA, TOMAS),
        False,
        False,
    )
    nobody = plan("crm.deal.amount", True, PEOPLE, OWNER, SALES, {SALES.id})
    assert (nobody.routed_to, nobody.nobody) == ((), True)
    assert "nobody signs off for it" in nobody.reason
    assert signers(FINANCE.id, PEOPLE, LENA) == (TOMAS,)


def test_by_default_a_rule_question_is_proposed_to_the_requester() -> None:
    proposed = plan("comp.policy.by", True, PEOPLE, OWNER, FINANCE, ())
    assert (proposed.department, proposed.routed_to, proposed.proposal) == (
        FINANCE,
        (OWNER,),
        True,
    )
    other = plan("crm.deal.amount", True, PEOPLE, OWNER, SALES, {FINANCE.id})
    assert (other.routed_to, other.proposal) == ((OWNER,), True)


def test_the_premise_and_unmatched_areas_are_the_requesters_even_auto_routed() -> None:
    """A question that doesn't need authority (the premise) is the requester's whatever
    the Matcher picked; one whose area has no pick is too."""
    premise = plan("request.premise", False, PEOPLE, OWNER, FINANCE, {FINANCE.id})
    assert (premise.department, premise.routed_to, premise.proposal) == (
        None,
        (OWNER,),
        False,
    )
    assert premise.reason == "request.premise is the requester's"
    unmatched = plan("legal.notice", True, PEOPLE, OWNER, None, {FINANCE.id})
    assert unmatched.routed_to == (OWNER,)
    assert unmatched.reason == "no department for legal.notice"


def test_a_requester_signing_off_decides_alone() -> None:
    owner = Holder(id=OWNER, signs_off=frozenset({FINANCE.id}))
    for selected in ((), {FINANCE.id}):
        mine = plan("comp.policy.by", True, [*PEOPLE, owner], OWNER, FINANCE, selected)
        assert (mine.department, mine.routed_to, mine.proposal) == (
            FINANCE,
            (OWNER,),
            False,
        )


@given(
    department=st.sampled_from([None, FINANCE, SALES]),
    needs=st.booleans(),
    selected=st.sets(st.sampled_from([FINANCE.id, SALES.id])),
)
def test_only_an_auto_routed_rule_question_skips_the_requester(
    department: Dept | None, needs: bool, selected: set[uuid.UUID]
) -> None:
    routed = plan("comp.x", needs, PEOPLE, OWNER, department, selected)
    if routed.routed_to != (OWNER,):
        assert needs
        assert department is not None
        assert department.id in selected
    assert OWNER not in routed.routed_to or routed.routed_to == (OWNER,)
    assert routed.proposal == (
        needs and department is not None and department.id not in selected
    )


def test_routed_again_by_the_stored_department_never_the_key() -> None:
    tagged = again("comp.scope", FINANCE, [], PEOPLE, OWNER)
    assert (tagged.department, tagged.routed_to) == (FINANCE, (LENA, TOMAS))
    kept = again("comp.policy.by", FINANCE, [KAI], PEOPLE, OWNER)
    assert kept.routed_to == (KAI,)  # an assignment is kept
    proposal = again("comp.policy.by", FINANCE, [OWNER], PEOPLE, OWNER)
    assert (proposal.routed_to, proposal.proposal) == ((OWNER,), True)
    intent = again("comp.policy.by", None, [OWNER], PEOPLE, OWNER)
    assert (intent.routed_to, intent.proposal) == ((OWNER,), False)


def test_d_0142_is_reused_and_an_expired_one_is_asked_again() -> None:
    assert reuse(D_0142.key, {}, [D_0142], NOW) == ("reused", D_0142)
    expired = D_0142.model_copy(update={"valid_until": NOW - timedelta(days=1)})
    assert reuse(D_0142.key, {}, [expired], NOW) == ("asked_again", expired)
    superseded = D_0142.model_copy(update={"status": "superseded"})
    assert reuse(D_0142.key, {}, [superseded], NOW)[0] == "asked_again"
    assert reuse("comp.policy.by", {}, [D_0142], NOW) == ("new", None)
    scoped = D_0142.model_copy(update={"scope": {"region": ["EMEA"]}})
    assert reuse(D_0142.key, {"region": "NA"}, [scoped], NOW) == ("new", None)


def test_a_retired_decision_stops_the_search_and_its_replacement_is_reused() -> None:
    """ADR 0017 §5: an older confirmed decision the retired one replaced is never
    reused; a supersede's newer replacement is met first, and reused."""
    older = D_0142.model_copy(update={"id": "D-0100"})
    retired = D_0142.model_copy(update={"status": "retired"})
    assert reuse(D_0142.key, {}, [retired, older], NOW) == ("asked_again", retired)
    newer = D_0142.model_copy(update={"id": "D-0184"})
    assert reuse(D_0142.key, {}, [newer, retired, older], NOW) == ("reused", newer)
    elsewhere = retired.model_copy(update={"scope": {"region": ["EMEA"]}})
    got = reuse(D_0142.key, {"region": "NA"}, [elsewhere, older], NOW)
    assert got == ("reused", older)  # a retire elsewhere stops nothing here


def test_scopes_overlap_unless_a_shared_dimension_disagrees() -> None:
    assert overlaps({}, {"region": "NA"})
    assert overlaps({"region": ["NA", "EMEA"]}, {"region": "NA", "team": "SMB"})
    assert not overlaps({"region": ["EMEA"]}, {"region": ["NA"]})


def test_at_most_five_per_person_most_money_first() -> None:
    pending = [
        Pending(
            id=f"Q-{n:02d}",
            routed_to=(LENA,),
            money_at_stake_cents=n * 100,
            blocking=n % 2 == 0,
        )
        for n in range(1, 8)
    ]
    assert this_round(pending) == ["Q-07", "Q-06", "Q-05", "Q-04", "Q-03"]
    ties = [
        Pending(id="Q-a", routed_to=(TOMAS,), money_at_stake_cents=0, blocking=False),
        Pending(id="Q-b", routed_to=(TOMAS,), money_at_stake_cents=0, blocking=True),
    ]
    assert this_round(ties) == ["Q-b", "Q-a"]


@given(
    st.lists(
        st.builds(
            Pending,
            id=st.uuids().map(str),
            routed_to=st.lists(st.sampled_from([OWNER, LENA, TOMAS]), max_size=2).map(
                tuple
            ),
            money_at_stake_cents=st.integers(0, 10**9),
            blocking=st.booleans(),
        ),
        max_size=20,
    )
)
def test_nobody_is_asked_more_than_five(pending: list[Pending]) -> None:
    order = this_round(pending)
    asked = set(order)
    money = {q.id: q.money_at_stake_cents for q in pending}
    assert [money[q] for q in order] == sorted((money[q] for q in order), reverse=True)
    for person in (OWNER, LENA, TOMAS):
        sole = [q for q in pending if q.id in asked and q.routed_to == (person,)]
        assert len(sole) <= 5


def test_a_round_counts_what_people_already_have_open() -> None:
    pending = [
        Pending(id=f"Q-{n}", routed_to=(LENA,), money_at_stake_cents=n, blocking=True)
        for n in range(3)
    ]
    assert this_round(pending, asked={LENA: 4}) == ["Q-2"]
    assert this_round(pending, asked={LENA: 5}) == []
