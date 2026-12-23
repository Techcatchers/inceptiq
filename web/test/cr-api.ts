// The change-request API, mocked for CR-1042 (ADR 0004 §7), as one function both MSW (Vitest) and
// page.route (Playwright) call. A world holds the stage the request is at and who is signed in; actions
// move it on as the backend would: sending makes a CR that LOGIQ reads for one poll, Lena's answer to D4
// puts every decision in, and Sofia's approval pins the fingerprint.
import {
  at,
  BEHAVIOUR_RULES,
  CR_ID,
  CR_TEXT,
  d4,
  D4_DECISION,
  DECISIONS,
  FINGERPRINT,
  LENA,
  NEXT_FINGERPRINT,
  PEOPLE_ON_CR,
  PID,
  RISK,
  run,
  SOFIA,
} from "./cr1042";
import { conversation, timeline } from "./cr1042-tabs";
import {
  codeAnswer,
  codeForYou,
  codeInbox,
  explored,
  impactReply,
  retryExplore,
  type CodeWorld,
} from "./cr-code-api";
import { RETIRED, RUNS } from "./cr1042-engine";
import { examples, simulate, type EngineWorld } from "./cr-engine-api";
import { NO_LINEAGE, type S } from "./fixtures";
import { dept } from "./departments";
import {
  expenseReply,
  followupEntries,
  messageReply,
  rereadCr,
  rereadTick,
  type FollowupsWorld,
} from "./cr-followups-api";
import {
  cancelCr,
  cancelEntries,
  cancelEvents,
  cancelReply,
  editReply,
  type CancelWorld,
} from "./cr-cancel-api";
import { suggestReply, type SuggestWorld } from "./cr-suggest-api";
import { routing, type RoutingWorld } from "./cr-routing-api";
import { timelineReply, type StepsWorld } from "./cr-steps-api";
import {
  archivedCr,
  archiveReply,
  listed,
  summaryOf,
  UNARCHIVED,
  type ArchiveWorld,
} from "./cr-archive-api";
import { hintsOf, stageOf, type StageHints } from "./stage";

const HERO_BEHAVIOUR =
  RUNS["DL-4471"]?.behaviour ??
  (() => {
    throw new Error("no hero run");
  })();

type Stage = "none" | "running" | "awaiting" | "decided" | "approved" | "failed";

export interface CrWorld
  extends
    CodeWorld,
    FollowupsWorld,
    EngineWorld,
    CancelWorld,
    SuggestWorld,
    RoutingWorld,
    StepsWorld,
    ArchiveWorld {
  stage: Stage;
  /** The signed-in login. */
  user: string;
  /** Answer create_cr with a 503. */
  failCreate?: boolean;
  answer: S["AnswerOut"] | null;
  /** D2 was answered in words: the behaviour has no figure and can't be approved. */
  unpriced?: boolean;
  /** Nobody held D4's role, so nobody was asked; the owner reroutes once it's assigned. */
  unassigned?: boolean;
  /** Two people in Compensation answered D4 differently; the requirement owner settles it. */
  disputed?: boolean;
  /** LOGIQ's change type for the CR, once it has run. */
  changeType?: S["ChangeType"];
  /** A decision changed since the page loaded: the fingerprint has moved on. */
  moved?: boolean;
  /** The approval of a simulated behaviour built this contract version (ADR 0012 §8.2). */
  contractVersion?: number;
  /** Approved, then the version was superseded (a signer joined): no contract is live (row 14a).
   * Otherwise an approved seeded behaviour built contract v1, as the backend does. */
  superseded?: boolean;
  /** The CR's stage outright, for a row `stageOf` doesn't read from the world. */
  crStage?: S["CrStage"];
  /** What the stage knows beyond the CR: PROTOLAB's run, and whether the caller signs. */
  stageHints?: Partial<Omit<StageHints, "me">>;
}

export const crWorld = (over: Partial<CrWorld> = {}): CrWorld => ({
  stage: "awaiting",
  user: "sofia.lindqvist",
  simulations: [],
  answer: null,
  ...over,
});

export interface Reply {
  status: number;
  body?: unknown;
}

const ok = (body: unknown): Reply => ({ status: 200, body });
const problem = (status: number, detail: string): Reply => ({ status, body: { detail } });

const decided = (w: CrWorld) => w.stage === "decided" || w.stage === "approved";
const MOVED = `c0ffee1${"0".repeat(57)}`;
const fingerprint = (w: CrWorld) => (w.moved ? MOVED : decided(w) ? NEXT_FINGERPRINT : FINGERPRINT);
const approval = (w: CrWorld) =>
  w.stage === "approved"
    ? { by: SOFIA, at: at("10:41"), fingerprint: NEXT_FINGERPRINT, simulation_id: null }
    : null;

/** An approved seeded behaviour built contract v1, as the backend does, unless it was superseded. */
const contractVersionOf = (w: CrWorld) =>
  w.contractVersion ?? (w.stage === "approved" && !w.superseded ? 1 : null);

const STATUS: Record<Stage, S["Status"]> = {
  none: "received",
  running: "understanding",
  failed: "understanding",
  awaiting: "awaiting_answers",
  decided: "ready_to_explore",
  approved: "ready_to_explore",
};

const RUN: Record<Stage, S["Run"]> = {
  none: run({ stage: "understand", state: "idle" }),
  running: run({ stage: "understand", state: "running" }),
  failed: run({ stage: "understand", state: "failed", error_kind: "provider_timeout" }),
  awaiting: run({ stage: "understand", state: "idle" }),
  decided: run({ stage: "understand", state: "idle" }),
  approved: run({ stage: "understand", state: "idle" }),
};
const STATUS_AT: Record<Stage, string> = {
  none: at("09:02"),
  running: at("09:02"),
  failed: at("09:02"),
  awaiting: at("09:41"),
  decided: at("10:34"),
  approved: at("10:34"),
};

/** The CR as the world serves it, with the caller's stage (test/stage.ts). */
function cr(w: CrWorld): S["CrOut"] {
  const out = archivedCr(w, routing.cr(w, cancelCr(w, rereadCr(w, base(w)))));
  const question = w.user === LENA_LOGIN ? "Q-1042-05" : undefined;
  return { ...out, stage: w.crStage ?? stageOf(out, hintsOf(w, question)) };
}

/** Who sees Finance's expense card: Sofia (the requester) and Tomás, in Finance, the department the
 * financial-reporting rule matched (ADR 0014). */
const SEES_EXPENSE = ["sofia.lindqvist", "tomas.ferreira"];

function base(w: CrWorld): S["CrOut"] {
  const early = w.stage === "running" || w.stage === "failed";
  return explored(w, {
    id: CR_ID,
    project_id: PID,
    title: "Pay 8% commission on closed deals, net of customer credits, from next quarter",
    text: CR_TEXT,
    owner: SOFIA,
    created_at: at("09:02"),
    status: STATUS[w.stage],
    status_at: STATUS_AT[w.stage],
    card_version: decided(w) ? 4 : 3,
    fingerprint: early ? null : fingerprint(w),
    risk: early ? null : { level: 4, label: "High", phase: "provisional" },
    counts: {
      questions: 5,
      answered: decided(w) ? 5 : 4,
      needs_you: w.user === LENA_LOGIN && w.stage === "awaiting" ? 1 : 0,
    },
    run: RUN[w.stage],
    unavailable: { impact: "not_explored", change: "no_code_graph", responsible: "not_explored" },
    behaviour_approval: approval(w),
    auto_route_departments: [],
    auto_route_people: [],
    sees_expense: SEES_EXPENSE.includes(w.user),
    unapproved: [],
    external: null,
    contract_version: contractVersionOf(w),
    change_type: early ? null : (w.changeType ?? "logic_change"),
    ...NO_LINEAGE,
    ...UNARCHIVED, // the archive and the stage are `cr`'s, once the other worlds have had their say
  });
}

const LENA_LOGIN = "lena.brandt";
const SOFIA_LOGIN = "sofia.lindqvist";
const riskCard: S["RiskCard"] = {
  kind: "risk",
  risk: { level: 4, label: "High", phase: "provisional" },
  reason: RISK.floors[0]?.reason ?? "",
};

function forYou(w: CrWorld): S["ForYou"] {
  const code = codeForYou(w) ?? routing.forYou(w);
  if (code) return code;
  if (w.stage === "failed" || w.logiq === "failed")
    return {
      acting_as: "requirement owner",
      cards: [{ kind: "run_failed", error_kind: "provider_timeout", at: at("09:07") }],
    };
  if (w.user === LENA_LOGIN) {
    const card =
      w.stage === "awaiting"
        ? { kind: "question" as const, question: d4(null) }
        : { kind: "answered" as const, question: d4(w.answer) };
    return { acting_as: "Compensation", cards: [card] };
  }
  if (w.user !== SOFIA_LOGIN) return { acting_as: null, cards: [{ kind: "nothing" }] };
  const first: S["ForYou"]["cards"][number] = decided(w)
    ? {
        kind: "approve_behaviour",
        decided: 5,
        total: 5,
        example_id: "DL-4471",
        approval: approval(w),
      }
    : {
        kind: "waiting",
        answered: 4,
        total: 5,
        open: [
          {
            question_id: "Q-1042-05",
            label: "D4",
            text: "Which rate applies above quota?",
            department: dept("Compensation"),
            asked: [LENA],
            asked_at: at("09:41"),
            waiting_for: "answer",
          },
        ],
        unsigned: [],
      };
  const assign: S["NoSignOffCard"] = {
    kind: "no_sign_off",
    department: { id: "dep_compensation", name: "Compensation" },
    question_labels: ["D4"],
    unsigned: false,
  };
  return {
    acting_as: "requirement owner",
    cards: w.unassigned ? [assign, first, riskCard] : [first, riskCard],
  };
}

function behaviour(w: CrWorld): S["BehaviourOut"] {
  return {
    kind: "engine",
    fingerprint: fingerprint(w),
    statement:
      "Pay 8% on net amended deal value using the policy effective at close. Apply the quota accelerator and flag any variance.",
    rules: BEHAVIOUR_RULES,
    example_id: "DL-4471",
    payout: w.unpriced ? null : HERO_BEHAVIOUR,
    unpriced: w.unpriced ? ["D2"] : [],
    reading_id: "B", // the hero's reading that pays exactly what the behaviour does
    decisions: [...DECISIONS, D4_DECISION],
    approval: approval(w),
  };
}

const inbox = (w: CrWorld): S["InboxItem"][] =>
  codeInbox(w, cr(w).title) ??
  routing.inbox(w, cr(w).title) ??
  (w.user === LENA_LOGIN && w.stage === "awaiting"
    ? [
        {
          can_answer: true,
          cr_id: CR_ID,
          project_id: PID,
          cr_title: cr(w).title,
          cr_text: CR_TEXT,
          raised_by: SOFIA,
          raised_at: at("09:02"),
          question: d4(null),
        },
      ]
    : []);

function resolve(w: CrWorld, body: S["AnswerIn"]): Reply {
  if (w.user !== SOFIA_LOGIN) return problem(403, "Only the requirement owner settles a dispute.");
  if (!w.disputed) return problem(409, "D4 isn't disputed.");
  w.answer = {
    person: SOFIA,
    option_id: body.option_id ?? null,
    other_text: body.other_text ?? null,
    at: "2026-11-13T10:34:12Z",
    card_version: 3,
  };
  w.disputed = false;
  w.stage = "decided";
  return ok(d4(w.answer));
}

function answer(w: CrWorld, body: S["AnswerIn"]): Reply {
  const code = codeAnswer(w, body);
  if (code) return code;
  if (w.user !== LENA_LOGIN)
    return problem(403, "D4 is Compensation's question; it isn't waiting on you.");
  if (w.stage !== "awaiting") return problem(409, "D4 is already answered.");
  w.answer = {
    person: LENA,
    option_id: body.option_id ?? null,
    other_text: body.other_text ?? null,
    at: "2026-11-13T10:34:12Z",
    card_version: 3,
  };
  w.stage = "decided";
  return ok(d4(w.answer));
}

function approve(w: CrWorld, body: S["ApprovalIn"]): Reply {
  if (w.user !== SOFIA_LOGIN)
    return problem(403, "Only the requirement owner approves the behaviour.");
  if (w.unpriced) return problem(409, RETIRED);
  if (body.fingerprint !== fingerprint(w))
    return problem(409, "The behaviour has a newer version.");
  w.stage = "approved";
  w.superseded = false; // a second Approve builds the next version
  return ok(behaviour(w));
}

function reroute(w: CrWorld): Reply {
  if (w.user !== SOFIA_LOGIN) return problem(403, "Only the requirement owner reroutes");
  w.unassigned = false;
  return ok(cr(w));
}

type Route = [string, RegExp, (w: CrWorld, body: unknown, query: string) => Reply];
const cr$ = `^/api/crs/${CR_ID}`;

const ROUTES: Route[] = [
  [
    "GET",
    /^\/api\/projects\/[^/]+\/crs$/,
    (w, _b, query) => ok(listed(w, query, w.stage === "none" ? [] : [summaryOf(cr(w))])),
  ],
  [
    "POST",
    /^\/api\/projects\/[^/]+\/crs$/,
    (w) => {
      if (w.failCreate) return problem(503, "INCEPTIQ didn't respond.");
      w.stage = "running";
      return { status: 202, body: { id: CR_ID, status: "received" } };
    },
  ],
  [
    "GET",
    new RegExp(`${cr$}$`),
    (w) => {
      const body = cr(w);
      if (w.stage === "running") w.stage = "awaiting"; // LOGIQ finishes after one poll
      rereadTick(w);
      return w.stage === "none" ? problem(404, "No such request.") : ok(body);
    },
  ],
  ["GET", new RegExp(`${cr$}/for-you$`), (w) => ok(forYou(w))],
  [
    "GET",
    new RegExp(`${cr$}/conversation$`),
    (w) =>
      ok([...conversation(decided(w), w.disputed), ...followupEntries(w), ...cancelEntries(w)]),
  ],
  ["GET", new RegExp(`${cr$}/expense$`), (w) => expenseReply(w, decided(w))],
  ["GET", new RegExp(`${cr$}/people$`), () => ok(PEOPLE_ON_CR)],
  ["GET", new RegExp(`${cr$}/impact$`), (w) => impactReply(w)],
  ["GET", new RegExp(`${cr$}/risk$`), () => ok(RISK)],
  [
    "GET",
    new RegExp(`${cr$}/behaviour$`),
    (w) => (decided(w) ? ok(behaviour(w)) : problem(404, "Blocking decisions are open.")),
  ],
  ["POST", new RegExp(`${cr$}/behaviour/approval$`), (w, b) => approve(w, b as S["ApprovalIn"])],
  [
    "POST",
    new RegExp(`${cr$}/messages$`),
    (w, b) => messageReply(w, (b as S["ReplyIn"]).text, base(w).status),
  ],
  ["POST", new RegExp(`${cr$}/reroute$`), (w) => reroute(w)],
  ["POST", new RegExp(`${cr$}/archive$`), (w) => archiveReply(w, { undo: false, cr: () => cr(w) })],
  [
    "POST",
    new RegExp(`${cr$}/unarchive$`),
    (w) => archiveReply(w, { undo: true, cr: () => cr(w) }),
  ],
  ["POST", new RegExp(`${cr$}/cancel$`), (w) => cancelReply(w, () => cr(w))],
  ["PATCH", new RegExp(`${cr$}$`), (w, b) => editReply(w, base(w), (b as S["CrEditIn"]).text)],
  [
    "POST",
    new RegExp(`${cr$}/retry$`),
    (w) => {
      if (w.impact) return retryExplore(w);
      w.stage = "running";
      return { status: 202, body: { id: CR_ID, status: "understanding" } };
    },
  ],
  ["GET", /^\/api\/inbox$/, (w) => ok(inbox(w))],
  ["POST", /^\/api\/questions\/[^/]+\/resolution$/, (w, b) => resolve(w, b as S["AnswerIn"])],
  ["POST", /^\/api\/questions\/[^/]+\/answers$/, (w, b) => answer(w, b as S["AnswerIn"])],
  ["POST", /^\/api\/questions\/[^/]+\/(reminders|reroute-suggestions)$/, () => ({ status: 204 })],
  ["GET", /^\/api\/projects\/[^/]+\/examples$/, (w) => ok(examples(w))],
  ["POST", /^\/api\/projects\/[^/]+\/simulations$/, (w, b) => simulate(w, b as S["SimulationIn"])],
];

/** The reply for a CR route, or null when the path isn't one. */
export function crReply(
  w: CrWorld,
  {
    method,
    path,
    body,
    query = "",
  }: { method: string; path: string; body: unknown; query?: string },
): Reply | null {
  const routed = routing.reply(w, { method, path, body });
  if (routed) return routed;
  const told = timelineReply(w, { method, path }, [...cancelEvents(w), ...timeline(decided(w))]);
  if (told) return told;
  const route = ROUTES.find(([m, pattern]) => m === method && pattern.test(path));
  return route ? route[2](w, body, query) : suggestReply(w, method, path);
}
