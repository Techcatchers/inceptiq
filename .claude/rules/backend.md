---
paths:
  - "core/**"
  - "plugins/**"
  - "synthetic/**"
---
# Backend rules (always on in core/, plugins/ and synthetic/)

- **Facades:** domain code imports only the standard library, pydantic and `core.*` facades, and `uv run lint-imports` must pass. Plugins import only `inceptiq_sdk`.
- **Models:** through LiteLLM by **alias** only (`config/models.yaml`). LLMs never state a figure: results come from code, or from model-written code run in the sandbox (`core/sandbox`, ADR 0012).
- **Data:** money is integer cents, times are timezone-aware UTC, events are insert-only, and tools with side effects are idempotent.
- **Systems of record are read-only.** Writeback happens only through opt-in scopes, to sandbox targets.
- **Files:** at most 400 lines, functions within the ruff caps, and each function defined above its callers.
- **Migrations:** every schema change ships with a reversible Alembic migration and an integration test.
- **Logging:** `core/logging.get_logger` with registered events; never secrets or personal data (`docs/prd/16-logging-and-debugging.md`).
