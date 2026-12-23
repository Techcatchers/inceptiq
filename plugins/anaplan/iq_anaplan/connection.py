"""A connection as one Anaplan user (ADR 0003 §5): what they can read, nothing more."""

from collections.abc import Callable
from datetime import datetime

from inceptiq_sdk import Batch, Connection, Edge, Health, Mode, Node, Resource, Scope
from iq_anaplan import mapping, structure
from iq_anaplan.source import Source


class AnaplanConnection(Connection):
    def __init__(
        self, mode: Mode, source: Source, observed_at: Callable[[], datetime]
    ) -> None:
        self.mode = mode
        self._source = source
        self._observed_at = observed_at

    async def health(self) -> Health:
        """Whether a token can be had and the authorizing user still reads Anaplan."""
        return mapping.health(await self._source.user(self.tokens), self.mode)

    async def resources(self) -> list[Resource]:
        """Every model the authorizing user can read, keyed
        ``<workspace_id>/<model_id>``."""
        return mapping.resources(
            await self._source.workspaces(self.tokens),
            await self._source.models(self.tokens),
        )

    async def revision(self, resource: str) -> str:
        """The model's ``lastModified``: one request. Core skips an unchanged export."""
        model = mapping.split_ref(resource)
        return structure.revision(
            await self._source.model(self.tokens, model), resource
        )

    async def export_config(self, scope: Scope) -> Batch:
        """Describe each Anaplan model in scope: its modules, line items with their
        formulas, lists, actions, and what each formula reads. Never cell data or list
        items."""
        nodes: list[Node] = []
        edges: list[Edge] = []
        for ref in scope.resources:
            raw = await self._source.structure(self.tokens, mapping.split_ref(ref))
            batch = structure.batch(raw, ref, self._observed_at())
            nodes += batch.nodes
            edges += batch.edges
        return Batch(nodes=nodes, edges=edges)

    async def aclose(self) -> None:
        await self._source.aclose()
