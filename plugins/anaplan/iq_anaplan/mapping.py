"""Raw Anaplan payloads -> SDK records. Pure: the same code runs in live and recorded
mode (ADR 0001 §7). Payload models ignore the fields we don't read.

A payload that doesn't parse raises ``UpstreamError``, never pydantic's error, and the
models hide their input in errors.
"""

import re
from collections.abc import Sequence

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    TypeAdapter,
)

from inceptiq_sdk import (
    ConnectResult,
    Grant,
    Health,
    Mode,
    Resource,
    UpstreamError,
)
from inceptiq_sdk.records import parse

SYSTEM = "anaplan"
HIDDEN = ConfigDict(hide_input_in_errors=True, populate_by_name=True)
ID = re.compile(r"[A-Za-z0-9]+")
"""An ID that is safe as a path part (ADR 0003 §5)."""


class _Payload(BaseModel):
    model_config = HIDDEN


class User(_Payload):
    id: str
    email: str
    customer_id: str = Field(alias="customerId")
    active: bool = True


class _UserBody(_Payload):
    user: User


class Workspace(_Payload):
    id: str
    name: str
    active: bool = True


class Model(_Payload):
    id: str
    name: str
    active_state: str = Field(alias="activeState")
    workspace_id: str = Field(alias="currentWorkspaceId")
    workspace_name: str | None = Field(default=None, alias="currentWorkspaceName")
    last_modified: str | None = Field(default=None, alias="lastModified")


_WORKSPACES = TypeAdapter(list[Workspace], config=HIDDEN)
_MODELS = TypeAdapter(list[Model], config=HIDDEN)


def user(payload: JsonValue) -> User:
    """``GET /2/0/users/me``."""
    return parse(_UserBody.model_validate, payload, "user").user


def split_ref(ref: str) -> tuple[str, str]:
    """``<workspace_id>/<model_id>``, each part checked before it is used in a path.

    Raises:
        UpstreamError: Not two plain IDs.
    """
    workspace_id, _, model_id = ref.partition("/")
    if not (ID.fullmatch(workspace_id) and ID.fullmatch(model_id)):
        msg = "a model ref isn't <workspace_id>/<model_id>"
        raise UpstreamError(None, msg)
    return workspace_id, model_id


def _ref(model: Model) -> str:
    ref = f"{model.workspace_id}/{model.id}"
    split_ref(ref)
    return ref


def connect_result(me: User, *, tokens: Grant, scope: str | None) -> ConnectResult:
    """The connection is the authorizing user (ADR 0003 §5), in their tenant. The
    tenant is shown as its customer ID: ``users/me`` gives no customer name."""
    return ConnectResult(
        external_id=me.id,
        account=me.email,
        config={"customer_id": me.customer_id},
        scopes=sorted((scope or "").split()),
        tenant=me.customer_id,
        tokens=tokens,
    )


def health(me: JsonValue, mode: Mode) -> Health:
    """A token that works for ``users/me``, for an active user."""
    if not user(me).active:
        return Health(ok=False, mode=mode, detail="the Anaplan user is inactive")
    detail = "recorded payloads" if mode is Mode.RECORDED else "authorized"
    return Health(ok=True, mode=mode, detail=detail)


def model_attrs(model: Model, workspace: str) -> dict[str, JsonValue]:
    return {
        "workspace_id": model.workspace_id,
        "workspace_name": workspace,
        "model_id": model.id,
        "model_name": model.name,
        "active_state": model.active_state,
    }


def _names(workspaces: Sequence[JsonValue]) -> dict[str, str]:
    return {
        w.id: w.name
        for w in parse(_WORKSPACES.validate_python, list(workspaces), "workspaces")
    }


def models(payloads: Sequence[JsonValue]) -> list[Model]:
    return parse(_MODELS.validate_python, list(payloads), "models")


def resources(
    workspaces: Sequence[JsonValue], payloads: Sequence[JsonValue]
) -> list[Resource]:
    """Every model the user can read, keyed ``<workspace_id>/<model_id>``."""
    names = _names(workspaces)
    listed: list[Resource] = []
    for model in models(payloads):
        workspace = names.get(
            model.workspace_id, model.workspace_name or model.workspace_id
        )
        listed.append(
            Resource(
                ref=_ref(model),
                name=f"{workspace} / {model.name}",
                attrs=model_attrs(model, workspace),
            )
        )
    return listed
