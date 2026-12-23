# 0001 · Plugin SDK and core's plugin registry

**Status:** accepted, 12 Nov 2026
**PRD:** 04 §1–§2.1 and §3, 05 §3, 06 §1, 13 §5–§6, 14 §3, 16 §3

## Context

The Fri 13 Nov go/no-go needs "every MVP plugin shows its verbs, or has switched to its fallback". `inceptiq_sdk` and the 7 `iq_<name>` packages are empty. PRD 04 fixes the three verbs, read-only by default, provenance, entry-point discovery, the manifest's fields and the testkit's checks. This ADR fixes what it leaves open. Constraints: the SDK imports neither `core` nor a plugin; no vendor names in `core/`; no silent fallbacks; modules ≤ 400 lines.

## Decision

### 1. Types: pydantic v2, frozen, `extra="forbid"`

`pydantic>=2.14` becomes the SDK's only runtime dependency. It is already locked (2.14.3) and is "allowed everywhere" (06 §1.1).

```python
# inceptiq_sdk/records.py: every model is frozen with extra="forbid"; Str1 = non-empty str
class Provenance:  source_system: Str1   # == manifest.id
                   source_ref: Str1      # stable ID or URL in the source system
                   source_version: Str1  # commit SHA, export hash, schema hash, updatedAt
                   observed_at: AwareDatetime
class NodeRef:     system: Str1; ref: Str1                    # identity = (system, ref)
class Node:        kind: Str1; ref: Str1; name: str; domain: str | None = None
                   attrs: dict[str, JsonValue] = {}; provenance: Provenance
class Edge:        kind: EdgeKind; src: NodeRef; dst: NodeRef  # may cross systems
                   attrs: dict[str, JsonValue] = {}; provenance: Provenance
class Fact:        node: NodeRef; predicate: Str1; value: JsonValue; provenance: Provenance
class Snapshot:    object: Str1; media_type: Str1; content: bytes; provenance: Provenance
                   sha256: str           # computed field
class ProbeResult: input: dict[str, JsonValue]; output: dict[str, int | str | bool | None]
                   provenance: Provenance
class Batch:       nodes: list[Node] = []; edges: list[Edge] = []
                   facts: list[Fact] = []; snapshots: list[Snapshot] = []
```

- `EdgeKind` is a `StrEnum` of 05 §2's list. `Node.kind` stays a string, because 05's list is open.
- Transactions (deals, credit memos) are `Node`s plus `Fact`s. There is no sixth record type.
- **Money is integer cents.** `ProbeResult.output` has no float type, so a payout can't arrive as one.
- Core adds `project_id`, `label` (always *observed* for plugin output), `extracted_by` and `gcs_uri` when it stores a record. Plugins never set them.
- `export_config` and `export_transactions` return a `Batch`; `probe` returns a `ProbeResult`. `# Note:` lists, not streams. Move to an async iterator when one export outgrows memory.

### 2. Interface: two ABCs

```python
# inceptiq_sdk/plugin.py
class Mode(StrEnum): LIVE = "live"; RECORDED = "recorded"
class ConnectionConfig(BaseModel): mode: Mode          # required, no default
class Credentials(BaseModel): ...                      # the plugin's fields are SecretStr
class Scope(BaseModel): ...                            # plugins subclass these three
class Query(BaseModel): since: AwareDatetime | None = None; until: AwareDatetime | None = None
class ProbeInput(BaseModel): ...
class Health(BaseModel): ok: bool; mode: Mode; detail: str = ""; expires_at: AwareDatetime | None = None

class Connection(ABC):
    mode: Mode
    @abstractmethod
    async def health(self) -> Health: ...
    async def export_config(self, scope: Scope) -> Batch: raise VerbNotSupported(...)
    async def export_transactions(self, query: Query) -> Batch: raise VerbNotSupported(...)
    async def probe(self, input: ProbeInput) -> ProbeResult: raise VerbNotSupported(...)
    async def subscribe(self, webhook_url: str) -> None: raise VerbNotSupported(...)
    async def writeback(self, kind: str, payload: Mapping[str, JsonValue]) -> None: raise VerbNotSupported(...)
    async def aclose(self) -> None: return None

class Plugin(ABC):
    connection_class: ClassVar[type[Connection]]
    config_model: ClassVar[type[ConnectionConfig]] = ConnectionConfig
    credentials_model: ClassVar[type[Credentials]] = Credentials
    scope_model: ClassVar[type[Scope]] = Scope
    query_model: ClassVar[type[Query]] = Query
    probe_model: ClassVar[type[ProbeInput]] = ProbeInput
    manifest: Manifest                                 # loaded in __init__ (§3)
    async def connect(self, config: Mapping[str, JsonValue],
                      credentials: Mapping[str, SecretStr]) -> Connection: ...  # final
    @abstractmethod
    async def open(self, config: ConnectionConfig, credentials: Credentials | None) -> Connection: ...

def validate_plugin(plugin: Plugin, *, entry_point: EntryPoint) -> None: ...  # raises PluginContractError
```

- The entry point (`iq_hubspot:plugin`) is a `Plugin` **instance**. It holds no state; the `Connection` does.
- `connect()` is written once in the SDK. It validates `config`, validates `credentials` **only in live mode**, then calls `open()`. Failures raise `ConfigError`.
- The plugin's own `scope_model`, `query_model` and `probe_model` give core the JSON Schema for each tool's arguments.
- **Undeclared verbs fail three ways, all loud:**
  - `validate_plugin` rejects a verb that is declared but not overridden, overridden but not declared, or overridden without its own docstring. The docstring is the agent tool's description (14 §2).
  - A call that reaches a base method raises `VerbNotSupported`.
  - The registry never lists an undeclared verb.
- `inceptiq_sdk/errors.py`: `PluginError` ← `PluginContractError`, `ConfigError`, `ModeNotSupported`, `VerbNotSupported`, `AuthError`, `RateLimited(retry_after)`, `FixtureMissing`.
- **Plugins don't log.** They return records or raise; core logs `plugin.*` around every call (16 §3).

### 3. Manifest

- `inceptiq_sdk/manifest.py` holds `Manifest`, a pydantic model of 04 §2.1's fields. **The model is the schema**; `Manifest.model_json_schema()` is the published form.
- `Plugin.__init__` loads it with `importlib.resources.files(<top package>) / "inceptiq-plugin.toml"` and `tomllib`.
- Closed sets are `StrEnum`s: `category`, `auth`, `freshness`, `data_classes`. `capabilities` entries match `export_config | export_transactions | probe | webhooks | writeback.<kind>`. `scopes` is `{required: [...], optional: [...]}`. `config_schema` must be a JSON Schema object.
- `validate_plugin` also checks that `id` equals the entry-point name and matches `^[a-z][a-z0-9_]*$`, and that `version` equals the installed distribution's version.
- `min_core_version` is parsed but **not enforced** until third-party plugins exist. This is the only unenforced field.

### 4. Registry: `core/integrations/registry.py`

```python
class Registry:
    @classmethod
    def load(cls, enabled: Sequence[str], environ: Mapping[str, str]) -> Registry: ...  # PluginLoadError
    def manifests(self) -> list[Manifest]: ...            # every installed plugin
    def verbs(self) -> list[VerbSpec]: ...                # enabled plugins, declared verbs only
    async def connection(self, plugin_id: str) -> Connection: ...  # lazy, cached per plugin
    async def aclose(self) -> None: ...

@dataclass(frozen=True)
class VerbSpec:
    plugin_id: str; verb: str; name: str                  # name = "<plugin_id>.<verb>"
    description: str; input_model: type[BaseModel]; output_model: type[BaseModel]
    call: Callable[[BaseModel], Awaitable[BaseModel]]     # logs plugin.call / plugin.rate_limited
```

- **It loads in the `lifespan` of `create_app()`** (API and worker), is kept on `app.state`, and is closed on shutdown.
- **Boot does no network I/O.** It discovers every entry point, runs `validate_plugin` on each, and validates the env config of each enabled plugin (§6). Connections open on first use.
- **Any failure raises `PluginLoadError` naming the plugin, and the process doesn't start.** That covers an import error, a bad manifest, a verb mismatch, an unknown ID in the enabled list, and bad config. A broken plugin is never skipped, enabled or not.
- **Enabled set:** a new `Settings.plugins_enabled` (`IQ_PLUGINS_ENABLED`, a JSON list, default `[]`). It stands in for `project_integration` until the store lands.
- **The seam for ADK:** `core/agents/tools.py` (later) turns each `VerbSpec` into a `FunctionTool`, and adds scope checks, result caps and redaction. Nothing else in core calls a plugin.
- `app.started` gains a `plugins` field with the enabled IDs and their modes. No new log event.

### 5. Testkit: `inceptiq_sdk/testkit.py`, extra `inceptiq-sdk[testkit]` (pytest, anyio)

```python
# plugins/hubspot/tests/test_contract.py: the whole file
from inceptiq_sdk.testkit import PluginContract
from iq_hubspot import plugin

class TestContract(PluginContract):
    plugin = plugin
    scope = {"pipelines": ["default"]}   # one input per declared verb: scope, query, probe_inputs
```

`PluginContract` carries `@pytest.mark.contract` and `@pytest.mark.anyio`, so `uv run pytest plugins -m contract` picks it up. It runs in **recorded mode with sockets blocked**, and checks:
1. `validate_plugin` passes, and the entry point resolves to this object;
2. each declared verb returns a non-empty `Batch` or `ProbeResult` that survives a dump-and-revalidate round trip;
3. every record's `provenance.source_system` equals the manifest `id`;
4. each undeclared verb raises `VerbNotSupported`, and with no `writeback.*` capability, `writeback` isn't overridden;
5. calling a verb twice gives equal results.

### 6. Config and credentials

- The SDK sees two mappings and nothing else: `connect(config, credentials)`.
- For the MVP, `core/integrations/registry.py` builds them from env. It strips `IQ_PLUGIN_<ID>_`, lowercases the rest, and routes each key by field name into `config_model` or `credentials_model`. Credential values are wrapped in `SecretStr`.
- **A key that is in neither model fails boot, as does a missing required field.** `IQ_PLUGIN_<ID>_MODE` is required for every enabled plugin.
- Later, `core/secrets` resolves `connection.secret_ref` into the same `credentials` mapping. The SDK doesn't change.

### 7. The go/no-go fallback: recorded mode

- **Every plugin ships recorded mode; it is what the contract test runs.** Live mode is added per plugin as its account arrives.
- A plugin splits into a **source** (fetches raw payloads) and a **mapping** (pure: raw payload → records). Recorded mode swaps only the source, so the same mapping runs in both modes.
- Raw payloads live in the package at `iq_<name>/recorded/`, with `_recorded.json` (`{"recorded_at": …}`) supplying `observed_at`. They are synthetic or scrubbed (13 §6).
- `inceptiq_sdk/recorded.py` provides `RecordedSource(package)` with `.json(name)`, `.bytes(name)` and `.recorded_at`. A missing payload raises `FixtureMissing`. It never returns an empty result.
- **Switching is explicit:** `IQ_PLUGIN_<ID>_MODE=recorded`. Nothing falls back by itself. A live-mode failure is an error, and `Health.mode` always reports the mode.

| Plugin | Default | In this design |
|---|---|---|
| `anaplan_cua` | The admin exports by hand | Recorded. The hand-exported Line Items and Actions files go in `recorded/`. Probe replays recorded input → output pairs. |
| `m365` | A personal Microsoft account | Live with other credentials. Recorded until consent or the account exists. |
| `hubspot` | Line items only | Live with a narrower scope. Recorded until the OAuth app is allowlisted. |
| `oracle_fusion` | Emulator; the REST stub is cut line 1 | Live against the emulator's URL. Recorded (Oracle's published payloads, 04 §5) if the stub is cut. |
| `github`, `jira`, `database` | None listed | Recorded until the account or database is reachable. |

**Go/no-go evidence:** `make test-contract` is green for all 7, and `make plugins` (`scripts/list_plugins.py`) prints each plugin's ID, version, verbs, mode and health.

## Rejected

| # | Alternative | Why not |
|---|---|---|
| 1 | Dataclasses for records | No validation at the plugin → core boundary and no JSON Schema for tool arguments or the manifest. We'd write both by hand. |
| 1 | `Provenance` fields flattened onto each record | Four fields repeated five times, and five places to check. |
| 2 | `Protocol` | Optional verbs make the protocol untrue, and it can't supply the base methods that raise. |
| 2 | `dict` for `scope`, `query` and `input` | The tool wrapper would have no argument schema, and the plugin would validate by hand. |
| 3 | A hand-written JSON Schema file, checked with `jsonschema` | A new dependency, and a second source for the same fields. |
| 4 | Log a bad plugin and skip it | A silent fallback: the agent would lose tools without anyone knowing. |
| 4 | Connect to every system at boot | A SaaS outage would stop the API from starting. |
| 5 | A pytest plugin with auto-generated tests | More machinery than one inherited class, and harder to debug. |
| 6 | The SDK or the plugin reads env or Secret Manager | It ties plugins to our deployment. Third parties couldn't reuse them. |
| 7 | Serialized `Batch` files as fixtures | The mapping, which is the plugin's real code, would never run. |
| 7 | Fall back to recorded when live fails | Recorded data would pass as live in the demo. |

## Consequences

- All 7 plugins can pass the go/no-go on recorded data alone; each live source is then one module per plugin.
- One payload set serves the contract test and the fallback. `pytest-recording` cassettes are only needed for testing live sources later.
- The SDK gains a runtime dependency (pydantic). Third-party plugin authors inherit it.
- Seven `tests/test_contract.py` files share a basename, so pytest needs `--import-mode=importlib`.
- **Later work, out of scope here:**
  - the store and `plugin_catalog` sync;
  - OAuth flows and token refresh;
  - webhooks (`subscribe`);
  - writeback and its project opt-in;
  - MCP out-of-process isolation;
  - the vendor API calls themselves;
  - `min_core_version` enforcement.

## As built

Where the code departs from the sketches above, after review:
- **Verb inputs and `open()` are typed `Any` in the base classes.** pyright rejects a narrower parameter in an override, so typed `scope: GithubScope` overrides wouldn't check. `VerbSpec.call` enforces the type at runtime instead (`TypeError` on the wrong input model).
- **`Plugin.modes: ClassVar[frozenset[Mode]]`** (non-empty) lists the modes a plugin can open. **A mode outside it fails boot.** `Plugin.parse_config()` (final) validates env config without opening anything, and the registry calls it at boot. `Registry.modes()` feeds `app.started`.
- **`connect()` refuses a connection whose `.mode` differs** from the one requested (`PluginContractError`), so recorded data can't pass as live.
- **Credentials:** every `credentials_model` field must be `SecretStr` (or optional `SecretStr`), `config_model` may hold none, and config errors are raised `from None` so pydantic's input values never print.
- **Money:** `Fact.value` is the recursive `Value` type, which rejects floats at any depth, as `ProbeResult.output` does.
- **`Snapshot.sha256`** is accepted on input and checked against `content`, so a snapshot round-trips through JSON.
- **More boot checks:** env prefixes that collide between installed IDs, a duplicate enabled ID, `capabilities` empty, config and credentials sharing a field name. A blank env value counts as unset.
- **The testkit** takes `config` (merged, with `mode` forced to recorded) and exposes `block_network(monkeypatch)`, whose limits are noted in the code.
- **`Registry.aclose()`** closes every connection, then raises one `ExceptionGroup`.
- **Not yet:** the deployment-settings versus per-connection-config split, the `contains` and `imports` edge kinds, and the connection key on `VerbSpec.call` land with ADR 0002.
