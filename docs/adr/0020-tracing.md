# 0020 · Tracing: OpenTelemetry behind a facade, with Phoenix as the local viewer

**Status:** accepted, 23 Dec 2026
**PRD:** 06 §1.1, §2 · 13 §1, §3 · 14 §7 · 16 §5, §6 · **Migration:** none

## Context

- The architecture page listed `core/tracing` as wrapping OpenTelemetry, but no code did. A simulation makes several model calls, some at once and some retried. The ledger holds each run's totals, but nothing showed them on one timeline.
- Every job already has a trace ID: the caller's W3C `traceparent`, or a new one. Its log lines and `agent_run` rows carry it.
- **ADK traces itself** through OpenTelemetry's global tracer. Checked on 2.14.0: a failed call's span records the exception with its message, which can quote the prompt or the reply. For INCEPTIQ those are business rules, source code and records, which never go in logs (16 §5).

## Decision

1. **`core/tracing` is the only module that imports OpenTelemetry,** which an import contract enforces.
2. **Three kinds of span:** the job, the agent run inside it, and each model call inside that. They're opened in the five agents' jobs, in `core.agents.runtime.run`, and in `core.llm`, so a new agent is traced with no code of its own.
3. **Our tracer is private.** We never set OpenTelemetry's global one, so ADK's spans go nowhere. What leaves is only what `core/tracing` writes.
4. **No text.** A span holds names, IDs, counts and timings. A failure leaves the error's class, never its message. `IQ_TRACE_CONTENT=true` adds prompts and replies to debug a prompt, and boot refuses it outside `ENVIRONMENT=development`, as it does `IQ_DB_ECHO`.
5. **One trace ID.** The job's span gives the ID that its log lines and `agent_run` rows carry. With tracing off, the ID is still made.
6. **The backend is configuration.** OpenTelemetry's own variables name any OTLP backend over HTTP. With none set, tracing is off. An address that isn't a URL, or a protocol that isn't installed, stops the worker at boot.
7. **Attributes follow the GenAI conventions.** The change request is the conversation, so a viewer groups all of its traces. `llm.model_name` is the one extra: Phoenix prices a call by it.
8. **Phoenix is the local viewer,** in the `traces` Compose profile and not in the default stack: its image is 1.4 GB, and a first run doesn't need it. Sign-in is off, because only the machine itself can open the port. Its outside requests are off too: by default its page loads two usage trackers (Scarf and Reo.dev), Google's fonts, and Phoenix's version and star count.

## Options rejected

- **ADK's own spans:** the recorded exception above, and each ADK release can add an attribute that leaks. They'd add nothing either: our agents have no tools or sub-agents.
- **OpenInference's instrumentors:** they would add a second set of spans, with text on by default.
- **Langfuse in the local stack:** seven services. It takes the same traces by address and key.
- **Spans for every queue job:** the ticket sync ticks every 30 seconds and calls no model.

## Consequences

- The worker sends spans in batches from a thread of its own. A backend that's down costs traces, never a job, though the worker then takes up to 10 seconds longer to stop while it retries.
- Phoenix's cost is its own estimate from list prices. Ours is `iq.cost_usd`, the figure in the ledger.
- Tool calls, syncs, the sandbox and API requests have no spans yet. The web app sends no `traceparent`, so a trace starts at the job.
- Phoenix is under the Elastic License 2.0: free to run, but not to offer as a service. We don't ship it; Compose downloads it.
