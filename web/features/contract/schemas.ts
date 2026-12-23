// The Contract page's shapes (ADR 0012 §9), validated at the boundary with zod and tied to the
// generated types (`declared`), so a backend change fails the typecheck. Only the fields the page
// reads are listed; zod drops the rest. `flow` is the code path and traces of the pinned simulation
// (Simulate's own shape): null when it gives none, and the Overview's flow card says so.
import { z } from "zod";
import { declared, type Schemas } from "@/lib/api/client";
import { Baseline } from "@/features/requests/lineage-schemas";
import { CellAgreement, CellVotes, withVotes } from "@/features/simulate/marks";
import { Flow } from "@/features/simulate/schemas";

const Scalar = z.union([z.boolean(), z.number(), z.string(), z.null()]);
const Outputs = z.record(z.string(), Scalar);

const Cite = declared<Schemas["Cite"]>()(z.object({ ref: z.string(), lines: z.array(z.number()) }));
const Traces = declared<Schemas["Traces"]>()(
  z.object({ as_is: z.unknown().optional(), to_be: z.unknown().optional() }),
);

const ConformanceCell = declared<Schemas["ConformanceCell"]>()(
  z.object({
    scenario: z.string(),
    system: z.string(),
    status: z.enum(["pass", "fail", "not_run", "waits_structure"]),
    /** Why a not-run cell didn't run. */
    reason: z
      .enum(["disagree", "close_call", "failed", "left_out", "refused", "refs_gone", "replaced"])
      .nullable()
      .optional(),
    waits_for: z.array(z.string()).optional(),
    /** A proposed object that exists now but differs, one line per difference: text. */
    diff: z.array(z.string()).optional(),
    breaks: z.array(z.string()),
    as_is: Outputs.nullable(),
    to_be: Outputs.nullable(),
    cites: z.array(Cite),
    traces: Traces,
  }),
);
const Conformance = declared<Schemas["Conformance"]>()(
  z.object({
    cells: z.array(ConformanceCell),
    /** Act 6's re-derivations, oldest first. */
    rederived: z
      .array(z.object({ system: z.string(), commit: z.string(), at: z.string() }))
      .optional(),
    /** The systems act 6 is re-deriving now, each with the commit it reads: poll while it isn't
     * empty. */
    rederiving: z.array(z.object({ system: z.string(), commit: z.string() })),
  }),
);

const Assertion = declared<Schemas["Assertion"]>()(
  z.object({
    scenario: z.string(),
    record_id: z.string(),
    inputs: Outputs,
    expected: Outputs,
    /** The rendered line, in the app's own terms. */
    text: z.string(),
  }),
);
const DraftKind = z.enum(["code", "planning_formula", "planning_model", "db_schema"]);
const Draft = declared<Schemas["ContractDraft"]>()(
  z.object({
    system: z.string(),
    kind: DraftKind,
    target: z.string(),
    /** A code patch, a formula, or a newline-separated change list: shown as text. */
    changes: z.string(),
    assertions: z.array(Assertion),
    why: z.string(),
    decisions: z.array(z.string()),
  }),
);
const ProposedColumn = declared<Schemas["ProposedColumn"]>()(
  z.object({
    table: z.string(),
    name: z.string(),
    type: z.enum(["integer", "bigint", "numeric", "text", "boolean", "date", "timestamp", "uuid"]),
    nullable: z.boolean(),
    references: z.object({ table: z.string(), column: z.string() }).nullable().optional(),
  }),
);
const ProposedLineItem = declared<Schemas["ProposedLineItem"]>()(
  z.object({
    module: z.string(),
    name: z.string(),
    format: z.string(),
    dimensions: z.array(z.string()).optional(),
  }),
);
const ProposedPin = declared<Schemas["ProposedPin"]>()(
  z.object({ system: z.string(), objects: z.array(z.union([ProposedColumn, ProposedLineItem])) }),
);
const Person = z.object({ id: z.string(), display_name: z.string() });
const Department = z.object({ id: z.string(), name: z.string() });

// -- sign-off (ADR 0014 §4): departments and the people the requester tagged, frozen at build ----

const Signer = declared<Schemas["Signer"]>()(
  z.object({
    department: Department.nullable(),
    person: Person.nullable(),
    /** A tagged person who left the project: their signature isn't needed. */
    lapsed: z.boolean(),
    /** Why a baseline's signer signs (ADR 0015 §5), in the API's words; null for the CR's own. */
    reason: z.string().nullish(),
    /** The cases `reason` names (`I-03`), each with its scenario in the baseline (`S3`). */
    changed: z.array(z.object({ id: z.string(), was: z.string() })).default([]),
  }),
);
const Signature = declared<Schemas["Signature"]>()(
  z.object({
    person_id: z.string(),
    /** The department IDs it counts for. */
    departments: z.array(z.string()),
    /** It counts for the signer as a tagged person too. */
    as_person: z.boolean(),
    /** Per department ID it counts for: signed off for it, or as an assignee of one of its
     * questions. Empty for a person-only press. */
    via: z.record(z.string(), z.enum(["sign_off", "assignment"])),
    at: z.string(),
  }),
);
/** A signer with no signature yet (`label` "v1"), or a stated rule its department hasn't approved
 * (`label` "D4"). */
const WaitingOn = declared<Schemas["WaitingOn"]>()(
  z.object({
    label: z.string(),
    department: Department.nullable(),
    person: Person.nullable(),
    /** Who may sign for the department (its sign-off people and assignees), the person, or who
     * was asked to approve the rule. */
    people: z.array(Person),
  }),
);
const SignAs = declared<Schemas["SignAs"]>()(
  z.object({ departments: z.array(Department), as_person: z.boolean() }),
);
const UnmatchedFloor = declared<Schemas["UnmatchedFloor"]>()(
  z.object({ floor: z.string(), area: z.string(), verdict: z.enum(["none", "ambiguous"]) }),
);

// -- ADR 0015: what a contract inherits, what replaced it, and a stale snapshot ------------------

const InheritedLeftOut = declared<Schemas["InheritedLeftOut"]>()(
  z.object({
    cr: z.string(),
    version: z.number(),
    title: z.string(),
    signed_id: z.string(),
    reason: z.string(),
  }),
);
const Inherits = declared<Schemas["InheritsOut"]>()(
  z.object({
    cr: z.string(),
    version: z.number(),
    title: z.string(),
    closed_at: z.string(),
    system: z.string(),
    label: z.string(),
    /** The baseline closed on its requester's approval alone: it brings no signer in. */
    approved_alone: z.boolean(),
    scenarios: z.array(
      z.object({
        /** Its ID in this contract (I-01). */
        id: z.string(),
        signed_id: z.string(),
        /** Its scenario's title in the baseline. */
        title: z.string(),
        /** What the baseline signed for it. */
        expected: Outputs,
        result: z.enum(["same", "changed"]).nullable(),
        explained_by: z.array(z.string()),
      }),
    ),
    left_out: z.array(InheritedLeftOut),
  }),
);
export type Inherits = z.infer<typeof Inherits>;
const ReplacedBy = declared<Schemas["ReplacedByOut"]>()(
  z.object({ system: z.string(), cr: z.string(), version: z.number(), at: z.string() }),
);
export type ReplacedBy = z.infer<typeof ReplacedBy>;

// -- ContractOut ----------------------------------------------------------------------------------

const ContractSystem = declared<Schemas["ContractSystemOut"]>()(
  z.object({
    id: z.string(),
    label: z.string(),
    kind: z.enum(["code", "planning", "database"]),
    source: z.string(),
    roles: z.array(z.enum(["change_target", "consumer", "data_source", "new_structure"])),
    touched: z.array(
      z.object({
        ref: z.string(),
        kind: z.enum(["function", "table", "column", "module", "line_item", "proposed"]),
      }),
    ),
    change_kinds: z.array(DraftKind),
    /** Its assertions, also for a change target with no draft. */
    assertions: z.array(Assertion),
    assertion_count: z.number(),
  }),
);

const Version = declared<Schemas["VersionOut"]>()(
  z.object({
    version: z.number(),
    fingerprint: z.string(),
    status: z.enum(["in_sign_off", "signed", "superseded"]),
    created_at: z.string(),
    changed: z.array(z.string()),
    removed: z.array(z.string()),
    reason: z.object({
      added: z.array(z.string()),
      removed: z.array(z.string()),
      decisions: z.array(z.string()),
      by: Person.nullable(),
    }),
    superseded_at: z.string().nullable(),
  }),
);

export const Contract = declared<Schemas["ContractOut"]>()(
  z.object({
    cr_id: z.string(),
    version: z.number(),
    fingerprint: z.string(),
    status: z.enum(["in_sign_off", "signed", "superseded"]),
    simulation_id: z.string(),
    code_hash: z.string(),
    statement: z.string(),
    outcomes: z.array(z.object({ scenario: z.string(), outputs: Outputs })),
    excluded: z.array(z.object({ scenario: z.string(), reason: z.string() })),
    params: z.array(
      z.object({
        name: z.string(),
        value: Scalar,
        /** From a decision, a question, a cite, the request, or `{assumed: [...]}`. */
        source: z.record(z.string(), z.unknown()),
      }),
    ),
    decisions: z.array(
      z.object({
        id: z.string(),
        label: z.string(),
        key: z.string(),
        question: z.string(),
        value: z.string(),
        decided_by: z.string().nullable(),
        decided_at: z.string(),
        reused_from: z.string().nullable(),
        sources: z.array(z.string()),
        exercised_by: z.array(z.string()),
      }),
    ),
    systems: z.array(ContractSystem),
    signers: z.array(Signer),
    /** No department was involved and nobody tagged: the requester's approval closed it. */
    approved_alone: z.boolean(),
    unmatched_floors: z.array(UnmatchedFloor),
    signatures: z.array(Signature),
    waiting_on: z.array(WaitingOn),
    can_sign: SignAs.nullable(),
    history: z.array(Version),
    conformance: Conformance.nullable(),
    conformance_at: z.string().nullable(),
    created_at: z.string(),
    signed_at: z.string().nullable(),
    untouched: z.array(z.object({ system: z.string(), why: z.string() })),
    drafts: z.array(Draft),
    proposed: z.array(ProposedPin),
    flow: Flow.nullable(),
    /** The pinned frame's outputs and units, frozen at build; null on an older version. */
    outputs: z
      .array(
        z.object({ name: z.string(), unit: z.string().nullable(), currency: z.string().nullish() }),
      )
      .nullish(),
    /** The baselines this version re-asserts and replaces at its close, frozen at build. */
    inherits: z.array(Inherits).default([]),
    /** This version's systems a later close replaced: their cells read `replaced`. */
    replaced_by: z.array(ReplacedBy).default([]),
    /** In sign-off: contracts that closed since the pinned simulation (the close holds). */
    stale_baselines: z.array(Baseline).default([]),
    /** Two runs: the pinned simulation's picks, read, never copied; empty for k = 3. */
    picks: z
      .array(
        z.object({
          system: z.string(),
          run: z.number().nullable(),
          verdict: z.enum(["single", "agree", "clear", "close_call"]),
          by: z.enum(["evaluator", "code", "answer", "single"]),
          substance: z.record(z.string(), z.number()).nullable(),
          substance_max: z.number(),
          total: z.record(z.string(), z.number()).nullable().default(null),
          reasons: z.array(z.object({ text: z.string(), scenarios: z.array(z.string()) })),
          question_label: z.string().nullable(),
          /** A close call nobody chose after the round: its differing cases left the contract. */
          left_out: z.boolean().default(false),
          answered_by: z
            .object({ id: z.string(), display_name: z.string() })
            .nullable()
            .default(null),
        }),
      )
      .default([]),
    /** The pinned simulation's runs, each with the systems it was picked for. */
    runs: z
      .array(z.object({ label: z.string(), model: z.string(), picked_for: z.array(z.string()) }))
      .default([]),
  }),
);
export type Contract = z.infer<typeof Contract>;
export type ContractSystem = z.infer<typeof ContractSystem>;
export type SignAs = z.infer<typeof SignAs>;
export type ConformanceCell = z.infer<typeof ConformanceCell>;
export type Draft = z.infer<typeof Draft>;
export type Version = z.infer<typeof Version>;
export type ProposedObject = z.infer<typeof ProposedPin>["objects"][number];

// -- CrSimulationOut: the pinned simulation's runs and scenarios, when it's still the newest ------

export const CrSimulation = declared<Schemas["CrSimulationOut"]>()(
  z.object({
    id: z.string(),
    state: z.enum(["running", "ok", "no_logic", "schema_invalid", "error"]),
    /** Only its entity, which heads the flow ("Each record is …"). */
    record_schema: z.object({ entity: z.string() }).nullable(),
    outputs: z.array(
      z.object({
        name: z.string(),
        unit: z.string().nullable().optional(),
        currency: z.string().nullish(),
        rounding: z.object({ places: z.string(), mode: z.string() }).nullish(),
      }),
    ),
    scenarios: z.array(
      z.object({
        id: z.string(),
        kind: z.enum(["normal", "boundary", "exception"]),
        title: z.string(),
        provenance: z.string(),
        /** Who kept it, for provenance `kept:<person id>`. */
        added_by: z.string().nullable().optional(),
        exercises: z.array(z.string()),
      }),
    ),
    systems: z.array(z.object({ id: z.string(), label: z.string() })),
    cells: z.array(
      z
        .object({
          scenario: z.string(),
          system: z.string(),
          agreement: CellAgreement,
          votes: CellVotes,
          ran: z.number().optional(),
          to_be: Outputs.nullable(),
          /** Run numbers, 1-based, as `runs[].n`. */
          dissent: z.array(z.object({ run: z.number(), to_be: Outputs.nullable() })).optional(),
        })
        .transform(withVotes),
    ),
    canonical: z.number().nullable(),
    /** Two runs: the headline's counts (cells are scenario by system); null on k = 3 rows. */
    matrix: z.object({ cells: z.number(), agree: z.number(), single: z.number() }).nullish(),
    runs: z.array(
      z.object({
        model: z.string(),
        ok: z.boolean(),
        code_hash: z.string(),
        failures: z.array(z.string()),
        /** The systems this run sets the figures for (two-run rows). */
        picked_for: z.array(z.string()).optional(),
      }),
    ),
    /** The caller may run PROTOLAB again: the sign-off hold's Run again (ADR 0015 §3). */
    can_rerun: z.boolean().default(false),
  }),
);
export type CrSimulation = z.infer<typeof CrSimulation>;
