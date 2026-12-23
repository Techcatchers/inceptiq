// One model call's input and output, for an admin (25 Nov, built without an artifact as a minimal
// change): what it was given, by reference (no source text), and what it returned, as stored. The
// output is the stored JSON for the call's purpose; the shapes the dialog reads are parsed here,
// and anything else is shown as a plain outline. Code wrote every figure; the web formats them.
import { z } from "zod";
import { declared, type Schemas } from "@/lib/api/client";
import { formatFigure } from "@/lib/numbers";
import { kindWords } from "./steps";

const Case = z.object({ id: z.string(), title: z.string() });

export const CallDetail = declared<Schemas["CallDetail"]>()(
  z.object({
    call: z.object({
      id: z.string(),
      agent: z.string(),
      version: z.string(),
      alias: z.string(),
      prompt_hash: z.string().nullable(),
      purpose: z.string().nullable(),
      run: z.number().int().nullable(),
      started_at: z.string(),
      ended_at: z.string().nullable(),
      timed: z.boolean(),
      tries: z.number().int(),
      refusals: z.number().int(),
      outcome: z.string().nullable(),
      error_kind: z.string().nullable(),
      tokens_in: z.number().int(),
      tokens_out: z.number().int(),
      cost_microusd: z.number().int(),
    }),
    simulation_id: z.string().nullable(),
    input: z.object({
      /** The request's words when the call ran. */
      request: z.string(),
      edited_since: z.boolean(),
      /** The owner's replies the prompt held, a count; null where it holds none. */
      replies: z.number().int().nullable(),
      /** PROTOLAB: the decisions its frame bound to params; empty for LOGIQ's calls. */
      decisions: z.array(z.object({ label: z.string(), param: z.string(), value: z.unknown() })),
      /** PROTOLAB after its frame: the frame's params. */
      params: z
        .array(z.object({ name: z.string(), value: z.unknown(), source: z.unknown() }))
        .nullable(),
      /** The simulation whose frame it read: its own, or for a re-derivation (act 6) the signed
       * contract's. */
      frame_of: z.string().nullable(),
      systems: z.array(
        z.object({
          id: z.string(),
          label: z.string(),
          kind: z.string(),
          commit: z.string().nullable(),
        }),
      ),
      /** By reference: never the source text. */
      slices: z.array(
        z.object({
          ref: z.string(),
          system: z.string().nullable(),
          path: z.string().nullable(),
          start_line: z.number().int().nullable(),
        }),
      ),
      records: z.number().int().nullable(),
      cases: z.array(Case).nullable(),
    }),
    output: z.unknown(),
    missing: z.enum(["not_recorded", "not_stored", "refused", "failed", "running"]).nullable(),
    refused: z.array(z.string()).nullable(),
  }),
);
export type CallDetail = z.infer<typeof CallDetail>;
export type CallParam = NonNullable<CallDetail["input"]["params"]>[number];

const Param = z.object({ name: z.string(), value: z.unknown(), source: z.unknown() });
const Cited = z.object({ code: z.string(), cites: z.array(z.object({ ref: z.string() })) });
const Line = z.object({ text: z.string() });
const Side = z.object({ score: z.number(), reasons: z.array(z.string()) });

/** The stored outputs the dialog reads by purpose; any other is an outline. */
export const OUTPUTS = {
  frame: z.object({
    params: z.array(Param),
    outputs: z.array(z.object({ name: z.string(), unit: z.string().nullish() })),
    scenarios: z.array(Case),
  }),
  cases: z.object({ scenarios: z.array(Case), records: z.array(z.unknown()) }),
  logic: z.object({
    ok: z.boolean(),
    logic: z.array(
      z.object({
        system: z.string(),
        to_be: Cited,
        today: z.array(Line).default([]),
        after: z.array(Line).default([]),
        draft: z.object({ kind: z.string(), target_ref: z.string(), text: z.string() }).nullish(),
      }),
    ),
  }),
  evaluate: z.object({
    systems: z.array(
      z.object({
        system: z.string(),
        sections: z.array(z.object({ section: z.string(), a: Side, b: Side, pick: z.string() })),
      }),
    ),
    overall: z.object({ pick: z.string(), reasons: z.array(z.string()) }),
  }),
  read: z.object({
    text: z.string().nullish(),
    understood: z.string().nullish(),
    questions: z.array(z.object({ label: z.string(), text: z.string() })),
  }),
  title: z.object({ title: z.string() }),
};

const MISSING: Record<NonNullable<CallDetail["missing"]>, string> = {
  not_recorded: "Not recorded for runs before 25 Nov.",
  not_stored: "Nothing was kept of what this call returned.",
  refused: "Its reply was refused, so nothing was kept.",
  failed: "Nothing came back: the call failed before the model answered.",
  running: "The call is still running.",
};

/** Why a call has no output, in words. */
export const missingWords = (missing: CallDetail["missing"]) =>
  missing ? MISSING[missing] : "Nothing was stored for this call.";

/** The call's outcome in words: "answered", "reply refused", "the model didn't answer in time". */
export function callOutcome(call: CallDetail["call"]): string {
  if (call.outcome === null) return "still running";
  if (call.outcome === "ok") return "answered";
  if (call.outcome === "schema_invalid") return "reply refused";
  return kindWords(call.error_kind ?? call.outcome);
}

const isRecord = (v: unknown): v is Record<string, unknown> =>
  typeof v === "object" && v !== null && !Array.isArray(v);

const citeWords = (cite: string, lines: unknown) => {
  const at = Array.isArray(lines) ? lines.map(String) : [];
  if (at.length === 0) return cite;
  return at.length === 1
    ? `${cite} line ${at[0] ?? ""}`
    : `${cite} lines ${at[0] ?? ""}–${at.at(-1) ?? ""}`;
};

/** Where a param's value came from, in words: "decision D4", "credits.py lines 41–44", "the
 * request", "contract CR-1042 v2", "assumed". */
export function sourceWords(source: unknown): string {
  if (source === null || source === undefined) return "–";
  if (!isRecord(source)) return typeof source === "string" ? source : JSON.stringify(source);
  if (typeof source.decision === "string") return `decision ${source.decision}`;
  if (typeof source.question === "string") return `question ${source.question}`;
  if (typeof source.cite === "string") return citeWords(source.cite, source.lines);
  if (typeof source.contract === "string") return `contract ${source.contract}`;
  if ("request" in source) return "the request";
  return "assumed" in source ? "assumed" : Object.keys(source).join(", ");
}

/** A stored value as a figure: rounded, with its exact value when rounding changed it; anything
 * that isn't a scalar as one line of text. */
export const figureOf = (value: unknown) =>
  value === null || ["string", "number", "boolean"].includes(typeof value)
    ? formatFigure(value as string | number | boolean | null)
    : { text: JSON.stringify(value) };

/** Which frame a call read: "Read SIM-0052's frame (the signed contract)" when it isn't its own
 * simulation's (a re-derivation, act 6). */
export function frameWords(frameOf: string | null, simulation: string | null): string | null {
  if (!frameOf) return null;
  return frameOf === simulation
    ? `Read ${frameOf}'s frame`
    : `Read ${frameOf}'s frame (the signed contract)`;
}
