import json

import pytest
from pydantic import ValidationError

from core.api.auth.config import AuthSettings
from core.api.auth.tests.support import USERS, VENDOR, settings


def test_an_old_env_with_stakeholder_roles_still_parses() -> None:
    """ADR 0014 §1: ``stakeholderRoles`` and ``groupStakeholderMap`` stay declared and
    are never read, so an old ``.env`` boots; a typo'd key still fails (below)."""
    parsed = settings(ui_auth_users_json=USERS, custom_auth=VENDOR)
    assert parsed.ui_auth_users_json["eli"].role == "editor"
    assert parsed.custom_auth is not None


def test_nothing_set_turns_auth_off_in_development() -> None:
    assert settings().mode == "off"


@pytest.mark.parametrize(
    "users",
    [
        {"x": {"password": "pw"}},  # no role
        {"x": {"password": "pw", "role": "owner"}},  # unknown role
        {"x": {"role": "admin"}},  # no password
        {"x": "pw"},  # a bare password, not an object
        {"x": {"password": "pw", "role": "admin", "colour": "red"}},  # typo'd key
    ],
)
def test_malformed_users_fail_at_boot(users: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        settings(ui_auth_users_json=users)


def test_auth_is_required_outside_development() -> None:
    with pytest.raises(ValidationError, match="Auth is required"):
        settings(environment="production")
    assert (
        settings(environment="production", ui_auth_users_json=USERS).mode == "builtin"
    )


@pytest.mark.parametrize("environment", ["dev", "demo", "production"])
def test_deployed_environments_are_never_treated_as_local(environment: str) -> None:
    """GCP's ``dev`` and ``demo`` are deployed: auth is required at boot (so it is never
    off, and nobody is an admin by default) and cookies are Secure."""
    with pytest.raises(ValidationError, match="Auth is required"):
        settings(environment=environment)
    deployed = settings(environment=environment, ui_auth_users_json=USERS)
    assert not deployed.is_local
    assert deployed.mode == "builtin"
    assert deployed.cookie_secure


def test_vendor_urls_must_be_https_outside_development() -> None:
    plain = VENDOR | {"sessionUrl": "http://sso.internal/session"}
    with pytest.raises(ValidationError, match="https"):
        settings(environment="production", custom_auth=plain)
    assert settings(environment="development", custom_auth=plain).mode == "custom"


@pytest.mark.parametrize(
    "broken",
    [
        {k: v for k, v in VENDOR.items() if k != "loginUrl"},
        VENDOR | {"groupRoleMap": {}},
        VENDOR | {"groupRoleMap": {"g": "owner"}},
    ],
)
def test_malformed_custom_auth_fails_at_boot(broken: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        settings(custom_auth=broken)


def test_custom_auth_wins_over_users() -> None:
    assert settings(ui_auth_users_json=USERS, custom_auth=VENDOR).mode == "custom"


def test_cookie_secure_follows_environment_unless_set() -> None:
    assert settings(environment="production", ui_auth_users_json=USERS).cookie_secure
    assert not settings(ui_auth_users_json=USERS).cookie_secure
    assert settings(ui_auth_users_json=USERS, ui_auth_cookie_secure=True).cookie_secure


def test_changing_any_user_rotates_the_token_secret() -> None:
    before = settings(ui_auth_users_json=USERS).token_secret
    changed = USERS | {"val": {"password": "new", "role": "viewer"}}
    assert settings(ui_auth_users_json=changed).token_secret != before


def test_reads_json_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("UI_AUTH_USERS_JSON", json.dumps(USERS))
    monkeypatch.setenv("UI_AUTH_SESSION_TTL_SECONDS", "900")
    monkeypatch.setenv("CUSTOM_AUTH", "")  # empty means unset
    parsed = AuthSettings()
    assert (parsed.mode, parsed.ui_auth_session_ttl_seconds) == ("builtin", 900)
