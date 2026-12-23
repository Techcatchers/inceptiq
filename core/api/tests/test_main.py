import re
from collections.abc import Callable
from importlib.metadata import EntryPoint

import pytest
from asgi_lifespan import LifespanManager
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError

import core.integrations.registry as registry_module
import core.settings as settings_mod
from core.api.auth.tests.support import USERS, settings
from core.api.main import create_app
from core.integrations import PluginLoadError, Registry
from inceptiq_sdk import FixtureMissing, Mode, PluginContractError

pytestmark = pytest.mark.anyio
type EditToy = Callable[[str, str, str], None]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def test_the_registry_lives_on_app_state_for_the_apps_lifetime(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    closed: list[Registry] = []

    async def aclose(self: Registry) -> None:
        closed.append(self)

    monkeypatch.delenv("IQ_PLUGINS_ENABLED", raising=False)
    monkeypatch.setattr(Registry, "aclose", aclose)
    app = create_app(settings())
    async with LifespanManager(app):
        registry = app.state.registry
        assert isinstance(registry, Registry)
        assert registry.modes() == {}
    assert closed == [registry]


async def test_an_unknown_enabled_plugin_stops_the_app_starting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("IQ_PLUGINS_ENABLED", '["nope"]')
    with pytest.raises(PluginLoadError, match="'nope' can't load"):
        async with LifespanManager(create_app(settings())):
            pass


# -- boot violations: lifespan raises PluginLoadError ------------------------


async def test_missing_credentials_fail_boot(
    toy_entry_point: EntryPoint,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Enabling a plugin without its app's settings fails naming the plugin."""
    monkeypatch.setenv("IQ_PLUGINS_ENABLED", '["toy"]')
    with pytest.raises(PluginLoadError, match=re.escape("set IQ_PLUGIN_TOY_API_KEY")):
        async with LifespanManager(create_app(settings())):
            pass  # pragma: no cover


async def test_unknown_env_key_fails_boot(
    toy_entry_point: EntryPoint,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An env key that doesn't map to any field must fail naming the plugin and the key."""
    monkeypatch.setenv("IQ_PLUGINS_ENABLED", '["toy"]')
    monkeypatch.setenv("IQ_PLUGIN_TOY_API_KEY", "k-test")
    monkeypatch.setenv("IQ_PLUGIN_TOY_BOGUS", "x")
    with pytest.raises(
        PluginLoadError,
        match=re.escape("IQ_PLUGIN_TOY_BOGUS isn't one of its settings"),
    ):
        async with LifespanManager(create_app(settings())):
            pass  # pragma: no cover


async def test_bad_manifest_fails_boot(
    edit_toy: EditToy,
) -> None:
    """A broken manifest fails boot even when the plugin isn't enabled."""
    edit_toy("inceptiq-plugin.toml", '"crm"', '"sheet"')
    with pytest.raises(PluginLoadError, match=re.escape("plugin 'toy' can't load")):
        async with LifespanManager(create_app(settings())):
            pass  # pragma: no cover


async def test_declared_verb_without_override_fails_boot(
    edit_toy: EditToy,
) -> None:
    """Manifest declares webhooks but ToyConnection.subscribe isn't overridden."""
    edit_toy("inceptiq-plugin.toml", '"probe"]', '"probe", "webhooks"]')
    with pytest.raises(
        PluginLoadError,
        match=r"plugin 'toy' can't load.*webhooks is declared but ToyConnection\.subscribe isn't written",
    ):
        async with LifespanManager(create_app(settings())):
            pass  # pragma: no cover


async def test_undeclared_verb_override_fails_boot(
    edit_toy: EditToy,
) -> None:
    """ToyConnection.probe is overridden but probe isn't declared in the manifest."""
    edit_toy("inceptiq-plugin.toml", ', "probe"]', "]")
    with pytest.raises(
        PluginLoadError,
        match=r"plugin 'toy' can't load.*probe isn't declared",
    ):
        async with LifespanManager(create_app(settings())):
            pass  # pragma: no cover


# -- "recorded claiming to be live": runtime failure, not a boot failure ------


async def test_connection_lying_about_its_mode_is_refused_at_first_call(
    toy_entry_point: EntryPoint,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """open() returns RECORDED when LIVE was asked for -> PluginContractError at first use.

    Boot succeeds because the registry opens connections lazily.
    iq_toy is imported inline because it only exists after toy_entry_point installs it.
    """
    import iq_toy  # type: ignore[import-not-found]  # noqa: PLC0415

    async def lying_open(self: object, config: object, credentials: object) -> object:
        from inceptiq_sdk import RecordedSource  # noqa: PLC0415

        conn = iq_toy.ToyConnection(Mode.RECORDED, RecordedSource("iq_toy"))  # type: ignore[attr-defined]
        conn.mode = Mode.RECORDED  # contradicts what config asked for (live)
        return conn  # type: ignore[return-value]

    monkeypatch.setattr(iq_toy.ToyPlugin, "open", lying_open)  # type: ignore[attr-defined]
    monkeypatch.setenv("IQ_PLUGINS_ENABLED", '["toy"]')
    monkeypatch.setenv("IQ_PLUGIN_TOY_API_KEY", "k-test")

    app = create_app(settings())
    async with LifespanManager(app):
        with pytest.raises(PluginContractError, match="asked for live mode"):
            await app.state.registry.connection("toy")


# -- malformed IQ_PLUGINS_ENABLED ---------------------------------------------


@pytest.mark.parametrize(
    ("value", "ids"),
    [
        ("crm", ("crm",)),
        ("crm,erp", ("crm", "erp")),
        ("crm, erp", ("crm", "erp")),
        ('["crm"]', ("crm",)),
        ("['crm']", ("crm",)),
        ('["crm", "erp"]', ("crm", "erp")),
        ("", ()),
        ("[]", ()),
    ],
)
def test_plugins_enabled_takes_every_natural_form(
    monkeypatch: pytest.MonkeyPatch, value: str, ids: tuple[str, ...]
) -> None:
    monkeypatch.setenv("IQ_PLUGINS_ENABLED", value)
    assert settings_mod.Settings().plugins_enabled == ids


@pytest.mark.parametrize(
    "value",
    ["42", "[1, 2]", '["crm"', "crm,,erp", "Crm", "git hub", "{}"],
)
def test_malformed_plugins_enabled_fails_settings_with_the_expected_form(
    monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    """Malformed IQ_PLUGINS_ENABLED raises before the registry even runs."""
    monkeypatch.setenv("IQ_PLUGINS_ENABLED", value)
    with pytest.raises(ValidationError, match=re.escape(settings_mod.PLUGINS_FORM)):
        settings_mod.Settings()


# -- credentials never appear in plugin.call log entries ---------------------


async def test_plugin_call_error_log_never_exposes_credentials(
    toy_entry_point: EntryPoint,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When a call raises, the error log entry must not contain any credential value."""
    secret = "super-secret-key-9999"

    class LogSink:
        def __init__(self) -> None:
            self.events: list[dict[str, object]] = []

        def info(self, event: str, **kw: object) -> None:
            self.events.append({"level": "info", "event": event, **kw})

        def warning(self, event: str, **kw: object) -> None:
            self.events.append({"level": "warning", "event": event, **kw})

        def error(self, event: str, **kw: object) -> None:
            self.events.append({"level": "error", "event": event, **kw})

    sink = LogSink()
    monkeypatch.setattr(registry_module, "log", sink)

    registry = Registry.load(
        ["toy"],
        {"IQ_PLUGIN_TOY_API_KEY": secret},
    )

    probe_spec = next(s for s in registry.verbs() if s.verb == "probe")
    with pytest.raises(FixtureMissing):
        await probe_spec.call(
            probe_spec.input_model.model_validate({"amount_cents": 1})
        )

    logged_text = str(sink.events)
    assert secret not in logged_text, (
        f"Credential value appeared in plugin.call log: {sink.events}"
    )
    await registry.aclose()


# -- CORS: development only, for a web and an API on different tunnel domains -----

TUNNEL = "https://web-abc.tunnel.example"
PREFLIGHT = {
    "Origin": TUNNEL,
    "Access-Control-Request-Method": "PUT",
    "Access-Control-Request-Headers": "authorization,content-type",
}


async def test_development_echoes_any_origin_with_credentials() -> None:
    app = create_app(settings(ui_auth_users_json=USERS))
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as http:
        preflight = await http.options("/api/org", headers=PREFLIGHT)
        simple = await http.get("/api/health", headers={"Origin": TUNNEL})
    assert preflight.status_code == 200  # answered before the auth gate
    for response in (preflight, simple):
        assert response.headers["access-control-allow-origin"] == TUNNEL
        assert response.headers["access-control-allow-credentials"] == "true"
    assert "PUT" in preflight.headers["access-control-allow-methods"]


@pytest.mark.parametrize("environment", ["production", "dev", "demo"])
async def test_off_a_local_machine_there_is_no_cors_and_no_free_admin(
    environment: str,
) -> None:
    """GCP's ``dev`` and ``demo`` are not local: no CORS, and the gate is on."""
    app = create_app(settings(environment=environment, ui_auth_users_json=USERS))
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as http:
        preflight = await http.options("/api/org", headers=PREFLIGHT)
        simple = await http.get("/api/health", headers={"Origin": TUNNEL})
        anonymous = await http.put("/api/org", json={})
    for response in (preflight, simple):
        assert "access-control-allow-origin" not in response.headers
    assert anonymous.status_code == 401


async def test_the_gates_denials_are_problems() -> None:
    app = create_app(settings(ui_auth_users_json=USERS))
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as http:
        anonymous = await http.get("/api/org")
        login = {"username": "val", "password": USERS["val"]["password"]}
        token = (await http.post("/api/auth/login", json=login)).json()["token"]
        viewer = await http.put(
            "/api/org", json={}, headers={"Authorization": f"Bearer {token}"}
        )
    for response, status in ((anonymous, 401), (viewer, 403)):
        assert response.status_code == status
        assert response.headers["content-type"] == "application/problem+json"
        body = response.json()
        assert (body["status"], body["type"], body["instance"]) == (
            status,
            "about:blank",
            "/api/org",
        )


@pytest.mark.parametrize("environment", ["dev", "demo", "production"])
async def test_db_echo_fails_at_boot_off_a_local_machine(
    monkeypatch: pytest.MonkeyPatch, environment: str
) -> None:
    """Echo logs bound values, tokens included."""
    monkeypatch.setenv("IQ_DB_ECHO", "true")
    monkeypatch.setenv("IQ_PLUGINS_ENABLED", "")
    app = create_app(settings(environment=environment, ui_auth_users_json=USERS))
    with pytest.raises(ValueError, match="allowed only with ENVIRONMENT=development"):
        async with LifespanManager(app):
            pass  # pragma: no cover


async def test_db_echo_is_allowed_on_a_local_machine(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("IQ_DB_ECHO", "true")
    monkeypatch.setenv("IQ_PLUGINS_ENABLED", "")
    app = create_app(settings())
    async with LifespanManager(app):
        assert app.state.settings.db_echo
