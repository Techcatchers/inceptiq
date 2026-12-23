"""``GET …/connections/{id}/tables`` (ADR 0013 §6, §7): the stored tables with their
marks, in scope only; the sample for admins only, and names and sizes for everyone
else."""

from datetime import UTC, datetime

import pytest

from core.api.tests.conftest import Api, bearer
from core.db.repos import connections, profile
from core.db.repos import tables as repo
from core.db.rows import IntegrationScope, NewConnection
from core.db.testing import Sessions

pytestmark = [pytest.mark.anyio, pytest.mark.integration]
ORG: dict[str, object] = {"slug": "kestrel", "name": "Kestrel Co"}
ATTRS: dict[str, object] = {
    "schema": "s",
    "name": "customer",
    "view": False,
    "comment": None,
    "rows_estimate": 2,
    "primary_key": ["name"],
    "columns": [
        {"name": "name", "type": "str", "db_type": "TEXT", "nullable": False},
        {"name": "email", "type": "str", "db_type": "TEXT", "nullable": True},
    ],
    "sample": [{"name": "C-1", "email": "~0123456789"}],
    "marked": ["email"],
    "suggested": [],
}


async def seeded(db: Sessions, project_id: str, refs: list[str]) -> str:
    async with db() as s:
        org = await profile.get_org(s)
        assert org is not None
        row = await connections.upsert_connection(
            s,
            project_id=project_id,  # type: ignore[arg-type]
            plugin_id="db",
            new=NewConnection(
                plugin_version="0.1.0",
                external_id="u@h:1/d",
                account="u",
                config={},
                scopes=[],
                manage_url=None,
                tenant=None,
            ),
            created_by="ada",
        )
        scope = IntegrationScope(resources=refs)
        await connections.put_scope(
            s, row.project_id, row.id, scope=scope, enabled=True
        )
        for ref in ("s.customer", "s.other"):
            node = repo.TableNode("db", ref, ATTRS, "v1", datetime.now(UTC))  # type: ignore[arg-type]
            await repo.load_table(
                s,
                org_id=org.id,
                project_id=row.project_id,
                connection_id=row.id,
                system="db",
                node=node,
            )
        await s.commit()
        return str(row.id)


async def test_tables_show_marks_and_only_admins_see_samples(
    api: Api, db: Sessions
) -> None:
    http = await api()
    ada = await bearer(http, "ada")
    await http.put("/api/org", json=ORG, headers=ada)
    made = await http.post("/api/projects", json={"name": "Comp"}, headers=ada)
    pid = str(made.json()["id"])
    cid = await seeded(db, pid, ["s.customer"])
    path = f"/api/projects/{pid}/connections/{cid}/tables"
    (table,) = (await http.get(path, headers=ada)).json()
    detail = table["detail"]
    assert (table["ref"], detail["schema"], detail["sample"]) == (
        "s.customer",
        "s",
        [{"name": "C-1", "email": "~0123456789"}],
    )
    email = detail["columns"][1]
    assert (email["sensitive"], email["suggested"]) == (True, False)  # changed by you
    for user in ("val", "eli"):  # a viewer and an editor: names and sizes only
        (seen,) = (await http.get(path, headers=await bearer(http, user))).json()
        assert seen == {
            "ref": "s.customer",
            "name": "customer",
            "rows_estimate": 2,
            "detail": None,
        }
    missing = await http.get(
        f"/api/projects/{pid}/connections/{pid}/tables", headers=ada
    )
    assert missing.status_code == 404
