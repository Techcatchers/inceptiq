"""A synthetic GitHub (github.com and api.github.com) behind ``httpx.MockTransport``:
org ``kestrel-co``, no real app. Every token is made up here.

It answers the calls the plugin makes with user tokens (G1 to G5), rotates refresh
tokens as GitHub does (G2), and records as a stray anything the plugin must never send:
a request to api.github.com that isn't a GET, or a POST anywhere but the token
endpoint (read-only, ADR 0003 §4).
"""

import json
from importlib.resources import files
from urllib.parse import quote

import httpx

CLIENT_ID = "Iv23liSyntheticId"
CLIENT_SECRET = "synthetic-client-secret"  # gitleaks:allow (synthetic test value)
APP_SLUG = "inceptiq-dev"
RECORDED = files("iq_github") / "recorded"
USER = {"id": 5550001, "login": "ada-kestrel", "type": "User"}
TOKEN_PATH = "/login/oauth/access_token"
HEAD_SHA = "4471" * 10
ACCESS_S, REFRESH_S = 28800, 15897600


def recorded(name: str) -> dict[str, object]:
    loaded: dict[str, object] = json.loads((RECORDED / name).read_text())
    return loaded


def _listing(
    key: str, items: list[dict[str, object]], request: httpx.Request
) -> httpx.Response:
    page, per_page = (
        int(request.url.params["page"]),
        int(request.url.params["per_page"]),
    )
    chunk = items[(page - 1) * per_page : page * per_page]
    return httpx.Response(200, json={"total_count": len(items), key: chunk})


class FakeGithub:
    """Answers the calls the plugin makes, and keeps every request it saw."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.strays: list[str] = []
        self.codes = {"code-ada"}
        (first,) = recorded("installations.json")["installations"]  # type: ignore[misc]
        self.installations: list[dict[str, object]] = [
            first,
            {
                "id": 81234568,
                "account": {"login": "kestrel-labs"},
                "html_url": "https://github.com/organizations/kestrel-labs/settings/installations/81234568",
                "permissions": {"metadata": "read"},
                "suspended_at": None,
            },
        ]
        repos: list[dict[str, object]] = recorded("repositories.json")["repositories"]  # type: ignore[assignment]
        handbook = dict(repos[0]) | {
            "name": "handbook",
            "full_name": "kestrel-labs/handbook",
            "html_url": "https://github.com/kestrel-labs/handbook",
        }
        self.repos: dict[int, list[dict[str, object]]] = {
            81234567: repos,
            81234568: [handbook, repos[0]],  # one repo in both: listed once
        }
        self.rotating = True
        self.refuse_refresh = False
        self.send_refresh_token = True
        self.access_tokens: set[str] = set()
        self.refresh_tokens: set[str] = set()
        self.refreshed_with: list[str] = []
        self.revoked: set[str] = set()
        """Access tokens GitHub now answers 401 to, though they haven't expired."""
        self.refuse_api = False
        """Answer 401 to every API call."""
        self._issued = 0

    def token_calls(self) -> list[dict[str, object]]:
        return [
            json.loads(r.content) for r in self.requests if r.url.path == TOKEN_PATH
        ]

    def issue(self) -> dict[str, object]:
        self._issued += 1
        access, refresh = (
            f"ghu_synthetic_{self._issued}",
            f"ghr_synthetic_{self._issued}",
        )
        self.access_tokens.add(access)
        body: dict[str, object] = {
            "access_token": access,
            "expires_in": ACCESS_S,
            "token_type": "bearer",
            "scope": "",
        }
        if self.send_refresh_token:
            self.refresh_tokens.add(refresh)
            body |= {"refresh_token": refresh, "refresh_token_expires_in": REFRESH_S}
        return body

    def _token(self, request: httpx.Request) -> httpx.Response:
        body: dict[str, object] = json.loads(request.content)
        if (body.get("client_id"), body.get("client_secret")) != (
            CLIENT_ID,
            CLIENT_SECRET,
        ):
            return httpx.Response(200, json={"error": "incorrect_client_credentials"})
        if body.get("grant_type") == "refresh_token":
            token = str(body.get("refresh_token"))
            self.refreshed_with.append(token)
            if self.refuse_refresh or token not in self.refresh_tokens:
                return httpx.Response(200, json={"error": "bad_refresh_token"})
            if self.rotating:
                self.refresh_tokens.discard(token)
            return httpx.Response(200, json=self.issue())
        if body.get("code") not in self.codes:
            return httpx.Response(200, json={"error": "bad_verification_code"})
        self.codes.discard(str(body["code"]))  # a code works once
        return httpx.Response(200, json=self.issue())

    def _api(self, request: httpx.Request) -> httpx.Response:
        bearer = request.headers.get("authorization", "").removeprefix("Bearer ")
        if (
            self.refuse_api
            or bearer not in self.access_tokens
            or bearer in self.revoked
        ):
            return httpx.Response(401, json={"message": "Bad credentials"})
        # the wire form, as GitHub routes it: an encoded "/" in a branch stays %2F
        path = request.url.raw_path.decode().partition("?")[0]
        if path == "/user":
            return httpx.Response(200, json=USER)
        if path == "/user/installations":
            return _listing("installations", self.installations, request)
        for installation_id, repos in self.repos.items():
            if path == f"/user/installations/{installation_id}/repositories":
                return _listing("repositories", repos, request)
        found: dict[str, object] = {}
        for repos in self.repos.values():
            for repo in repos:
                branch = repo["default_branch"]
                found[f"/repos/{repo['full_name']}"] = repo
                found[
                    f"/repos/{repo['full_name']}/branches/{quote(str(branch), safe='')}"
                ] = {
                    "name": branch,
                    "commit": {"sha": HEAD_SHA},
                }
        if path in found:
            return httpx.Response(200, json=found[path])
        return httpx.Response(404, json={"message": "Not Found"})

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        host, method, path = request.url.host, request.method, request.url.path
        if host == "github.com" and method == "POST" and path == TOKEN_PATH:
            return self._token(request)
        if host == "api.github.com" and method == "GET":
            return self._api(request)
        self.strays.append(f"{method} {host}{path}")
        return httpx.Response(418)
