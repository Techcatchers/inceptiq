"""ADR 0012 §8.3 and ADR 0014 §4 against Postgres: a contract that involved no
department and tagged no one is approved by the requester alone, at any risk level, so
Approve goes straight to the close (``approved_for_dev``, the version signed,
conformance frozen, ``approved_alone`` stored); a rule the requester stated involves its
department, which approves it and signs before the close."""

import uuid

import pytest

from core.api.tests.conftest import Api
from core.api.tests.test_approval_flow import _approve, _sim  # pyright: ignore[reportPrivateUsage]
from core.api.tests.test_crs import sign_in, start
from core.api.tests.test_simulation_api import _cr  # pyright: ignore[reportPrivateUsage]
from core.cr import answers, contract_sign, loop
from core.cr.contract_schemas import SignIn
from core.cr.schemas import AnswerIn
from core.cr.tests.simulation_factory import FINGERPRINT
from core.db.cr_rows import NewQuestion
from core.db.repos import contracts, crs, profile, questions
from core.db.testing import Sessions, department_named, grant

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def test_no_signer_goes_straight_to_the_close(api: Api, db: Sessions) -> None:
    http, project = await start(api, db)
    org_id, cr_id = await _cr(db, project)
    sofia = await sign_in(http, "sofia")
    sim = await _sim(db, org_id, cr_id, guessed=[])
    assert (await _approve(http, cr_id, sofia, sim, FINGERPRINT))[0] == 200
    async with db() as session:
        cr = await crs.get_cr(session, cr_id)
        live = await contracts.current(session, cr_id)
        events = await crs.list_events(session, cr_id)
    assert cr is not None
    assert live is not None
    assert (cr.status, live.status) == ("approved_for_dev", "signed")
    assert (live.approved_alone, live.signer_departments, live.signer_people) == (
        True,
        [],
        [],
    )
    assert live.approved_alone_level == "Very Low"  # frozen: the reason reads it
    assert live.conformance_at is not None
    moves = [(e.to_status, e.reason) for e in events if e.type == "status_changed"]
    assert moves == [
        ("awaiting_approvals", None),
        (
            "approved_for_dev",
            "Approved by the requester alone at Very Low risk: no department was"
            " involved",
        ),
    ]
    assert [e.type for e in events].count("conformance_run") == 1
    shown = (await http.get(f"/api/crs/{cr_id}/contract", headers=sofia)).json()
    assert (shown["approved_alone"], shown["signers"], shown["waiting_on"]) == (
        True,
        [],
        [],
    )
    assert shown["unmatched_floors"] == []  # no floor fired at Very Low


async def test_a_stated_rule_holds_the_contract_until_its_department_approves(
    api: Api, db: Sessions
) -> None:
    """The requester's stated answer waits on Sales Ops: Approve builds no contract
    until Sales Ops has approved it (everyone approves first)."""
    http, project = await start(api, db)
    org_id, cr_id = await _cr(db, project)
    sofia_headers = await sign_in(http, "sofia")
    async with db() as session:
        sam = await profile.ensure_person(
            session, login="sam", app_role="editor", seen=True
        )
        assert sam is not None
        await grant(session, org_id, uuid.UUID(project), "sam", ["Sales Ops"])
        question = await questions.add_question(
            session,
            org_id,
            cr_id,
            NewQuestion(
                seq=1,
                key="rules.region",
                scope={},
                text="Which region books the deal?",
                detector="vague",
                why="It changes who is paid.",
                blocking=False,
                options=[{"id": "billing", "text": "The billing region"}],
                department_id=await department_named(session, org_id, "Sales Ops"),
                routed_to=[sam.id],
                routing_reason="Sales Ops decides",
                status="asked",
            ),
        )
        await session.commit()
    answer = f"/api/questions/{question.id}/answers"
    stated = await http.post(
        answer, json={"option_id": "billing"}, headers=sofia_headers
    )
    assert (stated.status_code, stated.json()["status"]) == (200, "stated")
    fp = (await http.get(f"/api/crs/{cr_id}", headers=sofia_headers)).json()[
        "fingerprint"
    ]
    sim = await _sim(db, org_id, cr_id, fp, guessed=[])
    # No contract while a stated rule waits on its department.
    assert await _approve(http, cr_id, sofia_headers, sim, fp) == (
        409,
        "Sales Ops hasn't approved D1 yet: the contract is built once every rule you"
        " stated is approved",
    )
    async with db() as session:
        assert await contracts.current(session, cr_id) is None
    async with db() as session:  # Sales Ops approves the stated rule
        await answers.answer(session, sam, question.id, AnswerIn(option_id="billing"))
        await session.commit()
    after = (await http.get(f"/api/crs/{cr_id}", headers=sofia_headers)).json()
    assert after["unapproved"] == []
    fp = after["fingerprint"]
    sim = await _sim(db, org_id, cr_id, fp, guessed=[])
    assert (await _approve(http, cr_id, sofia_headers, sim, fp))[0] == 200
    async with db() as session:
        cr = await crs.get_cr(session, cr_id)
        live = await contracts.current(session, cr_id)
    assert cr is not None
    assert live is not None
    sales = await _sales(db, org_id)
    assert (cr.status, live.signer_departments, live.approved_alone, live.status) == (
        "awaiting_approvals",
        [sales],  # the department that approved the stated rule signs
        False,
        "in_sign_off",
    )
    async with db() as session:  # Sales Ops signs: the last signer
        locked = await crs.get_cr(session, cr_id, for_update=True)
        assert locked is not None
        await contract_sign.sign(
            session,
            locked,
            sam.id,
            SignIn(
                version=live.version, fingerprint=live.fingerprint, departments=[sales]
            ),
        )
        await loop.close_signing(session, locked)
        await session.commit()
        cr = await crs.get_cr(session, cr_id)
        live = await contracts.current(session, cr_id)
    assert cr is not None
    assert live is not None
    assert (cr.status, live.status) == ("approved_for_dev", "signed")


async def _sales(db: Sessions, org_id: uuid.UUID) -> uuid.UUID:
    async with db() as session:
        found = await department_named(session, org_id, "Sales Ops")
    assert found is not None
    return found
