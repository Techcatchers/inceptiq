"""A synthetic Anaplan behind ``httpx.MockTransport``: one region's OAuth host and API
host, a made-up client, user, workspace and models (the recorded payloads). Every token
is made up here. It refuses, and records as a stray, any request other than a POST to
the token endpoint or a GET to the API host: the plugin is read-only (ADR 0003 §5).
"""

import json
import re
from collections.abc import Sequence
from importlib.resources import files

import httpx

OAUTH_HOST = "us1a.app.anaplan.com"
API_HOST = "api.anaplan.com"
APP_URL, API_URL = f"https://{OAUTH_HOST}", f"https://{API_HOST}"
CLIENT_ID = "synthetic-client-7f3a"
CLIENT_SECRET = "cs-synthetic-9b21"  # gitleaks:allow (synthetic test value)
SCOPE = "openid profile email offline_access"
RECORDED = files("iq_anaplan") / "recorded"
OAUTH_PATHS = frozenset({"/oauth/token"})


def recorded(name: str) -> dict[str, object]:
    loaded: dict[str, object] = json.loads((RECORDED / name).read_text())
    return loaded


USER = recorded("user.json")["user"]
USER_ID: str = USER["id"]  # type: ignore[index]
CUSTOMER_ID: str = USER["customerId"]  # type: ignore[index]
EMAIL: str = USER["email"]  # type: ignore[index]
WORKSPACE_ID = "8A80DA9C7D5E4F0A9B1C2D3E4F5A1000"
MODELS: list[dict[str, object]] = recorded("models.json")["models"]  # type: ignore[assignment]
_MODEL = re.compile(
    r"/2/0/(?:workspaces/(?P<w>\w+)/)?models/(?P<m>\w+)(?:/(?P<call>\w+)(?:/(?P<id>\w+))?)?"
)
KEYS = {"lineItems": "items", "versions": "versionMetadata"}
"""A listing's key in its response, where it isn't the path's last part."""


def structure(model_id: str) -> dict[str, object] | None:
    if not (RECORDED / f"model-{model_id}.json").is_file():
        return None
    return recorded(f"model-{model_id}.json")


def _page(request: httpx.Request, key: str, items: Sequence[object]) -> httpx.Response:
    limit = int(request.url.params.get("limit", 1000))
    offset = int(request.url.params.get("offset", 0))
    paging = {"currentPageSize": len(items[offset : offset + limit]), "offset": offset}
    body = {"meta": {"paging": paging | {"totalSize": len(items)}}}
    return httpx.Response(200, json=body | {key: items[offset : offset + limit]})


def _error(name: str, status: int = 400) -> httpx.Response:
    return httpx.Response(
        status, json={"error": name, "error_description": "synthetic"}
    )


class FakeAnaplan:
    """Answers the calls the plugin makes, and keeps every request it saw."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.strays: list[str] = []
        self.code = "code-ada"
        self.rotating = True
        self.refuse_refresh = False
        self.expires_in: int | None = 2100
        self.refresh_tokens: set[str] = set()
        self.access_tokens: set[str] = set()
        self.refreshed_with: list[str] = []
        self.models = list(MODELS)
        self.refuse: dict[str, httpx.Response] = {}
        """A call's name (``modules``, ``model``…) -> the answer it gets instead."""
        self._issued = 0

    def calls(self, path: str) -> list[httpx.Request]:
        return [r for r in self.requests if r.url.path == path]

    def token_calls(self, grant: str) -> list[dict[str, object]]:
        bodies = [json.loads(r.content) for r in self.calls("/oauth/token")]
        return [b for b in bodies if b.get("grant_type") == grant]

    def issue(self, *, refresh: bool = True) -> httpx.Response:
        self._issued += 1
        access = f"at-synthetic-{self._issued}"
        self.access_tokens.add(access)
        body: dict[str, object] = {
            "access_token": access,
            "token_type": "Bearer",
            "scope": SCOPE,
        }
        if self.expires_in is not None:
            body["expires_in"] = self.expires_in
        if refresh:
            token = f"rt-synthetic-{self._issued}"
            self.refresh_tokens.add(token)
            body["refresh_token"] = token
        return httpx.Response(200, json=body)

    def _refresh(self, body: dict[str, object]) -> httpx.Response:
        token = str(body.get("refresh_token"))
        self.refreshed_with.append(token)
        if body.get("client_secret") != CLIENT_SECRET:
            return _error("invalid_client", 401)
        if self.refuse_refresh or token not in self.refresh_tokens:
            return _error("invalid_grant")
        if self.rotating:
            self.refresh_tokens.discard(token)
        return self.issue(refresh=self.rotating)

    def _token(self, request: httpx.Request) -> httpx.Response:
        body: dict[str, object] = json.loads(request.content)
        if body.get("client_id") != CLIENT_ID:
            return _error("invalid_client", 401)
        grant = body.get("grant_type")
        if grant == "authorization_code":
            ok = (
                body.get("code") == self.code
                and body.get("client_secret") == CLIENT_SECRET
            )
            return self.issue() if ok else _error("invalid_grant")
        if grant == "refresh_token":
            return self._refresh(body)
        return _error("unsupported_grant_type")

    def _api(self, request: httpx.Request) -> httpx.Response:
        bearer = request.headers.get("authorization", "").removeprefix("Bearer ")
        if bearer not in self.access_tokens:
            return httpx.Response(401, json={"status": {"code": 401}})
        path = request.url.path
        if path == "/2/0/users/me":
            return httpx.Response(200, json=recorded("user.json"))
        if path == "/2/0/workspaces":
            return httpx.Response(200, json=recorded("workspaces.json"))
        if path == "/2/0/models":
            return _page(request, "models", self.models)
        if match := _MODEL.fullmatch(path):
            return self._model(request, match)
        return httpx.Response(404, json={"status": {"code": 404}})

    def _model(self, request: httpx.Request, match: re.Match[str]) -> httpx.Response:
        """P1 to P6 (ADR 0006 §1), from ``recorded/model-<id>.json``."""
        raw = structure(match["m"])
        call = match["call"] or "model"
        if call == "lists" and match["id"]:
            call = "list"
        if raw is None or (match["w"] and match["w"] != WORKSPACE_ID):
            return httpx.Response(404, json={"status": {"code": 404}})
        if call in self.refuse:
            return self.refuse.pop(call)  # once: a retry sees the real answer
        if call == "model":
            return httpx.Response(200, json={"model": raw["model"]})
        if call == "modelCalendar":
            return httpx.Response(200, json={"modelCalendar": raw["calendar"]})
        if call == "list":
            lists: list[dict[str, object]] = raw["lists"]  # type: ignore[assignment]
            (meta,) = [ls for ls in lists if ls["id"] == match["id"]]
            return httpx.Response(200, json={"metadata": meta})
        items: list[dict[str, object]] = raw[call]  # type: ignore[assignment]
        if call == "lists":
            items = [{"id": ls["id"], "name": ls["name"]} for ls in items]
        return _page(request, KEYS.get(call, call), list(items))

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        host, method, path = request.url.host, request.method, request.url.path
        if host == OAUTH_HOST and method == "POST" and path in OAUTH_PATHS:
            return self._token(request)
        if host == API_HOST and method == "GET":
            return self._api(request)
        self.strays.append(f"{method} {host}{path}")
        return httpx.Response(418)
