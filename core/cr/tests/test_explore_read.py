"""The explore job's read step, its wait and its message (ADR 0007 §2, §3), with a
scripted model and no database."""

import contextlib
import json
import sqlite3
import uuid
from pathlib import Path

import pytest

from core import index_store
from core.agents.testing import scripted
from core.blobs import BlobError
from core.cr import explore, explore_map, explore_read, snapshot
from core.cr.tests.test_explore_units import DONE, REPO, impact, read_by, row, symbol
from core.db.cr_rows import AgentRunRow, ExplorationRow
from core.knowledge.impact import Impact

CARD = explore_read.Card(
    request="Pay 8% commission, net of credits.",
    text="{}",
    asked=frozenset({"comp.policy.by"}),
)
NET_REF = f"{REPO}:app/rates.py#net"


def explorer_json(
    *ambiguities: dict[str, object], lines: list[int] | None = None
) -> str:
    note = {
        "ref": NET_REF,
        "changes": "likely",
        "why": "It nets credits.",
        "lines": lines or [2],
    }
    return json.dumps({"notes": [note], "ambiguities": list(ambiguities)})


def ambiguity(key: str) -> dict[str, object]:
    return {
        "detector": "code_gap",
        "phrase": "net of credits",
        "key": key,
        "scope": {},
        "question": "Which credits?",
        "why": "The code nets every credit.",
        "blocking": True,
        "decides": "rule",
        "options": [
            {"id": "applied", "text": "Applied ones"},
            {"id": "none", "text": "None"},
        ],
        "ref": NET_REF,
        "lines": [3],
    }


async def read(
    found: list[tuple[snapshot.System, Impact]],
    prior: list[ExplorationRow] | None = None,
    runs: list[AgentRunRow] | None = None,
) -> explore_read.Reading:
    current = row(5)
    return await explore_read.read(
        CARD,
        found,
        current=current,
        prior=prior or [current],
        events=[],
        trace_id="t",
        runs=runs or [],
    )


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.mark.anyio
async def test_the_read_step_keeps_new_questions_and_drops_asked_ones(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    found = [(DONE, impact(symbol("net", 1)))]
    reply = explorer_json(
        ambiguity("finance.credits.which"), ambiguity("comp.policy.by")
    )
    with scripted(monkeypatch, [reply]):
        reading = await read(found)
    assert reading.notes is not None
    assert ([n.ref for n in reading.notes], reading.sent, reading.already_asked) == (
        [NET_REF],
        1,
        1,
    )
    assert [d.key for d in reading.drafts] == ["finance.credits.which"]
    assert reading.drafts[0].needs_authority  # a rule: its area's department's
    assert reading.drafts[0].given_against == {
        "code": {"ref": NET_REF, "lines": [3], "commit": "a" * 40}
    }
    assert reading.run is not None
    assert (reading.run[1].outcome, reading.run[1].prompt_hash is not None) == (
        "ok",
        True,
    )


@pytest.mark.anyio
async def test_an_intent_question_from_the_code_is_the_requesters(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """ADR 0010 decision 2: what the change should do is the requester's to say,
    whatever its area's pick; only a ``rule`` question needs a department."""
    found = [(DONE, impact(symbol("net", 1)))]
    intent = ambiguity("billing.start") | {"decides": "intent"}
    with scripted(monkeypatch, [explorer_json(intent, ambiguity("billing.credits"))]):
        reading = await read(found)
    assert {d.key: d.needs_authority for d in reading.drafts} == {
        "billing.start": False,
        "billing.credits": True,
    }


@pytest.mark.anyio
async def test_the_read_step_failures(monkeypatch: pytest.MonkeyPatch) -> None:
    found = [(DONE, impact(symbol("net", 1)))]
    outside = explorer_json(lines=[99])
    with scripted(monkeypatch, [outside, outside]):
        refused = await read(found)
    assert (refused.notes, refused.finding) == (None, explore_read.UNREADABLE)
    assert refused.run is not None
    assert refused.run[1].outcome == "schema_invalid"

    def down() -> str:
        msg = "provider down"
        raise TimeoutError(msg)

    with scripted(monkeypatch, [down]):
        failed = await read(found)
    assert failed.failed == "explorer:TimeoutError"
    nothing = await read([(DONE, impact())])
    assert (nothing.notes, nothing.run, nothing.sent) == (None, None, 0)
    noted = [{"ref": NET_REF, "changes": "unlikely", "why": "x", "lines": [1]}]
    ours = read_by()
    stored = row(1, notes=noted, agent_run_id=ours.id)
    with scripted(monkeypatch, []):
        reused = await read(found, [row(5), stored], [ours])
    assert (reused.reused, reused.run) == (True, None)


@pytest.mark.anyio
async def test_the_wait_polls_until_no_repo_is_busy_or_the_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    busy = DONE.model_copy(update={"state": "running", "commit": None})
    states = [[busy], [busy], [DONE]]
    stored: list[list[snapshot.System]] = []

    async def systems(project_id: uuid.UUID) -> list[snapshot.System]:
        del project_id
        return states.pop(0) if len(states) > 1 else states[0]

    async def store(exploration_id: int, found: list[snapshot.System]) -> None:
        del exploration_id
        stored.append(found)

    monkeypatch.setattr(explore_map, "_systems", systems)
    monkeypatch.setattr(explore_map, "_store_systems", store)
    monkeypatch.setattr(explore_map, "POLL_S", 0)
    pid = uuid.uuid4()
    held = index_store.cached_path(
        str(pid), str(DONE.connection_id), DONE.object, DONE.commit or ""
    )
    held.parent.mkdir(parents=True)
    with contextlib.closing(sqlite3.connect(held)) as made:  # a whole SQLite file
        made.execute("CREATE TABLE t(x)")
        made.commit()
    assert await explore_map.wait(1, uuid.uuid4(), pid) == [DONE]
    assert [s[0].state for s in stored] == ["running", "done"]  # stored as they change
    states[:] = [[busy]]
    monkeypatch.setattr(explore_map, "WAIT_S", 0)
    late = await explore_map.wait(1, uuid.uuid4(), pid)
    assert [(s.state, s.error) for s in late] == [
        ("failed", "the sync didn't finish in time")
    ]


@pytest.mark.anyio
async def test_the_wait_fails_a_done_repo_whose_index_cant_be_fetched(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """ADR 0018 §4: a ``done`` repo with no index at its commit is a stated failure,
    and so is storage failing; neither reaches the Linker or the map."""

    async def systems(project_id: uuid.UUID) -> list[snapshot.System]:
        del project_id
        return [DONE]

    async def store(exploration_id: int, found: list[snapshot.System]) -> None:
        del exploration_id, found

    monkeypatch.setattr(explore_map, "_systems", systems)
    monkeypatch.setattr(explore_map, "_store_systems", store)
    missing = await explore_map.wait(1, uuid.uuid4(), uuid.uuid4())  # an empty bucket
    assert [(s.state, s.commit, s.error) for s in missing] == [
        ("failed", None, explore_map.MISSING)
    ]

    async def down(*_: object) -> Path:
        raise BlobError("timeout")

    monkeypatch.setattr(index_store, "fetch", down)
    unread = await explore_map.wait(1, uuid.uuid4(), uuid.uuid4())
    assert [s.error for s in unread] == [
        "the code index couldn't be read from storage (timeout)"
    ]


def test_the_explored_message_is_written_from_the_counts() -> None:
    mapped = explore_map.Mapped(
        systems=[DONE],
        found=[(DONE, impact(symbol("net", 1), symbol("rate", 2)))],
        card=CARD,
        current=row(),
        prior=[],
        events=[],
    )
    text = explore.explored_text(mapped, explore_read.Reading(sent=2))
    assert text == "I explored 1 repo of 1: 1 file ranked, 2 functions chosen, 2 read."
    assert explore.explored_text(mapped, explore_read.Reading(reused=True)).endswith(
        "still holds."
    )
    empty = explore_map.Mapped([], [], CARD, row(), [], [])
    assert explore.explored_text(empty, explore_read.Reading()) == explore.NO_CODE
    # CR-1065: no repo, but the planning model's line items were read
    planning = explore.explored_text(empty, explore_read.Reading(items=20))
    assert planning == "I read 20 line items of the planning model."
    reread = explore.explored_text(empty, explore_read.Reading(reused=True))
    assert reread != explore.NO_CODE
