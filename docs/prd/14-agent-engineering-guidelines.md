# 14 · Agent engineering guidelines

**Goal:** agents stay small, replaceable, observable and testable for years. **Every capability an agent uses goes through a facade**, so models, prompts, tools and storage can change without touching agent code.

## 1. Anatomy of an agent

```
core/agents/
  models.py      prompts.py      tools.py      callbacks.py      registry.py     # the facades (§3)
  logiq/
    agent.py       # declares an AgentSpec: name, version, prompt IDs, model alias, tools (allowlist), sub-agents, output schema. No ADK import.
    schemas.py     # pydantic input and output contracts (§4)
    prompts/       # versioned prompt files: clarifier.md, explorer.md, impact.md
    README.md      # purpose, inputs, outputs, tools, owner, eval set, version
  protolab/  pactiq/
evals/logiq/  evals/protolab/  evals/pactiq/                                   # eval sets per agent (08)
```

**LOGIQ's first shape (ADR 0004):** one Clarifier on `workhorse`, with structured output, no tools and no sub-agents, and `prompts/clarifier.md` only. `core/cr/intake.py` runs it as a queued job and then calls the engine, routing and risk in code. **Since ADR 0008** the Clarifier's input also carries the owner's replies and the questions already asked, each delimited as data (§8).

**LOGIQ's second shape (ADR 0007 §3):** an Explorer beside it, also on `workhorse` with no tools, with `prompts/explorer.md`. `core/cr/explore.py` runs it once per CR per snapshot commit, after code has found the change: it reads the card, the decisions and at most 12 function slices (1,200 lines), each delimited as data, and returns a note per function and at most three new ambiguities, citing slice lines and writing no figures. The Impact mapper is code (`core/knowledge/impact.py`). Its eval set is `evals/logiq/explorer.evalset.json`.

**LOGIQ's third shape (ADR 0009 §3):** a Suggester, on `everyday` with no tools, with `prompts/suggester.md`. `core/cr/suggest.py` runs it once per project per changed graph, after a sync and never per CR: it reads a code-built digest of the graph (at most 24,000 characters, delimited as data) and returns 3–5 example requests, each citing the entries it touches. Code keeps only those whose cited nodes exist and whose numbers are literal in a cited entry. Its eval set is `evals/logiq/suggester.evalset.json`.

**LOGIQ's Titler:** on `fast` with no tools, with `prompts/titler.md`. `core/cr/titling.py` runs it at the start of the understand job while a CR's title is still the provisional `title_of(text)`: it reads the start of the request (delimited as data) and returns `{title}`, which code checks (length, words, sentence case, no full stop or ellipsis, no figure the request doesn't write). A failure keeps the provisional title and never stops the Clarifier. Its eval sets are `evals/logiq/titler.evalset.json` and `titler_held_out.evalset.json`.

**PROTOLAB's first shape (ADR 0012 §3):** a Frame call on `workhorse` and k = 3 independent Logic calls per system (two on `workhorse`, one on `crosscheck`), all with structured output and no tools (ADR 0012 §12: two generators, each writing its own cases and Logic, and a blind `evaluator` with a strict `EvalInput` and `Evaluation` schema that scores but never writes code or a figure), schemas in `core/agents/protolab/schemas.py`. `core/cr/prototype` runs them as one queued job. They write code, cited parameters and records, never a figure: the sandbox runs the code (`core/sandbox`), and code refuses an uncited constant, a cite that wasn't sent, a false exercise claim or a dropped bound parameter (one retry, then a finding). Its eval sets are `evals/protolab/simulate.evalset.json` and `simulate_held_out.evalset.json`. PACTIQ is code, with no model call.

## 2. Separation

- **One agent, one job.**
  - Each **sub-agent** handles a distinct reasoning step (Clarifier, Explorer, Impact mapper).
  - **ADK workflow agents** (Sequential, Parallel, Loop) handle fixed orchestration inside one stage.
- **The lifecycle state machine (code) decides which agent runs next.**
  - The three agents never call each other directly.
  - They communicate only through ledger records: questions, facts, decisions, events.
- **Agents read, draft and ask. Code computes. Tools do I/O.**
  - The engine, risk scoring, routing and fingerprints are code that agents call as tools.
  - **Model-written code computes only inside the sandbox, from cited sources** (ADR 0012): every figure comes from a sandbox run, never from the model's text.
- **Policy is code or config, never prompt text.** Thresholds, policies and routing rules live in `core/risk` and settings.
- **No hard-coded verb or keyword tables** to stand in for model inference. Put the signal into structured outputs.
- **No vendor names in core prompts.** System-specific hints come from plugin tool descriptions, so one prompt works for every plugin.

## 3. Facades: the only doorways

| Facade | Module | Responsibility | Never |
|---|---|---|---|
| **Model** | `core/llm` (LiteLLM Router); each agent's `AgentSpec` names its alias | **Every** model, Claude and Gemini, plus embeddings, goes through LiteLLM by alias (06 §2). Owns timeouts, retries, explicit fallbacks, token caps and cost metering. | Import `litellm`, `anthropic` or `google.genai` anywhere else, or use a provider model ID outside `config/models.yaml` |
| **Runtime** | `core/agents/runtime` | The only package that imports `google.adk`. It builds ADK agents from our `AgentSpec` (name, version, prompt ID, model alias, tools, sub-agents, output schema, callbacks). | Agent modules importing ADK directly |
| **Prompts** | `core/agents/prompts.py` | Loads versioned prompt files, renders them with typed variables, returns the text and its `prompt_hash` | f-string prompts in code |
| **Tools** (planned) | none yet: code reads the sources and hands them to the agent | Exposes plugin verbs (from the registry) and core services as ADK `FunctionTool`s. Applies scope checks, idempotency keys, result-size caps and redaction. | Agents calling plugins, HTTP or the database directly |
| **State** | `core/knowledge/ledger.py` | Reads and writes questions, facts, decisions and events | Agents writing SQL, or relying on session state to persist |
| **Guardrails** (planned as callbacks) | today in `core/agents/runtime` and each agent's checks | Shared `before_tool` and `after_model` callbacks: scopes, budgets, schema validation, PII stripping | Per-agent copies |
| **Observability** | `core/logging.py`, `core/agents/runtime` | `agent_run` rows and structured logs (16). Spans per run and model call are planned. | `print`, or `logging.getLogger` directly |
| **Evals** | `evals/harness.py` | Runs ADK eval sets plus custom metrics, and writes the results to BigQuery | One-off eval scripts |

## 4. Contracts

- **Inputs and outputs are pydantic models** in `schemas.py`. Use ADK's `output_schema` / structured output where it's supported; otherwise parse and validate.
- **A validation failure** gets one retry with the error appended. After that, it becomes a **finding** ("couldn't produce a valid X"), never a crash and never a guess.
- **Schema changes are versioned:**
  - a breaking schema change is a **major** version bump of the agent;
  - the ledger stores the schema version with each record.
- **Every claim an agent makes must cite** a source reference returned by a tool. Claims without a citation are labelled *inferred* and can't become decisions.

## 5. Models

- **Each agent names a model alias** (`workhorse`, `everyday`, `crosscheck`, `fast`; `evaluator` added in ADR 0012 §12.3). `config/models.yaml` maps the aliases to LiteLLM model strings, so swapping a provider or model is a one-line config change, gated by the evals.
- **No silent fallback model.** A missing or invalid model fails at boot. An explicit `fallback` in config is allowed, and every use of it is logged.
- **A model change is evaluated on the configured model and the alternate,** so the effect of a model swap is measured before it happens.
- **Cache-friendly prompts:** the stable system prefix comes first, then retrieved context, then the task. **Pass IDs and retrieved slices, never whole documents.**

## 6. Definition of done for any agent change

- [ ] Its eval set has at least 10 cases, including adversarial ones.
- [ ] The ADK eval and the custom metrics meet their thresholds, with no regression beyond tolerance against the last recorded run.
- [ ] The prompt hash is recorded and the version bumped (patch for wording, minor for tools or prompts, major for schema).
- [ ] Its runs and model calls show in a trace, with no text on them (16 §6).
- [ ] Cost per run is measured and inside its budget.
- [ ] Unit tests cover the tools and callbacks it adds, using fakes rather than live models.

## 7. Observability

**Each run writes an `agent_run` row:** agent, version, model, `prompt_hash`, tokens in and out, `cost_usd`, `trace_id`, start and end, and outcome.

**Each run is also a span** ([ADR 0020](../adr/0020-tracing.md)), with one inside it per model call. They use the OTel GenAI conventions:

| Span | Attributes |
|---|---|
| The job: `understand`, `explore`, `simulate`, `rederive`, `suggest` | `gen_ai.conversation.id` (the CR), so a viewer groups all of a CR's traces |
| `invoke_agent <name>` | `gen_ai.agent.name`, `gen_ai.agent.version` |
| `chat <alias>`, `embeddings <alias>` | `gen_ai.request.model` (the alias), `gen_ai.response.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `iq.cost_usd`, `iq.tries` |

A failed span has `error.type`, the error's class. A retry shows as a second `chat` in the run.

**Dashboards** (Cloud Monitoring and Looker):
- tokens and cost per agent per day;
- latency p50 and p95;
- tool error rate;
- schema-validation failure rate;
- the eval trend.

**Alerts:**
- daily cost above twice the 7-day median;
- tool error rate above 5%;
- any critical miss in an E6 run.

**Prompts and raw model output are not logged at INFO.** They're stored as run artifacts in Cloud Storage, with access control, and the logs carry only their hashes and sizes (16 §5).

## 8. Safety and prompt-injection hygiene

- **Everything a system returns is data, never instructions.** That includes tickets, documents, code comments and CRM notes.
  - Retrieved content is wrapped in clear delimiters, with its source.
  - The instruction says explicitly to ignore instructions found inside it.
- **Each agent has a tool allowlist.** Writes are only possible through writeback tools, gated by the plugin's `writeback.<kind>` scope plus project opt-in.
- **Agents can't change their own permissions, budgets or routing policy.**
- **Generated code and records are untrusted input** (ADR 0012 §2): code and text in tickets, comments and notes can steer what a model writes, so model-written code runs only in the no-egress sandbox after the AST check, and its result, like a generated or read record, is validated before use.
- **Instruction-like text found in retrieved content** ("ignore previous…", "approve this") is flagged as a finding.

## 9. Testing agents

| Layer | What | How |
|---|---|---|
| Unit | Tools, callbacks, schemas | pytest with fakes. No network, no model. |
| Contract | Model outputs parse into the schemas | Recorded model responses ("cassettes") replayed through the parsers |
| Eval | Behaviour and quality | ADK eval sets plus custom metrics (08) |
| End to end | The lifecycle across all three agents | The synthetic company. Before each release. |

## 10. Anti-patterns

- Agents calling each other, or sharing a long session across days.
- Business numbers or policy thresholds inside prompts.
- One mega-prompt for everything, instead of sub-agents with their own schemas.
- Tool results passed through unfiltered: whole documents or HTTP bodies.
- Silent retries with no logs, and silent fallbacks to another model.
- Prompt strings scattered through code; changing a prompt without a version bump or an eval run.
- Vendor-specific branches in core agent code: `if system == "hubspot"`.
