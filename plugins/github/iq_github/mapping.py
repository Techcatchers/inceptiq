"""Raw GitHub payloads -> SDK records. Pure: the same code runs in live and recorded
mode (ADR 0001 §7). Payload models ignore the many fields we don't read.

A payload that doesn't parse raises ``UpstreamError``, never pydantic's error, and the
models hide their input in errors: a payload can sit next to a token.
"""

import base64
from collections.abc import Sequence
from datetime import datetime

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    JsonValue,
    SecretStr,
    TypeAdapter,
)

from inceptiq_sdk import (
    AuthError,
    Checkout,
    ConnectResult,
    Grant,
    Health,
    Mode,
    Node,
    Provenance,
    Resource,
)
from inceptiq_sdk.records import parse

SYSTEM = "github"
HIDDEN = ConfigDict(hide_input_in_errors=True)
OWNERS_PATHS = [".github/CODEOWNERS", "CODEOWNERS", "docs/CODEOWNERS"]
NOREPLY_DOMAIN = "users.noreply.github.com"
"""``<id>+<login>@`` (or ``<login>@``, older accounts): the email GitHub writes for a
user who keeps theirs private."""
"""Where GitHub looks for CODEOWNERS, in its order: the first one found is used."""


class _Payload(BaseModel):
    model_config = HIDDEN


class _Account(_Payload):
    login: str


class User(_Payload):
    id: int
    login: str


class Installation(_Payload):
    id: int
    account: _Account
    html_url: str
    permissions: dict[str, str] = {}
    suspended_at: AwareDatetime | None = None


class Repo(_Payload):
    name: str
    full_name: str
    html_url: str
    default_branch: str
    visibility: str
    language: str | None = None
    archived: bool = False
    pushed_at: AwareDatetime | None = None


class _Commit(_Payload):
    sha: str


class Branch(_Payload):
    commit: _Commit


_INSTALLATIONS = TypeAdapter(list[Installation], config=HIDDEN)
_REPOS = TypeAdapter(list[Repo], config=HIDDEN)


def _iso(moment: datetime | None) -> str | None:
    return moment.isoformat().replace("+00:00", "Z") if moment else None


def installations(payloads: Sequence[JsonValue]) -> list[Installation]:
    return parse(_INSTALLATIONS.validate_python, list(payloads), "installations")


def health(found: Sequence[Installation], mode: Mode) -> Health:
    """``GET /user/installations``: healthy while one installation the user can reach
    isn't suspended."""
    if not found:
        detail = "removed: the app isn't installed anywhere this user can reach"
        return Health(ok=False, mode=mode, detail=detail)
    active = sum(1 for i in found if not i.suspended_at)
    if not active:
        return Health(ok=False, mode=mode, detail="suspended on GitHub")
    # Every role sees the detail, so it never names the accounts (admins see them).
    noun = "account" if active == 1 else "accounts"
    return Health(ok=True, mode=mode, detail=f"installed on {active} {noun}")


def _repo_attrs(repo: Repo) -> dict[str, JsonValue]:
    return {
        "default_branch": repo.default_branch,
        "visibility": repo.visibility,
        "language": repo.language,
        "archived": repo.archived,
        "pushed_at": _iso(repo.pushed_at),
    }


def resources(payloads: Sequence[JsonValue]) -> list[Resource]:
    """Every installation's ``repositories`` listing: one resource per repo, keyed by
    full name, each once."""
    repos = parse(_REPOS.validate_python, list(payloads), "repositories")
    unique = {repo.full_name: repo for repo in repos}
    return [
        Resource(ref=repo.full_name, name=repo.name, attrs=_repo_attrs(repo))
        for repo in sorted(unique.values(), key=lambda repo: repo.full_name)
    ]


def repo_node(payload: JsonValue, observed_at: datetime) -> Node:
    """``GET /repos/{owner}/{name}``: one ``repo`` node. Its version is ``pushed_at``,
    which moves on every push."""
    repo = parse(Repo.model_validate, payload, "repository")
    return Node(
        kind="repo",
        ref=repo.full_name,
        name=repo.name,
        attrs=_repo_attrs(repo),
        provenance=Provenance(
            source_system=SYSTEM,
            source_ref=repo.html_url,
            source_version=_iso(repo.pushed_at) or "never-pushed",
            observed_at=observed_at,
        ),
    )


def connect_result(
    user: JsonValue,
    found: Sequence[Installation],
    hint: str | None,
    *,
    tokens: Grant,
    manage_url: str,
) -> ConnectResult | None:
    """The user's grant (ADR 0003 §4); ``None`` while the app isn't installed anywhere
    they can reach. A callback's ``installation_id`` can be spoofed (G7), so it must
    be one of theirs.

    Raises:
        AuthError: ``hint`` isn't an installation this user can reach.
    """
    if hint and hint not in {str(installation.id) for installation in found}:
        msg = "the callback's installation isn't one this user can reach"
        raise AuthError(msg)
    if not found:
        return None
    me = parse(User.model_validate, user, "user")
    granted = {
        f"{name}:{level}" for i in found for name, level in i.permissions.items()
    }
    return ConnectResult(
        external_id=str(me.id),
        account=me.login,
        scopes=sorted(granted),
        manage_url=manage_url,
        tokens=tokens,
        # where the app is installed; shown on
        # the account card as "on <tenant>", even before any repo is granted
        tenant=", ".join(
            sorted({i.account.login for i in found if not i.suspended_at})
        ),
    )


def repo(payload: JsonValue) -> Repo:
    """``GET /repos/{owner}/{name}``."""
    return parse(Repo.model_validate, payload, "repository")


def checkout(
    repo: Repo, branch_payload: JsonValue, token: SecretStr, observed_at: datetime
) -> Checkout:
    """``GET …/branches/{default_branch}``: how core clones ``repo`` at its default
    branch's head. Git takes a token as HTTP basic auth with the user
    ``x-access-token``."""
    sha = parse(Branch.model_validate, branch_payload, "branch").commit.sha
    basic = base64.b64encode(f"x-access-token:{token.get_secret_value()}".encode())
    return Checkout(
        clone_url=f"{repo.html_url}.git",
        sha=sha,
        auth_header=SecretStr(f"Authorization: Basic {basic.decode()}"),
        owners_paths=OWNERS_PATHS,
        noreply_domain=NOREPLY_DOMAIN,
        provenance=Provenance(
            source_system=SYSTEM,
            source_ref=repo.html_url,
            source_version=sha,
            observed_at=observed_at,
        ),
    )
