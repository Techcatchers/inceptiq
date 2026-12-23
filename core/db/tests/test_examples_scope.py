"""ADR 0012 (migration 0011): an example kept for one CR is listed for that CR only,
beside the project-wide ones; without a CR, only the project-wide ones, as before."""

import uuid

import pytest

from core.db.cr_rows import ExampleRow
from core.db.repos import examples
from core.db.testing import Sessions
from core.db.tests.test_cr_repos import new_cr, setup

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


def _example(
    project_id: uuid.UUID, example_id: str, kind: str, cr_id: str | None = None
) -> ExampleRow:
    return ExampleRow(
        id=example_id,
        project_id=project_id,
        kind=kind,
        title=example_id,
        inputs={},
        readings=[],
        exercises=[],
        source="judge" if cr_id else "seed",
        cr_id=cr_id,
    )


async def test_a_crs_examples_join_the_project_wide_ones(db: Sessions) -> None:
    org_id, project, owner = await setup(db)
    mine = await new_cr(db, org_id, project, owner)
    other = await new_cr(db, org_id, project, owner)
    async with db() as session:
        for row in (
            _example(project.id, "EX-1", "exception"),
            _example(project.id, "DL-1", "normal"),
            _example(project.id, "J-1", "boundary", mine),
            _example(project.id, "J-2", "normal", other),
        ):
            await examples.put_example(session, org_id, row)
        await session.commit()
        wide = await examples.list_examples(session, project.id)
        for_mine = await examples.list_examples(session, project.id, mine)
        for_other = await examples.list_examples(session, project.id, other)
    assert [e.id for e in wide] == ["DL-1", "EX-1"]  # today's callers see no change
    assert [e.id for e in for_mine] == ["DL-1", "J-1", "EX-1"]
    assert [(e.id, e.cr_id) for e in for_other] == [
        ("DL-1", None),
        ("J-2", other),
        ("EX-1", None),
    ]
