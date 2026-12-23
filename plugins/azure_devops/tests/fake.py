"""A synthetic Azure DevOps (dev.azure.com, app.vssps.visualstudio.com) and Entra
(login.microsoftonline.com) behind ``httpx.MockTransport``: orgs ``kestrel-co`` and
``kestrel-labs``, plus ``contoso-guest``, which refuses signed-in users. No real app;
every token and PAT is made up here.

It answers as task 0's recordings did: a missing org is a 404 in plain text,
``connectionData`` serves only a preview api-version, the refs filter is a prefix match.
Anything the plugin must never send is a stray: a request to Azure DevOps that isn't a
GET, or a POST anywhere but Entra's token endpoint (read-only, ADR 0019 §4).
"""

import base64
import json
from importlib.resources import files
from urllib.parse import parse_qs

import httpx

CLIENT_ID = "00000000-0000-4000-8000-0000000000a1"
CLIENT_SECRET = "synthetic-client-secret"  # gitleaks:allow (synthetic test value)
TENANT = "organizations"
TOKEN_PATH = f"/{TENANT}/oauth2/v2.0/token"
PAT = "synthetic-pat-0019"  # gitleaks:allow (synthetic test value)
ORG = "kestrel-co"
RECORDED = files("iq_azure_devops") / "recorded"
PROFILE = {
    "id": "5ca1ab1e-0000-4000-8000-0000000000ad",
    "displayName": "Ada Kestrel",
    "emailAddress": "ada@kestrel.example",
    "publicAlias": "5ca1ab1e-0000-4000-8000-0000000000ad",
}
WHO = {
    "authenticatedUser": {
        "id": PROFILE["id"],
        "providerDisplayName": "Ada Kestrel",
        "isActive": True,
    },
    "instanceId": "00000000-0000-4000-8000-00000000c0de",
}
SCOPE = (
    "499b84ac-1321-427f-aa17-267ca6975798/vso.code "
    "499b84ac-1321-427f-aa17-267ca6975798/vso.profile"
)
HEAD_SHA = "4471" * 10
DEVELOP_SHA = "d0d0" * 10
ACCESS_S = 4223


def recorded(name: str) -> dict[str, object]:
    loaded: dict[str, object] = json.loads((RECORDED / name).read_text())
    return loaded


def basic(pat: str) -> str:
    return "Basic " + base64.b64encode(f":{pat}".encode()).decode()


def _labs_repo() -> dict[str, object]:
    (first, *_) = recorded("repositories.json")["value"]  # type: ignore[misc]
    return dict(first) | {
        "id": "7e0a0009-0000-4000-8000-000000000009",
        "name": "handbook",
        "project": {"id": "p-labs", "name": "Labs"},
    }


class FakeAzureDevops:
    """Answers the calls the plugin makes, and keeps every request it saw."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.strays: list[str] = []
        self.codes = {"code-ada"}
        repos: list[dict[str, object]] = recorded("repositories.json")["value"]  # type: ignore[assignment]
        self.orgs: dict[str, list[dict[str, object]]] = {
            ORG: repos,
            "kestrel-labs": [_labs_repo()],
            "contoso-guest": [],
        }
        self.member_of = [ORG, "kestrel-labs", "contoso-guest"]
        self.refusing = {"contoso-guest"}
        """Orgs that answer 403 to a signed-in user (another tenant's policy)."""
        self.unauthorized: set[str] = set()
        """Orgs that answer 401 to a signed-in user, whatever the token."""
        self.pat_forbidden = False
        """Answer 403 to a PAT: its grant doesn't reach the call."""
        self.pats = {PAT: {ORG}}
        """Each PAT and the orgs it reads."""
        self.heads = {
            "refs/heads/main": HEAD_SHA,
            "refs/heads/main-old": "0" * 40,  # the filter matches it too: a prefix
            "refs/heads/develop": DEVELOP_SHA,
        }
        self.sign_in_page: int | None = None
        """Answer this status with HTML: a sign-in page, as a 203 or a 2xx."""
        self.access_tokens: set[str] = set()
        self.refresh_tokens: set[str] = set()
        self.refreshed_with: list[str] = []
        self.refuse_refresh = False
        self.send_refresh_token = True
        self._issued = 0

    def issue(self) -> dict[str, object]:
        self._issued += 1
        access, refresh = (
            f"eyJ.synthetic.{self._issued}",
            f"0.AR.synthetic.{self._issued}",
        )
        self.access_tokens.add(access)
        body: dict[str, object] = {
            "token_type": "Bearer",
            "scope": SCOPE,
            "expires_in": ACCESS_S,
            "ext_expires_in": ACCESS_S,
            "access_token": access,
        }
        if self.send_refresh_token:
            self.refresh_tokens.add(refresh)
            body["refresh_token"] = refresh
        return body

    def token_calls(self) -> list[dict[str, str]]:
        return [
            {k: v[0] for k, v in parse_qs(r.content.decode()).items()}
            for r in self.requests
            if r.url.path == TOKEN_PATH
        ]

    def _token(self, request: httpx.Request) -> httpx.Response:
        if request.headers.get("content-type") != "application/x-www-form-urlencoded":
            return httpx.Response(400, json={"error": "invalid_request"})
        body = {k: v[0] for k, v in parse_qs(request.content.decode()).items()}
        if (body.get("client_id"), body.get("client_secret")) != (
            CLIENT_ID,
            CLIENT_SECRET,
        ):
            return httpx.Response(401, json={"error": "invalid_client"})
        if body.get("grant_type") == "refresh_token":
            token = body.get("refresh_token", "")
            self.refreshed_with.append(token)
            if self.refuse_refresh or token not in self.refresh_tokens:
                return httpx.Response(400, json={"error": "invalid_grant"})
            self.refresh_tokens.discard(token)  # Entra rotates it
            return httpx.Response(200, json=self.issue())
        if body.get("code") not in self.codes:
            return httpx.Response(400, json={"error": "invalid_grant"})
        self.codes.discard(body["code"])
        return httpx.Response(200, json=self.issue())

    def _who(self, request: httpx.Request, org: str | None) -> str | None:
        """``pat`` or ``user`` for a credential this org takes; None otherwise."""
        auth = request.headers.get("authorization", "")
        for pat, orgs in self.pats.items():
            if auth == basic(pat) and (org is None or org in orgs):
                return "pat"
        if auth.removeprefix("Bearer ") in self.access_tokens:
            return "user"
        return None

    def _vssps(self, request: httpx.Request) -> httpx.Response:
        if self._who(request, None) != "user":
            return httpx.Response(401, json={"message": "TF400813"})
        if request.url.path == "/_apis/profile/profiles/me":
            return httpx.Response(200, json=PROFILE)
        if request.url.path == "/_apis/accounts":
            if request.url.params.get("memberId") != PROFILE["id"]:
                return httpx.Response(200, json={"count": 0, "value": []})
            value = [{"accountId": f"a-{n}", "accountName": n} for n in self.member_of]
            return httpx.Response(200, json={"count": len(value), "value": value})
        return httpx.Response(404, text="The resource cannot be found.")

    def _repo(self, org: str, project: str, name: str) -> dict[str, object] | None:
        found = (r for r in self.orgs[org] if r["name"] == name)
        return next((r for r in found if r["project"]["name"] == project), None)  # type: ignore[index]

    def _refs(self, request: httpx.Request) -> httpx.Response:
        prefix = "refs/" + request.url.params.get("filter", "")
        value = [
            {"name": name, "objectId": sha}
            for name, sha in self.heads.items()
            if name.startswith(prefix)
        ]
        return httpx.Response(200, json={"count": len(value), "value": value})

    def _gate(self, request: httpx.Request, org: str) -> httpx.Response | None:
        """The answer when this org won't serve the request; None when it will."""
        if self.sign_in_page is not None:
            return httpx.Response(self.sign_in_page, text="<html>Sign in</html>")
        if org not in self.orgs:
            return httpx.Response(404, text="The resource cannot be found.")
        who = self._who(request, org)
        if who is None:
            return httpx.Response(401, json={"message": "TF400813"})
        if who == "user" and org in self.unauthorized:
            return httpx.Response(401, json={"message": "TF400813"})
        if (who == "user" and org in self.refusing) or (
            who == "pat" and self.pat_forbidden
        ):
            return httpx.Response(403, json={"message": "TF50309"})
        return None

    def _dev(self, request: httpx.Request) -> httpx.Response:
        org, _, rest = request.url.path.removeprefix("/").partition("/")
        if (refused := self._gate(request, org)) is not None:
            return refused
        version = request.url.params.get("api-version")
        if version != ("7.1-preview" if rest == "_apis/connectionData" else "7.1"):
            return httpx.Response(400, json={"message": "api-version"})
        if rest == "_apis/connectionData":
            return httpx.Response(200, json=WHO)
        if rest == "_apis/git/repositories":
            listing = self.orgs[org]
            return httpx.Response(200, json={"count": len(listing), "value": listing})
        project, _, rest = rest.partition("/_apis/git/repositories/")
        name, _, tail = rest.partition("/")
        repo = self._repo(org, project, name)
        if repo is None or tail not in {"", "refs"}:
            return httpx.Response(404, json={"message": "TF401019"})
        return self._refs(request) if tail else httpx.Response(200, json=repo)

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        host, method, path = request.url.host, request.method, request.url.path
        if (
            host == "login.microsoftonline.com"
            and method == "POST"
            and path == TOKEN_PATH
        ):
            return self._token(request)
        if host == "app.vssps.visualstudio.com" and method == "GET":
            return self._vssps(request)
        if host == "dev.azure.com" and method == "GET":
            return self._dev(request)
        self.strays.append(f"{method} {host}{path}")
        return httpx.Response(418)
