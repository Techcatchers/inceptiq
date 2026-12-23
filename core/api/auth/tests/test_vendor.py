import time

import pytest

from core.api.auth.config import VendorAuthConfig
from core.api.auth.tests.support import VENDOR, jwt
from core.api.auth.vendor import (
    VendorAuth,
    coerce_groups,
    decode_jwt_claims,
    dig,
    identity_from_session,
    map_groups_to_role,
    merge_set_cookies,
)
from core.http import HttpError, HttpResult

pytestmark = pytest.mark.anyio
CFG = VendorAuthConfig.model_validate(VENDOR)


def body(groups: object, *, exp: float | None = None) -> dict[str, object]:
    claims: dict[str, object] = {"groups": groups} | ({"exp": exp} if exp else {})
    return {"session": {"accessToken": jwt(claims), "user": {"email": "sam@acme.test"}}}


class FakeVendor:
    """Answers the session and refresh endpoints and counts the calls."""

    def __init__(self, *results: HttpResult | Exception) -> None:
        self.results = list(results)
        self.calls: list[tuple[str, str, str]] = []

    async def __call__(
        self, method: str, url: str, headers: dict[str, str]
    ) -> HttpResult:
        self.calls.append((method, url, headers["Cookie"]))
        result = self.results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


def test_helpers() -> None:
    assert dig({"a": {"b": 1}}, "a.b") == 1
    assert dig({"a": 1}, "a.b") is None
    assert decode_jwt_claims(jwt({"x": 1})) == {"x": 1}
    assert decode_jwt_claims("nope") is None
    assert coerce_groups(["a", 2]) == ["a", "2"]
    assert coerce_groups("a") == ["a"]
    assert coerce_groups(None) == []
    assert merge_set_cookies("a=1; b=2", ["b=3; Path=/", "c=4"]) == "a=1; b=3; c=4"


def test_highest_role_wins_and_no_match_is_none() -> None:
    roles = CFG.group_role_map
    assert map_groups_to_role(["iq-viewers", "iq-admins"], roles) == "admin"
    assert map_groups_to_role(["iq-viewers"], roles) == "viewer"
    assert map_groups_to_role(["other"], roles) is None


def test_identity_from_session() -> None:
    admin = identity_from_session(CFG, body(["iq-admins", "finance"]))
    assert (admin.status, admin.user, admin.role) == ("ok", "sam@acme.test", "admin")
    assert not hasattr(admin, "stakeholder_roles")  # groupStakeholderMap is unread
    assert identity_from_session(CFG, body("iq-viewers")).role == "viewer"
    roleless = identity_from_session(CFG, body(["other"]))
    assert (roleless.status, roleless.role) == ("ok", None)
    assert (
        identity_from_session(CFG, body(["iq-admins"], exp=time.time() - 5)).status
        == "unauth"
    )
    assert identity_from_session(CFG, {"session": {}}).status == "unauth"


def test_nested_groups_path() -> None:
    cfg = VendorAuthConfig.model_validate(VENDOR | {"groupsPath": "realm.roles"})
    token = jwt({"realm": {"roles": ["iq-editors"]}})
    identity = identity_from_session(cfg, {"session": {"accessToken": token}})
    assert identity.role == "editor"


async def test_resolve_is_cached_per_cookie() -> None:
    fake = FakeVendor(HttpResult(200, body(["iq-editors"])))
    vendor = VendorAuth(CFG, fake)
    assert (await vendor.resolve("s=1")).role == "editor"
    assert (await vendor.resolve("s=1")).role == "editor"
    assert len(fake.calls) == 1


async def test_upstream_errors_are_error_and_never_cached() -> None:
    fake = FakeVendor(
        HttpError("down"), HttpResult(502, {}), HttpResult(200, body(["iq-admins"]))
    )
    vendor = VendorAuth(CFG, fake)
    assert (await vendor.resolve("s=1")).status == "error"
    assert (await vendor.resolve("s=1")).status == "error"
    assert (await vendor.resolve("s=1")).role == "admin"


async def test_refresh_relays_the_rotated_cookie_then_revalidates() -> None:
    fake = FakeVendor(
        HttpResult(200, {}, ["s=2; Path=/; HttpOnly"]),
        HttpResult(200, body(["iq-viewers"])),
    )
    identity, relay = await VendorAuth(CFG, fake).refresh("s=1")
    assert (identity.role, relay) == ("viewer", ["s=2; Path=/; HttpOnly"])
    assert fake.calls[1] == ("GET", CFG.session_url, "s=2")


async def test_refresh_without_a_new_cookie_or_url_stays_unauth() -> None:
    no_cookie = await VendorAuth(CFG, FakeVendor(HttpResult(200, {}))).refresh("s=1")
    assert no_cookie == (no_cookie[0], [])
    assert no_cookie[0].status == "unauth"
    no_url = VendorAuthConfig.model_validate(VENDOR | {"refreshUrl": None})
    assert (await VendorAuth(no_url, FakeVendor()).refresh("s=1"))[0].status == "unauth"
