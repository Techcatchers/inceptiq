// The Timeline's steps API for test/cr-api.ts: one reply for everyone, its
// costs and calls null for anyone but an admin, as the backend sends them. With no scene, the
// world's own status events become its stages and there are no steps; a scene (test/timeline-
// scenes.ts) serves its own events too. "fail" answers 500, "held" never answers.
import type { TimelineEvent } from "@/features/requests/schemas";
import type { Stage, TimelineSteps } from "@/features/requests/steps";
import { HELD } from "./cr-cancel-api";
import { PEOPLE } from "./fixtures";
import { callDetail } from "./timeline-calls";
import { scene, type Scene } from "./timeline-scenes";

export interface StepsWorld {
  timeline?: Scene | "fail" | "held";
  /** The call dialog's read answers 500. */
  callFails?: boolean;
}

type Reply = { status: number; body?: unknown };

const isAdmin = (login: string) => PEOPLE.find((p) => p.login === login)?.app_role === "admin";
const WORK = new Set(["understanding", "ready_to_explore", "exploring"]);

/** Each status a stage until the next, as the backend reads them; the raise is a row of its own. */
function stagesOf(events: TimelineEvent[]): Stage[] {
  const moves = events
    .filter((e) => e.type === "status_changed" && e.to_status && e.to_status !== "received")
    .sort((a, b) => Date.parse(a.at) - Date.parse(b.at) || a.id - b.id);
  return moves.map((e, i) => {
    const next = moves[i + 1]?.at ?? null;
    const seconds = ((next ? Date.parse(next) : Date.now()) - Date.parse(e.at)) / 1000;
    const work = WORK.has(e.to_status ?? "");
    return {
      status: e.to_status ?? "",
      started_at: e.at,
      ended_at: next,
      seconds,
      via: [],
      stopped_seconds: 0,
      stopped_after: null,
      archived: false,
      work_seconds: work ? seconds : 0,
      wait_seconds: work ? 0 : seconds,
      waiting_on: work ? null : { kind: "answers", people: [], departments: [] },
      event_id: e.id,
    };
  });
}

/** What anyone but an admin is sent: no cost, no calls. */
function forViewer(data: TimelineSteps): TimelineSteps {
  return {
    ...data,
    totals: { ...data.totals, microusd: null },
    note: null,
    steps: data.steps.map((s) => ({ ...s, total_microusd: null, models: null })),
  };
}

/** The Timeline's events: a scene's, or the world's own. */
const timelineEvents = (w: StepsWorld, own: TimelineEvent[]) =>
  w.timeline && w.timeline !== "fail" && w.timeline !== "held" ? scene(w.timeline).events : own;

function stepsReply(w: StepsWorld & { user: string }, own: TimelineEvent[]): Reply {
  if (w.timeline === "fail")
    return { status: 500, body: { detail: "The database is unavailable." } };
  if (w.timeline === "held") return { status: HELD };
  const data: TimelineSteps = w.timeline
    ? scene(w.timeline).steps
    : {
        note: "Estimated at list prices",
        steps: [],
        stages: stagesOf(own),
        totals: {
          elapsed_seconds: 0,
          model_seconds: 0,
          waiting_seconds: 0,
          other_seconds: 0,
          microusd: 0,
          closed_at: null,
        },
      };
  return { status: 200, body: isAdmin(w.user) ? data : forViewer(data) };
}

/** One call's input and output: an admin's only (403 for anyone else, as the backend). */
function callReply(w: StepsWorld & { user: string }, run: string): Reply {
  if (!isAdmin(w.user)) return { status: 403, body: { detail: "Admins only." } };
  if (w.callFails) return { status: 500, body: { detail: "The database is unavailable." } };
  const body = callDetail(run);
  return body ? { status: 200, body } : { status: 404, body: { detail: "No such call." } };
}

/** The Timeline's three reads (GET): its events, its steps, and one call; null for anything else. */
export function timelineReply(
  w: StepsWorld & { user: string },
  { method, path }: { method: string; path: string },
  own: TimelineEvent[],
): Reply | null {
  if (method !== "GET" || !path.startsWith("/api/crs/")) return null;
  const events = timelineEvents(w, own);
  if (path.endsWith("/timeline")) return { status: 200, body: events };
  if (path.endsWith("/timeline/steps")) return stepsReply(w, events);
  const call = /\/timeline\/calls\/([^/]+)$/.exec(path)?.[1];
  return call ? callReply(w, decodeURIComponent(call)) : null;
}
