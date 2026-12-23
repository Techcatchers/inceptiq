"""Migration 0016 (ADR 0014 §1), on a scratch schema: from a 0015 database holding
roles, domains, a stated question, a CR with ``auto_route_roles`` and a contract in
sign-off, roles become sign-off departments and domains plain ones in every project,
the role columns become department columns, a later duplicate project name is renamed;
then the lossy downgrade."""

import pytest
from sqlalchemy import Connection, create_engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.pool import NullPool

from core.db.testing import alembic
from core.db.tests.test_migration_0010 import CR, SETUP
from core.db.tests.test_migration_0011 import CONTRACT, NONE, SIMULATION
from core.db.tests.test_migrations import schema_url

__all__ = ["schema_url"]  # the scratch-schema fixture
pytestmark = pytest.mark.integration
ROLES_0015 = (
    "UPDATE org SET domains = '{Sales, finance}';"
    "INSERT INTO project (id, org_id, slug, name)"
    " SELECT 'ffffffff-ffff-7fff-bfff-ffffffffffff'::uuid, id, 'p2', ' p ' FROM org"
    " UNION ALL SELECT 'eeeeeeee-eeee-7eee-beee-eeeeeeeeeeee'::uuid, id, 'p3', 'P (2)' FROM org;"
    "INSERT INTO person (id, org_id, login, display_name, app_role,"
    " stakeholder_roles, domains) SELECT gen_random_uuid(), id, v.login, v.login,"
    " 'editor', v.roles::text[], v.domains::text[] FROM org,"
    " (VALUES ('Lena', '{comp-owner}', '{}'), ('tomas', '{finance-head}', '{Sales}'),"
    " ('kenji', '{}', '{Sales}')) AS v(login, roles, domains);"
    "INSERT INTO decision (id, org_id, key, value, authority_role, status)"
    " SELECT 'D-0901', id, 'crm.deal.x', 'y', 'sales-ops-lead', 'stated' FROM org;"
    "INSERT INTO question (id, org_id, cr_id, seq, key, text, detector, why,"
    " blocking, authority_role, routing_reason, status, decision_id)"
    " SELECT 'Q-1001-0' || n, org_id, id, n, 'k' || n, 'Q?', 'vague', 'w', true, r,"
    " 'reason', s, d FROM cr, (VALUES (1, 'finance-head', 'stated', 'D-0901'),"
    " (2, 'requirement-owner', 'asked', NULL)) AS v(n, r, s, d);"
    "UPDATE cr SET auto_route_roles = '{comp-owner, finance-head, cfo}'"
)


PERSON = (
    "INSERT INTO person (id, org_id, login, display_name, app_role)"
    " SELECT gen_random_uuid(), id, :login, :login, 'editor' FROM org"
)


def _rows(c: Connection, sql: str) -> list[tuple[object, ...]]:
    return [tuple(r) for r in c.execute(text(sql))]


def _upgraded(c: Connection) -> None:
    assert _rows(c, "SELECT name FROM department ORDER BY lower(name)") == [
        ("finance",),  # org.domains first, so its spelling wins over Finance
        ("Sales",),
        ("Sales Ops",),  # named by the decision only, so it doesn't fall back
    ]
    assert _rows(
        c,
        "SELECT pr.slug, pe.login, d.name, l.signs_off FROM business_user b"
        " JOIN project pr ON pr.id = b.project_id JOIN person pe ON pe.id = b.person_id"
        " JOIN business_user_department l ON l.business_user_id = b.id"
        " JOIN department d ON d.id = l.department_id ORDER BY 1, 2, lower(d.name)",
    ) == [
        (slug, login, name, signs)
        for slug in ("p", "p2", "p3")
        for login, name, signs in (
            ("kenji", "Sales", False),
            ("lena", "finance", True),  # lowercased: no other login collides
            ("tomas", "finance", True),
            ("tomas", "Sales", False),
        )
    ]
    assert _rows(
        c,
        "SELECT q.id, d.name, q.status FROM question q"
        " LEFT JOIN department d ON d.id = q.department_id ORDER BY q.id",
    ) == [("Q-1001-01", "finance", "stated"), ("Q-1001-02", None, "asked")]
    assert _rows(
        c,
        "SELECT d.name FROM decision x JOIN department d ON d.id = x.department_id",
    ) == [("Sales Ops",)]
    assert _rows(
        c,
        "SELECT d.name FROM cr JOIN department d ON d.id = ANY(cr.auto_route_departments)",
    ) == [("finance",)]
    assert _rows(
        c,
        "SELECT d.name, c.signer_people, c.approved_alone, c.approved_alone_level,"
        " c.unmatched_floors, c.status FROM contract c"
        " JOIN department d ON d.id = ANY(c.signer_departments)",
    ) == [("finance", [], False, None, [], "in_sign_off")]
    assert _rows(c, "SELECT slug, name FROM project ORDER BY slug") == [
        ("p", "P"),
        ("p2", "p (3)"),  # from its trimmed name, past the taken "P (2)"
        ("p3", "P (2)"),
    ]


def test_0016_moves_roles_to_departments_and_round_trips(schema_url: str) -> None:
    engine = create_engine(schema_url, poolclass=NullPool)
    with engine.begin() as c:
        alembic(c, "0015")
        c.execute(text(SETUP))
        c.execute(text(CR), {"id": "CR-1001", **NONE})
        c.execute(text(SIMULATION), {"outcome": "ok", "source": "generated"})
        c.execute(
            text(CONTRACT), {"version": 1, "fingerprint": "f1", "status": "in_sign_off"}
        )
        c.execute(text("UPDATE contract SET signers = '{comp-owner, finance-head}'"))
        c.execute(text(ROLES_0015))
        alembic(c, "0016")
        _upgraded(c)
        c.execute(
            text(
                "INSERT INTO person (id, org_id, login, display_name)"
                " SELECT gen_random_uuid(), id, 'priya@acme.test', 'priya' FROM org"
            )
        )  # added by the business: no app role until the first sign-in
        taken = (
            "INSERT INTO project (id, org_id, slug, name)"
            " SELECT gen_random_uuid(), id, 'p4', 'P' FROM org"
        )
        with (
            pytest.raises(IntegrityError, match="uq_project_org_id_name"),
            c.begin_nested(),
        ):
            c.execute(text(taken))
        with (
            pytest.raises(IntegrityError, match="uq_person_org_id_lower_login"),
            c.begin_nested(),
        ):
            c.execute(text(PERSON), {"login": "LENA"})
        alembic(c, "0015", down=True)
        assert _rows(c, "SELECT domains FROM org") == [
            (["finance", "Sales", "Sales Ops"],)
        ]
        assert _rows(
            c,
            "SELECT login, app_role, stakeholder_roles, domains FROM person"
            " ORDER BY login",
        ) == [
            ("kenji", "editor", [], ["Sales"]),
            ("lena", "editor", ["comp-owner"], ["finance"]),
            ("priya@acme.test", "viewer", [], []),  # lossy: never signed in
            ("sofia", "editor", [], []),
            ("tomas", "editor", ["comp-owner"], ["Sales", "finance"]),  # lossy
        ]
        assert _rows(c, "SELECT authority_role FROM question ORDER BY id") == [
            ("comp-owner",),
            ("requirement-owner",),
        ]
        assert _rows(c, "SELECT authority_role FROM decision") == [("sales-ops-lead",)]
        assert _rows(c, "SELECT auto_route_roles FROM cr") == [
            (["comp-owner", "finance-head", "cfo"],)
        ]
        assert _rows(c, "SELECT signers, consulted FROM contract") == [
            (["comp-owner"], [])
        ]
        alembic(c, "head")


def test_0016_stops_on_logins_that_differ_only_in_case(schema_url: str) -> None:
    engine = create_engine(schema_url, poolclass=NullPool)
    with engine.begin() as c:
        alembic(c, "0015")
        c.execute(text(SETUP))
        c.execute(text(PERSON), {"login": "Ana"})
        c.execute(text(PERSON), {"login": "ana"})
        with pytest.raises(RuntimeError, match="1 logins differ only in case"):
            alembic(c, "0016")
