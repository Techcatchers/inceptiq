"""core.knowledge.impact: hybrid-fn over text.db, then the injected graph step."""

from collections.abc import Sequence
from pathlib import Path

import pytest

from core import codetext
from core.db.testing import Sessions
from core.db.tests.test_graph import EDGES, GRAPH, edge, load, node, seed
from core.db.tests.test_graph import REPO as G_REPO
from core.knowledge.impact import (
    ImpactSymbol,
    LinkArea,
    RepoLink,
    Why,
    WhyKind,
    fuse,
    stored_graph,
    what_it_touches,
)
from core.tests.conftest import ast_nodes

REPO = "acme/billing"
NET = f"{REPO}:app/commission/rates.py#net_of_credits"
CALLER = ImpactSymbol(
    ref=f"{REPO}:app/commission/payout.py#Payout::compute",
    name="compute",
    symbol_kind="method",
    path="app/commission/payout.py",
    start_line=5,
    end_line=6,
    signature=None,
    rank=None,
    why=[Why(kind=WhyKind.CALLED_BY, via=NET)],
    source=None,
)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def text_db(remote: tuple[Path, str]) -> Path:
    tree, _ = remote
    db = tree.parent / "text.db"
    codetext.build(tree, db, ast_nodes(tree))
    return db


class Graph:
    """In memory: a chosen ref → what it touches."""

    def __init__(self, edges: dict[str, list[ImpactSymbol]]) -> None:
        self.edges, self.asked = edges, list[Sequence[str]]()

    async def __call__(self, refs: Sequence[str]) -> list[ImpactSymbol]:
        self.asked.append(refs)
        return [s for r in refs for s in self.edges.get(r, [])]


@pytest.mark.anyio
async def test_finds_the_change_then_what_it_touches(text_db: Path) -> None:
    graph = Graph({NET: [CALLER]})
    got = await what_it_touches(
        text_db,
        "Pay commission net of customer credits",
        graph,
        repo=REPO,
        commit="abc",
    )

    assert [f.path for f in got.files] == [
        "app/commission/rates.py",
        "app/commission/payout.py",
    ]
    assert [f.rank for f in got.files] == [1, 2]
    assert set(got.files[0].why[0].terms) >= {
        "commission",
        "net",
        "customer",
        "credits",
    }
    top = got.symbols[0]
    assert (top.ref, top.rank, top.start_line, top.end_line) == (NET, 1, 9, 13)
    assert top.source is not None
    assert top.source.splitlines()[0] == "def net_of_credits(amount, credits):"
    assert not any("test" in s.path for s in got.symbols)
    assert graph.asked == [[s.ref for s in got.symbols]]
    assert got.touches == [CALLER]
    assert [m.path for m in got.data_models] == [
        "app/doctype/sales_commission/sales_commission.json"
    ]
    assert got.commit == "abc"


@pytest.mark.anyio
async def test_the_graph_never_changes_step_one(text_db: Path) -> None:
    q = "commission net of customer credits"
    a = await what_it_touches(text_db, q, Graph({}), repo=REPO, commit="abc")
    b = await what_it_touches(
        text_db, q, Graph({NET: [CALLER]}), repo=REPO, commit="abc"
    )
    assert (a.files, a.symbols) == (b.files, b.symbols)


@pytest.mark.anyio
async def test_a_data_model_field_is_found_beside_the_files(text_db: Path) -> None:
    got = await what_it_touches(
        text_db, "clawback window", Graph({}), repo=REPO, commit="abc"
    )
    assert [m.path for m in got.data_models] == [
        "app/doctype/sales_commission/sales_commission.json"
    ]
    assert got.files == []
    assert got.symbols == []


@pytest.mark.anyio
async def test_an_empty_query_finds_nothing_and_asks_no_graph(text_db: Path) -> None:
    graph = Graph({})
    got = await what_it_touches(text_db, "the of and", graph, repo=REPO, commit="abc")
    assert (got.files, got.symbols, got.touches, got.data_models) == ([], [], [], [])
    assert graph.asked == []


# -- ADR 0016 §2: the Linker's areas and terms, fused with the text -----------------


@pytest.mark.anyio
@pytest.mark.parametrize("link", [None, RepoLink()], ids=["no-link", "empty-link"])
async def test_a_text_only_ranking_is_unchanged_when_the_linker_adds_nothing(
    text_db: Path, link: RepoLink | None
) -> None:
    q = "Pay commission net of customer credits"
    plain = await what_it_touches(text_db, q, Graph({}), repo=REPO, commit="abc")
    got = await what_it_touches(
        text_db, q, Graph({}), repo=REPO, commit="abc", link=link
    )
    assert got == plain


@pytest.mark.anyio
async def test_business_words_reach_the_code_through_the_linker(text_db: Path) -> None:
    """CR-1060's shape: none of the request's words is in the code, so text alone ranks
    nothing; the Linker's area and terms find the function, each with its why."""
    q = "Reps shouldn't be paid on what we give back to buyers"
    plain = await what_it_touches(text_db, q, Graph({}), repo=REPO, commit="abc")
    assert (plain.files, plain.symbols) == ([], [])
    link = RepoLink(
        areas=[LinkArea(n=0, functions=["app/commission/rates.py#net_of_credits"])],
        terms=["credit", "remaining"],
    )
    got = await what_it_touches(
        text_db, q, Graph({}), repo=REPO, commit="abc", link=link
    )
    assert [f.path for f in got.files] == ["app/commission/rates.py"]
    rates = got.files[0]
    assert rates.why == [
        Why(kind=WhyKind.CONCEPT, area=0),
        Why(kind=WhyKind.CONCEPT, terms=["credit", "remaining"]),
    ]
    top = got.symbols[0]
    assert (top.ref, top.rank) == (NET, 1)
    assert top.why == [
        Why(kind=WhyKind.CONCEPT, area=0),
        Why(kind=WhyKind.CONCEPT, terms=["credit", "remaining"]),
    ]
    assert top.source is not None  # read for the Explorer like any chosen function
    assert got.data_models == []  # the text's alone


@pytest.mark.anyio
async def test_a_hit_through_both_lists_carries_both_whys(text_db: Path) -> None:
    link = RepoLink(
        areas=[LinkArea(n=2, files=["app/commission/payout.py"])], terms=["remaining"]
    )
    got = await what_it_touches(
        text_db, "commission credits", Graph({}), repo=REPO, commit="abc", link=link
    )
    payout = next(f for f in got.files if f.path == "app/commission/payout.py")
    kinds = [(w.kind, w.area) for w in payout.why]
    assert kinds == [(WhyKind.TEXT_HIT, None), (WhyKind.CONCEPT, 2)]
    net = next(s for s in got.symbols if s.ref == NET)
    assert [w.kind for w in net.why] == [WhyKind.TEXT_HIT, WhyKind.CONCEPT]
    assert net.why[0].terms == ["credits"]  # the request's words it holds
    assert net.why[1].terms == ["remaining"]


@pytest.mark.anyio
async def test_a_directory_ref_adds_its_best_files(text_db: Path) -> None:
    link = RepoLink(areas=[LinkArea(n=0, dirs=["app/commission/"])], terms=["rate"])
    got = await what_it_touches(
        text_db, "nothing matches here", Graph({}), repo=REPO, commit="abc", link=link
    )
    assert {f.path for f in got.files} == {
        "app/commission/rates.py",
        "app/commission/payout.py",
    }
    assert "app/util.py" not in {f.path for f in got.files}


def test_fusion_orders_by_reciprocal_rank_then_best_rank() -> None:
    assert fuse([["a", "b", "c"], ["c", "a"]]) == ["a", "c", "b"]
    assert fuse([["a"], ["b"]]) == ["a", "b"]  # a tie: by best rank, then the item
    assert fuse([["a", "a", "b"]]) == ["a", "b"]  # a repeat counts once
    assert fuse([]) == []


@pytest.mark.integration
@pytest.mark.anyio
async def test_the_stored_graph_merges_each_touched_symbols_whys(db: Sessions) -> None:
    """Step 2 from Postgres: one entry per touched symbol, a ``why`` per chosen one."""
    ids = await seed(db)
    rate = "app/rates.py#rate"
    await load(
        db, ids, [*GRAPH, node(rate)], [*EDGES, edge("app/payout.py#compute", rate)]
    )
    chosen = [f"{G_REPO}:app/rates.py#net", f"{G_REPO}:{rate}"]
    async with db() as s:
        got = await stored_graph(s, ids[1])(chosen)
    compute = next(t for t in got if t.name == "compute")
    assert compute.node_id is not None
    assert (compute.rank, compute.source) == (None, None)
    assert [(w.kind, w.via) for w in compute.why] == [
        (WhyKind.CALLED_BY, chosen[0]),
        (WhyKind.CALLED_BY, chosen[1]),
    ]
    assert not any("test" in t.path for t in got)
