"""LOGIQ 0.12.0: the code is read before anyone is asked.
The Clarifier's questions wait on its
finding; the Explorer gives each a verdict, and code asks only those the code doesn't
settle. The store in memory and a scripted model; no database."""

import json
import uuid
from typing import cast

import pytest
from pydantic import JsonValue

from core import queue
from core.agents.logiq import agent
from core.agents.logiq.agent import Slice
from core.agents.logiq.schemas import (
    Ambiguity,
    ExplorerOutput,
    HeldVerdict,
    OptionDetail,
)
from core.agents.logiq.tests.cr1042 import JSON, REPLY, TEXT
from core.agents.testing import scripted
from core.cr import asking, explore, explore_map, explore_read, intake
from core.cr.asking import INTENT_KEY, PREMISE_KEY
from core.cr.bundle import load
from core.cr.tests.fixture import person
from core.cr.tests.store import Store
from core.cr.understand import understand
from core.db import Session
from core.db.cr_rows import ExplorationRow, NewEvent
from core.db.rows import Project

pytestmark = pytest.mark.anyio
NO_SESSION = cast("Session", None)
ORG = uuid.uuid4()
PROJECT = Project(id=uuid.uuid4(), slug="comp", name="Comp")
SOFIA = person("sofia")
HELD = [Ambiguity.model_validate(a) for a in cast("list[object]", REPLY["ambiguities"])]
BY, AMENDED = HELD[0], HELD[1]
PIECE = Slice(
    ref="acme/billing:app/rates.py#net",
    path="app/rates.py",
    commit="a" * 40,
    start_line=40,
    lines=("def net(deal):", "    return deal.closed_at", "    # amended deals"),
)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def store(monkeypatch: pytest.MonkeyPatch) -> Store:
    memory = Store(ORG, [SOFIA])
    memory.install(monkeypatch)
    queued: list[str] = []

    async def enqueue(job: object, *, key: str, **kwargs: object) -> bool:
        del job, kwargs
        queued.append(key)
        return True

    monkeypatch.setattr(queue, "enqueue", enqueue)
    memory.queued = queued
    return memory


async def understood(store: Store, monkeypatch: pytest.MonkeyPatch, reply: str) -> str:
    cr, _ = await intake.submit(NO_SESSION, ORG, PROJECT, SOFIA, TEXT, "k-1")
    with scripted(monkeypatch, [reply]):
        await understand(cr_id=cr.id)
    return cr.id


async def test_understand_holds_its_questions_and_explores_first(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr_id = await understood(store, monkeypatch, JSON)
    assert store.questions == {}  # nobody is asked before the code is read
    cr = store.crs[cr_id]
    assert cr.status == "ready_to_explore"
    assert f"explore:{cr_id}" in store.queued
    finding = next(e for e in store.events if e.cr_id == cr_id and e.type == "finding")
    assert "I'll read the connected systems first" in str(finding.data["text"])
    bundle = await load(NO_SESSION, cr)
    assert [a.key for a in explore_map.held_questions(bundle)] == [a.key for a in HELD]


async def test_a_request_too_unclear_to_explore_asks_at_once(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    unsure = json.dumps(REPLY | {"change_type": "unknown"})
    cr_id = await understood(store, monkeypatch, unsure)
    assert {q.key for q in store.questions.values()} == {a.key for a in HELD}
    bundle = await load(NO_SESSION, store.crs[cr_id])
    assert explore_map.held_questions(bundle) == ()


async def test_held_leaves_out_what_is_asked_and_what_the_code_settled(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr_id = await understood(store, monkeypatch, JSON)
    settled: list[JsonValue] = [{"key": BY.key, "question": BY.question, "why": "x"}]
    await store.add_event(
        NO_SESSION,
        ORG,
        cr_id,
        NewEvent(
            type="explored", actor="LOGIQ", data={explore_read.HELD_DROPPED: settled}
        ),
    )
    bundle = await load(NO_SESSION, store.crs[cr_id])
    assert BY.key not in [a.key for a in explore_map.held_questions(bundle)]
    card = explore_map.explorer_card(bundle, [])
    assert "held" not in json.loads(card.text)  # the Linker and PROTOLAB read it too
    sent = json.loads(explore_read.with_held(card.text, card.held))
    assert [h["key"] for h in sent["held"]] == [a.key for a in HELD[1:]]


def test_a_verdict_citing_the_code_settles_a_question_and_no_verdict_asks_it() -> None:
    sent = {PIECE.ref: PIECE}
    verdicts = [
        HeldVerdict(
            key=BY.key,
            ask=False,
            why="It reads the close date.",
            ref=PIECE.ref,
            lines=[41],
        ),
        HeldVerdict(
            key=AMENDED.key,
            ask=True,
            why="Amended deals exist.",
            ref=PIECE.ref,
            lines=[42],
            details=[
                OptionDetail(id="amended", detail="It pays on the amended value.")
            ],
        ),
    ]
    ask, settled = explore_read.judged(HELD, verdicts, sent)
    assert [d.key for d in ask] == [a.key for a in HELD[1:]]  # no verdict: asked
    assert ask[0].given_against == {
        "code": {"ref": PIECE.ref, "lines": [42], "commit": PIECE.commit}
    }
    lines = [cast("dict[str, object]", o).get("detail") for o in ask[0].options]
    assert lines == ["It pays on the amended value.", None]  # by id; none written
    assert settled == [
        {
            "key": BY.key,
            "question": BY.question,
            "why": "It reads the close date.",
            "code": {"ref": PIECE.ref, "lines": [41], "commit": PIECE.commit},
        }
    ]
    unsent = [HeldVerdict(key=BY.key, ask=False, why="x", ref="other#f", lines=[1])]
    assert [d.key for d in explore_read.judged([BY], unsent, sent)[0]] == [BY.key]


def test_the_explorers_check_refuses_a_verdict_it_cant_back() -> None:
    check = agent.explorer_check("Pay commission", "{}", [PIECE], (), [BY.key])

    def out(
        *verdicts: dict[str, object], asks: tuple[object, ...] = ()
    ) -> ExplorerOutput:
        return ExplorerOutput.model_validate(
            {"notes": [], "ambiguities": list(asks), "held": list(verdicts)}
        )

    held: dict[str, object] = {"key": BY.key, "why": "It reads the close date."}
    assert check(out(held | {"ask": True})) is None
    assert check(out(held | {"ask": False, "ref": PIECE.ref, "lines": [41]})) is None
    assert "needs the ref and lines" in str(check(out(held | {"ask": False})))
    outside: dict[str, object] = held | {"ask": False, "ref": PIECE.ref, "lines": [9]}
    assert "aren't inside" in str(check(out(outside)))
    assert "isn't a held question" in str(
        check(out({"key": "other.key", "ask": True, "why": "x"}))
    )
    assert "one held verdict per" in str(
        check(out(held | {"ask": True}, held | {"ask": True}))
    )
    raised = BY.model_dump(mode="json") | {
        "detector": "code_gap",
        "ref": PIECE.ref,
        "lines": [41],
    }
    assert "are held questions" in str(check(out(asks=(raised,))))


def test_a_question_the_code_settled_says_so_in_the_conversation() -> None:
    assert explore.unasked_text(
        {"question": "What does 'contract generation' mean?", "why": "It is the build."}
    ) == (
        "I didn't ask \u201cWhat does 'contract generation' mean?\u201d: the code"
        " settles it. It is the build."
    )


async def test_the_newest_finding_wins_and_a_superseded_question_is_held_again(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A re-read's finding replaces the last one's held questions (one it no longer
    raises, it read as settled); a question an edit superseded doesn't count as asked,
    so its key is held again."""
    cr_id = await understood(store, monkeypatch, JSON)
    newer: list[JsonValue] = [AMENDED.model_dump(mode="json")]
    await store.add_event(
        NO_SESSION,
        ORG,
        cr_id,
        NewEvent(
            type="finding", actor="LOGIQ", data={explore_read.HELD_QUESTIONS: newer}
        ),
    )
    bundle = await load(NO_SESSION, store.crs[cr_id])
    assert [a.key for a in explore_map.held_questions(bundle)] == [AMENDED.key]
    asked = bundle.cr.model_copy()
    await asking.ask(NO_SESSION, asked, [asking.draft(AMENDED)])
    bundle = await load(NO_SESSION, store.crs[cr_id])
    assert explore_map.held_questions(bundle) == ()  # asked: never held twice
    for q in list(store.questions.values()):  # an edit closes what nobody answered
        await store.update_question(NO_SESSION, q.id, status="superseded")
    bundle = await load(NO_SESSION, store.crs[cr_id])
    assert [a.key for a in explore_map.held_questions(bundle)] == [AMENDED.key]


async def test_a_held_premise_key_is_asked_as_intent_and_leaves_the_explorer_its_own(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The Clarifier once keyed an intent question ``request.premise`` (CR-1063): held,
    it is ``request.intent``, so the Explorer's premise question is still its own."""
    cr_id = await understood(store, monkeypatch, JSON)
    clash: JsonValue = BY.model_copy(update={"key": PREMISE_KEY}).model_dump(
        mode="json"
    )
    await store.add_event(
        NO_SESSION,
        ORG,
        cr_id,
        NewEvent(
            type="finding", actor="LOGIQ", data={explore_read.HELD_QUESTIONS: [clash]}
        ),
    )
    held = explore_map.held_questions(await load(NO_SESSION, store.crs[cr_id]))
    assert [a.key for a in held] == [INTENT_KEY]
    check = agent.explorer_check("Pay commission", "{}", [PIECE], (), [INTENT_KEY])
    premise = BY.model_dump(mode="json") | {
        "detector": "premise_conflict",
        "key": PREMISE_KEY,
        "ref": PIECE.ref,
        "lines": [41],
    }
    reply = {"notes": [], "ambiguities": [premise], "held": []}
    assert check(ExplorerOutput.model_validate(reply)) is None


def test_an_asking_verdict_is_never_refused_for_its_citation() -> None:
    check = agent.explorer_check("Pay commission", "{}", [PIECE], (), [BY.key])
    loose = {"key": BY.key, "ask": True, "why": "A real choice.", "ref": "other#f"}
    out = ExplorerOutput.model_validate(
        {"notes": [], "ambiguities": [], "held": [loose]}
    )
    assert check(out) is None
    assert [d.given_against for d in explore_read.judged([BY], out.held, {})[0]] == [{}]


async def test_with_no_code_or_an_unreadable_reply_every_held_question_is_asked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    card = explore_read.Card(
        request=TEXT, text="{}", asked=frozenset(), held=(BY, AMENDED)
    )
    current = ExplorationRow.model_validate(
        {
            "id": 1,
            "cr_id": "CR-1042",
            "started_at": "2026-11-27T10:00:00Z",
            "ended_at": None,
            "outcome": None,
            "error_kind": None,
            "systems": [],
            "impact": None,
            "notes": None,
            "agent_run_id": None,
        }
    )
    nothing = await explore_read.read(
        card, [], current=current, prior=[], events=[], trace_id="t"
    )
    assert [d.key for d in nothing.drafts] == [BY.key, AMENDED.key]
    with scripted(monkeypatch, ["not json", "still not json"]):
        unread = await explore_read.read(
            card, [], current=current, prior=[], events=[], trace_id="t", items=[PIECE]
        )
    assert unread.finding == explore_read.UNREADABLE
    assert [d.key for d in unread.drafts] == [BY.key, AMENDED.key]
