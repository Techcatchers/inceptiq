"""``python -m core.db.tools drop-scratch-schemas`` (``make db-clean``): drop the scratch
schemas integration tests create, if a crashed run left any behind (PRD 13 §6)."""

import os
import sys

from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool

SCRATCH_PREFIX = "iq_test_"


def drop_scratch_schemas(url: str) -> list[str]:
    """Drop every ``iq_test_*`` schema and return their names."""
    with create_engine(url, poolclass=NullPool).begin() as connection:
        names = list(
            connection.scalars(
                text("SELECT nspname FROM pg_namespace WHERE starts_with(nspname, :p)"),
                {"p": SCRATCH_PREFIX},
            )
        )
        for name in names:
            connection.execute(text(f'DROP SCHEMA "{name}" CASCADE'))
    return names


if __name__ == "__main__":
    if sys.argv[1:] != ["drop-scratch-schemas"]:
        sys.exit("usage: python -m core.db.tools drop-scratch-schemas")
    dropped = drop_scratch_schemas(os.environ["DATABASE_URL"])
    sys.stdout.write(f"dropped {len(dropped)} scratch schema(s)\n")
