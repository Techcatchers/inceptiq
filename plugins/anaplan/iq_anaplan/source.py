"""Where raw payloads come from: Anaplan's Integration API (live) or ``recorded/``.

**Read-only:** ``LiveSource.get`` is the only method that sends to the API host, and it
sends GET with the user's token (``HttpClient.request(tokens=)``), on an allow-list of
paths (ADR 0006 §1): cells, list items, files and tasks are unreachable, and a path
naming a model is refused unless it names the one model being read.

A model's structure is one dict (``structure``): the same keys live and recorded, where
``recorded/model-<model_id>.json`` holds it.
"""

import re
from collections.abc import Awaitable, Mapping

from pydantic import JsonValue

from inceptiq_sdk import (
    ConfigError,
    FixtureMissing,
    PluginContractError,
    RecordedSource,
    TokenSource,
    UpstreamError,
)
from inceptiq_sdk.http import HttpClient
from iq_anaplan.mapping import ID

PAGE = 1000
MAX_PAGES = 20
"""Note: 20,000 models is far past one user's grant; raise it if one outgrows it."""
_ID = ID.pattern
_ALLOWED = re.compile(
    rf"/2/0/(?:users/me|workspaces|models"
    rf"|models/(?P<m>{_ID})(?:/modules|/lineItems|/versions)?"
    rf"|workspaces/(?P<w>{_ID})/models/(?P<wm>{_ID})"
    rf"/(?:lists(?:/{_ID})?|actions|imports|exports|processes|modelCalendar))"
)
NEEDS_ADMIN = "needs_workspace_admin"
NOT_OPEN = "model_not_open"
"""A 404 on a model's own calls: the login sees the model listed but isn't one of its
users (checked on a real tenant, 14 Nov 2026: even ``/imports`` answers 404)."""
NO_MODULES = "no_modules_readable"
STATES = {422: "model_archived", 423: "model_locked", 424: "model_offline"}
"""P8: a model state, on any call. ``425`` (deployed) stays a plain upstream error."""
ACTIONS = ("actions", "imports", "exports", "processes")
"""P5: each listing's path, which is also its key."""
type ModelRef = tuple[str, str]
"""``(workspace_id, model_id)``, already checked as plain IDs."""


def allowed(path: str, model: ModelRef | None) -> bool:
    """Whether ``path`` is one of ADR 0006 §1's calls, naming no model but ``model``."""
    match = _ALLOWED.fullmatch(path)
    if match is None:
        return False
    model_id = match["m"] or match["wm"]
    if model_id is None:
        return True
    return model is not None and (match["w"] or model[0], model_id) == model


async def _read[T](call: Awaitable[T], *, admin: bool = False) -> T:
    """``call``, with Anaplan's refusals as reason codes (ADR 0006 §5): a model state
    on any call; a 404, the model can't be opened by this login; a 403 where only a
    workspace administrator may read."""
    try:
        return await call
    except UpstreamError as exc:
        reason = STATES.get(exc.status or 0)
        if reason is None and exc.status == 404:
            reason = NOT_OPEN
        if reason is None and admin and exc.status == 403:
            reason = NEEDS_ADMIN
        if reason is None:
            raise
        msg = f"the model can't be read: {reason}"
        raise UpstreamError(exc.status, msg, reason=reason) from None


def _ids(items: list[JsonValue]) -> list[str]:
    """The listing's IDs, each checked before it goes in a path."""
    ids = [item.get("id") if isinstance(item, dict) else None for item in items]
    if not all(isinstance(i, str) and ID.fullmatch(i) for i in ids):
        msg = "a listing item's id isn't a plain ID"
        raise UpstreamError(None, msg)
    return [str(i) for i in ids]


def _succeeded(body: JsonValue) -> bool:
    status = body.get("status") if isinstance(body, dict) else None
    return isinstance(status, dict) and status.get("code") == 200


def _listed(body: JsonValue, key: str) -> tuple[list[JsonValue], int | None]:
    """A listing's items and its ``meta.paging.totalSize``, if it says. Anaplan leaves an
    empty list out of a successful answer (seen on the real tenant, 14 Nov 2026: a model
    with no actions answers ``{meta, status}`` alone), so a missing key there is ``[]``;
    a missing key on any other answer, or a key that isn't a list, is an error."""
    chunk = body.get(key) if isinstance(body, dict) else None
    if chunk is None and _succeeded(body):
        chunk = []
    if not isinstance(chunk, list):
        msg = f"no {key} list in the response"
        raise UpstreamError(None, msg)
    meta = body.get("meta") if isinstance(body, dict) else None
    paging = meta.get("paging") if isinstance(meta, dict) else None
    total = paging.get("totalSize") if isinstance(paging, dict) else None
    return chunk, total if isinstance(total, int) else None


class LiveSource:
    """One Anaplan user's view, through the Integration API (v2)."""

    def __init__(self, api: HttpClient) -> None:
        self._api = api

    async def get(
        self,
        tokens: TokenSource | None,
        path: str,
        params: Mapping[str, str | int] | None = None,
        *,
        model: ModelRef | None = None,
    ) -> JsonValue:
        """GET ``path`` with the user's token, if ``allowed``.

        Raises:
            ConfigError: No token source: the connection wasn't opened by core.
            PluginContractError: The path isn't allowed; nothing was sent.
        """
        if not allowed(path, model):
            msg = "anaplan: a path outside the read allow-list was refused"
            raise PluginContractError(msg)
        if tokens is None:
            msg = "anaplan: a live connection needs core's token source"
            raise ConfigError(msg)
        response = await self._api.request("GET", path, params=params, tokens=tokens)
        return response.json()

    async def user(self, tokens: TokenSource | None) -> JsonValue:
        return await self.get(tokens, "/2/0/users/me")

    async def _all(
        self,
        tokens: TokenSource | None,
        path: str,
        key: str,
        *,
        model: ModelRef | None = None,
        params: Mapping[str, str] | None = None,
    ) -> list[JsonValue]:
        items: list[JsonValue] = []
        for _ in range(MAX_PAGES):
            page = {**(params or {}), "limit": PAGE, "offset": len(items)}
            body = await self.get(tokens, path, page, model=model)
            chunk, total = _listed(body, key)
            items.extend(chunk)
            if len(chunk) < PAGE or total is None or len(items) >= total:
                return items
        msg = f"GET {path}: more than {MAX_PAGES} pages"
        raise UpstreamError(None, msg)

    async def workspaces(self, tokens: TokenSource | None) -> list[JsonValue]:
        return await self._all(tokens, "/2/0/workspaces", "workspaces")

    async def models(self, tokens: TokenSource | None) -> list[JsonValue]:
        return await self._all(tokens, "/2/0/models", "models")

    async def _one(
        self,
        tokens: TokenSource | None,
        path: str,
        key: str,
        model: ModelRef,
        params: Mapping[str, str] | None = None,
    ) -> JsonValue:
        body = await self.get(tokens, path, params, model=model)
        if not isinstance(body, dict) or not isinstance(body.get(key), dict):
            msg = f"no {key} in the response"
            raise UpstreamError(None, msg)
        return body[key]

    async def model(self, tokens: TokenSource | None, model: ModelRef) -> JsonValue:
        """P1: the model with its ``lastModified``."""
        path = f"/2/0/models/{model[1]}"
        return await _read(
            self._one(tokens, path, "model", model, {"modelDetails": "true"})
        )

    async def structure(
        self, tokens: TokenSource | None, model: ModelRef
    ) -> dict[str, JsonValue]:
        """ADR 0006 §1's calls for one model, one at a time: about ``10 + lists``."""
        m = f"/2/0/models/{model[1]}"
        w = f"/2/0/workspaces/{model[0]}/models/{model[1]}"
        raw: dict[str, JsonValue] = {"model": await self.model(tokens, model)}
        modules = await _read(
            self._all(tokens, f"{m}/modules", "modules", model=model), admin=True
        )
        if not modules:
            msg = f"the model can't be read: {NO_MODULES}"
            raise UpstreamError(None, msg, reason=NO_MODULES)
        raw["modules"] = modules
        raw["lineItems"] = await _read(
            self._all(
                tokens,
                f"{m}/lineItems",
                "items",
                model=model,
                params={"includeAll": "true"},
            ),
            admin=True,
        )
        listed = await _read(
            self._all(tokens, f"{w}/lists", "lists", model=model), admin=True
        )
        raw["lists"] = [
            await _read(
                self._one(tokens, f"{w}/lists/{i}", "metadata", model), admin=True
            )
            for i in _ids(listed)
        ]
        for key in ACTIONS:
            raw[key] = await _read(self._all(tokens, f"{w}/{key}", key, model=model))
        raw["versions"] = await _read(
            self._all(tokens, f"{m}/versions", "versionMetadata", model=model),
            admin=True,
        )
        raw["calendar"] = await _read(
            self._one(tokens, f"{w}/modelCalendar", "modelCalendar", model), admin=True
        )
        return raw

    async def aclose(self) -> None:
        await self._api.aclose()


class RecordedAnaplan:
    """The same answers, from the synthetic payloads in ``recorded/``."""

    def __init__(self, files: RecordedSource) -> None:
        self._files = files

    def _items(self, name: str, key: str) -> list[JsonValue]:
        chunk, _ = _listed(self._files.json(name), key)
        if not chunk:
            msg = f"iq_anaplan: recorded/{name} lists no {key}"
            raise FixtureMissing(msg)
        return chunk

    async def user(self, tokens: TokenSource | None) -> JsonValue:
        return self._files.json("user.json")

    async def workspaces(self, tokens: TokenSource | None) -> list[JsonValue]:
        return self._items("workspaces.json", "workspaces")

    async def models(self, tokens: TokenSource | None) -> list[JsonValue]:
        return self._items("models.json", "models")

    async def structure(
        self, tokens: TokenSource | None, model: ModelRef
    ) -> dict[str, JsonValue]:
        body = self._files.json(f"model-{model[1]}.json")
        if not isinstance(body, dict):
            msg = f"iq_anaplan: recorded/model-{model[1]}.json isn't an object"
            raise FixtureMissing(msg)
        return body

    async def model(self, tokens: TokenSource | None, model: ModelRef) -> JsonValue:
        return (await self.structure(tokens, model))["model"]

    async def aclose(self) -> None:
        return


type Source = LiveSource | RecordedAnaplan
