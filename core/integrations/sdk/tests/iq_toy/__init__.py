"""A toy plugin for the SDK's and the registry's tests: synthetic data only.

The ``toy_entry_point`` fixture (``core/integrations/conftest.py``) installs a copy of
this package, with its own distribution metadata, for one test at a time. It opens no
socket in either mode: live reads the same recorded payloads, so core's tests can run
it as an enabled plugin. ``REACHABLE`` stands in for the system's answer to "who is this
code's user?", and ``TOKENS`` for its token endpoint: it issues tokens, rotates refresh
tokens, and refuses a spent or revoked one, so core's token tests need no real plugin.
"""

from collections.abc import Awaitable, Callable, Mapping
from urllib.parse import urlencode

from pydantic import BaseModel, SecretStr, TypeAdapter

from inceptiq_sdk import (
    AuthError,
    Batch,
    Connection,
    ConnectionConfig,
    ConnectResult,
    Credentials,
    Edge,
    EdgeKind,
    Fact,
    FixtureMissing,
    Grant,
    Health,
    Mode,
    Node,
    NodeRef,
    Plugin,
    ProbeInput,
    ProbeResult,
    Provenance,
    Query,
    RecordedSource,
    Resource,
    Scope,
    Snapshot,
    TokenSet,
)

SYSTEM = "toy"
REACHABLE: dict[str, tuple[str, str] | None] = {
    "code-ada": ("u-ada", "ada@toy.example"),
    "code-bob": ("u-bob", "bob@toy.example"),
    "code-none": None,  # authorized, but nothing installed
}
"""Authorization code -> the (user ID, account) it signs in."""
TOKEN_S = 3600


class ToyTokens:
    """The toy system's token endpoint and its idea of which tokens are good. Tests
    reach it as ``iq_toy.TOKENS`` once the toy is installed; it is fresh per test."""

    def __init__(self) -> None:
        self.access: set[str] = set()
        self.refresh: set[str] = set()
        self.refreshed_with: list[str] = []
        self.rotating = True
        self.refuse = False
        self.before_refresh: Callable[[], Awaitable[None]] | None = None
        """Awaited inside each refresh call, after it is counted: a test holds it."""
        self._issued = 0

    def issue(self) -> Grant:
        self._issued += 1
        access, refresh = f"at-toy-{self._issued}", f"rt-toy-{self._issued}"
        self.access.add(access)
        self.refresh.add(refresh)
        return Grant(
            access_token=SecretStr(access),
            expires_in=TOKEN_S,
            refresh_token=SecretStr(refresh),
        )

    async def refresh_call(self, refresh_token: SecretStr) -> TokenSet:
        token = refresh_token.get_secret_value()
        self.refreshed_with.append(token)
        if self.before_refresh is not None:
            await self.before_refresh()
        if self.refuse or token not in self.refresh:
            msg = "the refresh token was refused"
            raise AuthError(msg)
        issued = self.issue()
        if not self.rotating:
            self.refresh.discard(issued.refresh_token.get_secret_value())
            return TokenSet(access_token=issued.access_token, expires_in=TOKEN_S)
        self.refresh.discard(token)
        return TokenSet.model_validate(issued.model_dump())


TOKENS = ToyTokens()


class ToyConfig(ConnectionConfig):
    region: str = "eu"
    account_id: str | None = None
    """Per connection: from the stored row, never from env."""


class ToyCredentials(Credentials):
    api_key: SecretStr


class ToyScope(Scope):
    accounts: tuple[str, ...]


class ToyProbe(ProbeInput):
    amount_cents: int


class _Account(BaseModel):
    id: str
    name: str
    version: str


class _Deal(BaseModel):
    id: str
    account: str
    amount_cents: int
    version: str


class _Probe(BaseModel):
    input: dict[str, int]
    output: dict[str, int | str | bool | None]


class ToyConnection(Connection):
    def __init__(self, mode: Mode, source: RecordedSource) -> None:
        self.mode = mode
        self._source = source

    def _provenance(self, ref: str, version: str) -> Provenance:
        return Provenance(
            source_system=SYSTEM,
            source_ref=ref,
            source_version=version,
            observed_at=self._source.recorded_at,
        )

    async def _authorized(self) -> None:
        """Live: a token the toy system accepts, asking once more after a refusal,
        as ``HttpClient.request(tokens=)`` does."""
        if self.tokens is None:
            return
        token = await self.tokens()
        if token.get_secret_value() not in TOKENS.access:
            token = await self.tokens(rejected=token)
        if token.get_secret_value() not in TOKENS.access:
            msg = "the toy system refused the token"
            raise AuthError(msg)

    async def health(self) -> Health:
        await self._authorized()
        return Health(ok=True, mode=self.mode, detail="recorded payloads")

    async def resources(self) -> list[Resource]:
        """The toy accounts this connection can read."""
        raw = self._source.bytes("accounts.json")
        accounts = TypeAdapter(list[_Account]).validate_json(raw)
        return [Resource(ref=a.id, name=a.name) for a in accounts]

    async def export_config(self, scope: ToyScope) -> Batch:
        """List the toy accounts in scope, with the raw export as evidence."""
        raw = self._source.bytes("accounts.json")
        accounts = TypeAdapter(list[_Account]).validate_json(raw)
        nodes = [
            Node(
                kind="account",
                ref=a.id,
                name=a.name,
                provenance=self._provenance(a.id, a.version),
            )
            for a in accounts
            if a.id in scope.accounts
        ]
        snapshot = Snapshot(
            object="accounts",
            media_type="application/json",
            content=raw,
            provenance=self._provenance("accounts.json", "recorded"),
        )
        return Batch(nodes=nodes, snapshots=[snapshot])

    async def export_transactions(self, query: Query) -> Batch:
        """List closed toy deals and their amounts in cents."""
        deals = TypeAdapter(list[_Deal]).validate_python(
            self._source.json("deals.json")
        )
        nodes: list[Node] = []
        facts: list[Fact] = []
        edges: list[Edge] = []
        for d in deals:
            seen = self._provenance(d.id, d.version)
            deal = NodeRef(system=SYSTEM, ref=d.id)
            nodes.append(Node(kind="deal", ref=d.id, name=d.id, provenance=seen))
            facts.append(
                Fact(
                    node=deal,
                    predicate="amount_cents",
                    value=d.amount_cents,
                    provenance=seen,
                )
            )
            edges.append(
                Edge(
                    kind=EdgeKind.OWNS,
                    src=NodeRef(system=SYSTEM, ref=d.account),
                    dst=deal,
                    provenance=seen,
                )
            )
        return Batch(nodes=nodes, edges=edges, facts=facts)

    async def probe(self, input: ToyProbe) -> ProbeResult:
        """Replay the recorded payout for a toy deal amount."""
        probes = TypeAdapter(list[_Probe]).validate_python(
            self._source.json("probes.json")
        )
        wanted = input.model_dump()
        for recorded in probes:
            if recorded.input == wanted:
                return ProbeResult(
                    input=wanted,
                    output=recorded.output,
                    provenance=self._provenance("probes.json", "recorded"),
                )
        msg = f"no recorded probe for {wanted}"
        raise FixtureMissing(msg)


class ToyPlugin(Plugin):
    connection_class = ToyConnection
    modes = frozenset(Mode)
    config_model = ToyConfig
    connection_fields = frozenset({"account_id"})
    credentials_model = ToyCredentials
    scope_model = ToyScope
    probe_model = ToyProbe

    async def begin_connect(
        self,
        config: ToyConfig,
        credentials: ToyCredentials,
        *,
        state: str,
        redirect_uri: str,
        install: bool = False,
    ) -> str:
        page = "install" if install else "authorize"
        query = urlencode({"state": state, "redirect_uri": redirect_uri})
        return f"https://toy.example/{page}?{query}"

    async def finish_connect(
        self,
        config: ToyConfig,
        credentials: ToyCredentials,
        *,
        params: Mapping[str, str],
        redirect_uri: str,
    ) -> ConnectResult | None:
        code = params.get("code", "")
        if code not in REACHABLE:
            msg = "the code was refused"
            raise AuthError(msg)
        if (user := REACHABLE[code]) is None:
            return None
        return ConnectResult(
            external_id=user[0],
            account=user[1],
            config={"account_id": user[0]},
            scopes=["accounts.read"],
            manage_url="https://toy.example/manage",
            tenant="Toy Tenant",
            tokens=TOKENS.issue(),
        )

    async def refresh_tokens(
        self,
        config: ToyConfig,
        credentials: ToyCredentials,
        *,
        refresh_token: SecretStr,
    ) -> TokenSet:
        return await TOKENS.refresh_call(refresh_token)

    async def open(
        self, config: ToyConfig, credentials: ToyCredentials | None
    ) -> Connection:
        return ToyConnection(config.mode, RecordedSource(__name__))


plugin = ToyPlugin()
