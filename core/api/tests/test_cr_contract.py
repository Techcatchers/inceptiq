"""ADR 0004 §7: every CR, question and Simulate route is in the OpenAPI contract with
its stable ``operation_id``; the gate keeps viewers off every POST, and bad input is a
422 problem, before any database work. Behaviour is in ``test_crs.py`` (integration)."""

import re
import uuid
from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

from core.api.auth.gate import mutation_forbidden
from core.api.auth.tests.support import USERS, settings
from core.api.main import create_app

pytestmark = pytest.mark.anyio

PROJECT = uuid.uuid4()
RULES = {
    "policy_by": "close",
    "amount": "amended",
    "credits": "applied_and_tagged",
    "threshold": "accelerator",
}
ROUTES: list[tuple[str, str, str, object]] = [
    ("POST", f"/api/projects/{PROJECT}/crs", "create_cr", {"text": "Pay 8%"}),
    ("GET", f"/api/projects/{PROJECT}/crs", "list_crs", None),
    ("GET", "/api/crs/CR-1042", "get_cr", None),
    ("GET", "/api/crs/CR-1042/for-you", "get_cr_for_you", None),
    ("GET", "/api/crs/CR-1042/conversation", "get_cr_conversation", None),
    ("GET", "/api/crs/CR-1042/people", "get_cr_people", None),
    ("GET", "/api/crs/CR-1042/risk", "get_cr_risk", None),
    ("GET", "/api/crs/CR-1042/timeline", "get_cr_timeline", None),
    ("GET", "/api/crs/CR-1042/timeline/steps", "get_cr_steps", None),
    (
        "GET",
        "/api/crs/CR-1042/timeline/calls/01a20f8b-edf1-70be-8743-d57403105039",
        "get_cr_call",
        None,
    ),
    ("POST", "/api/crs/CR-1042/messages", "post_cr_message", {"text": "Also Q3"}),
    ("POST", "/api/crs/CR-1042/retry", "retry_cr", None),
    ("POST", "/api/crs/CR-1042/reroute", "reroute_cr", None),
    ("GET", "/api/crs/CR-1042/behaviour", "get_cr_behaviour", None),
    (
        "POST",
        "/api/crs/CR-1042/behaviour/approval",
        "approve_behaviour",
        {"fingerprint": "9f" * 32},
    ),
    ("GET", "/api/crs/CR-1042/simulation", "get_cr_simulation", None),
    ("POST", "/api/crs/CR-1042/simulation", "rerun_simulation", None),
    ("GET", "/api/crs/CR-1042/contract", "get_contract", None),
    (
        "POST",
        "/api/crs/CR-1042/contract/signatures",
        "sign_contract",
        {"version": 1, "fingerprint": "9f" * 32, "departments": []},
    ),
    ("POST", "/api/crs/CR-1042/contract/conformance", "run_conformance", None),
    ("GET", "/api/inbox", "get_inbox", None),
    ("POST", "/api/questions/Q-1042-04/answers", "answer_question", {"option_id": "a"}),
    (
        "POST",
        "/api/questions/Q-1042-04/resolution",
        "resolve_question",
        {"other_text": "The original invoice's rate"},
    ),
    (
        "POST",
        "/api/questions/Q-1042-04/reroute-suggestions",
        "suggest_reroute",
        {"text": "Ask Finance"},
    ),
    ("POST", "/api/questions/Q-1042-04/reminders", "remind_question", None),
    ("GET", f"/api/projects/{PROJECT}/examples", "list_examples", None),
    (
        "POST",
        f"/api/projects/{PROJECT}/simulations",
        "run_simulation",
        {"runs": [{"example_id": "DL-4471", "rules": RULES}]},
    ),
]
IDS = [operation_id for _, _, operation_id, _ in ROUTES]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def http() -> AsyncIterator[AsyncClient]:
    app = create_app(settings(ui_auth_users_json=USERS))
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        yield client


async def sign_in(http: AsyncClient, user: str) -> dict[str, str]:
    password = USERS[user]["password"]
    response = await http.post(
        "/api/auth/login", json={"username": user, "password": password}
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['token']}"}


def operations() -> dict[str, tuple[str, str]]:
    """``operation_id`` → (method, path template), from the app's OpenAPI document."""
    app = create_app(settings(ui_auth_users_json=USERS))
    paths: dict[str, dict[str, dict[str, object]]] = app.openapi()["paths"]
    return {
        str(operation["operationId"]): (method.upper(), path)
        for path, item in paths.items()
        for method, operation in item.items()
    }


@pytest.mark.parametrize(("method", "url", "operation_id", "body"), ROUTES, ids=IDS)
def test_the_route_is_in_the_contract(
    method: str, url: str, operation_id: str, body: object
) -> None:
    contract_method, template = operations()[operation_id]
    assert contract_method == method
    assert re.fullmatch(re.sub(r"\{[^}]+\}", "[^/]+", template), url)
    assert body is None or method == "POST"


BUSINESS = {
    "answer_question",
    "assign_question",
    "ask_department",
    "resolve_question",
    "sign_contract",
    "post_cr_message",
}
"""Open to any role at the gate; the handler checks the business's authority:
``test_gate``'s viewer test and ``test_viewer_authority``."""
GATED = [
    r
    for r in ROUTES
    if r[0] == "POST" and r[2] != "run_simulation" and r[2] not in BUSINESS
]


@pytest.mark.parametrize(
    ("method", "url", "operation_id", "body"), GATED, ids=[r[2] for r in GATED]
)
async def test_a_viewer_is_refused_every_post(
    http: AsyncClient, method: str, url: str, operation_id: str, body: object
) -> None:
    response = await http.request(
        method, url, json=body, headers=await sign_in(http, "val")
    )
    assert response.status_code == 403


def test_a_viewer_may_run_the_what_if() -> None:
    simulations = f"/api/projects/{PROJECT}/simulations"
    assert not mutation_forbidden("POST", "viewer", simulations)
    assert mutation_forbidden("POST", "viewer", f"/api/projects/{PROJECT}/crs")
