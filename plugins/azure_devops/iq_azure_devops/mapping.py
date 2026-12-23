"""Raw Azure DevOps payloads -> SDK records, and the ref and URL rules (ADR 0019 §2, §4,
§7). Pure: the same code runs in live and recorded mode. Payload models ignore the
fields we don't read and hide their input in errors: a payload can sit next to a token.

A ref is ``<org>/<project>/<repo>``, names as Azure DevOps shows them, spaces kept. No
part can hold ``/``: Azure DevOps forbids it in all three names.
"""

import base64
import re
from collections.abc import Sequence
from datetime import datetime
from urllib.parse import quote, urlencode

from pydantic import BaseModel, ConfigDict, JsonValue, SecretStr, TypeAdapter

from inceptiq_sdk import (
    Checkout,
    ConfigError,
    Health,
    Mode,
    Node,
    Provenance,
    Resource,
    UpstreamError,
)
from inceptiq_sdk.records import parse

SYSTEM = "azure_devops"
WEB_URL = "https://dev.azure.com"
HIDDEN = ConfigDict(hide_input_in_errors=True)
HEADS = "refs/heads/"
NEVER_PUSHED = "never-pushed"
LEGACY_HOST = ".visualstudio.com"
"""``<org>.visualstudio.com``: an organization's address before dev.azure.com."""
_SHA = re.compile(r"[0-9a-f]{40}")


class _Payload(BaseModel):
    model_config = HIDDEN


class _Project(_Payload):
    name: str


class Repo(_Payload):
    id: str
    name: str
    project: _Project
    defaultBranch: str | None = None  # noqa: N815 - the payload's name
    isDisabled: bool = False  # noqa: N815


class _Ref(_Payload):
    name: str
    objectId: str  # noqa: N815


class _Refs(_Payload):
    value: list[_Ref]


class _User(_Payload):
    id: str
    providerDisplayName: str  # noqa: N815


class ConnectionData(_Payload):
    authenticatedUser: _User  # noqa: N815


class Profile(_Payload):
    id: str
    displayName: str | None = None  # noqa: N815
    emailAddress: str | None = None  # noqa: N815


class _Account(_Payload):
    accountName: str  # noqa: N815


_REPOS = TypeAdapter(list[Repo], config=HIDDEN)
_ACCOUNTS = TypeAdapter(list[_Account], config=HIDDEN)


def q(name: str) -> str:
    """One name as a URL path segment: a space is ``%20``, a ``/`` can't pass."""
    return quote(name, safe="")


def split_ref(ref: str) -> tuple[str, str, str] | None:
    """``(org, project, repo)``, or None unless ``ref`` has exactly three non-empty
    parts, none of them ``.`` or ``..``."""
    parts = ref.split("/")
    if len(parts) != 3 or not all(parts) or {".", ".."} & set(parts):
        return None
    return parts[0], parts[1], parts[2]


def parts(ref: str) -> tuple[str, str, str]:
    """``split_ref``, for a ref that must be one.

    Raises:
        ConfigError: It isn't ``<org>/<project>/<repo>``.
    """
    if (found := split_ref(ref)) is None:
        msg = "azure_devops: a ref is <organization>/<project>/<repository>"
        raise ConfigError(msg)
    return found


def repo_url(org: str, project: str, repo: str) -> str:
    """The repo's web and clone URL, built: never ``remoteUrl``, which carries
    ``<org>@`` as userinfo."""
    return f"{WEB_URL}/{q(org)}/{q(project)}/_git/{q(repo)}"


def organization(value: str) -> str:
    """The bare name from the form's field: a name, or a pasted
    ``https://dev.azure.com/<org>/…`` or legacy ``https://<org>.visualstudio.com/…``
    URL reduced to it.

    Raises:
        ValueError: Nothing usable, or a name with a character no org name has.
    """
    text = value.strip()
    if text.lower().startswith(("https://", "http://")):
        rest = text.split("://", 1)[1]
        host, _, path = rest.partition("/")
        host = host.lower()
        if host == "dev.azure.com":
            text = path.split("/", 1)[0]
        elif host.endswith(LEGACY_HOST) and host.count(".") == LEGACY_HOST.count("."):
            text = rest[: len(host) - len(LEGACY_HOST)]
        else:
            msg = "a dev.azure.com/<organization> address"
            raise ValueError(msg)
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,49}", text):
        msg = "the name after dev.azure.com/"
        raise ValueError(msg)
    return text


def line_url(
    ref: str, sha: str, path: str, start: int | None, end: int | None
) -> str | None:
    """A file at a commit, at lines ``start``..``end`` when given (ADR 0019 §7)."""
    found = split_ref(ref)
    if found is None or not _SHA.fullmatch(sha) or not path:
        return None
    query: dict[str, str | int] = {"path": f"/{path}", "version": f"GC{sha}"}
    if start is not None:
        query |= {
            "line": start,
            "lineEnd": start if end is None else end,
            "lineStartColumn": 1,
            "lineEndColumn": 1,
            "lineStyle": "plain",
        }
    return f"{repo_url(*found)}?{urlencode(query, quote_via=quote, safe='/')}"


def listed(body: JsonValue, what: str) -> list[JsonValue]:
    """A ``{"count": n, "value": [...]}`` listing's items.

    Raises:
        UpstreamError: The body isn't one.
    """
    value = body.get("value") if isinstance(body, dict) else None
    if not isinstance(value, list):
        msg = f"no {what} list in the response"
        raise UpstreamError(None, msg)
    return value


def repos(payloads: Sequence[JsonValue]) -> list[Repo]:
    """A repositories listing, without disabled repos."""
    found = parse(_REPOS.validate_python, list(payloads), "repositories")
    return [repo for repo in found if not repo.isDisabled]


def repo(payload: JsonValue) -> Repo:
    return parse(Repo.model_validate, payload, "repository")


def account_names(payloads: Sequence[JsonValue]) -> list[str]:
    found = parse(_ACCOUNTS.validate_python, list(payloads), "accounts")
    return sorted({account.accountName for account in found})


def short_branch(repo: Repo) -> str | None:
    """``refs/heads/<x>`` -> ``<x>``; None for an empty repo."""
    branch = repo.defaultBranch
    return branch.removeprefix(HEADS) if branch and branch.startswith(HEADS) else None


def head(payload: JsonValue, branch: str) -> str | None:
    """The refs filter is a prefix match: the entry whose name is exactly
    ``refs/heads/<branch>``, its 40-hex ``objectId``; None when none is."""
    want = f"{HEADS}{branch}"
    found = parse(_Refs.model_validate, payload, "refs").value
    sha = next((r.objectId for r in found if r.name == want), None)
    return sha if sha and _SHA.fullmatch(sha) else None


def _attrs(org: str, found: Repo) -> dict[str, JsonValue]:
    return {
        "project_name": f"{org} / {found.project.name}",
        "repo": found.name,
        "default_branch": short_branch(found),
        "web_url": repo_url(org, found.project.name, found.name),
    }


def resources(by_org: Sequence[tuple[str, Sequence[Repo]]]) -> list[Resource]:
    """One resource per enabled repo, keyed ``<org>/<project>/<repo>``, each once."""
    unique = {
        f"{org}/{r.project.name}/{r.name}": (org, r)
        for org, found in by_org
        for r in found
    }
    return [
        Resource(ref=ref, name=r.name, attrs=_attrs(org, r))
        for ref, (org, r) in sorted(unique.items())
    ]


def provenance(ref: str, version: str, observed_at: datetime) -> Provenance:
    return Provenance(
        source_system=SYSTEM,
        source_ref=repo_url(*parts(ref)),
        source_version=version,
        observed_at=observed_at,
    )


def repo_node(ref: str, found: Repo, sha: str | None, observed_at: datetime) -> Node:
    """One ``repo`` node; its version is the default branch's head."""
    org = parts(ref)[0]
    return Node(
        kind="repo",
        ref=ref,
        name=found.name,
        attrs=_attrs(org, found),
        provenance=provenance(ref, sha or NEVER_PUSHED, observed_at),
    )


def health(orgs: int, refused: int, mode: Mode) -> Health:
    """Healthy while one organization answers. The detail is every role's, so it
    counts and never names."""
    if not orgs:
        return Health(ok=False, mode=mode, detail="removed: no organization to read")
    if refused == orgs:
        return Health(ok=False, mode=mode, detail="every organization refused access")
    noun = "organization" if orgs - refused == 1 else "organizations"
    detail = f"reads {orgs - refused} {noun}"
    return Health(
        ok=True, mode=mode, detail=detail + (f", {refused} refused" if refused else "")
    )


def basic(pat: SecretStr) -> str:
    """The PAT as an ``Authorization`` value: Basic with an empty user."""
    encoded = base64.b64encode(f":{pat.get_secret_value()}".encode()).decode()
    return f"Basic {encoded}"


def checkout(ref: str, sha: str, authorization: str, observed_at: datetime) -> Checkout:
    """How core clones ``ref`` at ``sha``. No CODEOWNERS and no no-reply domain on
    Azure DevOps (ADR 0019 §6)."""
    return Checkout(
        clone_url=repo_url(*parts(ref)),
        sha=sha,
        auth_header=SecretStr(f"Authorization: {authorization}"),
        owners_paths=[],
        noreply_domain=None,
        provenance=provenance(ref, sha, observed_at),
    )


def who(payload: JsonValue) -> ConnectionData:
    """``connectionData``'s authenticated user."""
    return parse(ConnectionData.model_validate, payload, "connection data")
