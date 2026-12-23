"""repos/suggestions and migration 0008 (ADR 0009 §5) against Postgres: the replace
keeps used and dismissed rows, the code read leaves tests out, the modules read,
project isolation, and the downgrade."""

import uuid
from datetime import UTC, datetime

import pytest
from pydantic import JsonValue
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.pool import NullPool

from core.db.cr_rows import NewSuggestion, RunResult
from core.db.repos import explorations, graph, plan, suggestions
from core.db.rows import NewNode
from core.db.testing import Sessions, alembic
from core.db.tests.test_graph import seed
from core.db.tests.test_migrations import schema_url
from core.tests.planning import SYSTEM, batch

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
__all__ = ["schema_url"]
MODEL = "w1/m1"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def node(ref: str, kind: str, path: str, **extra: object) -> NewNode:
    fields: dict[str, object] = {
        "ref": ref,
        "kind": kind,
        "name": ref.rpartition("#")[2] or path,
        "symbol_kind": "function" if kind == "symbol" else None,
        "path": path,
        "start_line": 1,
        "end_line": 9,
        "signature": "def pay(deal)" if kind == "symbol" else None,
        "docstring": None,
        "language": "python",
        "is_test": path.startswith("tests/"),
        "attrs": {},
    }
    return NewNode.model_validate(fields | extra)


async def loaded(db: Sessions, slug: str = "comp") -> tuple[uuid.UUID, ...]:
    ids = await seed(db, slug)
    org, project, conn = ids
    async with db() as s:
        await plan.load_batch(
            s,
            org_id=org,
            project_id=project,
            connection_id=conn,
            system=SYSTEM,
            object_=MODEL,
            batch=batch(MODEL, "v1"),
            observed_at=datetime.now(UTC),
        )
        await graph.load(
            s,
            org_id=org,
            project_id=project,
            connection_id=conn,
            system="gh",
            object_="a/r",
            sha="s" * 40,
            observed_at=datetime.now(UTC),
            nodes=[
                node("x.py", "file", "x.py", attrs={"churn_365d": 3}),
                node("x.py#pay", "symbol", "x.py", attrs={"call_sites": 2}),
                node("tests/t.py", "file", "tests/t.py"),
                node("tests/t.py#test_pay", "symbol", "tests/t.py"),
            ],
            edges=[],
        )
        await s.commit()
    return ids


async def run_id(db: Sessions, ids: tuple[uuid.UUID, ...]) -> uuid.UUID:
    async with db() as s:
        found = await explorations.record_run(
            s,
            org_id=ids[0],
            cr_id=None,
            project_id=ids[1],
            agent="LOGIQ.suggester",
            version="0.3.0",
            model="everyday",
            started_at=datetime.now(UTC),
            result=RunResult(outcome="ok"),
        )
        await s.commit()
    return found.id


def new(text_: str, refs: list[str], kind: str = "logic_change") -> NewSuggestion:
    cites = [{"ref": r, "kind": "line_item", "label": r, "parent": "M"} for r in refs]
    return NewSuggestion(text=text_, change_type=kind, why="w", cites=cites)  # pyright: ignore[reportArgumentType]


async def test_the_code_and_module_reads_are_project_scoped(db: Sessions) -> None:
    ids = await loaded(db)
    other = await seed(db, "other")
    async with db() as s:
        files = await suggestions.code_files(s, ids[1])
        stored = await plan.plan_graph(s, ids[1])
        assert await suggestions.code_files(s, other[1]) == []
    (only,) = files
    assert (only.ref, only.churn_365d, only.fix_commits_365d) == ("a/r:x.py", 3, None)
    assert [(f.ref, f.signature, f.call_sites) for f in only.symbols] == [
        ("a/r:x.py#pay", "def pay(deal)", 2)
    ]
    assert sorted(m.name for m in stored.modules) == [
        "CALC Commission",
        "DAT Sales",
        "REP Totals",
    ]
    async with db() as s:
        refs = {"a/r:x.py", stored.modules[0].ref, "gone"}
        assert await suggestions.live_refs(s, ids[1], refs) == refs - {"gone"}
        assert await suggestions.live_refs(s, other[1], refs) == set()


async def test_replace_keeps_used_and_dismissed_and_never_brings_one_back(
    db: Sessions,
) -> None:
    ids = await loaded(db)
    first, second = await run_id(db, ids), await run_id(db, ids)
    li = f"{MODEL}:line_item/"
    snap: dict[str, JsonValue] = {"c:r": "v1"}
    async with db() as s:
        await suggestions.replace(
            s,
            org_id=ids[0],
            project_id=ids[1],
            agent_run_id=first,
            snapshot=snap,
            new=[new("a", [f"{li}i1"]), new("b", [f"{li}i3"]), new("c", [f"{li}i5"])],
        )
        a, b, _ = await suggestions.listed(s, ids[1])
        assert await suggestions.mark_used(s, ids[1], a.id)
        assert await suggestions.dismiss(s, ids[1], b.id)
        assert not await suggestions.dismiss(s, uuid.uuid4(), b.id)
        dropped = await suggestions.replace(
            s,
            org_id=ids[0],
            project_id=ids[1],
            agent_run_id=second,
            snapshot={"c:r": "v2"},
            new=[
                new("b again", [f"{li}i3"]),  # same type and cites: stays gone
                new("b as a value", [f"{li}i3"], "config_value"),
            ],
        )
        await s.commit()
        assert dropped == 1
        assert [x.text for x in await suggestions.listed(s, ids[1])] == ["b as a value"]
        assert await suggestions.stored_snapshot(s, ids[1]) == {"c:r": "v2"}
        assert await suggestions.last_run(s, ids[1], "LOGIQ") is None
        last = await suggestions.last_run(s, ids[1], "LOGIQ.suggester")
        assert last is not None
        assert (last[0].id, last[1]) == (second, True)
        assert await suggestions.undismiss(s, ids[1], b.id)
        assert "b" in [x.text for x in await suggestions.listed(s, ids[1])]


def test_0008_round_trips_with_a_run_that_has_no_cr(schema_url: str) -> None:
    engine = create_engine(schema_url, poolclass=NullPool)
    with engine.begin() as c:
        alembic(c, "head")
        c.execute(
            text(
                "INSERT INTO org (id, slug, name) VALUES (gen_random_uuid(), 'k', 'K');"
                "INSERT INTO project (id, org_id, slug, name)"
                " SELECT gen_random_uuid(), id, 'p', 'P' FROM org;"
                "INSERT INTO agent_run (id, org_id, project_id, agent, version, model)"
                " SELECT gen_random_uuid(), org_id, id, 'LOGIQ', '0.3.0', 'everyday'"
                " FROM project;"
                "INSERT INTO suggestion (id, org_id, project_id, text, change_type, why,"
                " agent_run_id) SELECT gen_random_uuid(), r.org_id, r.project_id, 't',"
                " 'logic_change', 'w', r.id FROM agent_run r"
            )
        )
        assert c.scalar(text("SELECT count(*) FROM suggestion")) == 1
        c.execute(text("DELETE FROM project"))  # its run and its suggestion go with it
        assert c.scalar(text("SELECT count(*) FROM agent_run")) == 0
        c.execute(
            text(
                "INSERT INTO project (id, org_id, slug, name)"
                " SELECT gen_random_uuid(), id, 'p', 'P' FROM org;"
                "INSERT INTO agent_run (id, org_id, project_id, agent, version, model)"
                " SELECT gen_random_uuid(), org_id, id, 'LOGIQ', '0.3.0', 'everyday'"
                " FROM project"
            )
        )
        alembic(c, "0007", down=True)
        assert c.scalar(text("SELECT count(*) FROM agent_run")) == 0
        assert "suggestion" not in inspect(c).get_table_names()
        assert "from_suggestion_id" not in {
            x["name"] for x in inspect(c).get_columns("cr")
        }
        alembic(c, "head")
