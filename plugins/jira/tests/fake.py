"""A synthetic Atlassian behind ``httpx.MockTransport``: the auth host and the API host,
a made-up app, admin, site and tickets (the recorded payloads). Every token is made up
here. It refuses, and records as a stray, any request other than a POST to the token
endpoint or a GET to the API host: the plugin is read-only (ADR 0011 §1).
"""

import json
import re
from importlib.resources import files

import httpx

AUTH_HOST, API_HOST = "auth.atlassian.com", "api.atlassian.com"
CLIENT_ID = "synthetic-jira-client-4c2e"
CLIENT_SECRET = "jcs-synthetic-71d0"  # gitleaks:allow (synthetic test value)
SCOPE = "read:jira-work read:jira-user offline_access"
NEEDS = {"myself": "read:jira-user"}
"""The classic scope each API call needs, where it isn't ``read:jira-work``: Atlassian
answers 401 without it (ADR 0011 task 0, 26 Nov)."""
RECORDED = files("iq_jira") / "recorded"
CLOUD = "5f1c9e2a-7b3d-4c8e-9a10-2b6d8e4f0a11"
SECOND = "0b7e3f9c-2d4a-4e6b-9c8d-7a6b5c4d3e2f"
"""A second site, granted when ``FakeJira.second_site`` is set: project ``REQ`` again."""
_API = re.compile(r"/ex/jira/(?P<cloud>[0-9a-f-]{36})/rest/api/3/(?P<call>.+)")


def recorded(name: str) -> object:
    return json.loads((RECORDED / name).read_text())


ADMIN: dict[str, str] = recorded("myself.json")  # type: ignore[assignment]
SITES: list[dict[str, object]] = recorded("accessible-resources.json")  # type: ignore[assignment]
SITE_URL = str(SITES[0]["url"])


def _error(name: str, status: int = 400) -> httpx.Response:
    return httpx.Response(
        status, json={"error": name, "error_description": "synthetic"}
    )


class FakeJira:
    """Answers the calls the plugin makes, and keeps every request it saw."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.strays: list[str] = []
        self.code = "code-ada"
        self.refuse_refresh = False
        self.second_site = False
        self.no_grant = False
        self.refresh_tokens: set[str] = set()
        self.access_tokens: set[str] = set()
        self.refreshed_with: list[str] = []
        self.refuse_jql: str | None = None
        """A 400 with Atlassian's ``errorMessages`` for every search, when set."""
        self.limited = 0
        """How many API calls get a 429 with ``Retry-After: 1`` first."""
        self.granted: set[str] = set(SCOPE.split())
        """The scopes this grant holds; a call outside them is a 401, as Atlassian's
        is. Set it to an older scope set to stand for a connection made then."""
        self._issued = 0

    def calls(self, call: str) -> list[httpx.Request]:
        return [r for r in self.requests if r.url.path.endswith(call)]

    def token_calls(self, grant: str) -> list[dict[str, object]]:
        bodies = [json.loads(r.content) for r in self.calls("/oauth/token")]
        return [b for b in bodies if b.get("grant_type") == grant]

    def issue(self) -> httpx.Response:
        self._issued += 1
        access, refresh = f"at-jira-{self._issued}", f"rt-jira-{self._issued}"
        self.access_tokens.add(access)
        self.refresh_tokens.add(refresh)
        body = {
            "access_token": access,
            "refresh_token": refresh,
            "expires_in": 3600,
            "token_type": "Bearer",
            "scope": " ".join(sorted(self.granted)),
        }
        return httpx.Response(200, json=body)

    def _token(self, request: httpx.Request) -> httpx.Response:
        body: dict[str, object] = json.loads(request.content)
        if (body.get("client_id"), body.get("client_secret")) != (
            CLIENT_ID,
            CLIENT_SECRET,
        ):
            return _error("access_denied", 401)
        if body.get("grant_type") == "authorization_code":
            return (
                self.issue()
                if body.get("code") == self.code
                else _error("invalid_grant", 403)
            )
        token = str(body.get("refresh_token"))
        self.refreshed_with.append(token)
        if self.refuse_refresh or token not in self.refresh_tokens:
            return _error("unauthorized_client", 403)
        self.refresh_tokens.discard(token)  # every refresh rotates
        return self.issue()

    def _sites(self) -> list[dict[str, object]]:
        """Each Jira site lists the scopes this grant holds on it; ``offline_access``
        is the grant's own, so no site names it."""
        if self.no_grant:
            return SITES[1:]
        on_site = sorted(self.granted - {"offline_access"})
        first: dict[str, object] = {**SITES[0], "scopes": on_site}
        extra = {
            "id": SECOND,
            "url": "https://kestrel-ops.atlassian.net",
            "name": "kestrel-ops",
            "scopes": on_site,
        }
        rest = [*SITES[1:], extra] if self.second_site else SITES[1:]
        return [first, *rest]

    def _search(self, request: httpx.Request) -> httpx.Response:
        if self.refuse_jql is not None:
            body = {"errorMessages": [self.refuse_jql], "errors": {}}
            return httpx.Response(400, json=body)
        jql = request.url.params.get("jql", "")
        if 'key in ("REQ-404")' in jql:
            return httpx.Response(
                400,
                json={
                    "errorMessages": [
                        "An issue with key 'REQ-404' does not exist for field 'key'."
                    ]
                },
            )
        token = request.url.params.get("nextPageToken", "1")
        return httpx.Response(200, json=recorded(f"search-{token}.json"))

    def _api(self, request: httpx.Request) -> httpx.Response:  # noqa: C901, PLR0911 - a branch per call
        bearer = request.headers.get("authorization", "").removeprefix("Bearer ")
        if bearer not in self.access_tokens:
            return httpx.Response(401, json={"code": 401, "message": "Unauthorized"})
        if self.limited:
            self.limited -= 1
            return httpx.Response(429, headers={"Retry-After": "1"})
        path = request.url.path
        if path == "/oauth/token/accessible-resources":
            return httpx.Response(200, json=self._sites())
        match = _API.fullmatch(path)
        if match is None or match["cloud"] not in {str(s["id"]) for s in self._sites()}:
            return httpx.Response(404, json={"errorMessages": ["not found"]})
        call = match["call"]
        if NEEDS.get(call, "read:jira-work") not in self.granted:
            return httpx.Response(401, json={"code": 401, "message": "Unauthorized"})
        if call == "myself":
            return httpx.Response(200, json=ADMIN)
        if call == "project/search":
            return httpx.Response(200, json=recorded(f"projects-{CLOUD}.json"))
        if call == "search/jql":
            return self._search(request)
        for prefix, name in (
            ("issue/", "s-{}.json"),
            ("project/", "components-{}.json"),
        ):
            if call.startswith(prefix):
                key, _, tail = call.removeprefix(prefix).partition("/")
                stem = (
                    f"{tail}{name.format(key)}"
                    if prefix == "issue/"
                    else name.format(key)
                )
                if (RECORDED / stem).is_file():
                    return httpx.Response(200, json=recorded(stem))
        return httpx.Response(404, json={"errorMessages": ["not found"]})

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        host, method, path = request.url.host, request.method, request.url.path
        if host == AUTH_HOST and method == "POST" and path == "/oauth/token":
            return self._token(request)
        if host == API_HOST and method == "GET":
            return self._api(request)
        self.strays.append(f"{method} {host}{path}")
        return httpx.Response(418)
