"""A connection as one GitHub user (ADR 0003 §4): what they and the app can both read,
nothing more (G4)."""

from collections.abc import Callable
from datetime import datetime

from pydantic import JsonValue

from inceptiq_sdk import (
    Batch,
    Checkout,
    ConfigError,
    Connection,
    Health,
    Mode,
    ModeNotSupported,
    Resource,
    Scope,
)
from iq_github import mapping
from iq_github.source import LiveSource, Source


class GithubConnection(Connection):
    def __init__(
        self, mode: Mode, source: Source, observed_at: Callable[[], datetime]
    ) -> None:
        self.mode = mode
        self._source = source
        self._observed_at = observed_at

    async def _installations(self) -> list[mapping.Installation]:
        return mapping.installations(await self._source.installations(self.tokens))

    async def health(self) -> Health:
        """Whether the app is still installed, unsuspended, where the user can reach."""
        return mapping.health(await self._installations(), self.mode)

    async def resources(self) -> list[Resource]:
        """Every repository of every installation the user can reach, keyed
        ``owner/name``."""
        payloads: list[JsonValue] = []
        for installation in await self._installations():
            if not installation.suspended_at:
                payloads += await self._source.repositories(
                    self.tokens, installation.id
                )
        return mapping.resources(payloads)

    async def export_config(self, scope: Scope) -> Batch:
        """Describe each repository in scope: its default branch, visibility,
        language and when it was last pushed. Repository code is not included."""
        observed_at = self._observed_at()
        return Batch(
            nodes=[
                mapping.repo_node(
                    await self._source.repo(self.tokens, ref), observed_at
                )
                for ref in scope.resources
            ]
        )

    async def checkout(self, resource: str) -> Checkout:
        """How core clones ``owner/name`` at its default branch's head, as this user.

        Raises:
            ModeNotSupported: A recorded connection has nothing to clone.
            ConfigError: No token source: the connection wasn't opened by core.
        """
        if not isinstance(self._source, LiveSource):
            msg = "github: checkout needs a live connection"
            raise ModeNotSupported(msg)
        if self.tokens is None:
            msg = "github: a live connection needs core's token source"
            raise ConfigError(msg)
        repo = mapping.repo(await self._source.repo(self.tokens, resource))
        head = await self._source.branch(self.tokens, resource, repo.default_branch)
        # after the calls above, so a token they refreshed is the one git gets
        token = await self.tokens()
        return mapping.checkout(repo, head, token, self._observed_at())

    async def aclose(self) -> None:
        await self._source.aclose()
