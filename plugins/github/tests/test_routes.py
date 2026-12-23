"""GitHub through the API (ADR 0003 §4), against Postgres and the synthetic GitHub: the
GitHub-specific parts only (the grant, every installation, connect at the install page
and its returns, GitHub's rotating refresh). Core's own tests prove the token rules,
isolation and no-leak."""

from datetime import UTC, datetime
from urllib.parse import parse_qs, urlsplit

import pytest
from httpx import AsyncClient, Response

from core.api.tests.conftest import Api, bearer
from core.db.repos import connections
from core.db.rows import NewTokens
from core.db.testing import Sessions
from plugins.github.tests.fake import APP_SLUG, USER, FakeGithub

pytestmark = [pytest.mark.anyio, pytest.mark.integration]
ORG = {"slug": "kestrel", "name": "Kestrel Co"}
CALLBACK = "/api/integrations/github/callback"


async def ready(api: Api) -> tuple[AsyncClient, dict[str, str], str]:
    http = await api()
    ada = await bearer(http, "ada")
    await http.put("/api/org", json=ORG, headers=ada)
    created = await http.post("/api/projects", json={"name": "Comp"}, headers=ada)
    return http, ada, str(created.json()["id"])


INSTALL = f"/apps/{APP_SLUG}/installations/new"
AUTHORIZE = "/login/oauth/authorize"
INSTALLED = {"installation_id": "81234567", "setup_action": "install"}
UPDATED = {"installation_id": "81234567", "setup_action": "update"}


async def start(http: AsyncClient, ada: dict[str, str], pid: str) -> str:
    """Connect, reconnect or connect again: GitHub's install page, carrying state."""
    response = await http.post(
        f"/api/projects/{pid}/integrations/github/connect", headers=ada
    )
    url = urlsplit(response.json()["redirect_url"])
    assert (url.netloc, url.path) == ("github.com", INSTALL)
    return parse_qs(url.query)["state"][0]


def sent_to(response: Response) -> tuple[str, str, str]:
    """Where the callback sent the browser on, and the state it carries."""
    url = urlsplit(response.headers["location"])
    return url.netloc, url.path, parse_qs(url.query).get("state", [""])[0]


async def rows(
    http: AsyncClient, ada: dict[str, str], pid: str
) -> list[dict[str, object]]:
    listed: list[dict[str, object]] = (
        await http.get(f"/api/projects/{pid}/connections", headers=ada)
    ).json()
    return listed


async def back(http: AsyncClient, ada: dict[str, str], **params: str) -> Response:
    response = await http.get(CALLBACK, params=params, headers=ada)
    assert response.status_code == 302
    return response


async def connected(
    http: AsyncClient, ada: dict[str, str], pid: str
) -> dict[str, object]:
    state = await start(http, ada, pid)
    done = await back(http, ada, state=state, code="code-ada", **INSTALLED)
    assert "error" not in done.headers["location"]
    (row,) = await rows(http, ada, pid)
    return row


async def expire(db: Sessions, connection_id: object) -> None:
    """The stored access token is at its end, as eight hours later."""
    async with db() as session:
        stored = await connections.read_tokens(session, connection_id)  # type: ignore[arg-type]
        assert stored is not None
        assert stored.access_token is not None
        await connections.store_tokens(
            session,
            connection_id,  # type: ignore[arg-type]
            NewTokens(
                access_token=stored.access_token,
                expires_at=datetime.now(UTC),
                refresh_token=None,
                refresh_expires_at=None,
            ),
        )
        await session.commit()


async def test_connect_stores_the_users_grant_and_reads_every_installation(
    api: Api, github: FakeGithub
) -> None:
    http, ada, pid = await ready(api)
    row = await connected(http, ada, pid)
    assert (row["account"], row["health"], row["created_by"]) == (
        USER["login"],
        "ok",
        "ada",
    )
    assert row["manage_url"] == f"https://github.com/apps/{APP_SLUG}/installations/new"
    refreshed = await http.post(
        f"/api/projects/{pid}/connections/{row['id']}/refresh", headers=ada
    )
    assert refreshed.status_code == 200
    body = refreshed.json()
    assert body["health"] == "ok"
    assert [r["ref"] for r in body["resources"]] == [
        "kestrel-co/erpnext",
        "kestrel-co/frappe",
        "kestrel-labs/handbook",
    ]
    assert github.refreshed_with == []  # a fresh token is used as stored


async def test_a_reconnect_on_the_configure_page_stores_the_new_grant(
    api: Api, github: FakeGithub
) -> None:
    """Already installed: GitHub's install page configures the installation, and its
    "Redirect on update" return carries a code and our state."""
    http, ada, pid = await ready(api)
    row = await connected(http, ada, pid)
    github.codes.add("code-again")
    state = await start(http, ada, pid)
    done = await back(http, ada, state=state, code="code-again", **UPDATED)
    assert "error" not in done.headers["location"]
    (again,) = await rows(http, ada, pid)
    assert (again["id"], again["account"]) == (row["id"], USER["login"])


@pytest.mark.parametrize(
    "returned",
    [
        pytest.param({"code": "code-ada"}, id="state-dropped-on-install"),
        pytest.param({"code": "code-ada"} | UPDATED, id="state-dropped-on-update"),
        pytest.param({"state": "ours"}, id="setup-url-return-without-code"),
        pytest.param({"state": "ours"} | UPDATED, id="setup-url-update-without-code"),
    ],
)
async def test_a_return_without_state_or_code_authorizes_once_then_stores(
    api: Api, github: FakeGithub, returned: dict[str, str]
) -> None:
    http, ada, pid = await ready(api)
    state = await start(http, ada, pid)
    params = {"setup_action": "install", "installation_id": "81234567"} | returned
    if params.get("state") == "ours":
        params["state"] = state
    host, path, fresh = sent_to(await back(http, ada, **params))
    assert (host, path) == ("github.com", AUTHORIZE)
    assert fresh not in {"", state}
    assert await rows(http, ada, pid) == []  # the code, if any, was discarded
    done = await back(http, ada, state=fresh, code="code-ada")
    assert "error" not in done.headers["location"]
    assert len(await rows(http, ada, pid)) == 1


async def test_nothing_installed_after_the_install_page_is_not_installed(
    api: Api, github: FakeGithub
) -> None:
    """The user signed in but installed nothing: no second trip to GitHub (G7)."""
    http, ada, pid = await ready(api)
    github.installations = []
    state = await start(http, ada, pid)
    done = await back(http, ada, state=state, code="code-ada")
    assert parse_qs(urlsplit(done.headers["location"]).query)["error"] == [
        "not_installed"
    ]
    assert await rows(http, ada, pid) == []


async def test_an_expired_token_is_refreshed_before_the_call(
    api: Api, db: Sessions, github: FakeGithub
) -> None:
    http, ada, pid = await ready(api)
    row = await connected(http, ada, pid)
    await expire(db, row["id"])
    used = await http.post(
        f"/api/projects/{pid}/connections/{row['id']}/refresh", headers=ada
    )
    assert used.json()["health"] == "ok"
    assert len(github.refreshed_with) == 1
