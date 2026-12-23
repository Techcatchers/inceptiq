"""ADR 0014 §4 against Postgres: a version's signer set is frozen at build, and a tag
during sign-off supersedes it only when it adds a signer, with the reason; one that adds
nobody changes nothing. And the inbox's read-only department rows (§3)."""

import uuid

import pytest

from core.api.tests.conftest import Api
from core.api.tests.test_approval_flow import _sim  # pyright: ignore[reportPrivateUsage]
from core.api.tests.test_crs import sign_in, start
from core.api.tests.test_simulation_api import _cr  # pyright: ignore[reportPrivateUsage]
from core.cr import replies
from core.cr.bundle import load
from core.cr.loop import current_fingerprint
from core.cr.schemas import MentionIn
from core.cr.tests.simulation_factory import new_contract
from core.db.cr_rows import NewQuestion
from core.db.repos import contracts, crs, profile, questions
from core.db.testing import Sessions, department_named, grant, with_signers

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def _signing(db: Sessions, project: str) -> tuple[uuid.UUID, str, uuid.UUID]:
    """A CR in sign-off whose contract v1, at its current fingerprint, Finance signs;
    Ada is in Engineering in the project. Returns the org, the CR and Ada."""
    org_id, cr_id = await _cr(db, project)
    async with db() as session:
        cr = await crs.get_cr(session, cr_id)
        assert cr is not None
        fp = current_fingerprint(await load(session, cr))
        await crs.update_cr(session, cr_id, fingerprint=fp)
        await session.commit()
    sim = await _sim(db, org_id, cr_id, fp, guessed=[])
    async with db() as session:
        new = await with_signers(session, org_id, new_contract(sim, fp))
        await contracts.create_version(session, org_id, cr_id, new)
        await crs.update_cr(session, cr_id, status="awaiting_approvals")
        ada = await profile.ensure_person(
            session, login="ada", app_role="admin", seen=False
        )
        assert ada is not None
        await grant(session, org_id, uuid.UUID(project), "ada", ["Engineering"])
        await session.commit()
    return org_id, cr_id, ada.id


async def test_a_tag_that_adds_a_signer_supersedes_the_version(
    api: Api, db: Sessions
) -> None:
    _, project = await start(api, db)
    _, cr_id, ada = await _signing(db, project)
    async with db() as session:
        cr = await crs.get_cr(session, cr_id, for_update=True)
        assert cr is not None
        finance = await department_named(session, cr.org_id, "Finance")
        await replies.post(
            session,
            cr,
            cr.owner_id,
            "Finance?",
            mentions=[MentionIn(department_id=finance)],
        )
        same = await crs.get_cr(session, cr_id)
        assert same is not None
        assert same.status == "awaiting_approvals"  # Finance signs already
        await replies.post(
            session, same, cr.owner_id, "Ada?", mentions=[MentionIn(person_id=ada)]
        )
        moved = await crs.get_cr(session, cr_id)
        assert moved is not None
        events = await crs.list_events(session, cr_id)
        live = await contracts.current(session, cr_id)
        await session.commit()
    assert (moved.status, live) == ("in_business_review", None)
    superseded = [e.reason for e in events if e.type == "contract_superseded"]
    assert superseded == ["ada was brought in, so contract v1 was superseded"]


async def test_a_member_sees_their_departments_questions_read_only(
    api: Api, db: Sessions
) -> None:
    """Kai is in Finance without signing off: the inbox lists Finance's open question
    with ``can_answer`` false, and he can't answer it until assigned."""
    http, project = await start(api, db)
    org_id, cr_id = await _cr(db, project)
    async with db() as session:
        kai = await profile.ensure_person(
            session, login="val", app_role="viewer", seen=False
        )
        assert kai is not None
        finance = await department_named(session, org_id, "Finance")
        await grant(session, org_id, uuid.UUID(project), "val", ["Finance"])
        await session.commit()
    val = await sign_in(http, "val")
    users = (
        await http.get(f"/api/projects/{project}/business-users", headers=val)
    ).json()
    row = next(u for u in users if u["login"] == "val")
    ada = await sign_in(http, "ada")
    off = [{"department_id": str(finance), "signs_off": False}]
    patched = await http.patch(
        f"/api/projects/{project}/business-users/{row['id']}",
        json={"departments": off},
        headers=ada,
    )
    assert patched.status_code == 200, patched.text
    async with db() as session:
        await questions.add_question(
            session,
            org_id,
            cr_id,
            NewQuestion(
                seq=1,
                key="comp.cap",
                scope={},
                text="Is there a cap?",
                detector="vague",
                why="It changes the payout.",
                blocking=False,
                options=[{"id": "yes", "text": "Yes"}],
                department_id=finance,
                routed_to=[],
                routing_reason="Finance's",
                status="asked",
            ),
        )
        await session.commit()
    inbox = (await http.get("/api/inbox", headers=val)).json()
    assert [(i["question"]["label"], i["can_answer"]) for i in inbox] == [("D1", False)]


async def test_removing_the_last_signer_closes_sign_off(api: Api, db: Sessions) -> None:
    """Contract v1 waits only on Ada, tagged: once she leaves the project her
    signature lapses, and the CR closes then, not at the next signature."""
    http, project = await start(api, db)
    org_id, cr_id = await _cr(db, project)
    async with db() as session:
        cr = await crs.get_cr(session, cr_id)
        assert cr is not None
        fp = current_fingerprint(await load(session, cr))
        await crs.update_cr(session, cr_id, fingerprint=fp)
        await session.commit()
    sim = await _sim(db, org_id, cr_id, fp, guessed=[])
    async with db() as session:
        ada = await profile.ensure_person(
            session, login="ada", app_role="admin", seen=False
        )
        assert ada is not None
        new = await with_signers(
            session, org_id, new_contract(sim, fp), names=(), people=[ada.id]
        )
        await contracts.create_version(session, org_id, cr_id, new)
        await crs.update_cr(session, cr_id, status="awaiting_approvals")
        await grant(session, org_id, uuid.UUID(project), "ada", ["Engineering"])
        await session.commit()
    admin = await sign_in(http, "ada")
    url = f"/api/projects/{project}/business-users"
    users = (await http.get(url, headers=admin)).json()
    row = next(u for u in users if u["login"] == "ada")
    removed = await http.delete(f"{url}/{row['id']}", headers=admin)
    assert removed.status_code == 204
    async with db() as session:
        closed = await crs.get_cr(session, cr_id)
        live = await contracts.current(session, cr_id)
    assert closed is not None
    assert live is not None
    assert (closed.status, live.status) == ("approved_for_dev", "signed")
