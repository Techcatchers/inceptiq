// The Timeline's rows: the ledger's events, the API's stages and
// its agent steps in one list, newest first. Stages replace the status events they start from;
// messages from one person inside a minute fold into one row; an empty finding and `explored` are
// left out (the step row already says LOGIQ read the code). Pure: every figure is the API's.
import { formatDuration } from "@/lib/dates";
import { agentOf, type Agent } from "@/ui/agent-mark";
import { eventText, statusOf } from "./helpers";
import type { TimelineEvent } from "./schemas";
import { failed, stepLabel, type Stage, type TimelineStep } from "./steps";

export type Who = { kind: "person"; name: string } | { kind: "agent"; agent: Agent };

export type TimelineRow =
  | { kind: "event"; key: string; at: string; who: Who; text: string }
  | {
      kind: "stage";
      key: string;
      at: string;
      stage: Stage;
      waiting: boolean;
      agent: Agent;
      detail: string;
    }
  | {
      kind: "step";
      key: string;
      at: string;
      step: TimelineStep;
      agent: Agent;
      stoppedBy: string | null;
    };

/** How close one person's messages are to fold into one row. */
const BURST_MS = 60_000;
/** Stages where INCEPTIQ itself works; any other stage's work is a step running inside it. */
const WORK = new Set(["received", "understanding", "ready_to_explore", "exploring"]);

const time = (iso: string) => new Date(iso).getTime();

function whoOf(event: TimelineEvent): Who {
  const agent = event.actor.kind === "agent" ? agentOf(event.actor.id) : null;
  return agent ? { kind: "agent", agent } : { kind: "person", name: event.actor.name };
}

/** "a", "a and b", "a, b and c". */
function list(names: string[]): string {
  if (names.length < 2) return names.join("");
  return `${names.slice(0, -1).join(", ")} and ${names.at(-1) ?? ""}`;
}

/** Who a stage waited on, in words: "waiting on answers from Lena and Finance". */
function waitWords(waiting: NonNullable<Stage["waiting_on"]>): string {
  const who = list([
    ...waiting.people.map((p) => p.display_name),
    ...waiting.departments.map((d) => d.name),
  ]);
  switch (waiting.kind) {
    case "answers":
      return who ? `waiting on answers from ${who}` : "waiting on answers";
    case "approval":
      return `waiting on ${who || "the requester"} to approve the behaviour`;
    case "signatures":
      return `waiting on ${who || "the signers"} to sign the contract`;
    case "retry":
      return `waiting on ${who || "someone"} to try again`;
    default:
      return `waiting on ${who || "someone"}`;
  }
}

/** The agent whose steps ran inside a stage: PROTOLAB's simulation in a review stage, else LOGIQ. */
function workerIn(stage: Stage, steps: TimelineStep[]): Agent {
  const from = time(stage.started_at);
  const to = stage.ended_at ? time(stage.ended_at) : Infinity;
  const inside = steps.filter(
    (s) => time(s.at) < to && (s.ended_at ? time(s.ended_at) : Infinity) > from,
  );
  return inside.some((s) => s.agent === "PROTOLAB") ? "PROTOLAB" : "LOGIQ";
}

function stopPart(stage: Stage, stopped: string | null): string | null {
  if (stage.stopped_seconds < 1 || !stopped) return null;
  const on = stage.waiting_on;
  const then = on ? `, ${waitWords(on)}` : "";
  return `${formatDuration(stage.stopped_seconds)} stopped after ${stopped}${then}`;
}

/** The wait on people beyond any stop; its time only beside the work's. */
function waitPart(stage: Stage, stopped: boolean): string | null {
  const on = stage.waiting_on;
  if (!on) return null;
  const rest = stage.wait_seconds - (stopped ? stage.stopped_seconds : 0);
  if (rest < 1 || (stopped && on.kind === "retry")) return null;
  return stage.work_seconds >= 1 ? `${formatDuration(rest)} ${waitWords(on)}` : waitWords(on);
}

function archivedWords(stage: Stage, agent: Agent): string {
  if (stage.work_seconds < 1) return "archived";
  const doing = agent === "PROTOLAB" ? "simulating" : "reading";
  return `${formatDuration(stage.work_seconds)} ${doing} · archived`;
}

/** A stage's work and wait in words: "11 min 34 s simulating · 7 h 54 min stopped after PROTOLAB
 * didn't finish, waiting on someone to try again"; a wait alone carries no time. */
function spentWords(stage: Stage, opts: { agent: Agent; stopped: string | null }): string | null {
  // Archived: the clock runs on, the wait names no one.
  if (stage.archived) return archivedWords(stage, opts.agent);
  const on = stage.waiting_on;
  if (WORK.has(stage.status) || (!on && stage.stopped_seconds < 1)) return null;
  const stop = stopPart(stage, opts.stopped);
  const wait = waitPart(stage, stop !== null);
  const protolab = opts.agent === "PROTOLAB";
  if (stage.work_seconds < 1)
    return [stop, wait].filter(Boolean).join(" · ") || (on && waitWords(on));
  if (!stop && !wait) return `${opts.agent} ${protolab ? "simulated" : "read"} the whole time`;
  const work = `${formatDuration(stage.work_seconds)} ${protolab ? "simulating" : "reading"}`;
  return [work, stop, wait].filter(Boolean).join(" · ");
}

function stageDetail(
  stage: Stage,
  opts: { agent: Agent; reason: string | null; stopped: string | null },
): string {
  const parts = [spentWords(stage, opts)];
  parts.push(
    opts.reason === "guess_check" ? "PROTOLAB found a guess that moves an output" : opts.reason,
  );
  if (stage.status === "exploring" && stage.seconds < 1) parts.push("nothing new to read");
  if (stage.via.length) parts.push(`after ${list(stage.via.map((s) => statusOf(s).label))}`);
  return parts.filter(Boolean).join(" · ");
}

/** A failure the step row already shows: its agent's failed step started before it. */
/** How long after a step's end its agent's failure event may land and still be that step's. */
const AFTER_MS = 60_000;

function shownByStep(event: TimelineEvent, steps: TimelineStep[]) {
  const at = time(event.at);
  return steps.some(
    (s) =>
      s.agent === event.actor.name &&
      failed(s) &&
      time(s.at) <= at &&
      at <= (s.ended_at ? time(s.ended_at) : time(s.at)) + AFTER_MS,
  );
}

function kept(event: TimelineEvent, steps: TimelineStep[]): boolean {
  // The API already leaves out `explored` and findings with no words.
  if (event.type === "status_changed") return event.to_status === "received";
  if (event.type === "run_failed") return !shownByStep(event, steps);
  return true;
}

/** The step a stage stopped after, in words ("PROTOLAB didn't finish"). */
function stoppedLabel(stage: Stage, steps: TimelineStep[]) {
  const step = steps.find((s) => s.id === stage.stopped_after);
  return step ? stepLabel(step) : null;
}

/** Why the stage started (its status event's reason), unless another row at that moment says it
 * already: the cancel, the edit, the contract replaced. */
function reasonOf(stage: Stage, ctx: { events: TimelineEvent[]; steps: TimelineStep[] }) {
  const own = ctx.events.find((e) => e.id === stage.event_id);
  if (!own?.reason) return null;
  const told = ctx.events.some(
    (e) => e.at === own.at && e.type !== "status_changed" && kept(e, ctx.steps),
  );
  return told ? null : own.reason;
}

function stageRows(stages: Stage[], ctx: { events: TimelineEvent[]; steps: TimelineStep[] }) {
  return stages.map((stage): TimelineRow => {
    const agent = workerIn(stage, ctx.steps);
    const reason = reasonOf(stage, ctx);
    return {
      kind: "stage",
      key: `s${String(stage.event_id)}`,
      at: stage.started_at,
      stage,
      agent,
      // An archived stage waits on no one: no Clock, no band.
      waiting: !stage.archived && stage.wait_seconds > stage.work_seconds,
      detail: stageDetail(stage, { agent, reason, stopped: stoppedLabel(stage, ctx.steps) }),
    };
  });
}

function textOf(event: TimelineEvent): string {
  if (event.type === "status_changed") return `${event.actor.name} raised the request`;
  if (event.type === "finding" && event.reason) return `${event.actor.name} found: ${event.reason}`;
  if (event.type === "reminded" && event.question_label)
    return `${event.actor.name} sent a reminder about ${event.question_label}`;
  return eventText(event);
}

/** The events as rows, oldest first, one person's messages inside a minute as one: never across
 * another row between them (an event, a stage starting, a step starting). */
function eventRows(events: TimelineEvent[], data: { steps: TimelineStep[]; stages: Stage[] }) {
  const { steps } = data;
  const starts = [...data.stages.map((s) => time(s.started_at)), ...steps.map((s) => time(s.at))];
  const between = (from: number, to: number) => starts.some((t) => t > from && t < to);
  const rows: TimelineRow[] = [];
  type Burst = { row: TimelineRow & { kind: "event" }; actor: string; last: number; n: number };
  let burst = null as Burst | null; // reassigned in the loop: no narrowing to null
  for (const e of [...events].sort((a, b) => time(a.at) - time(b.at) || a.id - b.id)) {
    if (!kept(e, steps)) continue;
    if (e.type === "message") {
      const near = burst && time(e.at) - burst.last < BURST_MS && !between(burst.last, time(e.at));
      if (burst && near && burst.actor === e.actor.id) {
        burst.n += 1;
        burst.last = time(e.at);
        burst.row.text = `${String(burst.n)} messages from ${e.actor.name}`;
        continue;
      }
      const row = {
        kind: "event" as const,
        key: `e${String(e.id)}`,
        at: e.at,
        who: whoOf(e),
        text: `Message from ${e.actor.name}`,
      };
      burst = { row, actor: e.actor.id, last: time(e.at), n: 1 };
      rows.push(row);
      continue;
    }
    burst = null;
    rows.push({ kind: "event", key: `e${String(e.id)}`, at: e.at, who: whoOf(e), text: textOf(e) });
  }
  return rows;
}

/** Who cancelled a step: the first cancel at or after it started. */
function stoppedBy(step: TimelineStep, events: TimelineEvent[]): string | null {
  if (step.error_kind !== "cancelled") return null;
  const cancel = events
    .filter((e) => e.type === "run_cancelled" && time(e.at) >= time(step.at))
    .sort((a, b) => time(a.at) - time(b.at))[0];
  return cancel?.actor.name ?? null;
}

/** The Timeline, newest first; at one moment a step first, then the latest event or stage. */
export function timelineRows(
  events: TimelineEvent[],
  data: { steps: TimelineStep[]; stages: Stage[] },
): TimelineRow[] {
  const ord = (r: TimelineRow) =>
    r.kind === "step" ? Infinity : r.kind === "stage" ? r.stage.event_id : Number(r.key.slice(1));
  const rows = [
    ...eventRows(events, data),
    ...stageRows(data.stages, { events, steps: data.steps }),
    ...data.steps.map((step): TimelineRow => ({
      kind: "step",
      key: `t${step.id}`,
      at: step.at,
      step,
      agent: agentOf(`agent:${step.agent}`) ?? "LOGIQ",
      stoppedBy: stoppedBy(step, events),
    })),
  ];
  return rows.sort((a, b) => time(b.at) - time(a.at) || ord(b) - ord(a));
}

/** The latest `n` events and stages, each step with the rows around it; the rest behind Show
 * more, counted without the steps. */
export function splitLatest(rows: TimelineRow[], n: number) {
  let seen = 0;
  const cut = rows.findIndex((r) => r.kind !== "step" && ++seen > n);
  if (cut === -1) return { latest: rows, earlier: [], earlierEvents: 0 };
  const earlier = rows.slice(cut);
  return {
    latest: rows.slice(0, cut),
    earlier,
    earlierEvents: earlier.filter((r) => r.kind !== "step").length,
  };
}
