// CR-1042's exploration (ADR 0007), as get_cr_impact would serve it in each of the approved
// cr-exploration views, plus the two questions the code raised: D3a for Tomás, with its
// "From the code" lines, and the author question for Kenji. Synthetic only; never source text.
import { at, run } from "./cr1042";
import {
  BASIS,
  DATA_MODELS,
  ERP,
  FILES,
  person,
  range,
  SHA,
  SYNC,
  TOUCHES,
  urlOf,
} from "./cr1042-impact-files";
import { AREA_VIEWS, type AreasView } from "./cr1042-areas";
import { PLANNING_VIEWS, withPlanning, type PlanningView } from "./cr1067-planning";
import type { S } from "./fixtures";
import { dept } from "./departments";

export type ImpactView =
  | "not_started"
  | "syncing"
  | "reading"
  | "done"
  | "syncfail"
  | "blocked"
  | "stale"
  | "nocode"
  | "lqfail"
  | "lqbad"
  | "code_planning"
  | AreasView
  | PlanningView;

const KENJI = person("kenji.watanabe");
const TOMAS = person("tomas.ferreira");

const SYNCED: Record<string, string> = {
  [ERP]: "2026-11-13T09:59:58Z",
  [SYNC]: "2026-11-13T09:59:55Z",
};
const LATEST = `c03d7e1${"0".repeat(33)}`;

const system = (
  object: string,
  state: S["SystemState"],
  error: string | null = null,
): S["SystemOut"] => ({
  connection_id: "con_github",
  system: "github", // the plugin's ID; the web names it from its manifest
  object,
  state,
  commit: state === "done" ? (SHA[object] ?? null) : null,
  error,
  // Each repo's last sync (ADR 0008 §4); a queued or running one hasn't finished one in this run.
  synced_at: state === "done" ? (SYNCED[object] ?? null) : null,
});

const unread = (f: S["FileOut"]): S["FileOut"] => ({
  ...f,
  symbols: f.symbols.map((s) => ({ ...s, note: null })),
});

const BASE: S["ImpactOut"] = {
  state: "done",
  reading: "done",
  reading_reason: null,
  at: at("10:12"),
  stale: false,
  stale_repos: [],
  unavailable: null,
  systems: [system(ERP, "done"), system(SYNC, "done")],
  files: FILES,
  touches: TOUCHES,
  data_models: DATA_MODELS,
  link: null,
  areas: [],
  size: null,
  kinds_connected: ["code"],
  planning: [],
  signed: [],
};
const EMPTY = { systems: [], files: [], touches: [] };
const NO_NOTES = { files: FILES.map(unread) };
const ERP_ONLY = { files: FILES.filter((f) => f.object === ERP) };

const VIEWS: Record<ImpactView, Partial<S["ImpactOut"]>> = {
  not_started: {
    ...EMPTY,
    state: "not_started",
    reading: "not_run",
    at: null,
    unavailable: "not_explored",
  },
  nocode: { ...EMPTY, reading: "not_run", unavailable: "no_code_connection" },
  syncing: {
    ...EMPTY,
    state: "exploring",
    reading: "not_run",
    at: null,
    unavailable: "exploring",
    systems: [system(ERP, "running"), system(SYNC, "queued")],
  },
  reading: {
    ...NO_NOTES,
    state: "exploring",
    reading: "running",
    at: at("09:59"),
    unavailable: "exploring",
  },
  lqfail: {
    ...NO_NOTES,
    state: "failed",
    reading: "failed",
    at: at("10:00"),
    unavailable: "read_failed",
    reading_reason: "timeout",
  },
  lqbad: { ...NO_NOTES, reading: "unreadable", reading_reason: "reply_invalid", at: at("10:00") },
  syncfail: {
    ...ERP_ONLY,
    systems: [system(ERP, "done"), system(SYNC, "failed", "it didn't finish in time")],
  },
  blocked: {
    ...ERP_ONLY,
    systems: [
      system(ERP, "done"),
      system(SYNC, "blocked_on_access", "the GitHub App no longer has this repo"),
    ],
  },
  stale: {
    stale: true,
    stale_repos: [{ object: ERP, read_commit: SHA[ERP] ?? "", latest_commit: LATEST }],
  },
  done: {},
  ...AREA_VIEWS,
  ...PLANNING_VIEWS,
  code_planning: withPlanning(AREA_VIEWS.areas),
};

/** get_cr_impact in each view. */
export const impactOut = (view: ImpactView): S["ImpactOut"] => ({ ...BASE, ...VIEWS[view] });

/** The next view a poll shows while it explores; the mock moves one step per read. */
export const NEXT: Partial<Record<ImpactView, ImpactView>> = {
  syncing: "reading",
  reading: "done",
  linking: "areas_reading",
  areas_reading: "areas",
};

/** After retry_cr the whole stage runs again: sync, map, then LOGIQ's read. */
export const retried = (): ImpactView => "syncing";

/** The CR's status and run in each view (ADR 0007 §1). */
export function exploreCr(view: ImpactView): Pick<S["CrOut"], "status" | "run"> {
  if (view === "syncing" || view === "reading" || view === "linking" || view === "areas_reading")
    return { status: "exploring", run: run({ stage: "explore", state: "running" }) };
  if (view === "lqfail" || view === "areas_failed")
    return {
      status: "exploring",
      run: run({ stage: "explore", state: "failed", error_kind: "explorer_timeout" }),
    };
  return {
    status: "in_business_review",
    run: run({ stage: "explore", state: "idle" }),
  };
}

// -- the questions the code raised ----------------------------------------------------------------

const AUTHOR_OPTIONS = [
  ...["ola.nwosu", "kenji.watanabe", "aisha.karim"].map((login) => {
    const p = person(login);
    return {
      id: `member:${p.id}`,
      text: `Yes, ${p.display_name}`,
      consequence: null,
      priced: null,
      label: null,
    };
  }),
  {
    id: "external_accountable",
    text: "No: someone outside the org who is accountable for it",
    consequence: null,
    priced: null,
    label: null,
  },
  {
    id: "external_not_accountable",
    text: "No: someone outside the org, not accountable for it",
    consequence: null,
    priced: null,
    label: null,
  },
];

/** "Is Ravi Okafor one of our people?", routed to Engineering, non-blocking (ADR 0007 §5). */
export function authorQuestion(answer: S["AnswerOut"] | null): S["QuestionOut"] {
  return {
    id: "Q-1042-07",
    label: "A1",
    key: "code.author_membership.4471",
    text: `Is Ravi Okafor, who wrote much of ${BASIS}, one of our people?`,
    why: "The people who own the code this change lands in are Responsible for building it.",
    blocking: false,
    status: answer ? "confirmed" : "asked",
    department: dept("Engineering"),
    assignee: null,
    assigned_by: null,
    assigned_at: null,
    routing_reason: "code.* is Engineering's",
    routed_to: [KENJI],
    asked_at: at("10:00"),
    options: AUTHOR_OPTIONS,
    my_answer: answer,
    answers: answer ? [answer] : [],
    decision: answer
      ? {
          id: "D-0160",
          value: answer.option_id ?? "",
          by: KENJI,
          at: answer.at,
          reused_from: null,
          awaiting: null,
        }
      : null,
    // The file the author is in, with no lines: no blame is kept (ADR 0008 §4, conflict 5).
    code: { path: BASIS, lines: [], url: urlOf(ERP, BASIS) },
    can_ask_department: false,
    can_assign: false,
    mentionable: false,
    rank: 0,
    consequence_unit: null,
    consequences_stale: false,
  };
}

/** D3a, raised from basis.py's lines 58 to 64, for Tomás. Options without engine figures here. */
export const d3aFromCode = (): S["QuestionOut"] => ({
  id: "Q-1042-06",
  label: "D3a",
  key: "finance.credits.on_account",
  text: "A customer credit isn't against any invoice. Does it reduce the commission?",
  why: "The code nets only credit notes raised against an invoice.",
  blocking: true,
  status: "asked",
  department: dept("Finance"),
  assignee: null,
  assigned_by: null,
  assigned_at: null,
  routing_reason: "finance.* is Finance's",
  routed_to: [TOMAS],
  asked_at: at("10:00"),
  options: [
    {
      id: "tagged",
      text: "Yes, when Finance tagged it to the deal",
      consequence: null,
      priced: null,
      label: null,
    },
    {
      id: "invoice_only",
      text: "No, only credits against an invoice",
      consequence: null,
      priced: null,
      label: null,
    },
  ],
  my_answer: null,
  answers: [],
  decision: null,
  code: { path: BASIS, lines: range(58, 64), url: urlOf(ERP, BASIS, "#L58-L64") },
  can_ask_department: false,
  can_assign: false,
  mentionable: false,
  rank: 0,
  consequence_unit: null,
  consequences_stale: false,
});

export const KENJI_LOGIN = "kenji.watanabe";
export const TOMAS_LOGIN = "tomas.ferreira";
