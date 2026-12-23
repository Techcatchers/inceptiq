"""Follow-up notices (ADR 0015 §13) without a database: who gets ``follow_up_started``
and ``contract_replaced`` on CR-1042, every exclusion in the design's States table, and
the counts from the follow-up's ``contract.inherits``.

The story: Sofia raised CR-1042; Lena signed v1 for Finance, Aisha for Sales Ops, and
Kenji signed as a tagged person. Mei raises CR-1061, which Finance signs."""

import uuid
from datetime import timedelta

from pydantic import JsonValue

from core.cr import notices, views
from core.cr.bundle import Bundle, as_person
from core.cr.contract_schemas import Behaviour, Outcome
from core.cr.coverage import Baseline, InheritedCase, LeftOut
from core.cr.notice_schemas import ContractReplacedCard, FollowUpStartedCard
from core.cr.tests.fixture import (
    AISHA,
    CR,
    DEPTS,
    KENJI,
    LENA,
    PEOPLE,
    SOFIA,
    bundle,
    event,
    person,
)
from core.cr.tests.simulation_factory import AT, closed_of, signed_event
from core.cr.tests.test_stage import contract
from core.db.cr_rows import ContractRow, CrRow, EventRow, NewEvent
from core.db.rows import Member

FINANCE, SALES = DEPTS["Finance"].id, DEPTS["Sales Ops"].id
MEI = person("mei", "Engineering")
VAL = person("val", "Sales Ops").model_copy(update={"app_role": "viewer"})
ADA = person("ada").model_copy(update={"app_role": "admin"})
ERP, PLAN = "code:erp", "plan:comp"
EVERYONE: dict[uuid.UUID, Member] = {**PEOPLE, MEI.id: MEI, VAL.id: VAL, ADA.id: ADA}


def _system(sid: str) -> dict[str, JsonValue]:
    return {"id": sid, "label": sid.split(":")[1], "roles": ["change_target"]}


def _case(n: int, result: str = "same") -> InheritedCase:
    return InheritedCase(
        id=f"I-0{n}",
        signed_id=f"S{n}",
        title=f"Scenario {n}",
        expected={"commission_cents": 100},
        result=result,  # pyright: ignore[reportArgumentType]
    )


def _entry(
    system: str, cases: list[InheritedCase], left: list[LeftOut] | None = None
) -> Baseline:
    return Baseline(
        cr="CR-1042",
        version=1,
        system=system,
        label=system.split(":")[1],
        refs=[],
        closed_at=AT,
        scenarios=cases,
        left_out=left or [],
    )


PARENT = contract(
    "signed",
    systems=[_system(ERP), _system(PLAN)],
    signer_departments=[FINANCE, SALES],
    signer_people=[KENJI.id],
).model_copy(update={"signed_at": AT})
SAME = [_entry(ERP, [_case(1), _case(2)])]


def _follow_up(
    inherits: list[Baseline] = SAME,
    departments: list[uuid.UUID] | None = None,
    people: list[uuid.UUID] | None = None,
) -> ContractRow:
    behaviour = Behaviour(
        statement="Pay 10% over $500,000.",
        outcomes=[
            Outcome(scenario=s, outputs={"commission_cents": 1})
            for s in ("S1", "S2", "S3", "I-01", "I-02")
        ],
    )
    return contract(
        "signed",
        inherits=[b.model_dump(mode="json") for b in inherits],
        signer_departments=[FINANCE] if departments is None else departments,
        signer_people=people or [],
        behaviour=behaviour.model_dump(mode="json"),
    ).model_copy(update={"cr_id": "CR-1061", "signed_at": AT + timedelta(days=3)})


def _signed(eid: int, new: NewEvent) -> EventRow:
    return EventRow(**new.model_dump(), id=eid, cr_id="CR-1042", at=AT)


SIGNATURES = [
    _signed(10, signed_event(LENA.id, [FINANCE])),
    _signed(11, signed_event(AISHA.id, [SALES])),
    _signed(12, signed_event(KENJI.id, as_person=True)),
]
FOLLOWED = event(50, "followed_up", as_person(MEI.id), data={"cr": "CR-1061"})
REPLACED = event(
    60,
    "contract_replaced",
    "agent:PACTIQ@0.1.0",
    data={
        "version": 1,
        "by": {"cr": "CR-1061", "version": 1},
        "systems": [ERP],
        "changed": False,
    },
)


def _child(status: str = "in_business_review", **changes: object) -> CrRow:
    return CR.model_copy(
        update={
            "id": "CR-1061",
            "title": "Pay 10% instead of 8% on deals over $500,000",
            "owner_id": MEI.id,
            "status": status,
            "follows_id": "CR-1042",
            "follows_version": 1,
            **changes,
        }
    )


def _world(
    child: CrRow | None = None,
    follow_up: ContractRow | None = None,
    signatures: list[EventRow] = SIGNATURES,
    people: dict[uuid.UUID, Member] = EVERYONE,
    parent: ContractRow = PARENT,
    closed: bool = True,
) -> tuple[Bundle, notices.Related]:
    child = child or _child("approved_for_dev")
    follow_up = follow_up or _follow_up()
    events = [*signatures, FOLLOWED, *([REPLACED] if closed else [])]
    found = bundle(
        cr=CR.model_copy(update={"status": "approved_for_dev"}),
        events=events,
        people=people,
        questions=[],
        answers={},
        decisions={},
        examples=[],
        contract=parent,
        closed=[closed_of(parent), closed_of(follow_up, follows="CR-1042")],
    )
    related = notices.Related(
        crs={"CR-1061": child},
        versions={("CR-1042", 1): parent, ("CR-1061", 1): follow_up},
        titles={("CR-1042", 1): {"S3": "Credit posted on the payout date"}},
    )
    return found, related


def _mine(world: tuple[Bundle, notices.Related], who: Member) -> list[str]:
    return [c.kind for c in notices.cards(*world, who.id)]


def _replaced(
    world: tuple[Bundle, notices.Related], who: Member
) -> ContractReplacedCard:
    [card] = notices.cards(*world, who.id)
    assert isinstance(card, ContractReplacedCard)
    return card


def test_a_follow_up_by_someone_else_tells_the_parents_owner() -> None:
    world = _world(_child(), closed=False)
    [card] = notices.cards(*world, SOFIA.id)
    assert isinstance(card, FollowUpStartedCard)
    assert (card.id, card.at, card.version) == (50, FOLLOWED.at, 1)
    assert card.follow_up.cr == "CR-1061"
    assert card.follow_up.requester.display_name == "Mei"
    assert (card.follow_up.archived, card.follow_up.archived_by) == (False, None)
    for other in (LENA, AISHA, KENJI, MEI, VAL, ADA):  # the owner's alone
        assert _mine(world, other) == []


def test_a_follow_up_the_owner_raised_tells_nobody() -> None:
    world = _world(_child(owner_id=SOFIA.id), closed=False)
    assert _mine(world, SOFIA) == []


def test_archived_keeps_the_started_notice_paused() -> None:
    later = AT + timedelta(days=1)
    held = _child(archived_at=later, archived_by=MEI.id)
    [card] = notices.cards(*_world(held, closed=False), SOFIA.id)
    assert isinstance(card, FollowUpStartedCard)
    assert card.follow_up.archived is True
    assert {d.name for d in card.signers} == {"Finance", "Sales Ops"}  # signed v2
    assert card.follow_up.archived_by is not None
    assert (card.follow_up.archived_by.id, card.follow_up.archived_at) == (
        MEI.id,
        later,
    )


def test_withdrawn_rejected_or_superseded_removes_it() -> None:
    for status in ("withdrawn", "rejected", "superseded"):
        assert _mine(_world(_child(status), closed=False), SOFIA) == [], status
    assert _mine(_world(_child("on_hold"), closed=False), SOFIA) == [
        "follow_up_started"
    ]  # cancelled is still open, as lineage.refusal reads it


def test_at_the_close_started_gives_way_to_replaced() -> None:
    assert _mine(_world(), SOFIA) == ["contract_replaced"]
    assert _replaced(_world(), SOFIA).yours == "requester"


def test_signers_only_notified_get_it_and_those_brought_in_dont() -> None:
    world = _world()
    aisha = _replaced(world, AISHA)  # Sales Ops isn't in CR-1061's set
    assert aisha.yours == "signer"
    assert aisha.signed_for is not None
    assert aisha.signed_for.name == "Sales Ops"
    kenji = _replaced(world, KENJI)  # tagged, signed as himself
    assert (kenji.yours, kenji.signed_for) == ("signer", None)
    assert _mine(world, LENA) == []  # Finance signs CR-1061: she's brought in
    assert _mine(world, MEI) == []  # the follow-up's requester never does


def test_a_signer_tagged_on_the_follow_up_is_brought_in() -> None:
    world = _world(follow_up=_follow_up(people=[KENJI.id]))
    assert _mine(world, KENJI) == []
    assert _mine(world, AISHA) == ["contract_replaced"]


def test_a_signer_who_left_the_project_gets_none() -> None:
    gone = KENJI.model_copy(update={"departments": [], "signs_off": []})
    world = _world(people={**EVERYONE, KENJI.id: gone})
    assert _mine(world, KENJI) == []


def test_the_follow_ups_requester_never_does_even_having_signed() -> None:
    world = _world(
        signatures=[*SIGNATURES, _signed(13, signed_event(MEI.id, as_person=True))]
    )
    assert _mine(world, MEI) == []


def test_an_approved_alone_parent_tells_only_its_owner() -> None:
    alone = PARENT.model_copy(
        update={"signer_departments": [], "signer_people": [], "approved_alone": True}
    )
    world = _world(parent=alone, signatures=[])
    assert _mine(world, SOFIA) == ["contract_replaced"]
    for other in (LENA, AISHA, KENJI, VAL, ADA):
        assert _mine(world, other) == []


def test_access_roles_never_decide() -> None:
    viewer_signed = [*SIGNATURES[:1], _signed(11, signed_event(VAL.id, [SALES]))]
    world = _world(signatures=viewer_signed)
    assert _replaced(world, VAL).yours == "signer"  # a viewer who signed
    assert _mine(world, ADA) == []  # an admin who didn't


def test_a_requester_who_also_signed_reads_the_signers_words() -> None:
    owner = SOFIA.model_copy(update={"departments": [SALES], "signs_off": [SALES]})
    signed = [_signed(11, signed_event(SOFIA.id, [SALES]))]
    world = _world(signatures=signed, people={**EVERYONE, SOFIA.id: owner})
    card = _replaced(world, SOFIA)
    assert card.yours == "signer"
    assert card.signed_for is not None
    assert card.signed_for.name == "Sales Ops"


def test_the_owner_tagged_on_the_follow_up_gets_none() -> None:
    world = _world(follow_up=_follow_up(people=[SOFIA.id]))
    assert _mine(world, SOFIA) == []


def test_counts_come_from_inherits_in_part() -> None:
    card = _replaced(_world(), AISHA)
    assert (card.whole, card.same, card.changed, card.left_out) == (False, 2, [], [])
    assert [s.system for s in card.systems] == [ERP]
    assert [s.system for s in card.kept] == [PLAN]  # still checked against v1
    assert card.added == 3  # S1, S2 and S3 are CR-1061's own; I-01 and I-02 inherited
    assert (card.by.cr, card.by.version, card.by.closed_at) == (
        "CR-1061",
        1,
        AT + timedelta(days=3),
    )
    assert card.requester.display_name == "Mei"
    assert (card.id, card.version) == (60, 1)


def test_whole_left_out_and_changed_for_the_requester_only() -> None:
    left = [
        LeftOut(signed_id="S3", reason="schema_moved: credit_posted_on"),
        LeftOut(signed_id="S4", reason="outputs_gone"),
    ]
    cases = [_case(1), _case(2, "changed")]
    whole = [_entry(ERP, cases, left), _entry(PLAN, cases, left)]
    world = _world(follow_up=_follow_up(inherits=whole))
    owner = _replaced(world, SOFIA)
    assert (owner.whole, owner.kept, owner.same) == (True, [], 1)
    assert owner.changed == ["S2"]  # counted once across both systems
    assert [(x.signed_id, x.title, x.reason, x.field) for x in owner.left_out] == [
        ("S3", "Credit posted on the payout date", "schema_moved", "credit_posted_on"),
        ("S4", None, "outputs_gone", None),
    ]
    assert _replaced(world, AISHA).changed == []  # decision 4: the requester's only


def test_a_replacing_version_reopened_since_tells_nobody() -> None:
    reopened = _follow_up().model_copy(update={"status": "superseded"})
    assert _mine(_world(follow_up=reopened), SOFIA) == []


def test_notices_lead_for_you_and_never_count() -> None:
    world = _world()
    mine = notices.cards(*world, SOFIA.id)
    out = views.for_you(world[0], SOFIA.id, mine)
    assert out.cards[0].kind == "contract_replaced"
    assert views.cr_out(world[0], SOFIA.id).counts.needs_you == 0
