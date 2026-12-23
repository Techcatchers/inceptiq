"""The in-memory store's people, departments and the Matcher's cache (ADR 0014): a
mixin, so ``store.py`` stays within the length cap."""

import uuid
from collections.abc import Collection

from core.cr.areas import Picked
from core.cr.tests.fixture import DEPTS
from core.db.people_rows import Department
from core.db.rows import Member
from core.risk.routing import Dept


class PeopleRows:
    people: list[Member]
    areas: dict[str, Dept | None]
    floors: dict[str, Dept | None]

    async def list_people(self, _s: object, _org: uuid.UUID) -> list[Member]:
        return self.people

    async def list_members(
        self, _s: object, _org: uuid.UUID, _project: uuid.UUID
    ) -> list[Member]:
        return self.people

    async def member(
        self, _s: object, _org: uuid.UUID, _project: uuid.UUID, person_id: uuid.UUID
    ) -> Member:
        return next(p for p in self.people if p.id == person_id)

    async def list_departments(self, _s: object, _org: uuid.UUID) -> list[Department]:
        return list(DEPTS.values())

    async def picks(
        self, _s: object, _project: uuid.UUID, wanted: Collection[str]
    ) -> dict[str, Picked]:
        found = self.areas | self.floors
        return {
            a: Picked(found.get(a), "department" if found.get(a) else "none")
            for a in wanted
        }

    async def resolve(self, *_: object) -> None:  # the Matcher: ``areas`` is the cache
        pass
