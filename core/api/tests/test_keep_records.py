"""Try your own, Keep and Remove (ADR 0012 §4, §9, G6) against Postgres, the test Redis
and the real sandbox container. PROTOLAB's first simulation runs with the model
scripted, at two runs (the default) and at k = 3 (old rows); Try writes nothing; a keep is idempotent, refused when stale, past the cap
or after approval, and moves the fingerprint, and its re-run makes no model call (the
scripted model has no reply to give); a remove moves it back."""

import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass

import pytest
from httpx import AsyncClient, Response

from core import queue
from core.agents.protolab import agent
from core.agents.protolab.inputs import SystemIn
from core.agents.protolab.tests.world import SYSTEM, TO_BE, frame, logic
from core.agents.testing import scripted_by_alias
from core.api.auth.gate import mutation_forbidden
from core.api.tests.conftest import Api
from core.api.tests.test_crs import sign_in, start
from core.cr import areas, conformance, flow, kept, prototype
from core.cr.bundle import KEPT, Bundle
from core.cr.prototype import inputs, store, store_interim
from core.cr.tests.test_two_runs import scripted, two_replies
from core.db import Session
from core.db.cr_rows import ExampleRow, NewEvent, NewQuestion, SimulationRow
from core.db.repos import crs, examples, profile, questions, simulations
from core.db.testing import Sessions, department_named
from core.tests.sandbox_box import box, compose

__all__ = ["box", "compose"]  # fixtures
pytestmark = [pytest.mark.anyio, pytest.mark.integration]
RECORD = {"amount_cents": 5_000_000, "credits_cents": 1_000_000}
OPTIONS = [{"id": "net", "text": "Net of credits"}, {"id": "gross", "text": "Gross"}]


@dataclass(frozen=True)
class World:
    http: AsyncClient
    cr_id: str
    base: str
    db: Sessions
    first: SimulationRow


async def _cr(db: Sessions, project: str) -> str:
    async with db() as session:
        org = await profile.get_org(session)
        owner = await profile.ensure_person(
            session, login="sofia", app_role="editor", seen=True
        )
        assert org is not None
        assert owner is not None
        cr = await crs.create_cr(
            session,
            org_id=org.id,
            project_id=uuid.UUID(project),
            owner_id=owner.id,
            title="Pay 8%",
            text="Pay 8% commission on closed deals, net of customer credits.",
            status="in_business_review",
            idempotency_key=None,
        )
        question = NewQuestion(
            seq=2,
            key="comp.credit_basis",
            scope={},
            text="Which amount does the rate apply to?",
            detector="vague",
            why="It changes the payout.",
            blocking=False,
            options=OPTIONS,  # pyright: ignore[reportArgumentType] - JSON
            department_id=await department_named(session, org.id, "Finance"),
            routed_to=[],
            routing_reason="the comp owner's",
            status="asked",
        )
        await questions.add_question(session, org.id, cr.id, question)
        await session.commit()
    return cr.id


async def _fingerprint(db: Sessions, cr_id: str) -> str:
    async with db() as session:
        cr = await crs.get_cr(session, cr_id)
        assert cr is not None
        return await prototype.fingerprint_of(session, cr)


async def _rows(db: Sessions, cr_id: str, fingerprint: str) -> SimulationRow | None:
    async with db() as session:
        return await simulations.latest(session, cr_id, fingerprint, ok_only=True)


@pytest.fixture(params=[True, False], ids=["two_runs", "k3"])
def mode(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """Both modes: two runs (the default) and k = 3 (old rows)."""
    monkeypatch.setattr(agent, "TWO_RUNS", request.param)


@pytest.fixture
async def world(
    api: Api, db: Sessions, box: tuple[str, str], monkeypatch: pytest.MonkeyPatch
) -> World:
    """The first simulation, in the mode ``agent.TWO_RUNS`` holds."""
    http, project = await start(api, db)
    prototype.configure(box[1], runs_code=True, embeddings=False)  # after the boot's

    @asynccontextmanager
    async def scope() -> AsyncGenerator[Session]:
        async with db() as opened:
            yield opened
            await opened.commit()

    async def code(bundle: Bundle) -> tuple[list[SystemIn], list[str]]:
        del bundle
        return [SYSTEM], [SYSTEM.ref.label]

    async def no_plan(*_: object, **__: object) -> inputs.Planned:
        return inputs.Planned([], [])

    async def no_database(*_: object) -> tuple[tuple[()], tuple[()]]:
        return (), ()

    monkeypatch.setattr(store, "session_scope", scope)
    monkeypatch.setattr(store_interim, "session_scope", scope)  # §12.15's interim
    monkeypatch.setattr(areas, "session_scope", scope)  # the guess check's resolve
    monkeypatch.setattr(inputs, "_code", code)
    monkeypatch.setattr(inputs, "_planning", no_plan)
    monkeypatch.setattr(inputs, "_database", no_database)  # its sessions are ours
    cr_id = await _cr(db, project)
    fp = await _fingerprint(db, cr_id)
    if agent.TWO_RUNS:
        with scripted(monkeypatch, two_replies()):
            await prototype.simulate(cr_id=cr_id, fingerprint=fp)
    else:
        k3 = {
            "workhorse": [
                frame().model_dump_json(),
                *[logic(TO_BE).model_dump_json()] * 2,
            ],
            "crosscheck": [logic(TO_BE).model_dump_json()],
        }
        with scripted_by_alias(monkeypatch, k3):
            await prototype.simulate(cr_id=cr_id, fingerprint=fp)
    first = await _rows(db, cr_id, fp)
    assert first is not None
    return World(http, cr_id, f"/api/crs/{cr_id}/simulation", db, first)


def test_try_is_open_to_every_role() -> None:
    assert not mutation_forbidden("POST", "viewer", "/api/crs/CR-1/simulation/try")
    assert mutation_forbidden("POST", "viewer", "/api/crs/CR-1/simulation/records")
    assert mutation_forbidden("DELETE", "viewer", "/api/crs/CR-1/simulation/records/x")


@pytest.mark.usefixtures("k3")  # three votes
async def test_try_runs_every_run_on_the_worker_and_stores_nothing(
    world: World,
) -> None:
    val = await sign_in(world.http, "val")  # a viewer
    async with queue.worker([prototype.try_job], queue="trial"):  # holds the sandbox
        tried = await world.http.post(
            f"{world.base}/try", json={"record": {"id": "DL-9", **RECORD}}, headers=val
        )
    assert tried.status_code == 200, tried.text
    body = tried.json()
    assert body["simulation_id"] == world.first.id
    (cell,) = body["cells"]
    assert (cell["scenario"], cell["agreement"], cell["votes"]) == ("try", "agreed", 3)
    assert cell["as_is"] == {"commission_cents": 300_000}  # the sandbox's figures
    assert cell["to_be"] == {"commission_cents": 320_000}
    assert cell["trace"]["to_be"][-1]["label"] == "Commission"
    bad = await world.http.post(
        f"{world.base}/try", json={"record": {"amount_cents": "lots"}}, headers=val
    )
    assert bad.status_code == 422
    fp = await _fingerprint(world.db, world.cr_id)
    latest = await _rows(world.db, world.cr_id, fp)
    assert latest is not None
    assert latest.id == world.first.id  # no row written
    missing = await world.http.post(
        "/api/crs/CR-9999/simulation/try", json={"record": RECORD}, headers=val
    )
    assert missing.status_code == 404


async def test_try_at_two_runs_marks_its_cell_as_the_matrix_does(
    world: World,
) -> None:
    val = await sign_in(world.http, "val")
    async with queue.worker([prototype.try_job], queue="trial"):
        tried = await world.http.post(
            f"{world.base}/try", json={"record": {"id": "DL-9", **RECORD}}, headers=val
        )
    assert tried.status_code == 200, tried.text
    (cell,) = tried.json()["cells"]
    assert (cell["agreement"], cell["votes"]) == ("agree", None)  # two runs: no votes
    assert cell["to_be"] == {"commission_cents": 320_000}


async def post_keep(world: World, who: dict[str, str], **body: object) -> Response:
    values = {
        "record": RECORD,
        "kind": "boundary",
        "title": "Credits a fifth of the deal",
        "simulation_id": world.first.id,
    }
    return await world.http.post(
        f"{world.base}/records", json=values | body, headers=who
    )


@pytest.mark.usefixtures("mode")
async def test_keep_reruns_with_no_model_and_remove_moves_it_back(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    lena = await sign_in(world.http, "lena")  # an editor, not the owner
    val = await sign_in(world.http, "val")
    assert (await post_keep(world, val)).status_code == 403
    kept_ = await post_keep(world, lena)
    assert kept_.status_code == 202, kept_.text
    example_id = kept_.json()["id"]
    assert example_id == kept.example_id(world.cr_id, RECORD)
    again = await post_keep(world, lena)  # a double click
    assert (again.status_code, again.json()["id"]) == (202, example_id)
    moved = await _fingerprint(world.db, world.cr_id)
    assert moved != world.first.fingerprint
    stale = await post_keep(world, lena, record={**RECORD, "credits_cents": 0})
    assert stale.status_code == 409  # no ok simulation at the new fingerprint yet
    key = f"simulate:{world.cr_id}:{moved}"
    assert await queue.pending(key)
    await queue.abort(key)  # no worker here: the job runs inline below
    with scripted_by_alias(monkeypatch, {}) as called:
        await prototype.simulate(cr_id=world.cr_id, fingerprint=moved)
    assert called == []  # no model call
    rerun = await _rows(world.db, world.cr_id, moved)
    assert rerun is not None
    assert (rerun.basis, rerun.agent_run_ids) == (world.first.basis, [])
    assert world.first.basis is not None
    ran = conformance.pinned(rerun)
    assert not isinstance(ran, str)
    assert flow.problems(flow.derive(ran), ran) == []  # flow_valid on real traces
    shown = (await world.http.get(world.base, headers=val)).json()
    added = shown["scenarios"][-1]
    assert added["provenance"].startswith("kept:")
    assert (added["kind"], added["added_by"]) == ("boundary", "lena")
    assert added["example_id"] == example_id  # what Remove sends
    assert shown["scenarios"][0]["example_id"] is None
    assert [s["roles"] for s in shown["systems"]] == [["change_target"]]
    assert (shown["proposed"], shown["can_rerun"]) == ([], False)  # a viewer
    sofia = await sign_in(world.http, "sofia")  # the owner
    assert (await world.http.get(world.base, headers=sofia)).json()["can_rerun"]
    cell = next(c for c in shown["cells"] if c["scenario"] == added["id"])
    assert cell["to_be"] == {"commission_cents": 320_000}  # what Try showed
    assert shown["flow"]["nodes"][0]["id"] == "request"
    gone = await world.http.delete(f"{world.base}/records/{example_id}", headers=lena)
    assert gone.status_code == 202, gone.text
    assert await _fingerprint(world.db, world.cr_id) == world.first.fingerprint
    assert not await queue.pending(f"simulate:{world.cr_id}:{world.first.fingerprint}")
    again_gone = await world.http.delete(
        f"{world.base}/records/{example_id}", headers=lena
    )
    assert again_gone.status_code == 404


async def _fill(world: World, count: int) -> None:
    """``count`` kept rows written as a keep would, without settling: the stored
    fingerprint stays, so the current simulation stays current."""
    async with world.db() as session:
        cr = await crs.get_cr(session, world.cr_id)
        assert cr is not None
        for n in range(count):
            record = {**RECORD, "credits_cents": n}
            eid = kept.example_id(cr.id, record)
            row = ExampleRow(
                id=eid,
                project_id=cr.project_id,
                kind=KEPT,
                title=f"Kept {n}",
                inputs=record,  # pyright: ignore[reportArgumentType] - JSON
                readings=[],
                exercises=[],
                source=f"kept:{world.first.id}",
                cr_id=cr.id,
            )
            await examples.put_example(session, cr.org_id, row)
            data = {
                "example_id": eid,
                "simulation_id": world.first.id,
                "kind": "normal",
            }
            event = NewEvent(type=kept.KEPT_EVENT, actor=f"person:{cr.owner_id}")
            await crs.add_event(
                session,
                cr.org_id,
                cr.id,
                event.model_copy(update={"data": data}),
            )
        await crs.update_cr(session, cr.id, fingerprint=world.first.fingerprint)
        await session.commit()


@pytest.mark.usefixtures("mode")
async def test_the_cap_and_approval_refuse_a_keep(world: World) -> None:
    lena = await sign_in(world.http, "lena")
    await _fill(world, 10)
    capped = await post_keep(world, lena)
    assert capped.status_code == 409
    assert "at most 10" in capped.json()["detail"]
    async with world.db() as session:
        await crs.update_cr(session, world.cr_id, status="approved_for_dev")
        await session.commit()
    signed = await post_keep(world, lena)
    assert signed.status_code == 409
    assert (
        signed.json()["detail"]
        == "The contract is signed; open a new request to change it"
    )
    remove = await world.http.delete(f"{world.base}/records/x", headers=lena)
    assert remove.status_code == 409
