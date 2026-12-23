"""Business users, departments and sign-off (ADR 0014 §1).

New: ``department`` (one org-wide list, names unique in any case),
``business_user`` (a person in a project), ``business_user_department`` (one or more
per business user, ``signs_off`` per department) and ``area_department`` (the
Matcher's cache). ``person.app_role`` becomes nullable: null is someone the business
added who hasn't signed in yet. Project names become unique in the org, trimmed and in
any case. The role columns become department columns: ``question`` and ``decision``
take ``department_id`` (null is the requester's), ``question`` its ``assignee_id``,
``cr`` its ``auto_route_departments``, and ``contract`` its frozen signer set
(``signer_departments``, ``signer_people``), ``approved_alone`` and
``unmatched_floors``.

The data moves with a frozen copy of ``raci.DEPARTMENTS`` as it stood on 16 Nov:
1. departments: ``org.domains``, the department of every role a person holds, and
   the department of every role a question, decision, CR or contract names (so none
   of those falls back to the requester), deduplicated in any case;
2. every project gets every person with a role or a domain as a business user (both
   were org-wide): a held role signs off for its department, a domain doesn't, OR'd;
3. ``question`` / ``decision.department_id`` from their role (``requirement-owner``
   is null), ``cr.auto_route_departments`` and ``contract.signer_departments`` from
   theirs;
4. logins are matched in any case and stored as given (an email lowercased);
   existing ones are lowercased here, and become unique in any case
   (``uq_person_org_id_lower_login``): two logins of an org that differ only in case
   stop the upgrade, to be merged by hand first (none on demo data);
5. a later project with the same name (trimmed, any case) is renamed from its trimmed
   name to the first free "<name> (2)", "<name> (3)"…
Events aren't rewritten: they're insert-only. ``contract.unmatched_floors`` holds
``{floor, area, verdict}`` objects and ``approved_alone_level`` the level, both frozen
at build.

The downgrade is lossy. It restores ``person.domains`` from their departments,
``stakeholder_roles`` from the first role of each department they sign off for, and
the role columns from each department's first role (every role, for
``auto_route_roles``); and it loses:
- per-project membership: a person's departments become org-wide domains and roles;
- a department the old map doesn't know becomes a role string of its name;
- ``question.assignee_id``: an assignment is gone (its routing stays);
- the contract's ``signer_people``, ``approved_alone``, ``approved_alone_level`` and
  ``unmatched_floors``;
- the Matcher's cache (``area_department``) and every department;
- a person nobody signed in as becomes a ``viewer``;
- renamed projects and lowercased logins stay as they are.

Revision ID: 0016
Revises: 0015
Created: 2026-11-16
"""

import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0016'
down_revision: str | None = '0015'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

FROZEN: dict[str, tuple[str, ...]] = {
    'Finance': ('comp-owner', 'finance-head', 'cfo'),
    'Sales Ops': ('sales-ops-lead',),
    'Engineering': ('dev-lead',),
    'HR and Legal': ('hr-legal',),
    'Operations': ('ops-lead',),
    'IT': ('cio',),
}
"""``raci.DEPARTMENTS`` on 16 Nov 2026. Never import it: the code moves on."""
OWNER = 'requirement-owner'
ROLES = "('viewer', 'editor', 'admin')"
UUIDS = sa.text("'{}'::uuid[]")
TEXTS = sa.text("'{}'::text[]")


def _department(role: str) -> str | None:
    if role == OWNER:
        return None
    return next((name for name, roles in FROZEN.items() if role in roles), role)


def _roles(name: str) -> tuple[str, ...]:
    return next((r for n, r in FROZEN.items() if n.lower() == name.lower()), (name,))


def _create_tables() -> None:
    op.create_table(
        'department',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('org_id', sa.Uuid(), nullable=False),
        sa.Column('name', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['org_id'], ['org.id'], name=op.f('fk_department_org_id_org'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_department')),
    )
    op.create_index('uq_department_org_id_name', 'department', ['org_id', sa.text('lower(name)')], unique=True)
    op.create_table(
        'business_user',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('org_id', sa.Uuid(), nullable=False),
        sa.Column('project_id', sa.Uuid(), nullable=False),
        sa.Column('person_id', sa.Uuid(), nullable=False),
        sa.Column('added_by', sa.Text(), nullable=False),
        sa.Column('added_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['org_id'], ['org.id'], name=op.f('fk_business_user_org_id_org'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['project_id'], ['project.id'], name=op.f('fk_business_user_project_id_project'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['person_id'], ['person.id'], name=op.f('fk_business_user_person_id_person')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_business_user')),
        sa.UniqueConstraint('project_id', 'person_id', name=op.f('uq_business_user_project_id_person_id')),
    )
    op.create_table(
        'business_user_department',
        sa.Column('business_user_id', sa.Uuid(), nullable=False),
        sa.Column('department_id', sa.Uuid(), nullable=False),
        sa.Column('signs_off', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        sa.ForeignKeyConstraint(['business_user_id'], ['business_user.id'], name=op.f('fk_business_user_department_business_user_id_business_user'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['department_id'], ['department.id'], name=op.f('fk_business_user_department_department_id_department'), deferrable=True, initially='DEFERRED'),
        sa.PrimaryKeyConstraint('business_user_id', 'department_id', name=op.f('pk_business_user_department')),
    )
    op.create_table(
        'area_department',
        sa.Column('project_id', sa.Uuid(), nullable=False),
        sa.Column('area', sa.Text(), nullable=False),
        sa.Column('names_hash', sa.Text(), nullable=False),
        sa.Column('verdict', sa.Text(), nullable=False),
        sa.Column('department_id', sa.Uuid(), nullable=True),
        sa.Column('agent_run_id', sa.Uuid(), nullable=True),
        sa.Column('decided_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("verdict IN ('department', 'none', 'ambiguous')", name=op.f('ck_area_department_verdict')),
        sa.ForeignKeyConstraint(['project_id'], ['project.id'], name=op.f('fk_area_department_project_id_project'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['department_id'], ['department.id'], name=op.f('fk_area_department_department_id_department'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['agent_run_id'], ['agent_run.id'], name=op.f('fk_area_department_agent_run_id_agent_run'), ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('project_id', 'area', name=op.f('pk_area_department')),
    )


def _add_columns() -> None:
    op.add_column('question', sa.Column('department_id', sa.Uuid(), nullable=True))
    op.add_column('question', sa.Column('assignee_id', sa.Uuid(), nullable=True))
    op.create_foreign_key(op.f('fk_question_department_id_department'), 'question', 'department', ['department_id'], ['id'])
    op.create_foreign_key(op.f('fk_question_assignee_id_person'), 'question', 'person', ['assignee_id'], ['id'])
    op.add_column('decision', sa.Column('department_id', sa.Uuid(), nullable=True))
    op.create_foreign_key(op.f('fk_decision_department_id_department'), 'decision', 'department', ['department_id'], ['id'])
    op.add_column('cr', sa.Column('auto_route_departments', postgresql.ARRAY(sa.Uuid()), server_default=UUIDS, nullable=False))
    op.add_column('contract', sa.Column('signer_departments', postgresql.ARRAY(sa.Uuid()), server_default=UUIDS, nullable=False))
    op.add_column('contract', sa.Column('signer_people', postgresql.ARRAY(sa.Uuid()), server_default=UUIDS, nullable=False))
    op.add_column('contract', sa.Column('approved_alone', sa.Boolean(), server_default=sa.text('false'), nullable=False))
    op.add_column('contract', sa.Column('unmatched_floors', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False))
    op.add_column('contract', sa.Column('approved_alone_level', sa.Text(), nullable=True))


def _named_roles(c: sa.Connection, org_id: uuid.UUID) -> set[str]:
    """Every role a question, decision, CR or contract of the org names."""
    sql = (
        'SELECT authority_role FROM question WHERE org_id = :o'
        ' UNION SELECT authority_role FROM decision WHERE org_id = :o'
        ' UNION SELECT unnest(auto_route_roles) FROM cr WHERE org_id = :o'
        ' UNION SELECT unnest(signers) FROM contract WHERE org_id = :o'
    )
    return set(c.execute(sa.text(sql), {'o': org_id}).scalars())


def _departments(c: sa.Connection, org_id: uuid.UUID, domains: list[str], people: list[sa.Row[tuple[uuid.UUID, list[str], list[str]]]]) -> dict[str, uuid.UUID]:
    """Step 1: the org's departments, by lowercased name."""
    roles = {r for _, held, _ in people for r in held} | _named_roles(c, org_id)
    wanted = [*domains, *(d for _, _, mine in people for d in mine)]
    wanted += sorted({d for r in roles if (d := _department(r))})
    ids: dict[str, uuid.UUID] = {}
    for name in (n.strip() for n in wanted):
        if name and name.lower() not in ids:
            ids[name.lower()] = uuid.uuid7()
            c.execute(
                sa.text('INSERT INTO department (id, org_id, name) VALUES (:i, :o, :n)'),
                {'i': ids[name.lower()], 'o': org_id, 'n': name},
            )
    return ids


def _business_users(c: sa.Connection, org_id: uuid.UUID, ids: dict[str, uuid.UUID], people: list[sa.Row[tuple[uuid.UUID, list[str], list[str]]]]) -> None:
    """Step 2: every person with a role or a domain, in every project."""
    projects = c.execute(sa.text('SELECT id FROM project WHERE org_id = :o'), {'o': org_id}).scalars().all()
    for person_id, held, mine in people:
        flags: dict[uuid.UUID, bool] = {}
        for name in (d.strip().lower() for d in mine if d.strip()):
            flags[ids[name]] = flags.get(ids[name], False)
        for role in held:
            if department := _department(role):
                flags[ids[department.lower()]] = True
        for project_id in projects if flags else ():
            user_id = uuid.uuid7()
            c.execute(
                sa.text(
                    'INSERT INTO business_user (id, org_id, project_id, person_id, added_by)'
                    " VALUES (:u, :o, :p, :pe, 'migration 0016')"
                ),
                {'u': user_id, 'o': org_id, 'p': project_id, 'pe': person_id},
            )
            for department_id, signs in flags.items():
                c.execute(
                    sa.text('INSERT INTO business_user_department VALUES (:u, :d, :s)'),
                    {'u': user_id, 'd': department_id, 's': signs},
                )


def _move_roles(c: sa.Connection, org_id: uuid.UUID, ids: dict[str, uuid.UUID]) -> None:
    """Step 3: the role columns' departments."""

    def of(role: str) -> uuid.UUID | None:
        department = _department(role)
        return ids.get(department.lower()) if department else None

    for table in ('question', 'decision'):
        rows = c.execute(sa.text(f'SELECT id, authority_role FROM {table} WHERE org_id = :o'), {'o': org_id})  # noqa: S608 - a fixed table name
        for row_id, role in rows.all():
            c.execute(sa.text(f'UPDATE {table} SET department_id = :d WHERE id = :i'), {'d': of(role), 'i': row_id})  # noqa: S608
    for cr_id, roles in c.execute(sa.text('SELECT id, auto_route_roles FROM cr WHERE org_id = :o'), {'o': org_id}).all():
        found = list(dict.fromkeys(d for r in roles if (d := of(r))))
        c.execute(sa.text('UPDATE cr SET auto_route_departments = CAST(:d AS uuid[]) WHERE id = :i'), {'d': found, 'i': cr_id})
    sql = 'SELECT cr_id, version, signers FROM contract WHERE org_id = :o'
    for cr_id, version, roles in c.execute(sa.text(sql), {'o': org_id}).all():
        found = list(dict.fromkeys(d for r in roles if (d := of(r))))
        c.execute(
            sa.text('UPDATE contract SET signer_departments = CAST(:d AS uuid[]) WHERE cr_id = :c AND version = :v'),
            {'d': found, 'c': cr_id, 'v': version},
        )


def _move_data() -> None:
    c = op.get_bind()
    for org_id, domains in c.execute(sa.text('SELECT id, domains FROM org')).all():
        people = c.execute(
            sa.text('SELECT id, stakeholder_roles, domains FROM person WHERE org_id = :o ORDER BY login'),
            {'o': org_id},
        ).all()
        ids = _departments(c, org_id, domains, people)
        _business_users(c, org_id, ids, people)
        _move_roles(c, org_id, ids)
    _logins(c)
    _project_names(c)


def _logins(c: sa.Connection) -> None:
    """Lowercase every login; two that differ only in case stop the upgrade."""
    clashes = c.execute(
        sa.text('SELECT count(*) FROM (SELECT 1 FROM person GROUP BY org_id, lower(login) HAVING count(*) > 1) x')
    ).scalar_one()
    if clashes:
        msg = f'{clashes} logins differ only in case from another of their org: merge those people first'
        raise RuntimeError(msg)
    op.execute('UPDATE person SET login = lower(login) WHERE login <> lower(login)')


def _project_names(c: sa.Connection) -> None:
    """A later project with an org's name (trimmed, any case) takes the first free
    "<name> (n)", from its trimmed name."""
    rows = c.execute(sa.text('SELECT id, org_id, name FROM project ORDER BY id')).all()
    taken: dict[uuid.UUID, set[str]] = {}
    for _, org_id, name in rows:
        taken.setdefault(org_id, set()).add(name.strip().lower())
    seen: set[tuple[uuid.UUID, str]] = set()
    for project_id, org_id, name in rows:
        base = name.strip()
        if (org_id, base.lower()) not in seen:
            seen.add((org_id, base.lower()))
            continue
        names = taken[org_id]
        n = 2
        while f'{base} ({n})'.lower() in names:
            n += 1
        renamed = f'{base} ({n})'
        names.add(renamed.lower())
        c.execute(sa.text('UPDATE project SET name = :n WHERE id = :i'), {'n': renamed, 'i': project_id})


def upgrade() -> None:
    _create_tables()
    _add_columns()
    op.drop_constraint(op.f('ck_person_app_role'), 'person', type_='check')
    op.alter_column('person', 'app_role', existing_type=sa.Text(), nullable=True)
    op.create_check_constraint(op.f('ck_person_app_role'), 'person', f'app_role IS NULL OR app_role IN {ROLES}')
    _move_data()
    op.create_index('uq_project_org_id_name', 'project', ['org_id', sa.text('lower(btrim(name))')], unique=True)
    op.drop_constraint(op.f('uq_person_org_id_login'), 'person', type_='unique')
    op.create_index('uq_person_org_id_lower_login', 'person', ['org_id', sa.text('lower(login)')], unique=True)
    for table, column in (('question', 'authority_role'), ('decision', 'authority_role'), ('cr', 'auto_route_roles'), ('contract', 'signers'), ('contract', 'consulted'), ('person', 'stakeholder_roles'), ('person', 'domains'), ('org', 'domains')):
        op.drop_column(table, column)


def _restore_columns() -> None:
    texts = postgresql.ARRAY(sa.Text())
    op.add_column('org', sa.Column('domains', texts, server_default=TEXTS, nullable=False))
    op.add_column('person', sa.Column('stakeholder_roles', texts, server_default=TEXTS, nullable=False))
    op.add_column('person', sa.Column('domains', texts, server_default=TEXTS, nullable=False))
    op.add_column('question', sa.Column('authority_role', sa.Text(), server_default=OWNER, nullable=False))
    op.add_column('decision', sa.Column('authority_role', sa.Text(), server_default=OWNER, nullable=False))
    op.add_column('cr', sa.Column('auto_route_roles', texts, server_default=TEXTS, nullable=False))
    op.add_column('contract', sa.Column('signers', texts, server_default=TEXTS, nullable=False))
    op.add_column('contract', sa.Column('consulted', texts, server_default=TEXTS, nullable=False))


def _restore_data() -> None:
    c = op.get_bind()
    names = dict(c.execute(sa.text('SELECT id, name FROM department')).all())
    first = {i: _roles(n)[0] for i, n in names.items()}
    op.execute('UPDATE org o SET domains = coalesce((SELECT array_agg(name ORDER BY lower(name)) FROM department d WHERE d.org_id = o.id), \'{}\')')
    links = c.execute(
        sa.text(
            'SELECT b.person_id, l.department_id, bool_or(l.signs_off) FROM business_user b'
            ' JOIN business_user_department l ON l.business_user_id = b.id GROUP BY 1, 2'
        )
    ).all()
    people: dict[uuid.UUID, tuple[list[str], list[str]]] = {}
    for person_id, department_id, signs in links:
        roles, domains = people.setdefault(person_id, ([], []))
        domains.append(names[department_id])
        roles += [first[department_id]] if signs else []
    for person_id, (roles, domains) in people.items():
        c.execute(
            sa.text('UPDATE person SET stakeholder_roles = CAST(:r AS text[]), domains = CAST(:d AS text[]) WHERE id = :i'),
            {'r': sorted(set(roles)), 'd': sorted(domains), 'i': person_id},
        )
    for table in ('question', 'decision'):
        for row_id, department_id in c.execute(sa.text(f'SELECT id, department_id FROM {table} WHERE department_id IS NOT NULL')).all():  # noqa: S608 - a fixed table name
            c.execute(sa.text(f'UPDATE {table} SET authority_role = :r WHERE id = :i'), {'r': first[department_id], 'i': row_id})  # noqa: S608
    for cr_id, ids in c.execute(sa.text('SELECT id, auto_route_departments FROM cr')).all():
        roles = [r for i in ids for r in _roles(names[i])]
        c.execute(sa.text('UPDATE cr SET auto_route_roles = CAST(:r AS text[]) WHERE id = :i'), {'r': roles, 'i': cr_id})
    for cr_id, version, ids in c.execute(sa.text('SELECT cr_id, version, signer_departments FROM contract')).all():
        c.execute(
            sa.text('UPDATE contract SET signers = CAST(:r AS text[]) WHERE cr_id = :c AND version = :v'),
            {'r': [first[i] for i in ids], 'c': cr_id, 'v': version},
        )
    op.execute("UPDATE person SET app_role = 'viewer' WHERE app_role IS NULL")


def downgrade() -> None:
    op.execute('SET CONSTRAINTS ALL IMMEDIATE')  # no deferred check left on a table dropped below
    _restore_columns()
    _restore_data()
    for table in ('question', 'decision'):
        op.alter_column(table, 'authority_role', server_default=None)
    op.drop_index('uq_project_org_id_name', table_name='project')
    op.drop_index('uq_person_org_id_lower_login', table_name='person')
    op.create_unique_constraint(op.f('uq_person_org_id_login'), 'person', ['org_id', 'login'])
    op.drop_constraint(op.f('ck_person_app_role'), 'person', type_='check')
    op.alter_column('person', 'app_role', existing_type=sa.Text(), nullable=False)
    op.create_check_constraint(op.f('ck_person_app_role'), 'person', f'app_role IN {ROLES}')
    for column in ('signer_departments', 'signer_people', 'approved_alone', 'unmatched_floors', 'approved_alone_level'):
        op.drop_column('contract', column)
    op.drop_column('cr', 'auto_route_departments')
    op.drop_constraint(op.f('fk_decision_department_id_department'), 'decision', type_='foreignkey')
    op.drop_column('decision', 'department_id')
    op.drop_constraint(op.f('fk_question_assignee_id_person'), 'question', type_='foreignkey')
    op.drop_constraint(op.f('fk_question_department_id_department'), 'question', type_='foreignkey')
    op.drop_column('question', 'assignee_id')
    op.drop_column('question', 'department_id')
    op.drop_table('area_department')
    op.drop_table('business_user_department')
    op.drop_table('business_user')
    op.drop_index('uq_department_org_id_name', table_name='department')
    op.drop_table('department')
