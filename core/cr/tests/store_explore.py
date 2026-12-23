"""The fake store's exploration rows (``store.Store`` mixes them in): starting,
updating and finishing a run, the CRs the explore stage still owes a run, and the
project's planning graph (``plan``: none unless a test sets one)."""

import uuid
from datetime import datetime
from typing import Any

from core.db.cr_rows import CrRow, ExplorationRow
from core.db.rows import PlanGraph


class ExplorationRows:
    explorations: list[ExplorationRow]
    crs: dict[str, CrRow]
    plan = PlanGraph(models=[], items=[], reads=[])

    async def plan_graph(self, _s: object, _project: uuid.UUID) -> PlanGraph:
        return self.plan

    def tick(self) -> datetime:
        raise NotImplementedError

    async def start(self, _s: object, _org: uuid.UUID, cr_id: str) -> ExplorationRow:
        row = ExplorationRow(
            id=len(self.explorations) + 1,
            cr_id=cr_id,
            started_at=self.tick(),
            ended_at=None,
            outcome=None,
            error_kind=None,
            systems=[],
            impact=None,
            agent_run_id=None,
            notes=None,
        )
        self.explorations.append(row)
        return row

    def _explored(self, eid: int, **changes: Any) -> None:
        i = next(i for i, e in enumerate(self.explorations) if e.id == eid)
        self.explorations[i] = self.explorations[i].model_copy(update=changes)

    async def update_exploration(self, _s: object, eid: int, **changes: Any) -> None:
        if next(e for e in self.explorations if e.id == eid).ended_at is None:
            self._explored(eid, **changes)  # as the repo: an ended run isn't written

    async def finish(self, _s: object, eid: int, **changes: Any) -> None:
        self._explored(eid, ended_at=self.tick(), **changes)

    async def waiting_crs(self, _s: object) -> list[str]:
        """As the repository: ready, or exploring with no run or an open one."""

        def stuck(cr_id: str) -> bool:
            runs = [e for e in self.explorations if e.cr_id == cr_id]
            return not runs or runs[-1].ended_at is None

        return sorted(
            c.id
            for c in self.crs.values()
            if c.status == "ready_to_explore"
            or (c.status == "exploring" and stuck(c.id))
        )
