"""Routing with the composer's @mentioned people: a rule question of
a department a mentioned person is in goes straight to them; intent stays the
requester's, a requester signing off still decides alone, and the requester mentioning
themselves changes nothing."""

import uuid

from hypothesis import given
from hypothesis import strategies as st

from core.risk.routing import Dept, Holder, plan

OWNER, LENA, KAI, RAJ = uuid.uuid4(), uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
FINANCE = Dept(id=uuid.uuid4(), name="Finance")
SALES = Dept(id=uuid.uuid4(), name="Sales Ops")
F = frozenset({FINANCE.id})
PEOPLE = [
    Holder(id=OWNER, name="Sofia"),
    Holder(id=LENA, departments=F, signs_off=F, name="Lena"),
    Holder(id=KAI, departments=F, name="Kai"),
    Holder(id=RAJ, departments=frozenset({SALES.id}), name="Raj"),
]


def test_a_mentioned_person_in_the_department_gets_it() -> None:
    got = plan("comp.policy.by", True, PEOPLE, OWNER, FINANCE, (), mentioned={KAI})
    assert (got.department, got.routed_to, got.proposal, got.nobody) == (
        FINANCE,
        (KAI,),
        False,
        False,
    )
    assert got.reason == "comp.policy.by goes to Kai, mentioned in the request"
    # over the department picked too: Kai, not Finance's sign-off people
    picked = plan(
        "comp.policy.by", True, PEOPLE, OWNER, FINANCE, {FINANCE.id}, mentioned={KAI}
    )
    assert picked.routed_to == (KAI,)


def test_two_mentioned_people_in_it_both_get_it() -> None:
    got = plan("comp.x", True, PEOPLE, OWNER, FINANCE, (), mentioned=[KAI, LENA, RAJ])
    assert set(got.routed_to) == {KAI, LENA}
    assert got.reason == "comp.x goes to Lena and Kai, mentioned in the request"


def test_a_mentioned_person_of_another_department_changes_nothing() -> None:
    assert plan("comp.x", True, PEOPLE, OWNER, FINANCE, (), mentioned={RAJ}) == plan(
        "comp.x", True, PEOPLE, OWNER, FINANCE, ()
    )
    routed = plan("comp.x", True, PEOPLE, OWNER, FINANCE, {FINANCE.id}, mentioned={RAJ})
    assert routed.routed_to == (LENA,)  # Finance's sign-off people, as before


def test_intent_stays_the_owners_and_the_owner_mentioned_is_ignored() -> None:
    intent = plan("comp.scope", False, PEOPLE, OWNER, FINANCE, (), mentioned={KAI})
    assert (intent.department, intent.routed_to) == (None, (OWNER,))
    owner_in = [*PEOPLE[1:], Holder(id=OWNER, departments=F, name="Sofia")]
    self_ = plan("comp.x", True, owner_in, OWNER, FINANCE, (), mentioned={OWNER})
    assert (self_.routed_to, self_.proposal) == ((OWNER,), True)  # proposed, as before
    signing = [*PEOPLE[1:], Holder(id=OWNER, departments=F, signs_off=F)]
    alone = plan("comp.x", True, signing, OWNER, FINANCE, (), mentioned={KAI})
    assert (alone.routed_to, alone.proposal) == ((OWNER,), False)  # decides alone


@given(mentioned=st.sets(st.sampled_from([OWNER, LENA, KAI, RAJ])), needs=st.booleans())
def test_only_mentioned_department_members_skip_the_requester(
    mentioned: set[uuid.UUID], needs: bool
) -> None:
    routed = plan("comp.x", needs, PEOPLE, OWNER, FINANCE, (), mentioned=mentioned)
    if routed.routed_to != (OWNER,):
        assert needs
        assert set(routed.routed_to) == mentioned & {LENA, KAI}
