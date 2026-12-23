// The generic Simulate tab's shapes (ADR 0012 §9; the generic-simulate design),
// validated at the boundary with zod and tied to the generated types (`declared`),
// so a backend change fails the typecheck. Only the fields the tab reads are listed; zod drops the rest.

import { z } from "zod";
import { declared, type Schemas } from "@/lib/api/client";
import { CellMark, CellVotes, withMarks } from "./marks";
import { Evaluation, MatrixCounts, Pick, RunSystem } from "./pick-schemas";

const Scalar = z.union([z.boolean(), z.number(), z.string(), z.null()]);
const Outputs = z.record(z.string(), Scalar);
const FieldType = z.enum(["int", "decimal", "str", "date", "bool", "enum"]);

const Cite = declared<Schemas["Cite"]>()(z.object({ ref: z.string(), lines: z.array(z.number()) }));
/** A step of a system's logic in words, the picked run's. `when` (a branch's condition, "When the
 * listener is in India") and `params` (the frame params it rests on) arrive with PROTOLAB 0.4.0:
 * shown when present, skipped when not. */
const Line = declared<Schemas["Line"]>()(
  z.object({
    text: z.string(),
    when: z.string().nullish(),
    decisions: z.array(z.string()).optional(),
    params: z.array(z.string()).optional(),
    cites: z.array(Cite).optional(),
  }),
);
export type Line = z.infer<typeof Line>;

const Cell = declared<Schemas["Cell"]>()(
  z
    .object({
      scenario: z.string(),
      system: z.string(),
      agreement: CellMark,
      votes: CellVotes,
      ran: z.number().optional(),
      /** Two runs: the run whose figures show, 1-based; null on k = 3 rows. */
      picked: z.number().nullish(),
      /** Two runs: the outputs whose figures differ between the runs, in declared order; empty when
       * they agree, on one run and on k = 3 rows. */
      differs: z.array(z.string()).default([]),
      waits_for: z.array(z.string()).optional(),
      as_is: Outputs.nullable(),
      to_be: Outputs.nullable(),
      trace: z.object({ as_is: z.unknown().optional(), to_be: z.unknown().optional() }),
      /** Run numbers, 1-based, as `runs[].n`. */
      dissent: z
        .array(z.object({ run: z.number(), as_is: Outputs.nullable(), to_be: Outputs.nullable() }))
        .optional(),
    })
    .transform(withMarks),
);
export type Cell = z.infer<typeof Cell>;

const RecordField = declared<Schemas["RecordField"]>()(
  z.object({
    name: z.string(),
    type: FieldType,
    unit: z.string().nullable().optional(),
    values: z.array(z.string()).nullable().optional(),
    /** The proposed object this field belongs to: generated, never typed into Try your own. */
    proposed: z.string().nullable().optional(),
  }),
);
export type RecordField = z.infer<typeof RecordField>;

const Param = declared<Schemas["Param"]>()(
  z.object({ name: z.string(), value: Scalar, source: z.record(z.string(), z.unknown()) }),
);

// -- the proposed structure, the drafts and the flow -----------------------------------------------

const ProposedObject = z.union([
  z.object({
    table: z.string(),
    name: z.string(),
    type: z.enum(["integer", "bigint", "numeric", "text", "boolean", "date", "timestamp", "uuid"]),
    nullable: z.boolean(),
    references: z.object({ table: z.string(), column: z.string() }).nullable().optional(),
  }),
  z.object({
    module: z.string(),
    name: z.string(),
    format: z.string(),
    dimensions: z.array(z.string()).optional(),
  }),
]);
const Proposed = declared<Schemas["ProposedPin"]>()(
  z.object({ system: z.string(), objects: z.array(ProposedObject), sha256: z.string() }),
);
export type Proposed = z.infer<typeof Proposed>;

/** One function (code) or line item (planning) of a system's code path, in call order: code's
 * words (core/cr/flow_path.py), never a model's. */
const PathRow = declared<Schemas["PathRow"]>()(
  z.object({
    ref: z.string().nullable(),
    name: z.string(),
    file: z.string().nullable(),
    lines: z.array(z.number()).nullable(),
    depth: z.number(),
    called_at: z.array(z.number()),
    today: z.enum(["entry", "called", "absent"]),
    after: z.enum(["same", "changed", "new"]),
    changed_at: z.array(z.number()),
    takes: z.array(z.string()),
    defined: z.boolean(),
    reads: z.array(z.string()),
    rule_steps: z.object({ today: z.array(z.number()), after: z.array(z.number()) }),
    formula_today: z.string().nullish(),
    formula_after: z.string().nullish(),
  }),
);

const SystemPath = declared<Schemas["SystemPath"]>()(
  z.object({
    system_id: z.string(),
    label: z.string(),
    kind: z.enum(["code", "planning"]),
    commit: z.string(),
    today: z.array(Line),
    after: z.array(Line),
    rows: z.array(PathRow),
    lands: z
      .object({
        ref: z.string(),
        name: z.string(),
        file: z.string().nullable(),
        at: z.array(z.number()),
      })
      .nullable(),
    reads: z.array(z.string()),
  }),
);
export type SystemPath = z.infer<typeof SystemPath>;

const TraceStep = z.object({ step: z.number(), label: z.string(), value: z.string() });
const FlowTrace = declared<Schemas["FlowTrace"]>()(
  z.object({
    scenario: z.string(),
    system_id: z.string(),
    /** Display strings built by the API ("Not set" for an empty one): shown as given. */
    today: z.array(TraceStep),
    after: z.array(TraceStep),
    outputs: z.array(z.object({ name: z.string(), today: z.string(), after: z.string() })),
  }),
);
export type FlowTrace = z.infer<typeof FlowTrace>;

/** The change flow (ADR 0012 §3c): The code path (`paths`) and Trace one scenario (`trace`), the design's. The graph's nodes, edges and steps are no longer read. */
export const Flow = declared<Schemas["Flow"]>()(
  z.object({
    paths: z.array(SystemPath).default([]),
    trace: z.array(FlowTrace).default([]),
  }),
);
export type Flow = z.infer<typeof Flow>;

const RunFailure = declared<Schemas["RunFailure"]>()(
  z.object({
    kind: z.string(),
    words: z.string(),
    half: z.enum(["as_is", "to_be"]).nullish(),
    records: z.number().nullish(),
    of: z.number().nullish(),
    error_class: z.string().nullish(),
    check: z.string().nullish(),
    object: z.string().nullish(),
  }),
);

const Role = z.enum(["change_target", "consumer", "data_source", "new_structure"]);

/** A suggested change for one system, never applied: a code patch, a formula, or the model change
 * or DDL code renders from the proposed structure (`changes`, shown as text). */
const Draft = declared<Schemas["ContractDraft"]>()(
  z.object({
    system: z.string(),
    kind: z.enum(["code", "planning_formula", "planning_model", "db_schema"]),
    target: z.string(),
    changes: z.string(),
  }),
);
export type Draft = z.infer<typeof Draft>;

// -- CrSimulationOut ------------------------------------------------------------------------------

const System = declared<Schemas["SimSystemOut"]>()(
  z.object({
    id: z.string(),
    label: z.string(),
    kind: z.enum(["code", "planning", "database"]),
    commit: z.string(),
    sources: z
      .array(
        z.object({ ref: z.string(), path: z.string(), start_line: z.number(), text: z.string() }),
      )
      .optional(),
    today: z.array(Line).optional(),
    after: z.array(Line).optional(),
    structure: z.enum(["agreed", "disagree"]).nullable().optional(),
    structure_reason: z.string().nullable().optional(),
    roles: z.array(Role),
    drafts: z.array(Draft),
  }),
);
export type System = z.infer<typeof System>;

export const CrSimulation = declared<Schemas["CrSimulationOut"]>()(
  z.object({
    id: z.string(),
    fingerprint: z.string(),
    state: z.enum(["running", "ok", "no_logic", "schema_invalid", "error"]),
    /** ADR 0012 §12.15: `evaluating` once both runs finished and the evaluator scores them (`state`
     * stays `running`); the view is then the runs' provisional one. Optional, so an older server's
     * read still parses (as running or done by `state`). */
    phase: z.enum(["running", "evaluating", "done"]).optional(),
    at: z.string(),
    /** Whether the simulation held (core/cr/held.py, on read): the API decides, never the web. */
    held: z
      .object({ held: z.boolean(), reason: z.enum(["too_few_runs", "no_agreement"]).nullable() })
      .nullish(),
    error_kind: z.string().nullable(),
    statement: z.string().nullable(),
    record_schema: z.object({ entity: z.string(), fields: z.array(RecordField) }).nullable(),
    outputs: z.array(
      z.object({
        name: z.string(),
        type: FieldType,
        unit: z.string().nullable().optional(),
        /** Money in each record's own currency: the output returning its ISO 4217 code. */
        currency: z.string().nullish(),
        /** Code rounds this decimal output by a declared rule (PROTOLAB 0.7.0): show it as written. */
        rounding: z.object({ places: z.string(), mode: z.string() }).nullish(),
      }),
    ),
    params: z.array(Param),
    /** PROTOLAB 0.7.1: the request changes nothing yet (a what-if), and where it says so. */
    no_change: z
      .object({ decision: z.string().optional(), request: z.string().optional() })
      .nullish(),
    scenarios: z.array(
      z.object({
        id: z.string(),
        kind: z.enum(["normal", "boundary", "exception"]),
        title: z.string(),
        provenance: z.string(),
        added_by: z.string().nullable().optional(),
        /** A kept record's example ID (`kept:<cr>:<sha>`), which Remove names; null otherwise. */
        example_id: z.string().nullable().optional(),
        record: Outputs.nullable(),
        exercises: z.array(z.string()),
        /** Whose case: a run's, a kept record, or a signed contract's run again (ADR 0015 §4). */
        by: z.enum(["run1", "run2", "kept", "inherited"]).default("run1"),
        /** False only for a coverage duplicate both runs give its twin's outputs: out of Combined. */
        in_combined: z.boolean().default(true),
        /** Set exactly when `by` is inherited: "From CR-1042's contract v2", what it signed, and
         * code's `same` or `changed` (null while no system has a figure). */
        inherited: z
          .object({
            cr: z.string(),
            version: z.number(),
            signed_id: z.string(),
            expected: Outputs,
            result: z.enum(["same", "changed"]).nullable(),
            explained_by: z.array(z.string()),
          })
          .nullish(),
      }),
    ),
    systems: z.array(System),
    cells: z.array(Cell),
    agreement_share: z.number().nullable(),
    canonical: z.number().nullable(),
    sandbox_calls: z.number(),
    finding: z.object({ kind: z.literal("no_logic"), read: z.array(z.string()) }).nullable(),
    runs: z.array(
      z.object({
        n: z.number(),
        label: z.string(),
        model: z.string(),
        ok: z.boolean(),
        code_hash: z.string(),
        canonical: z.boolean(),
        code: z.array(
          z.object({
            system: z.string(),
            as_is: z.string(),
            to_be: z.string(),
            draft: z
              .object({
                kind: z.enum(["code", "planning_formula"]),
                target_ref: z.string(),
                text: z.string(),
              })
              .nullable()
              .optional(),
          }),
        ),
        failures: z.array(z.string()),
        /** Why it didn't pass, in code's words and fields; never an exception's message. */
        failure: RunFailure.nullish(),
        /** The systems this run sets the figures for (two-run rows). */
        picked_for: z.array(z.string()).optional(),
        /** Each system's code gates on this run (Evaluation's Code checks). */
        systems: z.array(RunSystem(Line)).optional(),
        /** The run that wrote the frame: Run 1, unless the frame swapped (§12.4). */
        wrote_frame: z.boolean().default(false),
      }),
    ),
    /** Two runs: each system's pick, the evaluator's scores and the headline's counts (§12.9);
     * empty or null on k = 3 rows, which render as before. */
    picks: z.array(Pick).default([]),
    evaluation: Evaluation.nullish(),
    matrix: MatrixCounts.nullish(),
    asked: z.array(z.string()),
    flow: Flow.nullable(),
    proposed: z.array(Proposed),
    /** The caller may run PROTOLAB again (the owner or an admin). */
    can_rerun: z.boolean(),
    /** When this one isn't ok: the newest ok simulation at the same fingerprint, read by ID. */
    last_ok_id: z.string().nullable(),
    /** Why PROTOLAB's frame was refused, in the model check's words: admins only, else null. */
    refusals: z.array(z.string()).nullable(),
    /** The signed scenarios that didn't fit this frame, each with why (ADR 0015 §4): `schema_moved:
     * <field>`, `outputs_gone`, `no_record` or `cap`. */
    inherited_left_out: z
      .array(
        z.object({
          cr: z.string(),
          version: z.number(),
          title: z.string(),
          signed_id: z.string(),
          reason: z.string(),
        }),
      )
      .default([]),
    /** One entry per system of a baseline version its cases came from: "ERPNext · CR-1042 v2 ·
     * signed by Finance and Sales Ops" (`signed_by` empty when approved alone). */
    baselines: z
      .array(
        z.object({
          cr: z.string(),
          version: z.number(),
          title: z.string(),
          system: z.string(),
          system_label: z.string(),
          signed_by: z.array(z.string()),
          closed_at: z.string(),
        }),
      )
      .default([]),
  }),
);
export type CrSimulation = z.infer<typeof CrSimulation>;
export type Scenario = CrSimulation["scenarios"][number];
export type SimRecord = z.infer<typeof Outputs>;

/** Try your own's answer: the one record's cells across every run of that simulation. */
export const TryOut = declared<Schemas["TryOut"]>()(
  z.object({ simulation_id: z.string(), cells: z.array(Cell) }),
);

/** Keep's and Remove's 202: the example's ID. */
export const KeptOut = declared<Schemas["KeptOut"]>()(z.object({ id: z.string() }));
export type TryOut = z.infer<typeof TryOut>;
