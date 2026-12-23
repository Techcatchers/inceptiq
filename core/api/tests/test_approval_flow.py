"""ADR 0012 §8.1 to §8.4 against Postgres: Approve refuses before any write (403, 409
while PROTOLAB simulates, a stale pin, an asked guess through ``contract.check``, a CR
outside business review), then builds the contract once and moves the CR to
``awaiting_approvals`` while a department signs; ``settle`` supersedes a version when the fingerprint moves (back
to review, then waiting for answers if a blocking question is open), and the next
approval builds v2; ``score`` writes through ``risk_record``."""

import uuid

import pytest
from httpx import AsyncClient

from core.api.tests.conftest import Api
from core.api.tests.test_crs import sign_in, start
from core.api.tests.test_simulation_api import _cr  # pyright: ignore[reportPrivateUsage]
from core.cr import contract, loop, risk_record
from core.cr.bundle import LOGIQ
from core.cr.tests.simulation_factory import FINGERPRINT, new_contract, new_simulation
from core.db.cr_rows import NewQuestion
from core.db.repos import contracts, crs, profile, questions, simulations
from core.db.testing import Sessions, department_named, with_signers

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def _sim(
    db: Sessions,
    org_id: uuid.UUID,
    cr_id: str,
    fp: str = FINGERPRINT,
    **changes: object,
) -> str:
    async with db() as session:
        row = await simulations.create(
            session, org_id, cr_id, new_simulation(fp, **changes)
        )
        await session.commit()
    return row.id


async def _types(db: Sessions, cr_id: str) -> list[str]:
    async with db() as session:
        return [e.type for e in await crs.list_events(session, cr_id)]


async def _status(db: Sessions, cr_id: str, status: str | None = None) -> str:
    async with db() as session:
        if status is not None:
            await crs.update_cr(session, cr_id, status=status)
            await session.commit()
        cr = await crs.get_cr(session, cr_id)
    assert cr is not None
    return cr.status


async def with_signer(db: Sessions, org_id: uuid.UUID, cr_id: str) -> None:
    """A settled question Finance was asked, with no decision: Finance is involved and
    signs, so the contract waits for a signature (ADR 0014 §4); the fingerprint doesn't
    move. Lena, who signs off for Finance, has signed in."""
    async with db() as session:
        people = {p.login: p.id for p in await profile.list_people(session, org_id)}
        await questions.add_question(
            session,
            org_id,
            cr_id,
            NewQuestion(
                seq=9,
                key="rules.split_deals",
                scope={},
                text="How are split deals credited?",
                detector="vague",
                why="It changes who is paid.",
                blocking=False,
                options=[{"id": "share", "text": "By share"}],
                department_id=await department_named(session, org_id, "Finance"),
                routed_to=[people["lena"]],
                routing_reason="Finance decides",
                status="confirmed",
            ),
        )
        await session.commit()


async def _approve(
    http: AsyncClient, cr_id: str, who: dict[str, str], sim: str | None, fp: str
) -> tuple[int, str]:
    got = await http.post(
        f"/api/crs/{cr_id}/behaviour/approval",
        json={"fingerprint": fp, "simulation_id": sim},
        headers=who,
    )
    return got.status_code, got.json().get("detail", "")


async def test_approve_refuses_first_then_builds_once(api: Api, db: Sessions) -> None:
    http, project = await start(api, db)
    org_id, cr_id = await _cr(db, project)
    sofia, lena = await sign_in(http, "sofia"), await sign_in(http, "lena")
    assert (await _approve(http, cr_id, lena, None, FINGERPRINT))[0] == 403
    assert await _approve(http, cr_id, sofia, None, FINGERPRINT) == (
        409,
        "PROTOLAB is still simulating",
    )
    await with_signer(db, org_id, cr_id)
    asked = await _sim(db, org_id, cr_id)
    refusals = [
        (None, FINGERPRINT, "Review the current simulation, then approve"),
        (asked, "1" * 64, "The behaviour changed: review it again"),
        ("SIM-9999", FINGERPRINT, "The behaviour changed: review it again"),
        (asked, FINGERPRINT, "PROTOLAB asked D5: it needs an answer first"),
    ]
    for sim, fp, detail in refusals:
        assert await _approve(http, cr_id, sofia, sim, fp) == (409, detail)
    clean = await _sim(db, org_id, cr_id, guessed=[])
    for status in ("exploring", "withdrawn"):  # a re-explore; a closed request
        await _status(db, cr_id, status)
        assert await _approve(http, cr_id, sofia, clean, FINGERPRINT) == (
            409,
            f"{cr_id} is {status}: approve it in business review",
        )
    assert await _types(db, cr_id) == []  # nothing written by any refusal
    async with db() as session:
        assert await contracts.current(session, cr_id) is None
    await _status(db, cr_id, "in_business_review")
    for _ in range(2):
        assert (await _approve(http, cr_id, sofia, clean, FINGERPRINT))[0] == 200
    types = await _types(db, cr_id)
    assert [t for t in types if t != "finding"] == [
        "behaviour_approved",  # ADR 0012 §8.2: the event, the build, the move
        "contract_built",
        "status_changed",
    ]
    assert await _status(db, cr_id) == "awaiting_approvals"
    async with db() as session:
        versions = await contracts.list_versions(session, cr_id)
    assert [(v.version, v.simulation_id, v.status) for v in versions] == [
        (1, clean, "in_sign_off")
    ]


async def test_supersede_then_approve_builds_v2(
    api: Api, db: Sessions, monkeypatch: pytest.MonkeyPatch
) -> None:
    http, project = await start(api, db)
    org_id, cr_id = await _cr(db, project)
    sofia = await sign_in(http, "sofia")
    await sign_in(http, "lena")
    await with_signer(db, org_id, cr_id)
    first = await _sim(db, org_id, cr_id, guessed=[])
    assert (await _approve(http, cr_id, sofia, first, FINGERPRINT))[0] == 200
    scored: list[str] = []
    keep = risk_record.record

    async def spy(*args: object, **kwargs: object) -> None:
        scored.append(str(args[2]))  # the fingerprint
        await keep(*args, **kwargs)  # pyright: ignore[reportArgumentType]

    monkeypatch.setattr(risk_record, "record", spy)
    async with db() as session:  # a decision moved: here, none is in force any more
        cr = await crs.get_cr(session, cr_id, for_update=True)
        assert cr is not None
        cr = await loop.settle(session, cr, actor=LOGIQ)
        await session.commit()
    moved = cr.fingerprint
    assert moved is not None
    assert moved != FINGERPRINT
    assert scored == [moved]  # loop.score wrote through risk_record
    assert cr.status == "in_business_review"
    async with db() as session:
        events = await crs.list_events(session, cr_id)
        assert await contracts.current(session, cr_id) is None
    superseded = [e.data for e in events if e.type == "contract_superseded"]
    assert superseded == [{"version": 1}]
    second = await _sim(db, org_id, cr_id, moved, guessed=[])
    assert (await _approve(http, cr_id, sofia, second, moved))[0] == 200
    async with db() as session:
        versions = await contracts.list_versions(session, cr_id)
    assert [(v.version, v.status, v.fingerprint) for v in versions] == [
        (1, "superseded", FINGERPRINT),
        (2, "in_sign_off", moved),
    ]
    assert await _status(db, cr_id) == "awaiting_approvals"
    async with db() as session:  # settle again, nothing moved: v2 stands
        cr = await crs.get_cr(session, cr_id, for_update=True)
        assert cr is not None
        cr = await loop.settle(session, cr, actor=LOGIQ)
        await session.commit()
        live = await contracts.current(session, cr_id)
        events = await crs.list_events(session, cr_id)
    assert live is not None
    assert live.signer_departments == [await _finance(db, org_id)]  # frozen by approval
    assert (live.version, live.status) == (2, "in_sign_off")
    assert (cr.status, cr.fingerprint) == ("awaiting_approvals", moved)
    assert [e.type for e in events].count("contract_superseded") == 1


async def awaiting(db: Sessions, project: str) -> tuple[uuid.UUID, str]:
    """A CR awaiting approvals with contract v1 in sign-off at its fingerprint, Finance
    its one signer department."""
    org_id, cr_id = await _cr(db, project)
    sim = await _sim(db, org_id, cr_id)
    async with db() as session:
        new = await with_signers(session, org_id, new_contract(sim))
        await contracts.create_version(session, org_id, cr_id, new)
        await crs.update_cr(session, cr_id, status="awaiting_approvals")
        await session.commit()
    return org_id, cr_id


async def test_supersede_with_a_blocking_question_open_reopens(
    api: Api, db: Sessions
) -> None:
    _, project = await start(api, db)
    org_id, cr_id = await awaiting(db, project)
    async with db() as session:
        people = await profile.list_people(session, org_id)
        owner = next(p for p in people if p.login == "sofia")
        await questions.add_question(
            session,
            org_id,
            cr_id,
            NewQuestion(
                seq=1,
                key="rules.credits",
                scope={},
                text="Credits after the payout?",
                detector="vague",
                why="It changes the payout.",
                blocking=True,
                options=[{"id": "a", "text": "Reduce it"}],
                department_id=None,
                routed_to=[owner.id],
                routing_reason="Yours",
                status="asked",
            ),
        )
        cr = await crs.get_cr(session, cr_id, for_update=True)
        assert cr is not None
        cr = await loop.settle(session, cr, actor=LOGIQ)
        await session.commit()
        events = await crs.list_events(session, cr_id)
    assert cr.status == "awaiting_answers"
    moves = [e.to_status for e in events if e.type == "status_changed"]
    assert moves == ["in_business_review", "needs_clarification", "awaiting_answers"]
    assert [e.data for e in events if e.type == "contract_superseded"] == [
        {"version": 1}
    ]


async def test_build_refuses_a_version_live_at_another_fingerprint(
    api: Api, db: Sessions
) -> None:
    """Without ``settle``'s supersede first, the build refuses, and Approve's event is
    rolled back with it."""
    http, project = await start(api, db)
    org_id, cr_id = await awaiting(db, project)
    moved = "1" * 64
    sim = await _sim(db, org_id, cr_id, moved, guessed=[])
    async with db() as session:
        cr = await crs.update_cr(session, cr_id, fingerprint=moved)
        row = await simulations.get(session, sim)
        assert row is not None
        with pytest.raises(contract.ContractError, match="live at another fingerprint"):
            await contract.build(session, cr, row)
        await session.commit()
    sofia = await sign_in(http, "sofia")
    status, detail = await _approve(http, cr_id, sofia, sim, moved)
    assert (status, "v1 is live at another fingerprint" in detail) == (409, True)
    assert "behaviour_approved" not in await _types(db, cr_id)


async def _finance(db: Sessions, org_id: uuid.UUID) -> uuid.UUID:
    async with db() as session:
        found = await department_named(session, org_id, "Finance")
    assert found is not None
    return found
