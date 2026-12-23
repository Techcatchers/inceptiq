"""The connect flow's decisions (ADR 0002 §4, ADR 0003 §4), with no database or plugin."""

import uuid
from datetime import UTC, datetime

import pytest
from hypothesis import given
from hypothesis import strategies as st

from core.db.rows import ConnectionRow, IntegrationScope
from core.integrations import service
from core.integrations.service import Stage, Verdict
from inceptiq_sdk import Connection, Health, Mode, Resource

NONCE = "n" * 43
USER, PLUGIN = "ada", "toy"
PROJECT, OTHER_PROJECT = uuid.uuid7(), uuid.uuid7()
KEY = service.server_key("token-secret", b"plugin-credentials-digest")
ORIGIN = "http://localhost:3000"


def state(
    nonce: str = NONCE,
    *,
    stage: Stage = Stage.AUTHORIZE,
    key: bytes = KEY,
    user: str = USER,
    plugin_id: str = PLUGIN,
    project_id: uuid.UUID = PROJECT,
    origin: str = ORIGIN,
) -> str:
    return service.state_for(
        nonce,
        stage=stage,
        key=key,
        user=user,
        plugin_id=plugin_id,
        project_id=project_id,
        origin=origin,
    )


STATE = state()
STATE_INSTALL = state(stage=Stage.INSTALL)
STATE_VERIFY = state(stage=Stage.VERIFY)
AUTHORIZE = service.cookie_value(Stage.AUTHORIZE, PROJECT, NONCE)
INSTALL = service.cookie_value(Stage.INSTALL, PROJECT, NONCE)
VERIFY = service.cookie_value(Stage.VERIFY, PROJECT, NONCE)
RETURN = {"code": "c", "installation_id": "1", "setup_action": "install"}
UPDATE = {"installation_id": "1", "setup_action": "update"}


def judge(params: dict[str, str], cookie: str | None) -> Verdict:
    return service.judge(
        params,
        service.parse_cookie(cookie),
        key=KEY,
        user=USER,
        plugin_id=PLUGIN,
        origin=ORIGIN,
    )


def test_the_cookie_carries_the_stage_the_project_and_the_nonce() -> None:
    parsed = service.parse_cookie(INSTALL)
    assert parsed == service.Cookie(Stage.INSTALL, PROJECT, NONCE)
    for bad in (None, "", "install", f"install.{PROJECT}", f"other.{PROJECT}.n"):
        assert service.parse_cookie(bad) is None
    assert service.parse_cookie(f"install.not-a-uuid.{NONCE}") is None


def test_state_binds_the_key_the_nonce_the_user_the_plugin_and_the_project() -> None:
    assert len(STATE) == 64
    for other in (
        state(user="eve"),
        state(plugin_id="other"),
        state("m" * 43),
        state(key=b"k" * 32),
        state(project_id=OTHER_PROJECT),
        state(origin="https://other.tunnel.example"),
        STATE_INSTALL,
        STATE_VERIFY,
    ):
        assert other != STATE
    assert service.server_key("token-secret", b"other") != KEY
    assert service.server_key("other", b"plugin-credentials-digest") != KEY
    assert service.new_nonce() != service.new_nonce()


@pytest.mark.parametrize(
    ("params", "cookie", "verdict"),
    [
        (RETURN | {"state": STATE_INSTALL}, INSTALL, Verdict.EXCHANGE),
        ({"code": "c", "state": STATE}, AUTHORIZE, Verdict.EXCHANGE),
        ({"code": "c", "state": STATE_VERIFY}, VERIFY, Verdict.EXCHANGE),
        # A state minted for another stage never matches this cookie's.
        ({"code": "c", "state": STATE}, VERIFY, Verdict.STATE),
        ({"code": "c", "state": STATE_INSTALL}, AUTHORIZE, Verdict.STATE),
        # Another project's state never matches this cookie's project.
        (
            {"code": "c", "state": state(project_id=OTHER_PROJECT)},
            AUTHORIZE,
            Verdict.STATE,
        ),
        # The system may drop state on an install return: one re-authorization.
        (RETURN, INSTALL, Verdict.REVERIFY),
        (RETURN | {"state": "forged"}, INSTALL, Verdict.REVERIFY),
        # ... never two: the re-authorization's cookie is a verify one.
        (RETURN, VERIFY, Verdict.STATE),
        (RETURN, AUTHORIZE, Verdict.STATE),
        # A wrong state without setup_action, or no cookie at all: nothing happens.
        ({"code": "c", "state": "forged"}, INSTALL, Verdict.STATE),
        ({"code": "c", "state": STATE}, None, Verdict.STATE),
        (RETURN | {"state": STATE}, None, Verdict.STATE),
        (RETURN | {"state": STATE}, "garbage", Verdict.STATE),
        (RETURN | {"state": STATE}, f"other.{PROJECT}.{NONCE}", Verdict.STATE),
        ({"code": "c"}, INSTALL, Verdict.STATE),
        # Back from the install page with our state but no code (a Setup URL
        # return): authorize once for one.
        (RETURN | {"code": "", "state": STATE_INSTALL}, INSTALL, Verdict.REVERIFY),
        (UPDATE | {"state": STATE_INSTALL}, INSTALL, Verdict.REVERIFY),
        (UPDATE | {"state": STATE_VERIFY}, VERIFY, Verdict.EXCHANGE),
        # Repo access changed on the system with no connect of ours: back to the
        # page, nothing exchanged.
        (UPDATE, None, Verdict.UPDATED),
        (UPDATE | {"code": "c"}, AUTHORIZE, Verdict.UPDATED),
        (UPDATE | {"code": "c"}, VERIFY, Verdict.UPDATED),
        # ... but an update during our install-first connect (the app was already
        # there) re-authorizes once when the system dropped our state.
        (UPDATE | {"code": "c"}, INSTALL, Verdict.REVERIFY),
        (UPDATE | {"code": "c", "state": "forged"}, INSTALL, Verdict.REVERIFY),
        (UPDATE | {"code": "c", "state": STATE_INSTALL}, INSTALL, Verdict.EXCHANGE),
        # The user turned it down, or an org owner must approve it.
        ({"error": "access_denied", "state": STATE}, INSTALL, Verdict.DENIED),
        ({"error": "redirect_uri_mismatch"}, INSTALL, Verdict.UNVERIFIED),
        ({"setup_action": "request", "installation_id": "1"}, INSTALL, Verdict.PENDING),
    ],
)
def test_judge(params: dict[str, str], cookie: str | None, verdict: Verdict) -> None:
    assert judge(params, cookie) is verdict


@given(forged=st.text(min_size=1).filter(lambda s: s != STATE))
def test_no_other_state_ever_earns_an_exchange(forged: str) -> None:
    for params in ({"code": "c", "state": forged}, RETURN | {"state": forged}):
        for cookie in (AUTHORIZE, INSTALL, VERIFY, None):
            assert judge(params, cookie) is not Verdict.EXCHANGE


@given(user=st.text(), plugin_id=st.text(), project_id=st.uuids())
def test_another_users_plugins_or_projects_state_never_earns_an_exchange(
    user: str, plugin_id: str, project_id: uuid.UUID
) -> None:
    if (user, plugin_id, project_id) == (USER, PLUGIN, PROJECT):
        return
    forged = state(user=user, plugin_id=plugin_id, project_id=project_id)
    assert judge({"code": "c", "state": forged}, AUTHORIZE) is not Verdict.EXCHANGE


@given(
    nonce=st.text(
        alphabet="abcdefghijklmnopqrstuvwxyzABCDEFGHIJ0123456789-_", min_size=1
    ),
    guess=st.binary(min_size=1),
)
def test_a_planted_cookie_never_earns_an_exchange(nonce: str, guess: bytes) -> None:
    """Someone who plants ``install.<their nonce>`` (cookie tossing from a sibling
    subdomain, or plain HTTP) knows the nonce but not the server key. Neither the old
    nonce-keyed state nor any other key they try is accepted."""
    if guess == KEY:
        return
    planted = service.cookie_value(Stage.INSTALL, PROJECT, nonce)
    nonce_keyed = state(nonce, key=nonce.encode())
    guessed = state(nonce, key=guess)
    for tried in (nonce_keyed, guessed):
        for params in ({"code": "c", "state": tried}, RETURN | {"state": tried}):
            assert judge(params, planted) is not Verdict.EXCHANGE


def test_shrinking_access_shows_as_missing_and_narrows_nothing() -> None:
    granted = [Resource(ref="o/a", name="a"), Resource(ref="o/c", name="c")]
    scope = IntegrationScope(resources=["o/a", "o/b"])
    assert service.missing(scope, granted) == ["o/b"]
    assert scope.resources == ["o/a", "o/b"]
    assert service.missing(scope, None) == ["o/a", "o/b"]
    assert service.missing(IntegrationScope(all=True), []) == []


@pytest.mark.anyio
async def test_refresh_holds_no_transaction_across_the_network(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The caller's read transaction ends before the plugin is called, and the
    result is written in a fresh one."""
    calls: list[str] = []

    class Session:
        async def commit(self) -> None:
            calls.append("commit")

    class Probe(Connection):
        mode = Mode.RECORDED

        async def health(self) -> Health:
            calls.append("health")
            return Health(ok=True, mode=self.mode)

        async def resources(self) -> list[Resource]:
            calls.append("resources")
            return []

    class Plugins:
        def manifests(self) -> list[object]:
            return []  # no plugin connects by credentials

        async def connection(self, *_args: object, **_kwargs: object) -> Connection:
            return Probe()

    async def record(*_args: object) -> None:
        calls.append("write")

    monkeypatch.setattr(service.repo, "record_health", record)
    row = ConnectionRow(
        id=uuid.uuid7(),
        org_id=uuid.uuid7(),
        project_id=PROJECT,
        plugin_id="toy",
        plugin_version="0.1.0",
        external_id="u-ada",
        account="ada@toy.example",
        config={},
        scopes=[],
        manage_url=None,
        health=None,
        health_detail="",
        checked_at=None,
        resources=None,
        resources_at=None,
        created_by="ada",
        created_at=datetime.now(UTC),
        tenant=None,
        reconnect_requested_by=None,
        reconnect_requested_at=None,
        scope=IntegrationScope(),
        enabled=True,
        sync={},
    )
    await service.refresh(Session(), Plugins(), row)  # type: ignore[arg-type]
    assert calls == ["commit", "health", "resources", "write", "commit"]
