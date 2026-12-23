"""The business profile routes (ADR 0002 §2), against Postgres."""

import hashlib

import pytest
from httpx import AsyncClient

from core.api.tests.conftest import Api, bearer

pytestmark = [pytest.mark.anyio, pytest.mark.integration]
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
ORG = {"slug": "kestrel", "name": "Kestrel Co"}


async def admin(api: Api) -> tuple[AsyncClient, dict[str, str]]:
    http = await api()
    return http, await bearer(http, "ada")


async def test_the_org_is_created_once_and_seeds_every_built_in_user(api: Api) -> None:
    http, ada = await admin(api)
    assert (await http.get("/api/org", headers=ada)).status_code == 404
    assert (await http.get("/api/people", headers=ada)).json() == []

    created = await http.put("/api/org", json=ORG, headers=ada)
    assert created.status_code == 200
    org = created.json()
    assert (org["slug"], org["has_logo"]) == ("kestrel", False)
    assert "domains" not in org  # departments are their own list (ADR 0014)

    people = {
        p["login"]: p for p in (await http.get("/api/people", headers=ada)).json()
    }
    assert sorted(people) == ["ada", "eli", "val"]
    assert people["eli"]["app_role"] == "editor"
    assert not {"stakeholder_roles", "domains"} & set(people["eli"])
    assert people["val"]["last_seen_at"] is None

    renamed = await http.put("/api/org", json=ORG | {"name": "Kestrel"}, headers=ada)
    assert (renamed.json()["id"], renamed.json()["name"]) == (org["id"], "Kestrel")


async def test_status_upserts_the_caller_with_identity_and_app_role_only(
    api: Api,
) -> None:
    http, ada = await admin(api)
    eli = await bearer(http, "eli")
    status = await http.get("/api/auth/status", headers=eli)
    assert "stakeholderRoles" not in status.json()  # auth gives no roles (ADR 0014)

    await http.put("/api/org", json=ORG, headers=ada)
    await http.get("/api/auth/status", headers=eli)
    eli_row = next(
        p
        for p in (await http.get("/api/people", headers=ada)).json()
        if p["login"] == "eli"
    )
    assert (eli_row["app_role"], eli_row["last_seen_at"] is not None) == (
        "editor",
        True,
    )
    for old in ({"stakeholder_roles": ["cio"]}, {"domains": ["finance"]}):
        refused = await http.patch(
            f"/api/people/{eli_row['id']}", json=old, headers=ada
        )
        assert refused.status_code == 422, old


async def test_identities_store_an_email_as_its_hash_only(api: Api) -> None:
    http, ada = await admin(api)
    await http.put("/api/org", json=ORG, headers=ada)
    person = (await http.get("/api/people", headers=ada)).json()[0]
    digest = hashlib.sha256(b"ada@kestrel.example").hexdigest()

    patched = await http.patch(
        f"/api/people/{person['id']}",
        json={"identities": {"toy": "ada-k", "email": " Ada@Kestrel.example "}},
        headers=ada,
    )
    assert patched.json()["identities"] == {"toy": "ada-k", "email": digest}
    again = await http.patch(
        f"/api/people/{person['id']}",
        json={"identities": patched.json()["identities"]},
        headers=ada,
    )
    assert again.json()["identities"]["email"] == digest  # not hashed twice

    too_many = {f"plugin_{n}": "x" for n in range(11)}
    for bad in (
        {"email": "not-an-address"},
        {"Bad Key": "x"},
        {"toy": " "},
        {"toy": "x" * 201},
        too_many,
    ):
        response = await http.patch(
            f"/api/people/{person['id']}", json={"identities": bad}, headers=ada
        )
        assert response.status_code == 422


async def test_identities_merge_per_key_and_null_deletes_one(api: Api) -> None:
    """ADR 0011 §6's "This is…" sets one key: the others stay; ``null`` deletes; the
    cap counts the merged result; admins only."""
    http, ada = await admin(api)
    await http.put("/api/org", json=ORG, headers=ada)
    person = (await http.get("/api/people", headers=ada)).json()[0]
    url = f"/api/people/{person['id']}"
    digest = hashlib.sha256(b"ada@kestrel.example").hexdigest()
    first = {"github": "ada-k", "email": "ada@kestrel.example"}
    await http.patch(url, json={"identities": first}, headers=ada)
    merged = await http.patch(url, json={"identities": {"tracker": "x"}}, headers=ada)
    assert merged.json()["identities"] == {
        "github": "ada-k",
        "email": digest,
        "tracker": "x",
    }
    dropped = await http.patch(url, json={"identities": {"github": None}}, headers=ada)
    assert dropped.json()["identities"] == {"email": digest, "tracker": "x"}
    many = {f"plugin_{n}": "x" for n in range(9)}  # 9 + 2 held: past the cap of 10
    refused = await http.patch(url, json={"identities": many}, headers=ada)
    assert refused.status_code == 422
    kept = (await http.get("/api/people", headers=ada)).json()[0]["identities"]
    assert kept == {"email": digest, "tracker": "x"}  # the refused merge rolled back
    eli = await bearer(http, "eli")
    assert (
        await http.patch(url, json={"identities": {"tracker": "y"}}, headers=eli)
    ).status_code == 403
    seen = (await http.get("/api/people", headers=eli)).json()
    assert seen
    assert all(p["identities"] == {} for p in seen)  # admins only
    assert seen[0]["display_name"] == person["display_name"]


async def test_patching_a_missing_person_is_404(api: Api) -> None:
    http, ada = await admin(api)
    await http.put("/api/org", json=ORG, headers=ada)
    missing = await http.patch(
        "/api/people/00000000-0000-7000-8000-000000000000", json={}, headers=ada
    )
    assert missing.status_code == 404


async def test_the_logo_round_trips_and_only_images_are_accepted(api: Api) -> None:
    http, ada = await admin(api)
    assert (
        await http.put("/api/org/logo", content=PNG, headers=ada)
    ).status_code == 404
    await http.put("/api/org", json=ORG, headers=ada)

    stored = await http.put("/api/org/logo", content=PNG, headers=ada)
    assert stored.status_code == 204
    logo = await http.get("/api/org/logo", headers=ada)
    assert (logo.content, logo.headers["content-type"]) == (PNG, "image/png")
    assert logo.headers["x-content-type-options"] == "nosniff"
    assert (await http.get("/api/org", headers=ada)).json()["has_logo"] is True

    svg = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
    assert (
        await http.put("/api/org/logo", content=svg, headers=ada)
    ).status_code == 415
    big = PNG + b"\x00" * (256 * 1024)
    assert (
        await http.put("/api/org/logo", content=big, headers=ada)
    ).status_code == 413
    webp = b"RIFF\x00\x00\x00\x00WEBPVP8 "
    assert (
        await http.put("/api/org/logo", content=webp, headers=ada)
    ).status_code == 204


async def test_the_server_makes_slugs_and_names_are_unique(api: Api) -> None:
    """ADR 0014 §1: the slug comes from the name (NFKD, ASCII, ``-`` runs, ``-2`` on a
    clash) and never changes; a name is unique trimmed and in any case."""
    http, ada = await admin(api)
    project = {"name": "Sales Comp 2027"}
    assert (
        await http.post("/api/projects", json=project, headers=ada)
    ).status_code == 409  # no org yet
    await http.put("/api/org", json=ORG, headers=ada)

    created = await http.post("/api/projects", json=project, headers=ada)
    assert (created.status_code, created.json()["slug"]) == (201, "sales-comp-2027")
    second = await http.post(
        "/api/projects", json={"name": "Sales-Comp: 2027!"}, headers=ada
    )
    assert second.json()["slug"] == "sales-comp-2027-2"
    odd = await http.post("/api/projects", json={"name": "Ünïcode ✓"}, headers=ada)
    blank = await http.post("/api/projects", json={"name": "✓✓"}, headers=ada)
    assert (odd.json()["slug"], blank.json()["slug"]) == ("unicode", "project")

    clash = await http.post(
        "/api/projects", json={"name": " sales comp 2027 "}, headers=ada
    )
    assert clash.status_code == 409
    assert clash.json()["detail"] == "There's already a project called sales comp 2027"
    url = f"/api/projects/{second.json()['id']}"
    renamed = await http.patch(url, json={"name": "SALES COMP 2027"}, headers=ada)
    assert renamed.status_code == 409
    ok = await http.patch(url, json={"name": "Comp"}, headers=ada)
    assert (ok.json()["name"], ok.json()["slug"]) == ("Comp", "sales-comp-2027-2")
    for bad in (
        http.post("/api/projects", json={"slug": "x", "name": "x"}, headers=ada),
        http.patch(url, json={"slug": "comp"}, headers=ada),
        http.post("/api/projects", json={"name": "x" * 61}, headers=ada),
        http.patch(url, json={"name": "x" * 61}, headers=ada),
    ):
        assert (await bad).status_code == 422
    listed = (await http.get("/api/projects", headers=ada)).json()
    assert [p["slug"] for p in listed] == [
        "project",
        "sales-comp-2027",
        "sales-comp-2027-2",
        "unicode",
    ]


async def test_whoever_creates_a_project_is_its_owner_for_everyone(api: Api) -> None:
    """The user, 27 Nov: the business profile names whom to ask about a project. The
    owner is the person who created it; a rename keeps them; every role reads it."""
    http, ada = await admin(api)
    await http.put("/api/org", json=ORG, headers=ada)
    created = await http.post("/api/projects", json={"name": "Comp"}, headers=ada)
    owner = created.json()["owner"]
    assert (owner["login"], set(owner)) == ("ada", {"id", "login", "display_name"})
    url = f"/api/projects/{created.json()['id']}"
    renamed = await http.patch(url, json={"name": "Comp FY27"}, headers=ada)
    assert renamed.json()["owner"] == owner
    viewer = await bearer(http, "val")
    (listed,) = (await http.get("/api/projects", headers=viewer)).json()
    assert listed["owner"] == owner


@pytest.mark.parametrize("user", ["eli", "val"])
async def test_only_admins_write_the_profile(api: Api, user: str) -> None:
    http, ada = await admin(api)
    await http.put("/api/org", json=ORG, headers=ada)
    person = (await http.get("/api/people", headers=ada)).json()[0]
    project = (await http.post("/api/projects", json={"name": "P"}, headers=ada)).json()
    other = await bearer(http, user)
    writes = [
        ("PUT", "/api/org", {"json": ORG}),
        ("PUT", "/api/org/logo", {"content": PNG}),
        ("PATCH", f"/api/people/{person['id']}", {"json": {"display_name": "X"}}),
        ("POST", "/api/projects", {"json": {"name": "Q"}}),
        ("PATCH", f"/api/projects/{project['id']}", {"json": {"name": "Q"}}),
    ]
    for method, path, body in writes:
        response = await http.request(method, path, headers=other, **body)  # type: ignore[arg-type]
        assert response.status_code == 403, (method, path)
    for path in ("/api/org", "/api/people", "/api/projects", "/api/org/logo"):
        assert (await http.get(path, headers=other)).status_code in {200, 404}
