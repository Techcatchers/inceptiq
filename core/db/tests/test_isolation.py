"""The ``db_url`` guard (``core.db.testing.require_isolated``): a test schema whose
search path shows another schema's tables is never migrated, so a test run can't read
or write a developer's ``public``."""

import os
import secrets

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool

from core.db.testing import in_schema, require_isolated

pytestmark = pytest.mark.integration


def test_a_test_schema_that_can_see_another_schemas_tables_is_refused() -> None:
    """The ``db_url`` guard: with a second schema on the path holding
    ``alembic_version`` (a developer's ``public``, say), nothing is migrated."""
    base = os.environ["DATABASE_URL"]
    scratch, other = (f"iq_test_{secrets.token_hex(4)}" for _ in range(2))
    admin = create_engine(base, poolclass=NullPool)
    with admin.begin() as c:
        c.execute(text(f'CREATE SCHEMA "{scratch}"; CREATE SCHEMA "{other}"'))
        c.execute(text(f'CREATE TABLE "{other}".alembic_version (v text)'))
    try:
        leaky = in_schema(base, f"{scratch},{other}")
        with (
            create_engine(leaky, poolclass=NullPool).connect() as c,
            pytest.raises(RuntimeError, match=f"{other}.alembic_version"),
        ):
            require_isolated(c, scratch)
        with create_engine(in_schema(base, scratch), poolclass=NullPool).connect() as c:
            require_isolated(c, scratch)  # its own path: fine
    finally:
        with admin.begin() as c:
            c.execute(text(f'DROP SCHEMA "{scratch}", "{other}" CASCADE'))
