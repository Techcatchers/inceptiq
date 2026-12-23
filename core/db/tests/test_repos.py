"""Repository semantics the routes rely on (ADR 0002 §1 and §2), against Postgres."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
import time_machine
from pydantic import SecretStr
from sqlalchemy import text
from structlog.testing import capture_logs

from core.db import (
    ConflictError,
    dispose_engine,
    get_session,
    init_engine,
    session_scope,
)
from core.db.repos import business_users, connections, departments, profile
from core.db.rows import (
    HealthCheck,
    IntegrationScope,
    NewConnection,
    NewTokens,
    StorageError,
)
from core.db.testing import Sessions
from inceptiq_sdk import Resource

pytestmark = [pytest.mark.anyio, pytest.mark.integration]
LATER = datetime(2026, 11, 13, 17, 0, tzinfo=UTC)
NEW = NewConnection(
    plugin_version="0.1.0",
    external_id="u-ada",
    account="ada@toy.example",
    config={"account_id": "u-ada"},
    scopes=["accounts.read"],
    manage_url=None,
    tenant="tenant-1",
    access_token=SecretStr("at-1"),
    refresh_token=SecretStr("rt-1"),
    expires_at=LATER,
    refresh_expires_at=None,
)


async def test_ensure_person_mirrors_the_role_and_finds_a_business_user(
    db: Sessions,
) -> None:
    """ADR 0014 §1: the login matches in any case, so the first sign-in finds the
    person an admin added (``app_role`` null) and sets their app role."""
    async with db() as session:
        assert (
            await profile.ensure_person(
                session, login="eli", app_role="editor", seen=True
            )
            is None
        )  # no org yet
        org, _ = await profile.put_org(session, slug="kestrel", name="Kestrel")
        project = await profile.create_project(session, name="Comp")
        finance, _ = await departments.create_department(session, org.id, "Finance")
        added = await business_users.add_business_user(
            session, org.id, project.id, " Eli ", [(finance.id, True)], added_by="ada"
        )
        assert (added.login, added.app_role, added.last_seen_at) == ("Eli", None, None)
        seeded = await profile.ensure_person(
            session, login="eli", app_role="editor", seen=False
        )
        assert seeded is not None
        assert (seeded.id, seeded.app_role, seeded.last_seen_at) == (
            added.person_id,
            "editor",
            None,
        )

        seen = await profile.ensure_person(
            session, login="ELI", app_role="admin", seen=True
        )
        assert seen is not None
        assert (seen.id, seen.app_role) == (seeded.id, "admin")
        assert seen.last_seen_at is not None
        assert [p.login for p in await profile.list_people(session, org.id)] == ["Eli"]

        again = await profile.ensure_person(
            session, login="eli", app_role="admin", seen=False
        )
        assert again is not None
        assert again.last_seen_at == seen.last_seen_at  # an unseen upsert keeps it


async def test_a_project_has_one_connection_per_plugin_and_a_reconnect_keeps_its_scope(
    db: Sessions,
) -> None:
    async with db() as session:
        org, _ = await profile.put_org(session, slug="kestrel", name="Kestrel")
        project = await profile.create_project(session, name="Comp")
        first = await connections.upsert_connection(
            session,
            project_id=project.id,
            plugin_id="toy",
            new=NEW,
            created_by="ada",
        )
        assert first.org_id == org.id  # the project's org
        assert (first.health, first.enabled, first.scope) == (
            "ok",
            False,
            IntegrationScope(),
        )
        scoped = await connections.put_scope(
            session,
            project.id,
            first.id,
            scope=IntegrationScope(all=True),
            enabled=True,
        )
        assert scoped is not None
        await connections.mark_needs_reconnect(session, first.id, "refused")
        bob = NEW.model_copy(
            update={"account": "bob@toy.example", "access_token": SecretStr("at-2")}
        )
        again = await connections.upsert_connection(
            session,
            project_id=project.id,
            plugin_id="toy",
            new=bob,
            created_by="bea",
        )
        assert (again.id, again.account, again.created_by, again.health) == (
            first.id,
            "bob@toy.example",
            "bea",
            "ok",
        )
        assert (again.scope.all, again.enabled) == (True, True)
        assert await connections.find_connection(session, project.id, "toy") == again

        now = datetime.now(UTC)
        granted = [Resource(ref="AC-1", name="Account One")]
        await connections.record_health(
            session,
            project.id,
            first.id,
            HealthCheck(health="ok", detail="", checked_at=now, resources=granted),
        )
        failed = await connections.record_health(
            session,
            project.id,
            first.id,
            HealthCheck(health="failed", detail="suspended", checked_at=now),
        )
        assert failed is not None
        assert (failed.health, failed.resources) == ("failed", granted)  # kept
        assert await connections.delete_connection(session, project.id, first.id)
        assert not await connections.delete_connection(session, project.id, first.id)


async def test_tokens_are_read_stored_and_never_on_a_row(db: Sessions) -> None:
    async with db() as session:
        await profile.put_org(session, slug="kestrel", name="Kestrel")
        project = await profile.create_project(session, name="Comp")
        row = await connections.upsert_connection(
            session,
            project_id=project.id,
            plugin_id="toy",
            new=NEW,
            created_by="ada",
        )
        assert "at-1" not in str(row.model_dump())
        stored = await connections.read_tokens(session, row.id)
        assert stored is not None
        assert (stored.access_token, stored.refresh_token, stored.expires_at) == (
            SecretStr("at-1"),
            SecretStr("rt-1"),
            LATER,
        )
        assert "at-1" not in repr(stored)
        await connections.store_tokens(
            session,
            row.id,
            NewTokens(
                access_token=SecretStr("at-2"),
                expires_at=LATER,
                refresh_token=None,
                refresh_expires_at=None,
            ),
        )
        kept = await connections.lock_tokens(session, row.id)
        assert kept is not None
        assert (kept.access_token, kept.refresh_token) == (
            SecretStr("at-2"),
            SecretStr("rt-1"),  # a refresh without a new one keeps it
        )
        await connections.mark_needs_reconnect(session, row.id, "refused")
        dead = await connections.read_tokens(session, row.id)
        assert dead is not None
        assert dead.health == "needs_reconnect"
        assert await connections.read_tokens(session, uuid.uuid7()) is None


async def test_sessions_need_the_engine_and_session_scope_commits(db_url: str) -> None:
    with pytest.raises(RuntimeError, match="init_engine"):
        await anext(get_session())
    with pytest.raises(ValueError, match="postgresql"):
        init_engine("sqlite:///nope.db")
    init_engine(db_url)
    try:
        async with session_scope() as session:
            assert await profile.get_org(session) is None
    finally:
        await dispose_engine()


async def test_lookups_by_id_are_filtered_by_org_and_project(db: Sessions) -> None:
    async with db() as session:
        await profile.put_org(session, slug="kestrel", name="Kestrel")
        project = await profile.create_project(session, name="Comp")
        row = await connections.upsert_connection(
            session,
            project_id=project.id,
            plugin_id="toy",
            new=NEW,
            created_by="ada",
        )
        person = await profile.ensure_person(
            session, login="eli", app_role="editor", seen=False
        )
        assert person is not None
        other = uuid.uuid7()
        check = HealthCheck(health="ok", detail="", checked_at=datetime.now(UTC))
        assert await connections.get_connection(session, other, row.id) is None
        assert await connections.record_health(session, other, row.id, check) is None
        assert not await connections.delete_connection(session, other, row.id)
        assert await connections.list_connections(session, other) == []
        assert await profile.get_project(session, other, project.id) is None
        assert await profile.patch_project(session, other, project.id, name="X") is None
        assert (
            await profile.patch_person(session, other, person.id, {"display_name": "X"})
            is None
        )
        assert await profile.list_people(session, other) == []
        assert await profile.list_projects(session, other) == []
        assert await connections.get_connection(session, project.id, row.id) == row


async def test_a_second_org_is_a_conflict(
    db: Sessions, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two first PUTs racing: both read "no org", and the unique index on (true)
    refuses the second insert."""
    async with db() as session:
        await profile.put_org(session, slug="kestrel", name="Kestrel")
        await session.commit()

        async def not_yet(_session: object) -> None:
            return None  # what the racing request read before the first committed

        monkeypatch.setattr(profile, "_org_row", not_yet)
        with pytest.raises(ConflictError, match="the org is already taken"):
            await profile.put_org(session, slug="other", name="Other")


async def test_status_writes_last_seen_at_at_most_every_five_minutes(
    db: Sessions,
) -> None:
    async with db() as session:
        await profile.put_org(session, slug="kestrel", name="Kestrel")
        first = await profile.ensure_person(
            session, login="eli", app_role="editor", seen=True
        )
        assert first is not None
        assert first.last_seen_at is not None
        with time_machine.travel(first.last_seen_at + timedelta(minutes=4)):
            soon = await profile.ensure_person(
                session, login="eli", app_role="editor", seen=True
            )
            promoted = await profile.ensure_person(
                session, login="eli", app_role="admin", seen=True
            )
        assert soon is not None
        assert soon.last_seen_at == first.last_seen_at
        assert promoted is not None
        assert promoted.app_role == "admin"  # a role change always writes
        with time_machine.travel(first.last_seen_at + timedelta(minutes=11)):
            later = await profile.ensure_person(
                session, login="eli", app_role="admin", seen=True
            )
        assert later is not None
        assert later.last_seen_at is not None
        assert later.last_seen_at > first.last_seen_at + timedelta(minutes=10)


async def test_only_a_reconnect_clears_needs_reconnect_and_its_request(
    db: Sessions,
) -> None:
    async with db() as session:
        await profile.put_org(session, slug="kestrel", name="Kestrel")
        project = await profile.create_project(session, name="Comp")

        async def connect() -> uuid.UUID:
            row = await connections.upsert_connection(
                session,
                project_id=project.id,
                plugin_id="toy",
                new=NEW,
                created_by="ada",
            )
            return row.id

        cid = await connect()
        assert not await connections.request_reconnect(session, project.id, cid, "val")
        await connections.mark_needs_reconnect(session, cid, "refused")
        now = datetime.now(UTC)
        for health in ("ok", "failed"):  # a later check never overwrites it
            check = HealthCheck(health=health, detail="", checked_at=now)
            after = await connections.record_health(session, project.id, cid, check)
            assert after is not None
            assert after.health == "needs_reconnect"
        assert await connections.request_reconnect(session, project.id, cid, "val")
        assert await connections.request_reconnect(session, project.id, cid, "eli")
        asked = await connections.get_connection(session, project.id, cid)
        assert asked is not None
        assert asked.reconnect_requested_by == "eli"
        assert not await connections.request_reconnect(session, uuid.uuid7(), cid, "x")
        assert await connect() == cid
        cleared = await connections.get_connection(session, project.id, cid)
        assert cleared is not None
        assert (cleared.health, cleared.reconnect_requested_by) == ("ok", None)
        assert cleared.created_at == asked.created_at  # a reconnect keeps it


async def test_a_refused_write_names_the_constraint_and_never_the_tokens(
    db: Sessions,
) -> None:
    """The project is deleted mid-flow: the insert's ``org_id`` comes back null, and
    Postgres's own error would quote the failing row, tokens included."""
    async with db() as session:
        await profile.put_org(session, slug="kestrel", name="Kestrel")
        project = await profile.create_project(session, name="Comp")
        await session.execute(text("DELETE FROM project"))
        with capture_logs() as logged, pytest.raises(StorageError) as caught:
            await connections.upsert_connection(
                session,
                project_id=project.id,
                plugin_id="toy",
                new=NEW,
                created_by="ada",
            )
    error = caught.value
    told = f"{error} {error!r} {error.__cause__} {error.__context__!r} {logged}"
    assert "org_id" in str(error)
    assert (error.__cause__, error.__context__) == (None, None)
    for token in ("at-1", "rt-1"):
        assert token not in told


async def test_a_refused_token_write_never_quotes_the_tokens(db: Sessions) -> None:
    """``store_tokens``'s twin: a check the new tokens fail stands in for any refused
    update, whose ``Failing row contains (…)`` would quote the tokens."""
    async with db() as session:
        await profile.put_org(session, slug="kestrel", name="Kestrel")
        project = await profile.create_project(session, name="Comp")
        row = await connections.upsert_connection(
            session, project_id=project.id, plugin_id="toy", new=NEW, created_by="ada"
        )
        await session.execute(
            text(
                "ALTER TABLE connection ADD CONSTRAINT short_tokens"
                " CHECK (length(access_token) < 5) NOT VALID"
            )
        )
        fresh = NewTokens(
            access_token=SecretStr("at-new"),
            expires_at=LATER,
            refresh_token=SecretStr("rt-new"),
            refresh_expires_at=None,
        )
        with capture_logs() as logged, pytest.raises(StorageError) as caught:
            await connections.store_tokens(session, row.id, fresh)
    error = caught.value
    told = f"{error} {error!r} {error.__cause__} {error.__context__!r} {logged}"
    assert "short_tokens" in str(error)
    assert (error.__cause__, error.__context__) == (None, None)
    for token in ("at-new", "rt-new", "at-1", "rt-1"):
        assert token not in told
