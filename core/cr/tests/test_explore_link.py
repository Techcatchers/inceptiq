"""The explore job's step 2b, LOGIQ's Linker (ADR 0016), with the repositories in memory
(``store.Store``), a real ``text.db`` of a small synthetic lyrics library, and a scripted
model: business words reach the code, a stored link is reused, a re-worded request asks
again, nothing linked raises the level and asks nobody, two invalid replies fall back to
the request's words with a finding, and a provider error fails the stage."""

import json
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

import pytest

from core import codetext, queue
from core.agents.logiq.schemas import FunctionNote, LinkArea, LinkerOutput
from core.agents.testing import scripted
from core.cr import coverage, explore, explore_link, explore_map, explore_read
from core.cr.explore_read import Reading
from core.cr.snapshot import System, link, mapped
from core.cr.tests.fixture import person
from core.cr.tests.store import Store
from core.cr.tests.test_coverage import closed, system
from core.db import Session
from core.db.cr_rows import MapNode, RunResult
from core.db.repos import crs, explorations, graph
from core.integrations.registry import Registry
from core.logging import captured
from core.tests.index_cache import seed

pytestmark = pytest.mark.anyio
NO_SESSION = cast("Session", None)
ORG, PROJECT, CONNECTION = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
SOFIA = person("sofia")
REPO = "acme/lyrics"
GET = "lyrics/lyrics.py#SongLyrics::get_lyrics"
SEARCH = "lyrics/lyrics.py#SongLyrics::handle_search"
BODY_LINE = "page = fetch_result_page(song_name)"
"""A line of a function body: it must never reach the Linker."""
FILES = {
    "lyrics/lyrics.py": f'''class SongLyrics:
    def get_lyrics(self, song_name):
        """Find a song's lyrics on the web."""
        {BODY_LINE}
        return self.handle_search(page)

    def handle_search(self, page):
        return scrape_items(page)
''',
    "lyrics/settings.py": "API_KEY = None\n",
    "README.md": "# Lyrics finder\nExtracts lyrics of songs from search results.",
}
REQUEST = (
    "I want to integrate LLM and change the traditional retrieval way for this lib,"
    " how much of a change is this in this repo?"
)
DONE = System(
    connection_id=CONNECTION,
    system="toy",
    object=REPO,
    state="done",
    commit="b" * 40,
    error=None,
)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


class _Registry:
    def manifests(self) -> list[object]:
        return []

    def line_url(self, *args: object) -> str | None:
        del args


def _nodes() -> list[MapNode]:
    file = MapNode(
        path="lyrics/lyrics.py",
        ref=None,
        symbol_kind=None,
        signature=None,
        docstring=None,
    )
    cls = MapNode(
        path="lyrics/lyrics.py",
        ref="lyrics/lyrics.py#SongLyrics",
        symbol_kind="class",
        signature=None,
        docstring=None,
    )
    get = MapNode(
        path="lyrics/lyrics.py",
        ref=GET,
        symbol_kind="method",
        signature="(self, song_name)",
        docstring="Find a song's lyrics on the web.",
    )
    search = MapNode(
        path="lyrics/lyrics.py",
        ref=SEARCH,
        symbol_kind="method",
        signature="(self, page)",
        docstring=None,
    )
    settings = MapNode(
        path="lyrics/settings.py",
        ref=None,
        symbol_kind=None,
        signature=None,
        docstring=None,
    )
    return [file, cls, get, search, settings]


def _index(root: Path) -> None:
    tree = root / "tree"
    for path, text in FILES.items():
        (tree / path).parent.mkdir(parents=True, exist_ok=True)
        (tree / path).write_text(text)
    nodes = [
        codetext.IndexedNode(
            p, "file", p, None, p, 1, t.count("\n") + 1, None, None, "python", False
        )
        for p, t in FILES.items()
        if p.endswith(".py")
    ]
    nodes += [
        codetext.IndexedNode(
            GET,
            "symbol",
            "get_lyrics",
            "method",
            "lyrics/lyrics.py",
            2,
            5,
            "(self, song_name)",
            None,
            "python",
            False,
        ),
        codetext.IndexedNode(
            SEARCH,
            "symbol",
            "handle_search",
            "method",
            "lyrics/lyrics.py",
            7,
            8,
            "(self, page)",
            None,
            "python",
            False,
        ),
    ]
    seed(tree, nodes, PROJECT, CONNECTION, REPO, DONE.commit or "")


@pytest.fixture
def store(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Store:
    memory = Store(ORG, [SOFIA])
    memory.install(monkeypatch)
    _index(tmp_path)
    explore_map.configure(cast("Registry", _Registry()))

    async def enqueue(job: object, *, key: str, **kwargs: object) -> bool:
        del job, kwargs
        memory.queued.append(key)
        return True

    async def done(exploration_id: int, *_: uuid.UUID) -> list[System]:
        del exploration_id
        return [DONE]

    async def nodes(*_: object) -> list[MapNode]:
        return _nodes()

    async def nothing(*_: object, **__: object) -> list[object]:
        return []  # no graph hop, no file facts

    async def ids(*_: object) -> dict[str, int]:
        return {}

    monkeypatch.setattr(queue, "enqueue", enqueue)
    monkeypatch.setattr(explore_map, "wait", done)
    monkeypatch.setattr(explorations, "map_nodes", nodes)
    monkeypatch.setattr(explorations, "node_ids", ids)
    monkeypatch.setattr(explorations, "test_calls", nothing)
    monkeypatch.setattr(graph, "neighbours", nothing)
    monkeypatch.setattr(graph, "impact_facts", nothing)
    return memory


def _reading(notes: list[FunctionNote]) -> Any:
    async def read(_card: object, found: object, **__: object) -> Reading:
        del found
        ok = RunResult(outcome="ok")
        return Reading(notes=notes, run=(datetime.now(UTC), ok), sent=len(notes))

    return read


def _reply(*areas: tuple[str, list[str]], terms: list[str]) -> str:
    return LinkerOutput(
        areas=[
            LinkArea(label=lb, refs=refs, why="It fetches lyrics.")
            for lb, refs in areas
        ],
        terms=terms,
    ).model_dump_json()


LINKED = _reply(
    ("Finding the lyrics page for a song", [GET, SEARCH]),
    terms=["search", "scrape", "lyrics", "retrieval"],
)


async def new_cr(store: Store, text: str = REQUEST) -> str:
    cr = await store.create_cr(
        NO_SESSION,
        org_id=ORG,
        project_id=PROJECT,
        owner_id=SOFIA.id,
        title="LLM retrieval",
        text=text,
        status="ready_to_explore",
        idempotency_key=None,
    )
    await store.update_cr(
        NO_SESSION, cr.id, change_type="logic_change", fingerprint="0" * 64
    )
    return cr.id


def _note(ref: str, changes: str) -> FunctionNote:
    raw = {
        "ref": f"{REPO}:{ref}",
        "changes": changes,
        "why": "It searches.",
        "lines": [2],
    }
    return FunctionNote.model_validate(raw)


async def test_business_words_reach_the_code_and_a_rerun_reuses_the_link(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(explore_read, "read", _reading([_note(GET, "likely")]))
    cr_id = await new_cr(store)
    with scripted(monkeypatch, [LINKED]) as calls:
        await explore.explore(cr_id=cr_id)
    assert len(calls) == 1
    sent = json.dumps(calls[0]["messages"])
    assert BODY_LINE not in sent  # never a body
    assert '<map repo=\\"acme/lyrics\\"' in sent
    assert "Lyrics finder" in sent
    row = store.explorations[-1]
    [found] = mapped(row)
    assert [s.ref for s in found.impact.symbols][:2] == [
        f"{REPO}:{GET}",
        f"{REPO}:{SEARCH}",
    ]
    stored = link(row)
    assert stored is not None
    assert (stored.state, stored.systems[0].tier) == ("linked", "full")
    assert row.link is not None
    assert "repos" not in row.link
    assert '"kind": "code"' in json.dumps(row.link["systems"])  # the stored shape
    assert stored.systems[0].terms == ["search", "scrape", "lyrics"]
    assert stored.systems[0].terms_dropped == 1  # retrieval isn't the code's word
    assert stored.agent_run_id == next(
        r.id for r in store.runs if r.agent == crs.LINKER
    )
    explored = next(e for e in store.events if e.type == "explored")
    assert explored.data["link_state"] == "linked"
    assert explored.data["areas"] == ["Finding the lyrics page for a song"]
    assert explored.data["terms"] == ["search", "scrape", "lyrics"]
    assert store.risks[-1].level == "Low"  # linked: no raise
    assert store.crs[cr_id].status == "in_business_review"

    with scripted(monkeypatch, []):  # a call here would run out of replies
        await explore.explore(cr_id=cr_id)
    again = link(store.explorations[-1])
    assert again is not None
    assert again.agent_run_id == stored.agent_run_id
    assert again.systems == stored.systems


async def test_new_words_ask_the_linker_again() -> None:
    card = explore_read.Card(request=REQUEST, text="{}", asked=frozenset())
    assert explore_link.input_hash(REQUEST, card) != explore_link.input_hash(
        REQUEST + " Use a model to rank songs.", card
    )


async def test_nothing_linked_raises_the_level_and_asks_nobody(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(explore_read, "read", _reading([_note(GET, "unlikely")]))
    cr_id = await new_cr(store, "Rename the deal stages on the sales board")
    rejected = _reply(("Finding the lyrics page", [GET]), terms=["lyrics"])
    with scripted(monkeypatch, [rejected]):
        await explore.explore(cr_id=cr_id)
    row = store.explorations[-1]
    stored = link(row)
    assert stored is not None
    assert stored.state == "not_linked"
    texts = [e.reason or "" for e in store.events if e.type == "finding"]
    message = next(t for t in texts if t.startswith("INCEPTIQ couldn't link"))
    assert message == (
        "INCEPTIQ couldn't link this to the connected code. It searched acme/lyrics"
        " for your words (rename, deal, stages, sales, board) and for the code's"
        " (lyrics), and looked at Finding the lyrics page."
    )
    explored = next(e for e in store.events if e.type == "explored")
    assert (explored.data["text"], explored.data["link_state"]) == (
        message,
        "not_linked",
    )
    risk = store.risks[-1]
    # the same facts as the linked CR above, which scores Low: one step up
    assert (risk.level, risk.phase) == ("Medium", "provisional")
    assert not [q for q in store.questions.values() if q.cr_id == cr_id]  # never asks


async def test_two_invalid_replies_search_with_the_words_as_written(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(explore_read, "read", _reading([]))
    cr_id = await new_cr(store, "Make the lyrics search faster")
    bad = _reply(("Use get_lyrics", [GET]), terms=[])  # code in a label, twice
    with scripted(monkeypatch, [bad, bad]):
        await explore.explore(cr_id=cr_id)
    stored = link(store.explorations[-1])
    assert stored is not None
    assert stored.state == "text_only"
    assert stored.systems[0].areas == []
    assert stored.systems[0].terms == []
    assert explore_link.TEXT_ONLY in [
        e.reason for e in store.events if e.type == "finding"
    ]
    run = next(r for r in store.runs if r.agent == crs.LINKER)
    assert run.outcome == "schema_invalid"
    [found] = mapped(store.explorations[-1])
    assert found.impact.symbols  # the request's own words still found the search


async def test_a_provider_error_fails_the_stage_and_stores_no_link(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom() -> str:
        raise TimeoutError

    cr_id = await new_cr(store)
    with scripted(monkeypatch, [boom, boom, boom, boom, boom, boom]):
        await explore.explore(cr_id=cr_id)
    row = store.explorations[-1]
    assert row.outcome == "error"
    assert (row.error_kind or "").startswith("linker:")
    assert (row.link, row.impact) == (None, None)
    failed = next(e for e in store.events if e.type == "run_failed")
    assert failed.data["stage"] == "explore"
    assert next(r for r in store.runs if r.agent == crs.LINKER).outcome == "error"
    assert store.crs[cr_id].status == "exploring"  # Retry runs it again


async def test_the_snapshot_stores_the_signed_contracts_it_overlaps(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ADR 0015 §3: a closed contract citing a chosen function is a baseline of the
    exploration; one citing nothing it chose isn't."""
    monkeypatch.setattr(explore_read, "read", _reading([_note(GET, "likely")]))
    store.closed_contracts = [
        closed("CR-1001", systems=[system(f"code:{REPO}", (f"{REPO}:{GET}",))]),
        closed("CR-1002", systems=[system(f"code:{REPO}", (f"{REPO}:x.py#y",))]),
    ]
    cr_id = await new_cr(store)
    with scripted(monkeypatch, [LINKED]):
        await explore.explore(cr_id=cr_id)
    found = coverage.stored(store.explorations[-1].baselines)
    assert [(b.cr, b.system, b.refs) for b in found] == [
        ("CR-1001", f"code:{REPO}", [f"{REPO}:{GET}"])
    ]


async def test_a_linker_refused_twice_keeps_both_replies_problems_never_logged(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    """CR-1073: the row says why each reply was refused (admins read it in the
    Timeline's call), the last one's too, and no log line carries a word of it."""
    monkeypatch.setattr(explore_read, "read", _reading([]))
    cr_id = await new_cr(store, "Make the lyrics search faster")
    bad = _reply(("Use get_lyrics", [GET]), terms=[])  # code in a label, twice
    with scripted(monkeypatch, [bad, bad]), captured() as lines:
        await explore.explore(cr_id=cr_id)
    run = next(r for r in store.runs if r.agent == crs.LINKER)
    assert (run.outcome, run.refusals) == ("schema_invalid", 1)
    assert run.refused is not None
    assert len(run.refused) == 2  # the retried reply's and the last one's
    assert all("business words" in p for p in run.refused), run.refused
    logged = json.dumps(lines, default=str)
    for problem in run.refused:
        assert problem not in logged
    assert "get_lyrics" not in logged
    assert "business words" not in logged
