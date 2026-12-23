# 0018 · The code index on object storage: `text.db` per commit in a bucket, read through a local cache (phases 1 and 2)

**Status:** accepted, 23 Nov 2026
**PRD:** 01 FR-7 (exploration reads the code), FR-15 (sources stay current) · 05 §6 (code retrieval) · 06 §1, §1.1, §4, §6 · 13 §3, §5 · 15 §8 · 16 §3 · **Builds on** ADR 0005 (the code index; this realises part of §8's GCP target and amends it, below), 0007 (exploration, a failed system), 0012 (PROTOLAB reads the chosen functions; a failed run's reason), 0016 (the Linker's `kept_terms` and `repo_map.readme`), 0017 (Purge) · **Migration:** none.

## Context

**The user:** move each repo's code index, `text.db`, from the worker's local workspace disk to object storage: GCS in GCP, and locally the `fake-gcs` container compose already runs. The aim is that local testing validates the GCP behaviour.

**What exists today:**
- **`core/codetext.py`:** `text.db` is SQLite FTS5. It holds `file` (every included file's original text; every slice is read from here, never from the clone), `file_fts`, `symbol_fts` and `model_fts` (bm25), and the vocabulary the Linker's `kept_terms` reads. It is built as `text.db.tmp`, then renamed. It uses SQLite's default rollback journal, so a closed file is complete and opens read-only (`mode=ro`) with no side files.
- **Where it lives:** `workspace.repo_dir(root, project, connection, ref)`, as `<IQ_WORKSPACE_DIR>/<project>/<connection>/<owner>__<name>/{tree,text.db}`. There is one `text.db` per repo: the last sync's, whatever commit a reader asks for.
- **The builder:** `indexing.index_repo` builds it after the indexer and before the history and the load; `repo_sync.unchanged` skips a sync when the SHA and `indexer.INDEXER` match and `text.db` is a file.
- **The readers, all on the worker** (the api never opens it), all through `explore_map.text_db(project_id, system)`, which returns `None` when the file isn't there:
  - `explore_map.map_impact` (fails the system: "the code index isn't on this worker");
  - `explore_link._inputs` and `kept_terms` (a repo with no file is skipped, silently);
  - `prototype.inputs._code` (a repo with no file is skipped, silently);
  - `rederive_read._code` (`None`, so act 6 ended `unindexed`);
  - `core/knowledge/impact.py` and `repo_map.py` take the resolved `Path`.
- **Sizes, measured on the local volume:** ERPNext's `text.db` is 58 MB; PyLyrics-Extractor's is 104 KB. ERPNext's repo directory, clone included, is 361 MB.
- **Compose** runs `fake-gcs` (`fsouza/fake-gcs-server:1.56.1`, `-scheme http -port 4443 -public-host localhost:4443`, no volume) and sets `STORAGE_EMULATOR_HOST=http://fake-gcs:4443` on the api and worker. Nothing in `core` uses it. `google-cloud-storage` 3.17.1 is in `uv.lock` through another package; no `pyproject.toml` declares it.
- **Terraform** has one `runtime` service account for the api and the worker, and a `snapshots` bucket with versioning on. The worker's GCP shape is still a TODO (a volume for the git workspace).
- **ADR 0005 §8** already set the GCP target: an ephemeral Cloud Run Job per sync, `text.db` and a git bundle in a per-org CMEK bucket with a 30-day lifecycle, and the worker reading `text.db` into short-lived memory. Not built.

**A latent bug this fixes.** `prototype.inputs._code` reads the functions by ref "at the exploration's commit", but from the one `text.db` on disk, which is the newest sync's. A repo that moved between Explore and Simulate is read at the new commit while the snapshot says the old one. With one object per commit the reader gets the commit it names.

## Decision

### 1. `core/blobs.py`: the object-storage facade

One module, synchronous, because the library is (callers go through `index_store`, which runs it off the event loop with `asyncio.to_thread`). It knows nothing about code indexes.

```python
class BlobError(Exception):
    kind: Literal["unavailable", "denied", "timeout", "corrupt", "missing"]
class BlobMissing(BlobError): ...

class Bucket:
    def __init__(self, name: str, *, development: bool) -> None: ...
    def check(self) -> None: ...                         # boot, and a download's 404: lists at most one object
    def put_file(self, name: str, src: Path) -> bool: ...  # create-only; False if it already existed
    def get_file(self, name: str, dest: Path) -> int: ...  # bytes; dest written whole or not at all
    def exists(self, name: str) -> bool: ...
    def delete_prefix(self, prefix: str) -> int: ...       # objects deleted
```

- **The minimum API.** Put, get and exists are what the sync and the readers need. `delete_prefix` is in because Purge and disconnect must remove the stored source too (ADR 0005 §5, ADR 0017); without it, a disconnected repo's text would stay in the bucket until the lifecycle rule.
- **Immutable once written.** `put_file` uploads with `if_generation_match=0`, so the store itself refuses an overwrite. A 412 returns `False`: the same commit and indexer were already stored (a sync retried after a lost response, or Re-index at an unchanged commit), which is success, not an error; the stored copy stands and the local build is dropped (§3). This also makes the upload safe for the library's own retry.
- **`get_file` is atomic.** It downloads to a unique temporary file beside `dest` (`tempfile.mkstemp` in `dest`'s directory), `fsync`s it, then `os.replace`s it over `dest`; any failure deletes the temporary file. A reader never sees half a file, and two downloads of one object never corrupt each other.
- **Integrity.** Uploads and downloads use the library's CRC32C checksums (its default). A mismatch is `BlobError("corrupt")`.
- **Timeouts.** Every call passes one: `check`, `exists` and each `delete_prefix` page 10 s; `put_file` and `get_file` `(10, 300)` (connect, read), sized for a 58 MB file with room for a slower link. Retries are the library's defaults for idempotent calls (get, exists, list, delete, and a put with a generation precondition), within a 30-s deadline (`RETRY_S`; the library's default is 120 s), so an unreachable store fails a reader in tens of seconds. No retry loop of our own.
- **Error mapping.** Every library or transport error becomes a `BlobError` with a `kind`, raised outside the handler with no cause and no context, so no URL, bucket or key reaches a failed job's traceback:

  | From | To |
  |---|---|
  | `NotFound` on an object | `BlobMissing` (`get_file`); `exists` returns `False` |
  | `NotFound` on the bucket (`check`, `put_file`, `delete_prefix`'s list) | `BlobError("unavailable")`, message "the bucket doesn't exist" |
  | `Forbidden`, `Unauthorized`, `DefaultCredentialsError`, `RefreshError` | `BlobError("denied")` |
  | `PreconditionFailed` on `put_file` | not an error: returns `False` |
  | a timeout from the transport | `BlobError("timeout")` |
  | `ServiceUnavailable`, `InternalServerError`, `TooManyRequests`, `RetryError`, a connection error | `BlobError("unavailable")` |
  | `DataCorruption` | `BlobError("corrupt")` |

  A `BlobError`'s message is fixed text for its kind. It never holds the object name, the bucket or the library's message, so it is safe in a sync status, a stored run and a log.
- **The emulator.** When `STORAGE_EMULATOR_HOST` is set, `Bucket` builds its client with anonymous credentials and the project `iq-local`, and refuses to start outside `ENVIRONMENT=development`, so a deployed worker can never write to an emulator by accident. Unset, it uses Application Default Credentials (the Cloud Run service account; a developer's `gcloud auth application-default login` against a real dev bucket).
- **A trap to avoid.** The facade makes object handles with `bucket.blob(name)` and never reloads them before a download. A reloaded handle carries the emulator's `mediaLink`, built from `-public-host localhost:4443`, which a container can't reach.
- **The import contract** (13 §5), replacing the comment that says import-linter can't target `google`'s subpackages with a contract that doesn't need to:

  ```toml
  [[tool.importlinter.contracts]]
  name = "google only in core.agents.runtime (ADK) and core.blobs (storage)"  # ADR 0018 §1
  type = "forbidden"
  source_modules = ["core"]
  forbidden_modules = ["google"]
  ignore_imports = ["core.agents.runtime.** -> google", "core.agents.runtime -> google", "core.blobs -> google"]
  allow_indirect_imports = true  # core.cr reaches google through the two facades, as intended
  ```

  `core.blobs` joins the bottom layer (`"core.redis | core.blobs"`), and `core.index_store` joins the "Domain code uses facades" sources and the `core.codetext | core.facts` layer, above `core.workspace`, whose `repo_dir` it reuses.
- **The dependency.** `google-cloud-storage>=3.17` is declared in `core/pyproject.toml` with the comment "ADR 0018: only core/blobs imports it". It is already locked at 3.17.1, so the lock doesn't move. Declaring it is a product call (Decisions, 4).

### 2. The object layout, and `core/index_store.py`

```
gs://<IQ_INDEX_BUCKET>/<project_id>/<connection_id>/<owner>__<name>/<commit>/<indexer>/text.db
```

- **`<indexer>` is in the key.** It is `indexer.INDEXER` with every character outside `[A-Za-z0-9._-]` turned into `-` (today `codegraph-1.2.0-text-2`). The requested key was `<commit>/text.db`, but an `INDEXER` bump rebuilds a repo at the same commit with different bytes (`+text@2` added the README). Without the indexer in the key, that rebuild must overwrite an "immutable" object, and every cached copy of the old one would be read as current. With it, objects never change and a cache entry is always right.
- **Every part is validated** by the same rules as the workspace: `workspace.repo_dir(cache_dir, project, connection, ref)` gives the repo's cache directory and its relative path is the key's prefix; the commit must be 40 lowercase hex characters.
- **The cache mirrors the bucket:** `<IQ_INDEX_CACHE_DIR>/<same relative path>`. One function makes both, so the key and the cached path can't drift.

`core/index_store.py` is the only module that knows this layout. Its functions are async and run `core/blobs` and the file work with `asyncio.to_thread`:

```python
class IndexMissing(Exception): ...   # no object for this repo, commit and indexer
def configure(bucket: blobs.Bucket, cache_dir: Path) -> None
async def stored(project_id, connection_id, ref, commit) -> bool
async def store(built: Path, project_id, connection_id, ref, commit) -> None
async def fetch(project_id, connection_id, ref, commit) -> Path
async def purge(project_id, connection_id, ref: str | None) -> None
# and, as built: build_path (where the sync builds, in the repo's cache directory so the
# rename never crosses a volume), cached_path (tests seed it), cache_dir (the orphan
# sweep) and slug (the indexer's key part)
```

### 3. Upload after build (the sync)

- **Order in `indexing.index_repo`:** checkout → indexer → `codetext.build` into a temporary file in the repo's cache directory → **`index_store.store`** → history and CODEOWNERS → the load. The upload sits before the load so the graph never moves to a commit whose text isn't stored, and outside every transaction (13 §4: no transaction across the network).
- **`store`** uploads the built file to its key (create-only), then renames it into the cache at its mirrored path, then evicts (§4). The worker that built a commit reads it warm. On a 412 the stored copy stands: the build is deleted and the cache is left as it was, so **Re-index at an unchanged commit keeps the stored text** (it reloads the graph; a new indexer or commit is a new key).
- **An upload failure fails the sync.** `BlobError` propagates; `sync_status.failure` stores `failed` with `sha` and `indexer` cleared (the existing rule, so the next run rebuilds), and `error_text` gains one fixed text: "the code index couldn't be stored or checked (<kind>)" (the upload, or `unchanged`'s ask of the bucket). A local disk failure is `BlobError("unavailable")` with the fixed text "the worker's code index cache failed". The built file is deleted, so the cache never holds what the bucket doesn't: a cache that held it would let this worker read an index no other worker can, which is exactly what local testing must not hide. `plugin.sync` logs `outcome: error` with `error.kind` `BlobError`. No retry beyond the library's: a failed sync is retried by the next CR's sync or Sync now, as any failed sync is (ADR 0005 §5).
- **`repo_sync.unchanged`** asks `index_store.stored(project, connection, ref, sha)` instead of `text_db.is_file()`. An object expired by the lifecycle rule or removed by Purge makes the next sync a real one, as ADR 0005 §8 intended.
- **The old file.** After a successful `store`, the sync deletes `<repo>/text.db` and `<repo>/text.db.tmp` if present (`unlink(missing_ok=True)`), so a migrated worker doesn't keep two copies (§6).

### 4. Download and cache on read

- **`fetch`** returns the cached path when the file is there and whole, and sets its modification time to now (the "last used" mark). Whole means the size this process landed it at, or for a copy from before a restart the size SQLite's header gives; a copy that isn't whole is deleted and fetched again. Otherwise it downloads through `get_file` (atomic, §1), then evicts. A whole hit never calls the store: objects are immutable. On a 404 it asks the bucket (`check`), so a missing bucket reads as unavailable, not as a missing object. Each fetch is bounded by `FETCH_S` (120 s), a timeout is `BlobError("timeout")`, and a local `OSError` is `BlobError("unavailable")`; a worker never configured reads as unavailable.
- **Eviction: the 3 most recently used commits per repo** (`KEEP_COMMITS = 3`), by modification time, after every download or store into that repo's directory. Three covers the head, the commit before it, and one CR's explored commit that has since moved. There is no size cap across repos: at 58 MB a commit, 3 commits of 10 repos is under 2 GB. A copy used within `GRACE_S` (10 minutes) is never evicted, whatever the count, so a path handed to a reader keeps working (the Linker holds one across its model call); eviction also deletes the commit's download temporaries and any stray one older than an hour. `# Note:` per-repo count only; add a total-size cap when a worker holds enough repos for it to matter.
- **Concurrent reads on one worker** (several CRs exploring one repo at once; the worker runs four queues in one process) are serialised per repo by one `threading.Lock` held around landing, marking and evicting (fetch's whole thread step, and store's rename and eviction), so a second first read of a commit is a hit and an evictor never races a reader. A reader that already opened the file keeps reading it after an eviction (POSIX keeps an open file's inode).
- **`purge`** deletes the bucket prefix (with its trailing `/`, so `owner__name` never matches `owner__name2`) and the cache directory; `sweep_orphans` sweeps the cache root as it sweeps the workspace (both have the `<project>/<connection>/<repo>` shape). A purge on one worker leaves other workers' cached copies until their eviction or sweep: acceptable while there is one worker, and noted below.

**The readers.** `explore_map.text_db(project_id, system)` becomes `async` and returns `index_store.fetch(project_id, system.connection_id, system.object, system.commit)`, raising instead of returning `None`. Each reader then:

| Reader | Object missing (`IndexMissing`) | Storage failed (`BlobError`) | What the CR shows |
|---|---|---|---|
| **Explore** (`explore_map.wait`, at its end, once per `done` system, before the Linker and the map) | The system becomes `failed`: "the code index for this commit is missing; Sync now rebuilds it" | `failed`: "the code index couldn't be read from storage (<kind>)" | The Impact tab's system row, as any failed repo (ADR 0007). Other repos go on; with none left, the explore ends as it does today when every repo failed. |
| **The Linker and the map** (`explore_link._inputs`, `map_impact`) | Cache hits after `wait`; `map_impact`'s existing failed-system branch stays as the backstop, with the new texts | | |
| **Simulate** (`prototype.inputs._code`) | The job fails with `error_kind = "index_missing"` (`store.fail`, as `sandbox_unavailable` is) | `"index_unavailable"` | The stage's failed PROTOLAB row, with two new `PROTOLAB_WHY` texts: "The code index for the explored commit is gone. Explore again to read the code at its newest commit" and "The code index couldn't be read from storage". |
| **Act 6** (`rederive_read._code`) | Raises; the job ends with `index_missing` | Raises; `index_unavailable` | `contract.rederived`'s warning with `error.kind` `index_missing` or `index_unavailable` (replacing `unindexed`); the job stores nothing, as before, so the Contract page's conformance is unchanged. |

`prototype.inputs`' silent skip goes. `explore_link._inputs` still leaves out a repo whose fetch fails (a race after `wait`), because raising there would fail the whole explore before `map_impact`'s backstop runs; `map_impact` then fails that repo with the stated text in the same run, so a `done` system with no index is always a stated failure. `wait` fetches the repos at once, and `explore.TIMEOUT_S` budgets one `FETCH_S` for them (`explore_map.READY_S`). Moving the fetch to the end of `wait` also takes the one download out of `map_impact`'s and `_inputs`'s database sessions.

### 5. Config and boot

- **Settings:** `index_bucket: str | None` (`IQ_INDEX_BUCKET`) and `index_cache_dir: Path | None` (`IQ_INDEX_CACHE_DIR`, the existing writable-directory validator).
- **The worker's boot** (`check_index` in `core/worker/main.py`, after `check_tools` and the sandbox's check, with a code plugin enabled) checks, in order: `IQ_INDEX_BUCKET` set; `IQ_INDEX_CACHE_DIR` set and not inside `IQ_WORKSPACE_DIR` (the orphan sweep would delete it as a stray repo); `Bucket(IQ_INDEX_BUCKET).check()` passes, so a missing bucket, a missing permission or missing credentials stop the worker here, not at the first sync. Then `index_store.configure(bucket, cache_dir)`. The api needs neither setting.
- **Local (compose and `make up`):**
  - `fake-gcs` keeps its objects on a named volume (`fake-gcs:/storage`), so `make up` doesn't drop them and `docker compose down -v` drops them with the workspace, as it should.
  - No `-external-url`: 1.56.1 builds a resumable upload's address (the library uses one above 8 MB, so ERPNext's always does) from the request itself (`fakestorage/upload.go`, `urlhelper.GetBaseURL(r)`), so a container and the host both reach it; checked in task 1.
  - A one-shot `fake-gcs-init` service (`curlimages/curl`, pinned) creates the bucket `iq-index` with `curl --retry 10 --retry-connrefused` and accepts 409 (it exists). The worker depends on it with `service_completed_successfully`, so `docker compose up` alone works too. No code creates buckets.
  - The worker gets `IQ_INDEX_BUCKET=iq-index` and `IQ_INDEX_CACHE_DIR=/index-cache` on a new `index-cache` volume. Deleting that volume is how a person forces a cold read.
  - `.env.example`: the two settings, and for a worker run on the host, `STORAGE_EMULATOR_HOST=http://localhost:4443` (no hosts line: the resumable address follows the request).
  - CI's `python_integration` job runs the same emulator image (`docker run`, port 4443) with `STORAGE_EMULATOR_HOST`; each test makes its own bucket.
- **Terraform** (`make tf-validate`; a person runs `terraform apply`):
  - `google_storage_bucket.index`, `${var.project_id}-code-index`, in `var.region`: uniform access, public access prevention enforced, **no versioning** (immutable keys need none, and versions would keep purged source), **soft delete off** (`retention_duration_seconds = 0`, so Purge removes the source at once), `force_destroy = !local.is_demo`.
  - **One lifecycle rule:** delete at 30 days from creation, ADR 0005 §8's TTL. An expired head is rebuilt by the next sync; an expired older commit fails Simulate loudly with "Explore again".
  - `google_storage_bucket_iam_member.runtime_index`: `roles/storage.objectUser` on that bucket for the `runtime` account (objects only; no bucket or IAM admin). The api shares that account today; a worker-only account is a production item.
  - `IQ_INDEX_BUCKET` in `backend_env`; `IQ_INDEX_CACHE_DIR` on the worker with the workspace volume when that TODO lands. On Cloud Run's in-memory filesystem the cache counts against the worker's memory, which `KEEP_COMMITS` bounds.

### 6. Moving existing local indexes

No backfill. On the first sync of each repo after the deploy, `unchanged` asks the bucket, finds nothing, and rebuilds and uploads (about 70 s for ERPNext). Every CR syncs its repos before exploring, and Sync now does the same, so the head of every connected repo moves on its own. The sync then deletes the old `<repo>/text.db`. An exploration made before the deploy at a commit that is no longer the head has no object; its next Simulate fails with "Explore again", which re-syncs and reads the head. A backfill could only rebuild heads, which the first sync already does.

### 7. Logs (16 §3)

A new `index.*` family, logged by `core/index_store.py`; `project_id` and `connection_id` are bound by the job:
- `index.stored`: an upload; `duration_ms`, `attrs.bytes` and `attrs.existed` (the 412 case); `outcome: error` with `error.kind` the `BlobError` kind.
- `index.stored` also carries `attrs.evicted`.
- `index.fetched`: a cold download; `duration_ms`, `attrs.bytes`, `attrs.evicted` (a count); `outcome: error` with `error.kind` (`timeout` for `FETCH_S`, `unavailable` for the local cache). A cache hit logs nothing.
- `index.missing`: a warning, a reader found no object.
- `index.purged`: a purge; `attrs.objects` (a count; `outcome: skipped` at zero), or `outcome: error` with `error.kind`.

Never an object name, the bucket, a ref, an owner, a path or a file's text. `contract.rederived` gains the `error.kind` values `index_missing` and `index_unavailable`.

### 8. Phase 2, recorded and not built

**Now written out, below: [Phase 2](#phase-2-no-clone-kept-the-per-org-key-and-cmek-accepted-23-nov) (accepted, 23 Nov).** The paragraph here is the record as phase 1 was accepted.

**A temporary clone per sync, so the worker keeps nothing between jobs.** Phase 1 keeps the blobless clone `tree/` on the worker's disk for incremental fetch and `git log` history. Phase 2 replaces it with ADR 0005 §8's design: the sync runs in its own temporary directory (a fresh blobless clone, or one restored from a git bundle in the same bucket), and the only state left is the bucket and the Postgres graph. With it, the cache can become memory-backed with a short life, the per-org prefix and CMEK can land, and the parked production rule "no source on a backend server" becomes reachable. Trigger: the first GCP deploy of the worker, or a second worker.

## As built

Phase 1 is. Where it departs from the text as first accepted (the sections above now state the built behaviour):
- **No `-external-url`:** 1.56.1 builds the resumable address from the request (`fakestorage/upload.go`), so neither the flag nor the `.env.example` hosts line is needed (§5).
- **`explore_link._inputs` keeps one skip:** a fetch that fails after `wait` leaves the repo to `map_impact`, which fails it with the stated text; raising there would fail the whole explore (§4).
- **Act 6's kinds:** `rederive_read` raises, and `contract.rederived` logs `index_missing` or `index_unavailable` instead of `unindexed` (§4).
- **A 404 on an upload or a list is the bucket's** ("the bucket doesn't exist"), and a download's 404 asks the bucket, so a missing bucket reads as unavailable (§1, §4).
- **`BlobError.kind` has `missing`,** `BlobMissing`'s kind (§1).
- **64-hex SHAs are valid commits,** as `workspace.checkout` takes them (§2).
- **The boot checks are `check_index`,** called after `check_tools` and the sandbox's check (§5).
- **Public helpers in `index_store`:** `build_path`, `cached_path`, `cache_dir` and `slug` (§2).
- **`sync._settle` purges the stored index** of a repo that left the scope mid-run (the upload comes before the load's scope check); a refused purge is logged and the run still settles as skipped.
- **Re-index keeps the stored text** for an unchanged commit and indexer: a 412 drops the local build (§3).
- **Concurrency:** one lock per repo around landing, marking and evicting, a 10-minute grace window, and a size or SQLite-header check on every hit (§4).
- **The fetch is bounded:** `FETCH_S` (120 s) a fetch, the library's retries at 30 s a call, and `wait`'s fetches run at once within `explore.TIMEOUT_S` (§1, §4).
- **No cause chain:** a `BlobError` carries no cause or context; local disk failures and an unconfigured worker are `BlobError("unavailable")` with fixed texts (§1, §4).
- **`requests` is declared** by `core` beside `google-cloud-storage` (only `core/blobs` imports it).

## Options weighed

| Option | Why not |
|---|---|
| **Keep the local disk** | No change today, but GCP needs a persistent disk on a Cloud Run worker, which it doesn't have (an in-memory filesystem is lost on every restart). A second worker can't read the first one's index. And local testing would never exercise the path GCP needs. |
| **A shared NFS disk (Filestore)** | A POSIX disk every worker mounts. SQLite's locking over NFS is unreliable, Filestore's smallest tier is costly for 100 MB of data, it needs a VPC connector, compose can't reproduce it, and ADR 0005 §8 ruled out a clone on a shared server. |
| **The bucket mounted as a volume (Cloud Storage FUSE)** | No download code, but SQLite's random reads over FUSE are slow and unlocked, the mount behaves differently from `fake-gcs`, so local testing wouldn't validate it. |
| **Postgres full-text search** | Rejected in ADR 0005 §8: customers' source in the main database and its backups, `ts_rank_cd` isn't bm25, and `codetext`, the ranking and its evals would all be redone. |
| **The existing `snapshots` bucket, under a prefix** | Its versioning keeps a deleted object's versions, so Purge wouldn't remove the source; and its retention is the snapshots', not the index's. |
| **One object per repo, overwritten each sync** | Readers at an older commit (Simulate after a move) would read the wrong commit, as they do today, and every worker's cache would need a freshness check against the bucket. |
| **This: one immutable object per repo, commit and indexer, with a local cache** | Chosen. The standard library does the cache (files, `os.replace`, `utime`), the library is already locked, local and GCP run the same code against the same API, and a reader at any commit within the TTL reads that commit. |

## Consequences

- **Source text now sits in a bucket** as well as in the clone on the worker. It is private (no public access), encrypted by Google's default keys, deleted by Purge and disconnect, and expired after 30 days. CMEK and the per-org prefix are ADR 0005 §8's and wait for phase 2. The parked prod-0001 §6 rule ("GCS holds no source") is not met in phase 1, and neither is it today: the worker's disk holds the same text.
- **Simulate reads the explored commit,** not the newest: the latent bug in Context is fixed. A Simulate on an exploration older than 30 days, or made before this deploy at a commit that has moved, fails with "Explore again" instead of reading other code.
- **The first sync of every repo after the deploy is a full rebuild** (about 70 s for ERPNext).
- **A cold read costs a download** (58 MB for ERPNext: about a second in-region, less locally). A hit costs a `stat` and a `utime`.
- **An `INDEXER` bump** makes every older commit's object unreadable to the new code (its key has the old indexer). Heads rebuild on their next sync; Simulate on an older exploration fails with "Explore again". Bumps are rare and already rebuild every repo.
- **A purge on one worker** leaves other workers' cached copies until their eviction or orphan sweep. There is one worker today.
- **No migration, no API shape change, no web change.** The stage's two new texts come from `stage_words`.
- **Contracts, schemas, migrations:** the new import contract and two layer edits (§1); `core/pyproject.toml` gains `google-cloud-storage`; `Settings` gains two fields; compose gains `fake-gcs-init`, two volumes and one flag; Terraform gains a bucket, its IAM and two variables. No Alembic migration.

## Phase 2: no clone kept, the per-org key and CMEK (accepted, 23 Nov)

**Status:** accepted, 23 Nov 2026. **PRD:** 01 FR-7, FR-15 · 05 §6 · 06 §1.1, §4, §6 · 15 §8 · **Builds on** phase 1 above, and amends ADR 0005 §1 (the persistent clone) and §8 (the bundle and the job) · **Migration:** none

### P.1 Context

What phase 1 leaves on the worker, verified in the code:
- **Only the sync touches the clone.** `core/workspace.py` is the only module that runs git. `checkout` clones once into `<IQ_WORKSPACE_DIR>/<project>/<connection>/<owner>__<name>/tree/` and fetches on every later run. Its users are `indexing.index_repo` (`checkout`, then `indexer.index` and `codetext.build` read `tree/`, then `history` and `codeowners`) and `core/integrations/sync.py`: `_run` makes the repo's directory, `_settle` deletes it for a repo that left the scope, and `purge` and `sweep_orphans` call `workspace.delete` and `workspace.repos`. Nothing else reads `tree/`: every reader opens `text.db` through `index_store.fetch` (§4), and `core/knowledge/impact.py` and `repo_map.py` take the resolved path.
- **History is computed at the sync and stored.** `workspace.history` (a year of non-merge commits, offline, with `GIT_NO_LAZY_FETCH=1`) feeds `facts.file_attrs`, whose `churn_365d`, `fix_commits_365d` and `top_authors` go into `node.attrs`, and `match_authors` writes `code_author`. No reader runs git.
- **What the kept clone buys:** a changed-commit sync fetches only new commits and checks out only changed blobs. An unchanged commit never reaches git, because `repo_sync.unchanged` asks the bucket first.
- **What it costs:** ERPNext's clone is 361 MB on the worker between syncs. That is the source the parked prod-0001 §6 rule says no backend server keeps, and a second worker can't share it.

From ADR 0005 §8's target, phase 2 takes the per-org prefix, CMEK and a short-lived reader cache. The git bundle is rejected on measurement (P.3). The ephemeral Cloud Run Job is phase 3 (P.4).

### P.2 Rule check (AGENTS.md)

Nothing is broken.
1. **Facades:** no new library. The temporary directory is the standard library's `tempfile` and `shutil`, and git still runs only in `core/workspace.py`.
2. **Models through LiteLLM:** no model call.
3. **LLMs never state a figure:** untouched.
4. **400 lines:** `core/workspace.py` (230 lines) and `core/integrations/sync.py` (399) shrink, since the fetch branch, `delete`, `_root` and the repo directory go. `core/index_store.py` (341) gains the org part and `expire`, about 25 lines. If it passes 400, the eviction and `expire` move to `core/index_cache.py`.
5. **Design gate:** no screen changes.
6. **Logs:** no new event, and no path is logged. A scratch directory's name is random, and it is never logged either.
7. **No silent fallbacks:** `IQ_INDEX_RUNNER` unset outside development, or set to `job`, stops the worker at boot (P.4). A stale `IQ_WORKSPACE_DIR` left in someone's `.env` is ignored (`Settings` has `extra="ignore"`), which changes no behaviour, because nothing reads it.
8. **Tests ship with the code** (P.10).
9. **No vendor names in core:** the runner's values are `local` and `job`, and the boot message names this ADR, not a vendor. "Cloud Run" appears only here and in Terraform.
10. **Tidy:** `make check` green.

In addition: systems of record stay read-only (git only clones), the token still reaches git only through `GIT_CONFIG_*`, core and plugins don't import each other, and no agent changes.

### P.3 The sync in a temporary directory

**One fresh blobless clone per changed-commit sync, in a directory that exists only for that run.**

- **`workspace.clone(dest, *, clone_url, sha, auth_header) -> Path`** replaces `checkout`: `git clone --filter=blob:none --no-checkout` into `dest/tree`, then `git checkout --force --detach <sha>`. The URL and SHA checks, `_safety()` and `_env()` are unchanged. The `cloned` branch (`remote set-url`, `fetch --prune`, `clean -fdx`) goes, because a fresh clone has nothing to fetch or clean.
- **The directory.** `indexing.index_repo` makes it with `tempfile.mkdtemp(prefix=workspace.SCRATCH_PREFIX)` (`"iq-sync-"`, mode 0700, in the standard temporary directory, so `TMPDIR` moves it). Inside it run the clone, the indexer, `codetext.build`, `index_store.store`, `history` and `codeowners`. A `finally` removes it with `asyncio.shield(asyncio.to_thread(shutil.rmtree, scratch, ignore_errors=True))`: on success, on any exception, and on cancellation (the job's timeout or the worker stopping), off the event loop (0.57 s for ERPNext's 352 MB), and a second cancel can't skip it. It is removed **before the load**, so the 352 MB isn't held while the graph's transaction waits on the connection's lock. `text.db` is still built at `index_store.build_path`, in the cache directory and outside the scratch, so its rename into the cache never crosses a volume (§3).
- **What a kill leaves.** A `SIGKILL` or an out-of-memory kill skips the `finally`. `workspace.sweep_scratch(max_age_s)` deletes every `iq-sync-*` directory in the temporary directory whose modification time is older than `SCRATCH_STALE_S` (3600 s, twice the sync job's 1800-s timeout). No live run can be that old, so the sweep is safe from any process at any time. `sweep_orphans` calls it at the worker's startup and every 5 minutes (`RECOVER_CRON`). It matches only its own prefix, so it never deletes anything else in `/tmp`.
- **The history facts are unchanged.** A blobless clone has every commit and tree, which is all `history` reads. Measured on ERPNext at `16a4af1f`: a fresh clone's output for `history`'s exact `git log` command is byte-identical to the kept clone's at the same commit (2,452,154 bytes, the same SHA-1). `churn_365d`, `fix_commits_365d`, `top_authors` and `code_author` keep their meaning and their values.
- **The cost, measured on ERPNext from the user's Mac:**

  | | Phase 1 (kept clone) | Fresh blobless clone (chosen) | Restore a git bundle | `--shallow-since=365.days` |
  |---|---|---|---|---|
  | Get the history | `fetch` of the new commits (not measured; seconds for a day's commits) | `clone`: 17.0 s, 134 MB | download 74 MB, `unbundle` 2.0 s, `fetch` 9.2 s | `clone`: 3.9 s, 41 MB |
  | Check out the SHA | changed blobs only | 4.8 s (every blob at the head) | 4.6 s | about the same |
  | After the sync | nothing | nothing | `bundle create` 2.1 s, then upload 74 MB | nothing |
  | Kept between syncs | 361 MB on the worker | nothing | a 74 MB object in the bucket | nothing |
  | `history`'s output | the reference | byte-identical | byte-identical | **differs** (5,892,003 bytes: the commits at the cut list every file as added) |

  A changed-commit sync of ERPNext costs about 20 s more than in phase 1 (about 22 s of git, in a full sync of about 70 s). An unchanged commit costs nothing, as before. Two syncs at once (`IQ_INDEX_CONCURRENCY=2`) hold about 1.1 GB of scratch at peak: each has 352 MB of clone and checkout, CodeGraph's 116 MB `.codegraph/`, and the 58 MB `text.db` build in the cache.
- **Why not the bundle.** This answers ADR 0005 §8's "to verify": a blobless clone *can* be bundled (git 2.36's `git bundle create --filter=blob:none` writes a v3 bundle), but git refuses to clone one ("cannot clone from filtered bundle"), so a restore is `git init`, the promisor settings by hand, `unbundle` and `update-ref`. It saves about 5 s on ERPNext. It costs a mutable object per repo (or 74 MB per commit), an upload on every sync, and **every commit's author name and email in the bucket**, where ADR 0005 §6 keeps an email in memory and stores only its hash. Rejected.
- **Why not `--shallow-since`.** It is the fastest, and prod-0001 §6 planned it, but the commits at the cut list every file they hold as changed, which inflates `churn_365d` for every file older than the cut. Rejected.
- `# Note:` the clone fetches every branch's commits. A fetch by commit ID (`git fetch --filter=blob:none origin <sha>` after `git init`: 15 s in all on ERPNext, identical history) is the upgrade if clone time matters. It needs a host that serves a commit by ID: GitHub does, and a `file://` test remote needs `uploadpack.allowAnySHA1InWant`.

### P.4 The runner seam: `IQ_INDEX_RUNNER`

- **The setting:** `Settings.index_runner: Literal["local", "job"] | None` (`IQ_INDEX_RUNNER`). `local` runs `indexing.index_repo` in-process on the worker, in P.3's temporary directory.
- **At boot** (`check_index`, with a code plugin enabled): unset with `ENVIRONMENT=development` means `local`. Unset outside development stops the worker with "IQ_INDEX_RUNNER is required outside development: local clones and indexes source on this worker". `job` stops it everywhere with "IQ_INDEX_RUNNER=job isn't built yet (ADR 0018 phase 3)". A deploy therefore has to choose, in its configuration, to run source through the worker.
- **No runner facade yet.** The one call site is `repo_sync.attempt`'s call to `indexing.index_repo`. A facade with one implementation is a seam nothing exercises; phase 3 puts the launcher's facade at that call site. `# Note:` one runner; the facade comes with the second.
- **Phase 3, recorded: the Cloud Run Job runner.** Trigger: the first GCP deploy of the worker, or a second worker that must hold no source. It needs `core/index_runner.py` (the job launcher's facade, on a new Google client library, `google-cloud-run`, added then); an entry point (`python -m core.integrations.index_job`) that runs P.3's steps and the load; the job's own service account (read the one connection's token, write the graph rows, read and write its org's prefix, reach the code host, nothing else); its egress rule; a `google_cloud_run_v2_job` in Terraform; and the image in the deploy stage. **Why not now:** nothing local can run a Cloud Run Job (there is no emulator), so the launcher, the job's identity and its egress would merge untested. One design question is also open, and the deploy answers it: how the job gets the token (from Postgres with the token store's key, or handed over by the worker) without the token reaching the execution's metadata.

### P.5 The per-org prefix

- **The key:** `<org_id>/<project_id>/<connection_id>/<owner>__<name>/<commit>/<indexer>/text.db`. The org is a UUID, validated as a path part like the others.
- **The cache path doesn't carry the org:** it stays `<IQ_INDEX_CACHE_DIR>/<project>/<connection>/<owner>__<name>/<commit>/<indexer>/text.db`. A project ID is unique across orgs, and the cache sweep keeps its `*/*/*` shape. `_where` still makes both from one set of parts, so they can't drift: the key is the org followed by the cached path's relative path.
- **Who passes the org.** `index_store`'s `stored`, `store`, `fetch` and `purge` take `org_id` first. The sync has it on the row (`ConnectionRow.org_id`). `explore_map.text_db` gains `org_id` as its first argument: its four CR callers pass `cr.org_id` (`explore_map.wait`, which gains the argument from `explore`, and `map_impact`, `explore_link._inputs`, and `prototype.inputs._code` through `bundle.cr`), and `rederive_read._code` passes `row.org_id`. The `purge` job gains an `org_id` argument, which `sync_queue.enqueue_purge` takes from the row at its three callers (the scope save, disconnect and the knowledge base's Purge).
- **No migration, as long as phase 2 merges in this PR.** Phase-1 objects exist only on developers' `fake-gcs` volumes from testing this branch: main has none, and no deployed bucket exists. Under the new key they are simply not found, so each repo's next sync rebuilds and uploads, as §6 describes. The old objects are never purged, so a developer drops the `fake-gcs` volume once. A `purge` job queued in a developer's Redis before the change has no `org_id` and fails once; Purge again.

### P.6 CMEK

**In now, in Terraform only.** The code changes nothing: a bucket's default key applies on the server, so `core/blobs` sends nothing new, and `fake-gcs` has no keys to ignore.
- `google_project_service.apis` gains `cloudkms.googleapis.com`.
- `google_kms_key_ring.index` (`code-index`, in `var.region`) and `google_kms_crypto_key.index` (`code-index`, rotated every 90 days).
- `data.google_storage_project_service_account.gcs` and `google_kms_crypto_key_iam_member.gcs_index`: `roles/cloudkms.cryptoKeyEncrypterDecrypter` on that key for the storage service agent, the only identity that uses it. The `runtime` account needs no KMS role.
- `google_storage_bucket.index` gains `encryption { default_kms_key_name = google_kms_crypto_key.index.id }` and a `depends_on` on the grant, so no object is ever written with Google's key.
- **Why now:** the bucket isn't applied yet. Set before the first apply, every object is CMEK from the start; set later, the objects already there keep Google's key until they are rewritten.
- **One key per deployment is one key per org:** a deployment has one org (`profile.get_org`). Per-org keys within one deployment are a production item.
- **Checked by** `make tf-validate` and `make tf-plan ENV=dev`; a person runs `apply`. GCP never deletes a key ring, so a re-apply after a `terraform destroy` must import the ring first (`terraform import`). The Terraform README says so.

### P.7 The reader cache

**It stays on disk, with phase 1's eviction, and gains an idle limit.** On Cloud Run the filesystem is in memory, so this disk cache already is the memory-backed cache ADR 0005 §8 describes; locally it is the `index-cache` volume. What ADR 0005 §8 adds, and phase 1 lacks, is a short life.
- **`index_store.expire()`** deletes every cached commit directory whose `text.db` wasn't used for `IDLE_S` (1800 s), with the download temporaries in it, under the repo's lock. `sweep_orphans` calls it every 5 minutes. `IDLE_S` is longer than `GRACE_S` (600 s), so a path handed to a reader still keeps working. `KEEP_COMMITS = 3` stays, for a busy repo.
- **The memory it costs on Cloud Run:** only what was read in the last 30 minutes, at most 3 commits a repo: 58 MB for one ERPNext commit, 174 MB while three are in use.
- **Why not an in-memory SQLite database** (`sqlite3.deserialize`): every reader takes a `Path` (`impact.py`, `repo_map.py`, `codetext`), so each would change, and each connection would hold its own 58 MB copy. On Cloud Run that is the same memory twice over; locally it gives nothing.
- **For several workers:** a purge on one worker now leaves another worker's cached copy for at most `IDLE_S`. In phase 1 that lasted until an eviction or the orphan sweep, with no bound.

### P.8 What the orphan sweep, purge and `workspace.delete` become

| Phase 1 | Phase 2 |
|---|---|
| `workspace.checkout`: clone once, then fetch | `workspace.clone`: always fresh, into a scratch directory (P.3) |
| `workspace.delete`; `repo_dir` and `connection_dir` for the clone | `delete` goes. `repo_dir` and `connection_dir` stay, for `index_store`'s layout only, and `repos` stays, for the cache sweep. |
| `sync._run` makes the repo directory; `_root`, `_Env.root` and `sync.configure(root=)` | All go. `repo_sync.attempt` and `indexing.index_repo` lose their `repo` argument. |
| `sync._settle`: a repo that left the scope loses its stored index and its directory | Its stored index only: the scratch is already gone. |
| `sync.purge`: the bucket prefix, the cache directory and the clone | The bucket prefix and the cache directory; it gains `org_id` (P.5). |
| `sync.sweep_orphans`: stray repo directories in the workspace and in the cache | Stray repo directories in the cache, then `workspace.sweep_scratch`, then `index_store.expire`. With no code plugin (no cache configured) it does nothing, as today. |
| `indexing.index_repo` deletes the old `<repo>/text.db` | Goes: there is no repo directory. |
| `check_index`: the cache must sit apart from `IQ_WORKSPACE_DIR` | Becomes: the cache must sit apart from the temporary directory, either way round, because the cache's own sweeps (orphans and `expire`) walk the cache root and would reach a live sync's scratch or another program's files there (corrected in review, 23 Nov; D3). |
| **`IQ_WORKSPACE_DIR`**: `Settings.workspace_dir`, `check_tools`, compose, the image's `/workspace`, `.env.example` | **Deleted.** Nothing needs it: the scratch is the standard temporary directory, which `TMPDIR` moves when someone needs to (a bigger disk, or a sized in-memory volume on Cloud Run). |

### P.9 Compose, `.env.example`, Terraform and the PRD

- **Compose:** the worker loses `IQ_WORKSPACE_DIR` and its `workspace:/workspace` mount, and the `workspace` volume goes. It doesn't set `IQ_INDEX_RUNNER`: development means `local`. Its scratch is the container's own `/tmp`, which a recreate drops.
- **`docker/api.Dockerfile`:** it makes `/index-cache` only; `/workspace` goes.
- **`.env.example`:** the `IQ_WORKSPACE_DIR` lines go. The code index's comment says a sync clones into the temporary directory and removes it, and gains `# IQ_INDEX_RUNNER=local`, "required outside development; `job` is phase 3".
- **Terraform:** P.6's key, and `IQ_INDEX_CACHE_DIR = "/index-cache"` in `backend_env` (the image makes the directory; on Cloud Run it is in memory). `IQ_INDEX_RUNNER` is **not** set (Decisions P4). The comment about the workspace volume goes.
- **On acceptance:** a worker run on the host no longer needs `IQ_WORKSPACE_DIR`; drop the `workspace` volume once (`docker volume rm inceptiq_workspace`) and the `fake-gcs` volume once (P.5); the deploy to-dos lose "a volume for the git workspace" and gain the KMS key's apply and the `IQ_INDEX_RUNNER` choice.

| Section | Edit |
|---|---|
| 06 §1.1, the `core/workspace` row | "git: a fresh blobless clone per sync in a temporary directory, removed on every exit (ADR 0018 phase 2)". |
| 06 §4, "Code checkouts and indexing" | Phase 2 is built: no clone kept on the worker, the per-org key and CMEK, a reader cache with a 30-minute idle limit; the job runner is phase 3. Local column: "a temporary clone per sync in the worker's `/tmp`; `fake-gcs` holds the index". |
| 06 §6, Local | No `workspace` volume. |
| 05 §6, the GitHub row | "a `git fetch`" becomes "a fresh blobless clone in a temporary directory". |
| 05 §6, Maintenance | Purge removes "the stored index of those out of scope": there are no clones. |
| 15 §8 | The worker's compose lines without `IQ_WORKSPACE_DIR` or the `workspace` volume. |
| ADR 0005 §1 and §8 | A note on each: ADR 0018 phase 2 replaces the persistent clone; the bundle is rejected on measurement; the job is phase 3. |

prod-0001 is outside the repo and isn't edited.

### P.10 Tests

**Integration** (`make up`, then `make test-int` on its own Redis db while the compose worker runs; a `file://` remote with `workspace.PROTOCOLS` extended, as `test_workspace.py` does; `TMPDIR` set to a directory the test owns):
- **Nothing is left on disk:** after a successful sync; after a failure in each step (the clone, the indexer, `codetext.build`, the upload with the bucket removed after boot); and after a cancellation mid-index (the sync task cancelled while a stubbed indexer waits). No `iq-sync-*` directory is left, and the status is `ok`, `failed` or stopped, as before.
- **A second sync at a new commit, with no prior clone:** sync at A, add commit B to the remote, sync again. B's `text.db` is stored, the graph is at B, and nothing from A's run is on disk.
- **The history facts are unchanged against phase 1:** on a remote with dated commits (some `fix:` subjects, some older than 365 days, a rename, a merge), `facts.file_attrs` from a fresh `workspace.clone` at B equals the result over a full, unfiltered `git clone` at B. **Live, once, before the merge:** record ERPNext's `churn_365d` and `fix_commits_365d` per file from the phase-1 graph at commit X, Re-index at X under phase 2, and compare: equal for every file.
- **The per-org key:** a stored object's name starts with `<org_id>/`; `fetch` with another org's ID raises `IndexMissing`; Purge deletes that org's prefix only.
- **The cache's idle limit:** a copy unused for longer than `IDLE_S` (its modification time set back) goes at `sweep_orphans`; one used within `GRACE_S` stays.
- **The stale scratch sweep:** an `iq-sync-*` directory older than `SCRATCH_STALE_S` goes; a fresh one stays; a directory with another name, however old, stays.

**Unit:**
- **The runner setting's boot refusal:** with a code plugin, `IQ_INDEX_RUNNER` unset outside development stops the worker with its message; `job` stops it in every environment; unset in development, and `local` anywhere, boot.
- `workspace.clone` refuses a URL that isn't https, credentials in the URL and a short SHA, as `checkout` did, and the auth header is never in the argv (the existing checks, moved).
- A set `IQ_WORKSPACE_DIR` changes nothing.

**Updated:** the tests that pass `root=` to `sync.configure`, seed `<repo>/tree`, or check the cache's overlap with the workspace (`test_sync.py`, `test_sync_unit.py`, `test_sync_index_qa.py`, `test_index_store_qa_int.py`, `test_workspace.py`, `test_connected_records.py`, and the ticket and plan sync tests) follow the new signatures.

### P.12 Consequences

- **No source on the worker between syncs.** During a sync the worker holds one repo's checkout in a 0700 temporary directory; afterwards only `text.db` stays, in the cache, for at most 30 minutes idle. ADR 0005 §8's "nothing persists on the api or the worker" then holds, with the short-lived cache that section allows. prod-0001 §6's stricter "GCS holds none" was already superseded by ADR 0005 §8, which put `text.db` in the bucket. "No source on a backend server" while a sync runs needs phase 3's job.
- **Source in the bucket is encrypted with our own key and kept under the org's prefix,** deleted by Purge and disconnect, and expired at 30 days.
- **A changed-commit sync is about 20 s slower** on a repo the size of ERPNext, and downloads the repo's history every time (134 MB for ERPNext, plus the blobs at the head). An unchanged commit costs nothing.
- **A second worker works:** it reads the bucket, keeps its own cache, and holds no clone.
- **Contracts, schemas, migrations:** no Alembic migration, no API or web change, and no new dependency. `Settings` loses `workspace_dir` and gains `index_runner`; the `purge` job gains `org_id`; compose loses a volume; Terraform gains a KMS ring, a key, a grant and the bucket's encryption.

### P.13 Decisions for the user (phase 2)

P1. **Approve phase 2 for build in this PR.** It widens the scope phase 1 was accepted with. **Recommend yes.**

P2. **A fresh blobless clone per changed-commit sync, with no git bundle and no shallow clone.** About 20 s more per changed ERPNext sync, with byte-identical history. **Recommend yes:** the bundle saves about 5 s and puts every author's email in the bucket, and a shallow clone changes `churn_365d`.

P3. **The Cloud Run Job runner is phase 3** (trigger: the first GCP deploy of the worker, or a second worker that must hold no source). Phase 2 builds the local runner and `IQ_INDEX_RUNNER`, with `job` refused at boot. **Recommend yes:** the job can't be exercised locally, and how it gets the token is still a design question.

P4. **Terraform leaves `IQ_INDEX_RUNNER` unset,** so a GCP worker refuses to boot until someone builds phase 3 or sets `local` knowingly (the worker then clones source into its memory while a sync runs). **Recommend yes.**

P5. **CMEK now, in Terraform only, with one key per deployment.** **Recommend yes:** the bucket isn't applied yet, so every object is CMEK from the start. The key ring outlives a destroy.

P6. **The reader cache stays on disk, with a 30-minute idle limit;** no in-memory SQLite. **Recommend yes:** on Cloud Run the disk is already memory.

P7. **Delete `IQ_WORKSPACE_DIR`.** The scratch is the standard temporary directory, swept by its prefix after an hour. **Recommend yes.**

P8. **The org goes in the object key, not in the cache path, with no migration,** on condition that phase 2 merges in this PR (developers drop their `fake-gcs` volume once). **Recommend yes.**

### As built (phase 2, 23 Nov)

Built, P.11's tasks 1 to 8. Where it departs from the text above:
- **The org's place in the signatures.** `stored`, `fetch` and `purge` take `org_id` first; `store` takes it first after `built` (`store(built, org_id, project_id, …)`). `cached_path` and `build_path` take no org, since the cache path carries none. `explore_map.wait(exploration_id, org_id, project_id)`, and `sync_queue.enqueue_purge(org_id, project_id, connection_id, ref)`.
- **The org is validated by `workspace.part`,** the workspace's path-part rule (`_part` made public), not as a UUID: a bad org is `IndexMissing` on a fetch and `WorkspaceError` elsewhere, before the bucket or the disk is touched.
- **A warm cache hit doesn't check the org.** The cached path has no org part (P.5), so `fetch` under another org's ID finds nothing only when the copy isn't cached; P.10's "another org's ID raises `IndexMissing`" is tested cold. Every caller passes the org and the project from one row, and a deployment has one org.
- **`check_index` checks the runner first,** before the bucket and cache settings, so a deploy that hasn't chosen a runner is told that first.
- **`expire` also drops stray download temporaries** older than `STRAY_S` in every cached repo, not only in one a fetch or store just evicted.
- **`sweep_orphans` still returns the count of orphan repo directories;** the scratch and idle copies it removes aren't counted. With no cache configured it returns at once, without reading the database.
- **The hostile-hook test** plants a `post-checkout` hook in a fresh clone and runs the workspace's own `checkout` through `_git` there, since a fresh clone never carries a planted hook into a later run.
- **The Knowledge base's Purge route's docstring** now says the stored code index goes (not "the clone"), so `openapi.json` and the web's generated types move with it.
- **`.gitignore` keeps `.workspace/`,** commented as the old host worker's checkouts, so a developer's leftover directory is never committed.
- **Not done here:** P.10's live check (record ERPNext's `churn_365d` and `fix_commits_365d` from the phase-1 graph at a commit, Re-index under phase 2, compare); the offline equivalence over a synthetic history (an old commit, fixes, a rename, a merge) passes.

**Fixed in review and QA:**
- **D1, a cancel waited for (P.3).** The shielded `rmtree` ran while git or the indexer still wrote in the scratch (a cancel stops the await, never the thread), so mid-transfer git made the directory again. Each threaded step now runs through `indexing._Scratch.step`: on a cancel the run's `finally` waits up to `indexing.STOP_S` (60 s) for the running step's thread to end, then removes the scratch; a thread that outlives the wait removes it itself when it ends. git and the indexer aren't killed (QA's hostile test spies on `subprocess.run`; `# Note:` run them through `Popen` and kill them if the wait ever matters). The queue facade gains `CANCEL_WAIT_S` (`index`: 75 s; saq's 1 s elsewhere), so a timed-out or stopped sync's job ends after its clean-up and its status, not before.
- **D2, the build file.** A failed or stopped run's `text.db.build` and its `.tmp` are dropped with the scratch (`index_store.drop_build`), and `expire` (through `_strays`) drops any older than `STRAY_S`, a killed worker's. `build_path` gives a new name per run (`text.db.build.<hex>`), so two runs of one repo never share a build.
- **D3, the cache and the temporary directory.** `check_index` refuses a cache that equals, contains or sits inside `tempfile.gettempdir()`, and `workspace.repos` matches only `<uuid>/<uuid>/<owner>__<name>`, so neither sweep ever touches anything else in the cache's directory.
- **Smaller:** `index_repo` stores under `row.org_id`; `_expire` removes a repo directory it emptied, under the repo's lock (a build re-makes its directory in its own thread); `sweep_scratch` counts only directories actually gone; Terraform's key ring has `prevent_destroy`, and the README gives the `state rm` before a destroy, the imports and the key version's restore and enable after it, with the `region` variable, and the memory `IQ_INDEX_RUNNER=local` needs (about 1.1 GB of scratch for two syncs plus about 1.2 GB per indexer, or `TMPDIR` on a sized volume).
