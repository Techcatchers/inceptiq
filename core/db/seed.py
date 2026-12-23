"""``python -m core.db.seed <file> --project <slug>`` (``make seed``, ADR 0004 §8): load a
synthetic slice into a project: its examples, the decisions it names (the org's), the
glossary (the project's own, never the org's), and its business users with their
departments (ADR 0014).
Idempotent, and never run at boot. Needs the org and the project to exist already.
"""

import argparse
import asyncio
import json
import os
import uuid
from datetime import datetime
from pathlib import Path
from typing import cast

from pydantic import JsonValue

from core.db import dispose_engine, init_engine, session_scope
from core.db.cr_rows import ExampleRow, NewDecision
from core.db.engine import Session
from core.db.repos import business_users, decisions, departments, examples, profile
from core.db.repos.logins import as_login


class SeedError(Exception):
    """The file or the target project isn't what the seed expects."""


async def _business_users(
    session: Session,
    org_id: uuid.UUID,
    project_id: uuid.UUID,
    users: list[dict[str, JsonValue]],
) -> None:
    """Each ``{login, departments: [{name, signs_off}]}`` once: its departments made by
    name, then the business user, unless the project already has that login."""
    have = {
        u.login.lower()
        for u in await business_users.list_business_users(session, project_id)
    }
    for user in users:
        login = as_login(str(user["login"]))
        if login.lower() in have:
            continue
        picks: list[tuple[uuid.UUID, bool]] = []
        for raw in cast("list[dict[str, JsonValue]]", user["departments"]):
            made, _ = await departments.create_department(
                session, org_id, str(raw["name"])
            )
            picks.append((made.id, bool(raw.get("signs_off"))))
        await business_users.add_business_user(
            session, org_id, project_id, login, picks, added_by="seed"
        )


async def _department(
    session: Session, org_id: uuid.UUID, raw: dict[str, JsonValue]
) -> str | None:
    """A decision's ``department`` by name, made when the org hasn't got it."""
    name = raw.get("department")
    if not isinstance(name, str):
        return None
    made, _ = await departments.create_department(session, org_id, name)
    return str(made.id)


async def load(session: Session, data: dict[str, JsonValue], project_slug: str) -> int:
    """Load ``data`` into ``project_slug``; returns how many examples it holds."""
    org = await profile.get_org(session)
    projects = await profile.list_projects(session, org.id) if org else []
    project = next((p for p in projects if p.slug == project_slug), None)
    if org is None or project is None:
        msg = f"no project {project_slug!r}: create the org and the project first"
        raise SeedError(msg)
    items = cast("list[dict[str, JsonValue]]", data["examples"])
    for item in items:
        row = ExampleRow.model_validate(item | {"project_id": str(project.id)})
        await examples.put_example(session, org.id, row)
    for raw in cast("list[dict[str, JsonValue]]", data.get("decisions") or []):
        decision_id = str(raw["id"])
        if (await decisions.get_decisions(session, [decision_id])).get(decision_id):
            continue
        decided = await decisions.add_decision(
            session,
            org.id,
            NewDecision.model_validate(
                {
                    k: v
                    for k, v in raw.items()
                    if k not in {"id", "decided_at", "department"}
                }
                | {
                    "decided_by": None,
                    "department_id": await _department(session, org.id, raw),
                }
            ),
            decision_id=decision_id,
        )
        if when := raw.get("decided_at"):
            await decisions.set_decided_at(
                session, decided.id, datetime.fromisoformat(str(when))
            )
    glossary = data.get("glossary")
    if isinstance(glossary, dict):
        await profile.merge_project_settings(
            session, project.id, {"glossary": glossary}
        )
    users = cast("list[dict[str, JsonValue]]", data.get("business_users") or [])
    await _business_users(session, org.id, project.id, users)
    return len(items)


async def _main(data: dict[str, JsonValue], project_slug: str) -> int:
    init_engine(os.environ["DATABASE_URL"])
    try:
        async with session_scope() as session:
            return await load(session, data, project_slug)
    finally:
        await dispose_engine()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--project", required=True, help="the project's slug")
    args = parser.parse_args()
    given: Path = args.file
    count = asyncio.run(
        _main(json.loads(given.read_text(encoding="utf-8")), args.project)
    )
    print(f"seeded {count} examples into {args.project}")  # noqa: T201 - a CLI's result
