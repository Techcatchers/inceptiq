// CR-1061's generic Simulate API, as one function both MSW (Vitest) and page.route (Playwright) call.
// A world holds the simulation's state; Re-run, Keep and Remove move it as the backend would (202,
// then a running simulation), and Try your own runs the mock's sandbox. Shapes and status codes as
// schema.d.ts and core/cr/keep.py give them: Try 200 {simulation_id, cells}, 409, 503, 504; Keep 202
// {id} (a double keep too), 409 for the status, a stale simulation or the cap; Remove 202 {id}, 409
// for the status, 404 for an unknown kept record. After a 202 the new run appears only after `lag`
// reads, as the real worker's (the gap).
import { NO_LINEAGE, PEOPLE, type S } from "./fixtures";
import { stageOf } from "./stage";
import { dept } from "./departments";
import { reasked, SIM_CONVERSATION } from "./simulate-conversation";
import { STALE, withInherited, type InheritMode } from "./simulate-inherited";
import { simulation as rows } from "./simulate-rows";
import { evaluating, finished } from "./simulate-evaluating";
import { twoRuns, type TwoRunMode } from "./simulate-two-runs";
import { at, cell, SIM_CR, type SimOut } from "./simulate1061";

/** The world's simulation, with a signed contract's cases when it follows one (ADR 0015 §4). */
export const simulation = (w: SimWorld): SimOut => {
  const read = withInherited(rows(w), w.inherited);
  const sim = {
    ...read,
    phase: read.state === "running" ? ("running" as const) : ("done" as const),
  };
  // While the evaluator scores (§12.15): the runs' results with code's picks, still running.
  if (w.evaluating) return evaluating(twoRuns(sim, "noeval"));
  return w.twoRun ? (w.evaluated ? finished(twoRuns(sim, w.twoRun)) : twoRuns(sim, w.twoRun)) : sim;
};

type SimState =
  /** No simulation yet: 404. */
  | "none"
  | "running"
  | "ok"
  /** LOGIQ asked D1: the runs read it differently on S1. */
  | "disagree"
  /** Run 3 refused on the plan: those cells read "2 of 3 ran". */
  | "refused"
  | "no_logic"
  /** The current run failed (a model didn't answer); the API names the last ok one. */
  | "error"
  /** The frame was refused twice (`schema_invalid`, `frame_invalid`); an admin gets its refusals. */
  | "refused-frame"
  /** The simulation fails to load. */
  | "fail"
  /** SIM-0027: it didn't hold, too few runs passed (1 of 3: a KeyError, a refusal, one ran). */
  | "unheld"
  /** It didn't hold: all three ran, and they agree on no scenario. */
  | "unheld-agree";

export interface SimWorld {
  state: SimState;
  user: string;
  /** Records kept from Try your own: K-a1b2c3d0 onwards. */
  kept: number;
  /** The CR's status, when not the one the state implies (Keep and Remove refuse outside review). */
  status: S["Status"] | null;
  /** Reads after a 202 before the worker makes the new run: 404 after Keep or Remove (the
   * fingerprint moved), the old row after Re-run (core/cr/prototype/store.start). */
  lag: number;
  /** What the gap answers now, and for how many more reads. */
  gap: { left: number; old: SimOut | null };
  /** A contract is in sign-off (CR `awaiting_approvals`): Keep and Remove confirm. */
  signoff: boolean;
  /** The plan only consumes: no change suggested there. */
  consumer: boolean;
  /** A change in code alone: no proposed structure, no structural drafts, and no flow. */
  bare: boolean;
  /** Check 6 refused run 2's ERPNext draft: dropped, with `draft_refused` in its failures. */
  draftRefused: boolean;
  /** Run 1's ERPNext draft is outside check 6's patch grammar: it reads "didn't parse". */
  badPatch: boolean;
  /** PROTOLAB 0.2.0's simulation: no run drafted anything (simulate-predraft). */
  preDraft: boolean;
  /** Try your own answers 503 (the worker or sandbox is down) or 504 (past 20 s). */
  tryDown: 503 | 504 | null;
  /** What Keep sent, and what Remove named. */
  keptBodies: unknown[];
  removed: string[];
  /** Re-runs accepted. */
  reruns: number;
  /** The refused frame's problems, as the API sends them to this caller (null for a non-admin). */
  refusals: string[] | null;
  /** A run finished ok at this fingerprint: the API names it (`last_ok_id`) while running or failed.
   * Keep and Remove move the fingerprint, so they clear it. */
  everOk: boolean;
  /** The CR's stage outright (test/stage.ts reads the rest from the world). */
  crStage?: S["CrStage"];
  /** It follows CR-1042's contract v2: its signed scenarios ran again (ADR 0015 §4). */
  inherited?: InheritMode;
  /** CR-1058 closed since this snapshot (ADR 0015 §3): Approve waits for Run again. */
  stale?: boolean;
  /** PROTOLAB 0.4.0's lines: a branch condition (`when`) and an assumed param on a rule step. */
  branches?: boolean;
  /** LOGIQ asked D1 again after its answer: the conversation's later entry has it undecided. */
  reasked?: boolean;
  /** A two-run row (ADR 0012 §12, test/simulate-two-runs.ts), and which of its states. */
  twoRun?: TwoRunMode;
  /** Both runs finished and the evaluator scores (§12.15): for this many more reads (Infinity: until
   * the test says), then the finish, as `twoRun` with `phase: "done"`. */
  evaluating?: number;
  /** The row finished after evaluating: it reads `phase: "done"`. */
  evaluated?: boolean;
}

export const simWorld = (over: Partial<SimWorld> = {}): SimWorld => ({
  state: "ok",
  user: "sofia.lindqvist",
  kept: 0,
  status: null,
  lag: 0,
  gap: { left: 0, old: null },
  signoff: false,
  consumer: false,
  bare: false,
  draftRefused: false,
  badPatch: false,
  preDraft: false,
  tryDown: null,
  keptBodies: [],
  removed: [],
  reruns: 0,
  refusals: null,
  everOk: true,
  ...over,
});

export function simCr(w: SimWorld): S["CrOut"] {
  const out = simCrOut(w);
  const me = PEOPLE.find((p) => p.login === w.user)?.id ?? "";
  const failed = w.state === "error" || w.state === "refused-frame";
  const simulation = w.state === "running" ? "running" : failed ? "failed" : null;
  const rerun = out.status === "in_business_review";
  const unheld = w.state.startsWith("unheld");
  return { ...out, stage: w.crStage ?? stageOf(out, { me, simulation, rerun, unheld }) };
}

function simCrOut(w: SimWorld): Omit<S["CrOut"], "stage"> {
  return {
    id: SIM_CR,
    project_id: "prj_comp",
    title: "Apply a 5% loyalty discount to repeat customers, capped at $500 per order",
    text: "Apply a 5% loyalty discount to repeat customers, capped at $500 per order.",
    owner: { id: "per_sofia.lindqvist", display_name: "Sofia Lindqvist" },
    created_at: at("13:40"),
    status:
      w.status ??
      (w.signoff
        ? "awaiting_approvals"
        : w.state === "disagree"
          ? "awaiting_answers"
          : "in_business_review"),
    status_at: at("14:34"),
    change_type: "logic_change",
    card_version: 7,
    fingerprint: "4be07d2c9a11f0e83d5b27c46e90a1f2",
    risk: { level: 4, label: "High", phase: "provisional" },
    counts: { questions: 3, answered: 3, needs_you: 0 },
    run: {
      stage: "explore",
      state: "idle",
      error_kind: null,
      started_at: null,
      cancelled: null,
      edited: null,
      edit_locked_at: null,
      can_cancel: false,
      can_edit: false,
      can_run_again: false,
      rereading: false,
    },
    unavailable: { impact: null, change: null, responsible: null },
    behaviour_approval: null,
    auto_route_departments: [],
    auto_route_people: [],
    sees_expense: false,
    unapproved: [],
    external: null,
    contract_version: w.signoff ? 1 : null,
    archived: null,
    can_archive: w.user === "sofia.lindqvist",
    can_unarchive: false,
    ...NO_LINEAGE,
    stale_baselines: w.stale ? STALE : [],
  };
}

const FOR_YOU = (w: SimWorld): S["ForYou"] => ({
  acting_as: null,
  cards:
    w.state === "disagree"
      ? [
          {
            kind: "waiting",
            answered: 2,
            total: 3,
            open: [
              {
                question_id: "q_d1",
                label: "D1",
                text: "What makes a customer a repeat customer?",
                department: dept("Sales Operations"),
                asked: [],
                asked_at: at("14:06"),
                waiting_for: "answer",
              },
            ],
            unsigned: [],
          },
        ]
      : [{ kind: "nothing" }],
});

/** The mock's sandbox on one tried record: 5% off, at most $500, for a repeat customer. */
function tried(w: SimWorld, body: unknown): S["Cell"][] {
  const record = (body as { record?: Record<string, unknown> }).record ?? {};
  const total = Number(record.total_cents ?? 0);
  const repeat = Number(record.earlier_paid ?? 0) >= 1;
  // A two-run row marks a tried record as its matrix does (pick.cells): agree, votes null.
  const two = w.twoRun ? { agreement: "agree" as const, votes: null, ran: 2, picked: 2 } : {};
  return ["erp", "ana"].map((system) =>
    cell({ id: repeat ? "Y" : "S2", system, total }, { scenario: "Y", ...two }),
  );
}

export interface Reply {
  status: number;
  body?: unknown;
}

type Handler = (w: SimWorld, body: unknown, rest: string) => Reply;
const accepted = { status: 202, body: { id: SIM_CR, status: "in_business_review" } };

/** The simulation read: the gap after a 202 first, then the world's state. */
function readSimulation(w: SimWorld): Reply {
  if (w.gap.left > 0) {
    w.gap.left -= 1;
    return w.gap.old
      ? { status: 200, body: w.gap.old }
      : { status: 404, body: { detail: "PROTOLAB hasn't simulated this request yet." } };
  }
  if (w.state === "none")
    return { status: 404, body: { detail: "PROTOLAB hasn't simulated this request yet." } };
  if (w.state === "fail") return { status: 503, body: { detail: "The database is unavailable." } };
  const body = simulation(w);
  if (w.evaluating !== undefined && w.evaluating > 0) {
    w.evaluating -= 1;
    if (w.evaluating === 0) {
      w.evaluating = undefined;
      w.evaluated = true;
    }
  }
  return { status: 200, body };
}

/** Accepted: the new run starts after `lag` reads of the old row (Re-run) or of 404 (the rest). */
function startRun(w: SimWorld, old: SimOut | null) {
  w.gap = { left: w.lag, old };
  w.state = "running";
}

const KEEPS = new Set(["in_business_review", "awaiting_approvals"]);
const conflict = (detail: string): Reply => ({ status: 409, body: { detail } });
const sameRecord = (a: unknown, b: unknown) =>
  JSON.stringify((a as { record?: unknown }).record) ===
  JSON.stringify((b as { record?: unknown }).record);

/** Keep, in core/cr/keep.py's order: the status, a double keep (a no-op), a stale simulation, the cap. */
function keep(w: SimWorld, body: unknown): Reply {
  if (!KEEPS.has(simCr(w).status))
    return conflict("Keep a record once PROTOLAB has simulated the request");
  const id = `kept:${SIM_CR}:${"c".repeat(64)}`;
  if (w.keptBodies.some((b) => sameRecord(b, body))) return { status: 202, body: { id } };
  const current = simulation(w);
  const asked = (body as { simulation_id?: string }).simulation_id;
  if (w.state === "running" || asked !== current.id)
    return conflict("That simulation isn't the current one: try the record again");
  if (w.kept >= 10) return conflict("A request keeps at most 10 records");
  w.keptBodies.push(body);
  w.kept += 1;
  w.everOk = false;
  startRun(w, null);
  return { status: 202, body: { id } };
}

function remove(w: SimWorld, exampleId: string): Reply {
  if (!KEEPS.has(simCr(w).status))
    return conflict("Remove a record once PROTOLAB has simulated the request");
  const known = simulation(w).scenarios.some((s) => s.example_id === exampleId);
  if (!known) return { status: 404, body: { detail: "This request keeps no such record" } };
  w.removed.push(exampleId);
  w.kept -= 1;
  w.everOk = false;
  startRun(w, null);
  return { status: 202, body: { id: exampleId } };
}

function tryRecord(w: SimWorld, body: unknown): Reply {
  if (w.tryDown === 504) return { status: 504, body: { detail: "Try took too long" } };
  if (w.tryDown === 503) return { status: 503, body: { detail: "The sandbox is unavailable" } };
  if (!["ok", "disagree", "refused"].includes(w.state))
    return conflict("There's no finished simulation to try against");
  return { status: 200, body: { simulation_id: simulation(w).id, cells: tried(w, body) } };
}

const ROUTES: [string, RegExp, Handler][] = [
  ["GET", /^$/, (w) => ({ status: 200, body: simCr(w) })],
  ["GET", /^\/for-you$/, (w) => ({ status: 200, body: FOR_YOU(w) })],
  [
    "GET",
    /^\/conversation$/,
    (w) => ({ status: 200, body: w.reasked ? reasked() : SIM_CONVERSATION }),
  ],
  ["GET", /^\/simulation$/, readSimulation],
  [
    "POST",
    /^\/simulation$/,
    (w) => {
      w.reruns += 1;
      startRun(w, simulation(w));
      return accepted;
    },
  ],
  ["POST", /^\/simulation\/try$/, tryRecord],
  ["POST", /^\/simulation\/records$/, keep],
  ["DELETE", /^\/simulation\/records\/(.+)$/, (w, _body, id) => remove(w, decodeURIComponent(id))],
];

/** One request: `query` is the URL's search string (`?simulation_id=…`). */
export interface SimRequest {
  method: string;
  path: string;
  body: unknown;
  query?: string;
}

/** The reply for one request, or null for a route this world doesn't serve. */
export function simReply(w: SimWorld, req: SimRequest): Reply | null {
  const base = `/api/crs/${SIM_CR}`;
  if (!req.path.startsWith(base)) return null;
  const rest = req.path.slice(base.length).replace(/\/$/, "");
  const pinned = new URLSearchParams(req.query).get("simulation_id");
  if (req.method === "GET" && rest === "/simulation" && pinned) {
    // A failed run's last ok one, by ID (`last_ok_id`), or the current one.
    const sim = [simulation(w), simulation({ ...w, state: "ok" })].find((s) => s.id === pinned);
    return sim
      ? { status: 200, body: sim }
      : { status: 404, body: { detail: "No such simulation" } };
  }
  for (const [method, pattern, handle] of ROUTES) {
    const m = pattern.exec(rest);
    if (method === req.method && m) return handle(w, req.body, m[1] ?? "");
  }
  return null;
}
