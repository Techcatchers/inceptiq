// The Timeline's steps, stages and totals: one
// API for everyone, with every cost null for anyone but an admin. Code computed every figure (the
// seconds, the windows, the micro-dollars); the web only formats them and puts them in words.
import { z } from "zod";
import { declared, type Schemas } from "@/lib/api/client";

const Call = declared<Schemas["CallOut"]>()(
  z.object({
    /** Its `agent_run`: what the call's input and output are read by (admins only). */
    id: z.string(),
    started_at: z.string(),
    /** Null while the call runs. */
    ended_at: z.string().nullable(),
    /** False when its stored end is the job's, not the call's (PROTOLAB before 0.7.0). */
    timed: z.boolean(),
    outcome: z.string().nullable(),
    error_kind: z.string().nullable(),
    /** What the call was for: `frame`, `cases`, `logic`, `evaluate`, `read`, `title`, `link`,
     * `explore`; null on calls from before it was stored. */
    purpose: z.string().nullable(),
    /** PROTOLAB's run, 1 or 2. */
    run: z.number().int().nullable(),
    /** The model router's tries for this call: above 1 when it retried. */
    tries: z.number().int(),
    /** Replies our checks refused and asked again inside the call. */
    refusals: z.number().int(),
  }),
);
export type Call = z.infer<typeof Call>;

const StepModel = declared<Schemas["ModelStep"]>()(
  z.object({
    alias: z.string(),
    calls: z.number().int(),
    /** The union of its calls' windows (calls side by side count once); null when not timed. */
    seconds: z.number().nullable(),
    refused: z.number().int(),
    failed: z.number().int(),
    tokens_in: z.number().int(),
    tokens_out: z.number().int(),
    cost_microusd: z.number().int(),
    /** Oldest first. */
    calls_detail: z.array(Call),
  }),
);
export type StepModel = z.infer<typeof StepModel>;

const TimelineStep = declared<Schemas["TimelineStep"]>()(
  z.object({
    /** The step's first agent run (or its simulation): stable across reads, so it's the row's key. */
    id: z.string(),
    at: z.string(),
    agent: z.string(),
    label: z.string(),
    /** Null while it runs. */
    ended_at: z.string().nullable(),
    /** Null while it runs: the web counts it from `at` on its own clock. */
    seconds: z.number().nullable(),
    /** False when its calls' own ends weren't recorded (PROTOLAB before 0.7.0): the step's total
     * holds, a call's doesn't, so no call is drawn. */
    timed: z.boolean(),
    /** Null while it runs. */
    outcome: z.string().nullable(),
    error_kind: z.string().nullable(),
    /** Replies refused and retried inside the run. */
    refused: z.number().int(),
    simulation_id: z.string().nullable(),
    /** Admins only. */
    total_microusd: z.number().int().nullable(),
    /** Admins only (null for anyone else); empty for a simulation with no call recorded yet. */
    models: z.array(StepModel).nullable(),
  }),
);
export type TimelineStep = z.infer<typeof TimelineStep>;

const Stage = declared<Schemas["StageSpan"]>()(
  z.object({
    status: z.string(),
    started_at: z.string(),
    /** Null for the stage the request is in. */
    ended_at: z.string().nullable(),
    seconds: z.number(),
    /** The passes under a second folded into it ("after Impact mapped and Risk assessed"). */
    via: z.array(z.string()),
    work_seconds: z.number(),
    wait_seconds: z.number(),
    /** The part of the wait after a step that didn't finish: "7 h 54 min stopped after PROTOLAB
     * didn't finish". 0 when none failed. */
    stopped_seconds: z.number(),
    /** The step that didn't finish (its `id`). */
    stopped_after: z.string().nullable(),
    /** The current stage of an archived CR: the clock runs on, the wait names no one. */
    archived: z.boolean(),
    waiting_on: z
      .object({
        kind: z.string(),
        people: z.array(z.object({ id: z.string(), display_name: z.string() })),
        departments: z.array(z.object({ id: z.string(), name: z.string() })),
      })
      .nullable(),
    /** Its `status_changed` event. */
    event_id: z.number(),
  }),
);
export type Stage = z.infer<typeof Stage>;

export const TimelineSteps = declared<Schemas["TimelineSteps"]>()(
  z.object({
    /** Why the figures are estimates ("Estimated at list prices"); null once prices are exact. */
    note: z.string().nullable(),
    steps: z.array(TimelineStep),
    stages: z.array(Stage),
    totals: z.object({
      elapsed_seconds: z.number(),
      model_seconds: z.number(),
      waiting_seconds: z.number(),
      other_seconds: z.number(),
      /** Admins only: whether it's null is how the web knows to show costs. */
      microusd: z.number().int().nullable(),
      /** When the clock stopped (approved for development, or a close); null while open. */
      closed_at: z.string().nullable(),
    }),
  }),
);
export type TimelineSteps = z.infer<typeof TimelineSteps>;

/** Why a step or a call stopped, in plain words (the design's notes table). */
const KIND: Record<string, string> = {
  model_auth: "the model service refused INCEPTIQ's sign-in",
  Timeout: "the model didn't answer in time",
  TimeoutError: "the model didn't answer in time",
  InternalServerError: "the model service had an error",
  ServiceUnavailableError: "the model service had an error",
  APIConnectionError: "INCEPTIQ couldn't reach the model service",
  RateLimitError: "the model service was busy",
  EmbedError: "INCEPTIQ couldn't read the code index",
  schema_invalid: "its reply couldn't be read",
  frame_invalid: "PROTOLAB's plan didn't pass its checks",
  runs_failed: "neither run finished",
  error: "it didn't finish",
};

/** An error kind in words; an unknown one with its underscores spaced. */
export const kindWords = (kind: string) => KIND[kind] ?? kind.replaceAll("_", " ");

/** A step that stopped short: not running, not ok, and not PROTOLAB finding no logic. */
export const failed = (step: TimelineStep) =>
  step.outcome !== null && step.outcome !== "ok" && step.outcome !== "no_logic";

/** A running step with no calls recorded yet: PROTOLAB writes its calls only when the simulation
 * finishes (a re-run with no model, a Keep, writes none), so a running one has `models: []` while
 * it calls models (an admin's view: anyone else gets no models). The API has no queued signal, so
 * this never says queued. */
export const callsPending = (step: TimelineStep) =>
  step.outcome === null && step.models?.length === 0;

/** Every call's own time was recorded, so the calls can be drawn on the step's clock. A step, a
 * model or a call that isn't timed is never drawn: its stored ends are the job's, not the call's. */
export const drawable = (step: TimelineStep) =>
  step.timed &&
  (step.models ?? []).every((m) => m.seconds !== null && m.calls_detail.every((c) => c.timed));

const RUNNING: Record<string, string> = {
  "PROTOLAB simulated": "PROTOLAB is simulating",
  "PROTOLAB re-derived": "PROTOLAB is re-deriving",
  "LOGIQ read the request": "LOGIQ is reading the request",
  "LOGIQ re-read the request": "LOGIQ is re-reading the request",
  "LOGIQ named the request": "LOGIQ is naming the request",
  "LOGIQ read the code": "LOGIQ is reading the code",
};

/** A running simulation whose runs' calls are recorded: PROTOLAB writes them once both runs finish,
 * and the evaluator's at the end (§12.15), so this is the evaluator's wait. */
const evaluatingCalls = (step: TimelineStep) =>
  step.agent === "PROTOLAB" && step.outcome === null && (step.models?.length ?? 0) > 0;

/** A step's words for its state: "PROTOLAB is simulating" while it runs, "PROTOLAB didn't finish"
 * once it stopped short, else the API's label ("PROTOLAB simulated"). */
export function stepLabel(step: TimelineStep): string {
  if (step.outcome === null) return RUNNING[step.label] ?? step.label;
  return failed(step) ? `${step.agent} didn't finish` : step.label;
}

const PURPOSE: Record<string, string> = {
  frame: "Frame",
  cases: "Cases",
  logic: "Logic",
  evaluate: "Evaluation",
  read: "Read the request",
  title: "Named the request",
  link: "Linked your words to the code",
  explore: "Read the code",
};

/** A call's name in the calls list: "Run 1 · frame", "Evaluation", "Read the code"; "Call 3" when
 * its purpose wasn't stored. */
export function callName(call: Call, n: number): string {
  const what = call.purpose ? (PURPOSE[call.purpose] ?? call.purpose.replaceAll("_", " ")) : null;
  if (!what) return `Call ${String(n)}`;
  return call.run === null ? what : `Run ${String(call.run)} · ${what.toLowerCase()}`;
}

const TIMES = ["", "once", "twice"];

/** "retried twice after the model didn't answer in time", for a call the router tried again. */
export function retriedWords(call: Call): string | null {
  if (call.tries < 2) return null;
  const n = call.tries - 1;
  const times = TIMES[n] ?? `${String(n)} times`;
  return `retried ${times}${call.error_kind ? ` after ${kindWords(call.error_kind)}` : ""}`;
}

/** A failed step's line: why it stopped, what failed, and what to do, for the reader. */
export function stopWords(
  step: TimelineStep,
  who: { admin: boolean; owner: string | null; stoppedBy: string | null },
): string {
  if (step.error_kind === "cancelled")
    return who.stoppedBy ? `Stopped by ${who.stoppedBy}.` : "Stopped.";
  const reason = kindWords(step.error_kind ?? step.outcome ?? "error");
  const n = (step.models ?? []).reduce((sum, m) => sum + m.failed, 0);
  const lost = n === 0 ? "" : `, so its last ${n === 1 ? "call" : `${String(n)} calls`} failed`;
  const todo = who.admin
    ? step.error_kind === "model_auth"
      ? "Check the model credentials, then Try again."
      : "Try again from the stage bar."
    : who.owner
      ? `${who.owner}, who raised it, can try again from the stage bar.`
      : "The requester can try again from the stage bar.";
  return `Stopped: ${reason}${lost}. ${todo}`;
}

/** A quiet line under a step: still running with its calls to come, no logic found, or replies
 * refused. */
export function stepNote(step: TimelineStep): string | null {
  if (callsPending(step)) return "Running · any calls are recorded when it finishes";
  // Both runs' calls are in and the evaluator scores (ADR 0012 §12.15): they open; its own don't yet.
  if (evaluatingCalls(step))
    return "Evaluating which run to pick · the evaluator's calls are recorded when it finishes";
  if (step.outcome === "no_logic") return "Found no logic to run";
  if (step.refused === 0 || failed(step)) return null;
  return step.refused === 1
    ? "1 reply refused, the run went on"
    : `${String(step.refused)} replies refused, the run went on`;
}
