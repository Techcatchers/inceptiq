// Builders for the Timeline's test scenes (test/timeline-scenes.ts): events, calls, models, steps
// and stages in the API's shapes, from "24 21:51:00"-style times (24 Nov, UTC).
import type { TimelineEvent } from "@/features/requests/schemas";
import type { Call, Stage, StepModel, TimelineStep } from "@/features/requests/steps";
import { SOFIA } from "./cr1042";

export const NOW = "2026-11-25T06:20:00Z";

/** "24 21:51:00" is 24 Nov at 21:51:00 UTC. */
export const t = (when: string) => `2026-11-${when.slice(0, 2)}T${when.slice(3)}Z`;
const secs = (from: string, to: string) => (Date.parse(t(to)) - Date.parse(t(from))) / 1000;

export const sofia = {
  kind: "person" as const,
  id: SOFIA.id,
  name: SOFIA.display_name,
  role: null,
};
export const agent = (name: string) => ({
  kind: "agent" as const,
  id: `agent:${name}@0.7.0`,
  name,
  role: "0.7.0",
});

export type Extra = Partial<
  Pick<TimelineEvent, "reason" | "to_status" | "question_label" | "version" | "department">
>;
const counter = { id: 0 };
/** Restart the event IDs, so a scene reads the same every time. */
export const restartIds = (from: number) => {
  counter.id = from;
};
/** Number the events in the order they happened, as the ledger does (the builders made the status
 * events first, to name them). */
export function inOrder(events: TimelineEvent[], from: number): TimelineEvent[] {
  events.forEach((e, i) => {
    e.id = from + i + 1;
  });
  return events;
}
export const ev = (
  [type, when]: [string, string],
  actor: TimelineEvent["actor"],
  extra: Extra = {},
): TimelineEvent => ({
  id: ++counter.id,
  type,
  at: t(when),
  actor,
  reason: null,
  from_status: null,
  to_status: null,
  roles: null,
  department: null,
  person: null,
  question_label: null,
  version: null,
  ...extra,
});
export const status = (
  [when, to]: [string, string],
  actor: TimelineEvent["actor"] = agent("LOGIQ"),
  reason: string | null = null,
) => ev(["status_changed", when], actor, { to_status: to, reason });

export const call = (
  [id, from, to]: [string, string, string | null],
  [purpose, run, outcome = "ok"]: [string | null, number | null, string?],
  extra: Partial<Call> = {},
): Call => ({
  id,
  started_at: t(from),
  ended_at: to && t(to),
  outcome,
  error_kind: null,
  purpose,
  run,
  timed: true,
  tries: 1,
  refusals: outcome === "schema_invalid" ? 1 : 0,
  ...extra,
});

export const model = (
  alias: string,
  calls: Call[],
  m: Partial<StepModel> & { seconds: number | null; cost: number },
): StepModel => ({
  alias,
  calls: calls.length,
  seconds: m.seconds,
  refused: calls.filter((c) => c.outcome === "schema_invalid").length,
  failed: calls.filter((c) => c.outcome === "error").length,
  tokens_in: m.tokens_in ?? 40_000,
  tokens_out: m.tokens_out ?? 20_000,
  cost_microusd: m.cost,
  calls_detail: calls,
});

export const step = (
  s: Pick<TimelineStep, "id" | "agent" | "label"> & Partial<TimelineStep>,
  [from, to]: [string, string | null],
  models: StepModel[],
): TimelineStep => ({
  at: t(from),
  ended_at: to && t(to),
  seconds: to ? secs(from, to) : null,
  timed: true,
  outcome: to ? "ok" : null,
  error_kind: null,
  refused: 0,
  simulation_id: null,
  total_microusd: models.reduce((n, m) => n + m.cost_microusd, 0),
  models,
  ...s,
});

export const stage = (
  [ev_, to]: [TimelineEvent, string | null],
  s: Partial<Stage> & Pick<Stage, "work_seconds" | "wait_seconds">,
): Stage => ({
  status: ev_.to_status ?? "",
  started_at: ev_.at,
  ended_at: to && t(to),
  seconds: (Date.parse(to ? t(to) : NOW) - Date.parse(ev_.at)) / 1000,
  via: [],
  stopped_seconds: 0,
  stopped_after: null,
  archived: false,
  waiting_on: null,
  event_id: ev_.id,
  ...s,
});
export const on = (kind: string, people: string[] = [], departments: string[] = []) => ({
  kind,
  people: people.map((name) => ({ id: name, display_name: name })),
  departments: departments.map((name) => ({ id: name, name })),
});

/** The value, or a failed test naming what was missing. */
export function must<T>(value: T | null | undefined, what = "a value"): T {
  if (value === null || value === undefined) throw new Error(`Expected ${what}`);
  return value;
}
