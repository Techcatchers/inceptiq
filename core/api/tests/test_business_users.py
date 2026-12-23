"""Departments and a project's business users (ADR 0014 §1, §6), against Postgres."""

import pytest
from httpx import AsyncClient

from core.api.auth.tests.support import USERS, settings
from core.api.tests.conftest import Api, bearer
from core.logging import captured

pytestmark = [pytest.mark.anyio, pytest.mark.integration]
ORG = {"slug": "kestrel", "name": "Kestrel Co"}


async def started(api: Api) -> tuple[AsyncClient, dict[str, str], str]:
    http = await api()
    ada = await bearer(http, "ada")
    await http.put("/api/org", json=ORG, headers=ada)
    made = await http.post("/api/projects", json={"name": "Comp"}, headers=ada)
    return http, ada, made.json()["id"]


async def test_departments_are_one_list_unique_in_any_case(api: Api) -> None:
    http, ada, _ = await started(api)
    finance = await http.post("/api/departments", json={"name": "Finance"}, headers=ada)
    assert finance.status_code == 201
    again = await http.post("/api/departments", json={"name": " finance "}, headers=ada)
    assert (again.status_code, again.json()["department_id"]) == (
        409,
        finance.json()["id"],
    )
    await http.post("/api/departments", json={"name": "Engineering"}, headers=ada)
    eli = await bearer(http, "eli")
    listed = (await http.get("/api/departments", headers=eli)).json()
    assert [d["name"] for d in listed] == ["Engineering", "Finance"]
    refused = await http.post("/api/departments", json={"name": "HR"}, headers=eli)
    assert refused.status_code == 403
    for verdict in ("None", " ambiguous "):  # the Matcher's verdicts
        named = await http.post("/api/departments", json={"name": verdict}, headers=ada)
        assert named.status_code == 422


async def test_business_users_are_added_changed_and_removed(api: Api) -> None:
    http, ada, project = await started(api)
    finance = (
        await http.post("/api/departments", json={"name": "Finance"}, headers=ada)
    ).json()
    legal = (
        await http.post("/api/departments", json={"name": "Legal"}, headers=ada)
    ).json()
    url = f"/api/projects/{project}/business-users"
    signs = [{"department_id": finance["id"], "signs_off": True}]
    with captured() as lines:
        new = await http.post(
            url, json={"login": " Priya@Acme.TEST ", "departments": signs}, headers=ada
        )
    assert new.status_code == 201, new.text
    priya = new.json()
    assert (priya["login"], priya["app_role"], priya["last_seen_at"]) == (
        "priya@acme.test",  # an email is lowercased
        None,  # not signed in yet
        None,
    )
    assert priya["departments"] == [
        {"department": {"id": finance["id"], "name": "Finance"}, "signs_off": True}
    ]
    added = next(line for line in lines if line["event"] == "business_user.added")
    assert added["attrs"] == {
        "business_user_id": priya["id"],
        "departments": 1,
        "signs_off": 1,
    }
    assert "priya" not in str(lines).lower()  # never a login, an email or a name

    eli = await http.post(
        url,
        json={"login": "ELI", "departments": [{"department_id": legal["id"]}]},
        headers=ada,
    )
    assert (eli.json()["login"], eli.json()["app_role"]) == ("eli", "editor")
    taken = await http.post(
        url, json={"login": "eli", "departments": signs}, headers=ada
    )
    assert taken.status_code == 409
    unknown = [{"department_id": project}]  # a project's ID: not a department
    bads: list[dict[str, object]] = [
        {"login": "kai", "departments": []},
        {"login": "kai", "departments": unknown},
        {"login": "kai lee", "departments": signs},
        {"login": "kai@a@b", "departments": signs},
    ]
    for bad in bads:
        assert (await http.post(url, json=bad, headers=ada)).status_code == 422

    both = [
        {"department_id": finance["id"]},
        {"department_id": legal["id"], "signs_off": True},
    ]
    changed = await http.patch(
        f"{url}/{eli.json()['id']}", json={"departments": both}, headers=ada
    )
    assert [
        (d["department"]["name"], d["signs_off"]) for d in changed.json()["departments"]
    ] == [
        ("Finance", False),
        ("Legal", True),
    ]
    nina = await http.post(
        url,
        json={"login": " Nina.Rossi@Acme.TEST ", "departments": signs},
        headers=ada,
    )
    assert nina.status_code == 201, nina.text
    viewer = await bearer(http, "val")
    listed = (await http.get(url, headers=viewer)).json()
    # a new person's name comes from the login: an email's local part, in words where
    # it holds them, and never the address again (it sits under the name on screen)
    assert [(u["login"], u["person"]["display_name"]) for u in listed] == [
        ("eli", "eli"),
        ("nina.rossi@acme.test", "Nina Rossi"),
        ("priya@acme.test", "priya"),
    ]
    for method, path, body in (
        ("POST", url, {"login": "kai", "departments": signs}),
        ("PATCH", f"{url}/{priya['id']}", {"departments": signs}),
        ("DELETE", f"{url}/{priya['id']}", None),
    ):
        response = await http.request(method, path, json=body, headers=viewer)
        assert response.status_code == 403, (method, path)

    gone = await http.delete(f"{url}/{priya['id']}", headers=ada)
    assert gone.status_code == 204
    again = await http.delete(f"{url}/{priya['id']}", headers=ada)
    assert again.status_code == 404
    assert [u["login"] for u in (await http.get(url, headers=ada)).json()] == [
        "eli",
        "nina.rossi@acme.test",
    ]


async def test_a_person_added_before_signing_in_gets_their_role_at_sign_in(
    api: Api,
) -> None:
    """The business adds "Priya" before she has a login: her first sign-in finds that
    person, in any case, and sets her app role (ADR 0014 §1)."""
    http, ada, project = await started(api)
    finance = (
        await http.post("/api/departments", json={"name": "Finance"}, headers=ada)
    ).json()
    url = f"/api/projects/{project}/business-users"
    body = {"login": "Priya", "departments": [{"department_id": finance["id"]}]}
    added = (await http.post(url, json=body, headers=ada)).json()
    assert added["app_role"] is None
    later = await api(
        settings(
            ui_auth_users_json=USERS | {"priya": {"password": "p-pw", "role": "editor"}}
        )
    )
    login = await later.post(
        "/api/auth/login", json={"username": "priya", "password": "p-pw"}
    )
    token = {"Authorization": f"Bearer {login.json()['token']}"}
    assert (await later.get("/api/auth/status", headers=token)).json()["authenticated"]
    (row,) = (await http.get(url, headers=ada)).json()
    assert (row["id"], row["person"]["id"], row["login"], row["app_role"]) == (
        added["id"],
        added["person"]["id"],
        "Priya",  # a username keeps its case; it matches in any case
        "editor",
    )
    assert row["last_seen_at"] is not None
