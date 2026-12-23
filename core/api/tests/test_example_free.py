"""ADR 0012 §8.7 against Postgres, on a CR with no ``example`` rows: no card and no
error before a run, and 409 while PROTOLAB simulates once every blocking decision is
in; then the open question's options carry their consequences (``options.price``,
what ``prototype`` calls), For you shows the card, Approve works from the simulation
pinned to its ID (refused while PROTOLAB's guess is asked; then one event, carrying
it, one contract, and the CR awaiting approvals), a re-run needs a fresh approval, Finance's
card reads the money output, and a moved fingerprint hides the figures."""

import uuid

import pytest
from pydantic import JsonValue

from core.api.tests.conftest import Api
from core.api.tests.test_crs import sign_in, start
from core.api.tests.test_simulation_api import _cr  # pyright: ignore[reportPrivateUsage]
from core.cr import options
from core.cr.tests.simulation_factory import FINGERPRINT, new_simulation
from core.cr.tests.test_pricing import D1
from core.db.cr_rows import NewQuestion, SimulationRow
from core.db.repos import crs, profile, questions, simulations
from core.db.testing import Sessions

pytestmark = [pytest.mark.anyio, pytest.mark.integration]
FACTS: dict[str, JsonValue] = {
    "financial_reporting": {"value": True, "quote": "Pay 8% commission"}
}


async def _question(db: Sessions, org_id: uuid.UUID, cr_id: str) -> str:
    """D1, open and asked of the owner; a blocking Clarifier question beside it."""
    async with db() as session:
        sofia = await profile.ensure_person(
            session, login="sofia", app_role="editor", seen=True
        )
        assert sofia is not None
        made: list[str] = []
        for seq, blocking in ((1, False), (2, True)):
            row = await questions.add_question(
                session,
                org_id,
                cr_id,
                NewQuestion(
                    seq=seq,
                    key=f"rules.credits_{seq}",
                    scope={},
                    text="Credits after the payout?",
                    detector="vague",
                    why="It changes the payout.",
                    blocking=blocking,
                    options=[
                        {"id": "reduce", "text": "Reduce it"},
                        {"id": "ignore", "text": "Ignore them"},
                    ],
                    department_id=None,
                    routed_to=[sofia.id],
                    routing_reason="Yours",
                    status="asked",
                ),
            )
            made.append(row.id)
        await crs.update_cr(session, cr_id, facts=FACTS)
        await session.commit()
    return made[0]


async def _settle(db: Sessions, cr_id: str) -> None:
    """The blocking question settles, as an answer would."""
    async with db() as session:
        for q in await questions.list_questions(session, cr_id):
            if q.blocking:
                await questions.update_question(session, q.id, status="confirmed")
        await session.commit()


async def _simulate(db: Sessions, org_id: uuid.UUID, cr_id: str) -> SimulationRow:
    """An ``ok`` run at the CR's fingerprint, priced as ``prototype`` would."""
    async with db() as session:
        sim = await simulations.create(session, org_id, cr_id, new_simulation())
        cr = await crs.get_cr(session, cr_id)
        assert cr is not None
        written = await options.price(session, cr, sim, D1)
        await session.commit()
    assert len(written) == 1  # the settled Clarifier question gets none
    return sim


async def test_approve_waits_for_protolab_then_the_figures_show(
    api: Api, db: Sessions
) -> None:
    http, project = await start(api, db)
    org_id, cr_id = await _cr(db, project)
    await _question(db, org_id, cr_id)
    sofia = await sign_in(http, "sofia")
    base = f"/api/crs/{cr_id}"
    approve = {"fingerprint": FINGERPRINT}
    assert (await http.get(f"{base}/expense", headers=sofia)).json() is None
    early = await http.post(f"{base}/behaviour/approval", json=approve, headers=sofia)
    assert early.status_code == 404  # the blocking question is open
    await _settle(db, cr_id)
    waiting = await http.post(f"{base}/behaviour/approval", json=approve, headers=sofia)
    assert (waiting.status_code, waiting.json()["detail"]) == (
        409,
        "PROTOLAB is still simulating",
    )
    sim = await _simulate(db, org_id, cr_id)
    cards = (await http.get(f"{base}/for-you", headers=sofia)).json()["cards"]
    shown = next(c for c in cards if c["kind"] == "question")["question"]
    assert shown["rank"] == pytest.approx(1 / 3)
    assert shown["consequence_unit"] == "USD cents"
    assert shown["options"][1]["priced"]["figure"] == 1_800_000
    card = next(c for c in cards if c["kind"] == "approve_behaviour")
    assert card["simulation_id"] == sim.id
    async with db() as session:
        await crs.update_cr(session, cr_id, fingerprint="1" * 64)
        await session.commit()
    cards = (await http.get(f"{base}/for-you", headers=sofia)).json()["cards"]
    moved = next(c for c in cards if c["kind"] == "question")["question"]
    assert [o["priced"] for o in moved["options"]] == [None, None]
    assert (moved["rank"], moved["consequences_stale"]) == (0, True)


async def test_approve_is_pinned_to_the_simulation_seen(api: Api, db: Sessions) -> None:
    http, project = await start(api, db)
    org_id, cr_id = await _cr(db, project)
    await _question(db, org_id, cr_id)
    await _settle(db, cr_id)
    sim = await _simulate(db, org_id, cr_id)
    sofia = await sign_in(http, "sofia")
    base = f"/api/crs/{cr_id}"
    approve = {"fingerprint": FINGERPRINT}
    unpinned = await http.post(
        f"{base}/behaviour/approval", json=approve, headers=sofia
    )
    assert (unpinned.status_code, unpinned.json()["detail"]) == (
        409,
        "Review the current simulation, then approve",
    )
    other = approve | {"simulation_id": "SIM-9999"}
    wrong = await http.post(f"{base}/behaviour/approval", json=other, headers=sofia)
    assert (wrong.status_code, wrong.json()["detail"]) == (
        409,
        "The behaviour changed: review it again",
    )
    url = f"{base}/behaviour/approval"
    asked = await http.post(
        url, json=approve | {"simulation_id": sim.id}, headers=sofia
    )
    assert (asked.status_code, asked.json()["detail"]) == (
        409,
        "PROTOLAB asked D5: it needs an answer first",
    )  # the guess check's backstop, through contract.check
    async with db() as session:  # the answer's re-run asks nothing
        sim = await simulations.create(
            session, org_id, cr_id, new_simulation(guessed=[])
        )
        await session.commit()
    pinned = approve | {"simulation_id": sim.id}
    first = await http.post(url, json=pinned, headers=sofia)
    ok = await http.post(url, json=pinned, headers=sofia)  # adds no second event
    assert (first.status_code, ok.status_code) == (200, 200), ok.text
    body = ok.json()
    assert (body["kind"], body["simulation_id"]) == ("simulation", sim.id)
    assert body["approval"]["simulation_id"] == sim.id
    assert [o["scenario"] for o in body["outcomes"]] == ["S1", "S2"]
    async with db() as session:
        events = await crs.list_events(session, cr_id)
    approved = [e.data for e in events if e.type == "behaviour_approved"]
    assert approved == [{"fingerprint": FINGERPRINT, "simulation_id": sim.id}]
    assert [e.type for e in events].count("contract_built") == 1
    assert (await http.get(base, headers=sofia)).json()["status"] == (
        "approved_for_dev"  # no department involved: approved alone (ADR 0014 §4)
    )
    card = (await http.get(f"{base}/expense", headers=sofia)).json()
    assert (card["kind"], card["unit"]) == ("simulation", "USD cents")
    assert (card["simulation_id"], card["delta_cents"]) == (sim.id, 450_000)
    async with db() as session:  # Run again: the approval was for the earlier run
        await simulations.create(session, org_id, cr_id, new_simulation())
        await session.commit()
    assert (await http.get(base, headers=sofia)).json()["behaviour_approval"] is None
