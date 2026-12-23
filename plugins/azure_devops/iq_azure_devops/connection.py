"""A connection by one route (ADR 0019 §1): a PAT reads its one organization; a signed-in
user reads every organization their profile belongs to, skipping one that refuses
them."""

from collections.abc import Callable
from datetime import datetime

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
    UpstreamError,
)
from inceptiq_sdk.records import parse
from iq_azure_devops import mapping
from iq_azure_devops.source import LiveSource, Source


class AzureDevopsConnection(Connection):
    def __init__(
        self,
        mode: Mode,
        source: Source,
        observed_at: Callable[[], datetime],
        organization: str | None,
    ) -> None:
        self.mode = mode
        self._source = source
        self._observed_at = observed_at
        self._organization = organization

    async def _orgs(self) -> list[str]:
        """The PAT's (or recorded mode's) one org; else the signed-in user's."""
        if self._source.pat is not None or not isinstance(self._source, LiveSource):
            if not self._organization:
                msg = "azure_devops: this connection names no organization"
                raise ConfigError(msg, fields=("organization",))
            return [self._organization]
        me = parse(
            mapping.Profile.model_validate,
            await self._source.profile(self.tokens),
            "profile",
        )
        return mapping.account_names(await self._source.accounts(self.tokens, me.id))

    async def _reachable(self) -> tuple[int, list[tuple[str, list[mapping.Repo]]]]:
        """How many orgs there are, and each that answered with its repos."""
        orgs = await self._orgs()
        answered: list[tuple[str, list[mapping.Repo]]] = []
        for org in orgs:
            found = await self._source.repositories_if_allowed(self.tokens, org)
            if found is not None:
                answered.append((org, mapping.repos(found)))
        return len(orgs), answered

    async def health(self) -> Health:
        """Whether an organization still answers this connection's credential."""
        orgs, answered = await self._reachable()
        return mapping.health(orgs, orgs - len(answered), self.mode)

    async def resources(self) -> list[Resource]:
        """Every enabled repo the credential reads, keyed
        ``<org>/<project>/<repo>``."""
        return mapping.resources((await self._reachable())[1])

    async def _head(self, ref: str) -> tuple[mapping.Repo, str | None]:
        """The repo and its default branch's head.

        Raises:
            ConfigError: A PAT connection asked for another organization's repo.
        """
        org = mapping.parts(ref)[0]
        if (
            self._source.pat is not None
            and org.casefold() != (self._organization or "").casefold()
        ):
            msg = "azure_devops: the ref is another organization's"
            raise ConfigError(msg)
        found = mapping.repo(await self._source.repo(self.tokens, ref))
        branch = mapping.short_branch(found)
        if branch is None:
            return found, None
        return found, mapping.head(
            await self._source.refs(self.tokens, ref, branch), branch
        )

    async def export_config(self, scope: Scope) -> Batch:
        """Describe each repository in scope: its project, its default branch and
        that branch's head commit. Repository code is not included."""
        observed_at = self._observed_at()
        nodes = []
        for ref in scope.resources:
            found, sha = await self._head(ref)
            nodes.append(mapping.repo_node(ref, found, sha, observed_at))
        return Batch(nodes=nodes)

    async def checkout(self, resource: str) -> Checkout:
        """How core clones ``<org>/<project>/<repo>`` at its default branch's head.

        Raises:
            ModeNotSupported: A recorded connection has nothing to clone.
            ConfigError: No PAT and no token source.
            UpstreamError: The repository is empty, or its branch has no head.
        """
        source = self._source
        if not isinstance(source, LiveSource):
            msg = "azure_devops: checkout needs a live connection"
            raise ModeNotSupported(msg)
        _, sha = await self._head(resource)
        if sha is None:
            raise UpstreamError(None, "the repository is empty")
        # after the calls above, so a token they refreshed is the one git gets
        if source.pat is not None:
            authorization = mapping.basic(source.pat)
        elif self.tokens is not None:
            authorization = f"Bearer {(await self.tokens()).get_secret_value()}"
        else:
            msg = "azure_devops: a live connection needs a PAT or core's token source"
            raise ConfigError(msg)
        return mapping.checkout(resource, sha, authorization, self._observed_at())

    async def aclose(self) -> None:
        await self._source.aclose()
