"""repos/graph (ADR 0005 §2, §4 and §6) against Postgres: the load keeps IDs and drops
the stale, the one hop, the risk facts with owners resolved at read, authors, and
project isolation."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import JsonValue, SecretStr
from sqlalchemy import func, select
from sqlalchemy import text as sa_text

from core.db.models import CodeAuthorTable, EdgeTable, NodeTable
from core.db.repos import connections, graph, profile
from core.db.rows import AuthorStatus, NewAuthor, NewConnection, NewEdge, NewNode
from core.db.testing import Sessions

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
REPO = "acme/billing"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def node(
    ref: str, *, kind: str = "symbol", attrs: dict[str, JsonValue] | None = None
) -> NewNode:
    path = ref.partition("#")[0]
    return NewNode.model_validate(
        {
            "ref": ref,
            "kind": kind,
            "name": ref.rpartition("#")[2].rpartition("::")[2] or path,
            "symbol_kind": None if kind == "file" else "function",
            "path": path,
            "start_line": 1,
            "end_line": 9,
            "signature": None,
            "docstring": None,
            "language": "python",
            "is_test": "test" in path,
            "attrs": attrs or {},
        }
    )


def edge(src: str, dst: str, kind: str = "calls") -> NewEdge:
    return NewEdge.model_validate(
        {"src": src, "dst": dst, "kind": kind, "heuristic": src.endswith("guess")}
    )


async def seed(sessions: Sessions, slug: str = "comp") -> tuple[uuid.UUID, ...]:
    """An org (made once), a project and its connection: their IDs."""
    async with sessions() as s:
        org = await profile.get_org(s)
        if org is None:
            org, _ = await profile.put_org(s, slug="kestrel", name="K")
        project = await profile.create_project(s, name=slug)
        row = await connections.upsert_connection(
            s,
            project_id=project.id,
            plugin_id="toy",
            new=NewConnection(
                plugin_version="0.1.0",
                external_id="u",
                account="a",
                config={},
                scopes=[],
                manage_url=None,
                tenant=None,
                access_token=SecretStr("t"),
                refresh_token=SecretStr("r"),
                expires_at=datetime.now(UTC) + timedelta(hours=1),
                refresh_expires_at=None,
            ),
            created_by="ada",
        )
        await s.commit()
    return org.id, project.id, row.id


async def load(
    sessions: Sessions,
    ids: tuple[uuid.UUID, ...],
    nodes: list[NewNode],
    edges: list[NewEdge],
    sha: str = "a" * 40,
) -> tuple[int, int]:
    org, project, conn = ids
    async with sessions() as s:
        loaded = await graph.load(
            s,
            org_id=org,
            project_id=project,
            connection_id=conn,
            system="toy",
            object_=REPO,
            sha=sha,
            observed_at=datetime.now(UTC),
            nodes=nodes,
            edges=edges,
        )
        await s.commit()
    return loaded.edges, loaded.dropped_edges


async def ids_by_ref(sessions: Sessions) -> dict[str, int]:
    async with sessions() as s:
        rows = await s.execute(select(NodeTable.ref, NodeTable.id))
        return dict(rows.all())


GRAPH = [
    node("app/rates.py", kind="file"),
    node("app/rates.py#net"),
    node("app/rates.py#Rates"),
    node("app/payout.py#compute"),
    node("app/money.py#cents"),
    node("tests/test_rates.py#test_net"),
]
EDGES = [
    edge("app/payout.py#compute", "app/rates.py#net"),
    edge("app/rates.py#net", "app/money.py#cents"),
    edge("app/rates.py#Rates", "app/rates.py#net", "contains"),
    edge("app/rates.py", "app/rates.py#net", "contains"),  # a file: not a class
    edge("tests/test_rates.py#test_net", "app/rates.py#net"),
    edge("app/rates.py#net", "app/gone.py#missing"),  # no such node: dropped
]


async def test_a_reload_keeps_ids_drops_stale_nodes_and_replaces_edges(
    db: Sessions,
) -> None:
    ids = await seed(db)
    assert await load(db, ids, GRAPH, EDGES) == (5, 1)
    before = await ids_by_ref(db)
    assert set(before) == {f"{REPO}:{n.ref}" for n in GRAPH}
    kept = [n for n in GRAPH if "money" not in n.ref]
    assert await load(db, ids, kept, EDGES[:1], sha="b" * 40) == (1, 0)
    after = await ids_by_ref(db)
    assert after == {r: i for r, i in before.items() if "money" not in r}
    async with db() as s:
        assert await s.scalar(select(func.count()).select_from(EdgeTable)) == 1
        shas = set(await s.scalars(select(NodeTable.source_version)))
    assert shas == {"b" * 40}


async def test_one_hop_lists_callers_callees_and_the_class_never_tests(
    db: Sessions,
) -> None:
    ids = await seed(db)
    await load(db, ids, GRAPH, EDGES)
    net = f"{REPO}:app/rates.py#net"
    async with db() as s:
        got = await graph.neighbours(s, ids[1], [net])
        other = await seed(db, "other")
        assert await graph.neighbours(s, other[1], [net]) == []
    assert [(n.ref.partition(":")[2], n.why, n.via) for n in got] == [
        ("app/payout.py#compute", "called_by", net),
        ("app/money.py#cents", "calls", net),
        ("app/rates.py#Rates", "contains", net),
    ]


async def test_impact_facts_absent_keys_and_owners_resolved_at_read(
    db: Sessions,
) -> None:
    ids = await seed(db)
    async with db() as s:
        ada = await profile.ensure_person(s, login="ada", app_role="admin", seen=False)
        assert ada is not None
        found = await graph.upsert_authors(
            s,
            ids[0],
            [
                NewAuthor(identity_key="k-ada", display_name="Ada", person_id=ada.id),
                NewAuthor(identity_key="k-ext", display_name="Ext", person_id=None),
            ],
        )
        await s.commit()
    tops: list[JsonValue] = [
        {"author_id": found["k-ada"], "commits": 3},
        {"author_id": found["k-ext"], "commits": 1},
    ]
    files = [
        node("app/rates.py", kind="file", attrs={"churn_365d": 4, "top_authors": tops}),
        node("app/owned.py", kind="file", attrs={"owner_teams": ["acme/comp"]}),
        node("app/rates.py#net", attrs={"call_sites": 2, "commit": "a" * 40}),
    ]
    await load(db, ids, files, [])
    net_id = (await ids_by_ref(db))[f"{REPO}:app/rates.py#net"]
    async with db() as s:
        (rates,) = await graph.impact_facts(s, ids[1], symbol_ids=[net_id])
        assert (rates.churn_365d, rates.fix_commits_365d, rates.test_files) == (
            4,
            None,
            None,
        )
        assert [(a.display_name, a.status) for a in rates.authors] == [
            ("Ada", "member"),
            ("Ext", "unknown"),
        ]
        assert rates.owner_teams == ["ada"]  # the member's login; unknown never
        assert [(x.node_id, x.call_sites) for x in rates.symbols] == [(net_id, 2)]
        (owned,) = await graph.impact_facts(s, ids[1], paths=["app/owned.py"])
        assert owned.owner_teams == ["acme/comp"]
        assert await graph.impact_facts(s, ids[1], paths=["app/none.py"]) == []
        other = await seed(db, "other")
        assert await graph.impact_facts(s, other[1], paths=["app/rates.py"]) == []

        now = datetime.now(UTC)
        ext = found["k-ext"]
        decisions: list[tuple[AuthorStatus, list[str]]] = [
            ("external_accountable", ["Ext", "ada"]),
            ("external_not_accountable", ["ada"]),
        ]
        for status, owners in decisions:
            assert await graph.set_author_status(
                s,
                ids[0],
                ext,
                status=status,
                person_id=None,
                decided_by=ada.id,
                decided_at=now,
                decision_id="D-0143",
            )
            (facts,) = await graph.impact_facts(s, ids[1], paths=["app/rates.py"])
            assert facts.owner_teams == owners
        with pytest.raises(ValueError, match="member"):
            await graph.set_author_status(
                s,
                ids[0],
                ext,
                status="member",
                person_id=None,
                decided_by=None,
                decided_at=now,
                decision_id=None,
            )


async def test_a_matched_person_never_overwrites_a_decided_status(
    db: Sessions,
) -> None:
    org, *_ = await seed(db)
    async with db() as s:
        ada = await profile.ensure_person(s, login="ada", app_role="admin", seen=False)
        assert ada is not None
        unknown = NewAuthor(identity_key="k", display_name="A", person_id=None)
        (author_id,) = (await graph.upsert_authors(s, org, [unknown])).values()
        await graph.set_author_status(
            s,
            org,
            author_id,
            status="external_not_accountable",
            person_id=None,
            decided_by=ada.id,
            decided_at=datetime.now(UTC),
            decision_id=None,
        )
        matched = unknown.model_copy(update={"person_id": ada.id})
        assert await graph.upsert_authors(s, org, [matched]) == {"k": author_id}
        row = await s.get(CodeAuthorTable, author_id)
        assert row is not None
        assert (row.status, row.person_id) == ("external_not_accountable", None)


async def test_a_failed_load_leaves_the_previous_graph_intact(
    db: Sessions, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A load that raises before commit does not corrupt the previously-stored graph.
    The whole load is one transaction; rolling it back restores the prior state."""
    ids = await seed(db)
    await load(db, ids, GRAPH, EDGES)
    before = await ids_by_ref(db)
    assert len(before) == len(GRAPH)

    # Inject a failure at _EDGES_OUT (after the upsert, before edges are replaced):
    # the transaction must roll back and leave GRAPH intact.
    monkeypatch.setattr(graph, "_EDGES_OUT", sa_text("SELECT 1 / 0"))
    with pytest.raises(Exception, match="division by zero"):  # noqa: PT012 - any PG error proves rollback
        async with db() as s:
            await graph.load(
                s,
                org_id=ids[0],
                project_id=ids[1],
                connection_id=ids[2],
                system="toy",
                object_=REPO,
                sha="b" * 40,
                observed_at=datetime.now(UTC),
                nodes=GRAPH[:2],
                edges=[],
            )
            await s.commit()  # never reached; session rolls back on exit

    after = await ids_by_ref(db)
    assert after == before


async def test_deleting_a_repo_or_its_connection_deletes_its_graph(
    db: Sessions,
) -> None:
    ids = await seed(db)
    await load(db, ids, GRAPH, EDGES)
    async with db() as s:
        assert await graph.delete_object(s, ids[1], "toy", REPO) == len(GRAPH)
        await s.commit()
    await load(db, ids, GRAPH, EDGES)
    async with db() as s:
        await connections.delete_connection(s, ids[1], ids[2])
        await s.commit()
    assert await ids_by_ref(db) == {}
