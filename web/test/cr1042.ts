// CR-1042, "Pay 8% commission on closed deals, net of customer credits, from next quarter", as the API
// would serve it (PRD 07 §2).
// Synthetic only. People are test/fixtures.ts's; every payout is the stand-in engine's (test/engine.ts).
import { EXAMPLES, RUNS } from "./cr1042-engine";
import { PEOPLE, PROJECTS, type S } from "./fixtures";
import { dept } from "./departments";

export const PID = PROJECTS[0]?.id ?? "prj_comp";
export const CR_ID = "CR-1042";
export const CR_TEXT =
  "Pay 8% commission on closed deals, net of customer credits, from next quarter.";
export const FINGERPRINT = `9f2c41e${"0".repeat(57)}`;
export const NEXT_FINGERPRINT = `a41b77c${"0".repeat(57)}`;

const ref = (login: string): S["PersonRef"] => {
  const p = PEOPLE.find((x) => x.login === login);
  if (!p) throw new Error(login);
  return { id: p.id, display_name: p.display_name ?? p.login };
};
export const SOFIA = ref("sofia.lindqvist");
export const LENA = ref("lena.brandt");
const TOMAS = ref("tomas.ferreira");
const AISHA = ref("aisha.karim");
const MARCUS = ref("marcus.delaney");
const JOEL = ref("joel.mensah");

export const at = (hhmm: string) => `2026-11-13T${hhmm}:00Z`;

/** A run as get_cr serves it: the stage and state, with ADR 0008 §6's fields at rest. */
export const run = (r: Pick<S["Run"], "stage" | "state"> & Partial<S["Run"]>): S["Run"] => ({
  error_kind: null,
  started_at: null,
  cancelled: null,
  edited: null,
  edit_locked_at: null,
  can_cancel: false,
  can_edit: false,
  can_run_again: false,
  rereading: false,
  ...r,
});

// -- the engine's examples: the seed's, with the real engine's figures (test/cr1042-engine.ts) ---------

export { BEHAVIOUR_RULES, EXAMPLES } from "./cr1042-engine";

export function exampleById(id: string): S["ExampleOut"] {
  const found = EXAMPLES.find((e) => e.id === id);
  if (!found) throw new Error(`unknown example ${id}`);
  return found;
}

// -- questions and decisions ---------------------------------------------------------------------

const decision = (
  [id, value, when]: [string, string, string],
  by: S["PersonRef"],
  reused: string | null = null,
) => ({
  id,
  value,
  by,
  at: when,
  reused_from: reused,
  awaiting: null,
});

export const DECISIONS = [
  {
    label: "D1",
    key: "comp.policy.by",
    decision: decision(["D-0151", "The policy effective at close", at("09:20")], LENA),
  },
  {
    label: "D2",
    key: "crm.deal.amendments",
    decision: decision(
      ["D-0152", "Re-base on the amended value; flag an amendment after close", at("09:31")],
      AISHA,
    ),
  },
  {
    label: "D3",
    key: "finance.credits.reduce_basis",
    decision: decision(
      ["D-0142", "Customer credits reduce the basis", "2026-03-12T10:00:00Z"],
      TOMAS,
      "CR-0991",
    ),
  },
  {
    label: "D3a",
    key: "finance.credits.on_account",
    decision: decision(
      ["D-0153", "On-account credits count when Finance tagged them to the deal", at("09:38")],
      TOMAS,
    ),
  },
];
export const D4_DECISION = {
  label: "D4",
  key: "comp.quota.threshold",
  decision: decision(
    ["D-0154", "An accelerator: 1.5× the rate above 100% of quota", at("10:34")],
    LENA,
  ),
};

const consequence = (variant: string) => {
  const p = RUNS["BD-101"]?.[variant];
  if (!p) throw new Error(variant);
  return {
    example_id: "BD-101",
    basis_cents: p.basis_cents,
    rate_bp: p.rate_bp,
    payout_cents: p.payout_cents,
    steps: p.steps,
  };
};

export function d4(answer: S["AnswerOut"] | null): S["QuestionOut"] {
  return {
    id: "Q-1042-05",
    label: "D4",
    key: "comp.quota.threshold",
    text: "What happens to the rate once a rep's quarter passes quota?",
    why: "Without an answer, a rep above quota is paid the flat 8%, or more, depending on who reads the policy.",
    blocking: true,
    status: answer ? "confirmed" : "asked",
    department: dept("Compensation"),
    assignee: null,
    assigned_by: null,
    assigned_at: null,
    routing_reason: "comp.* is Compensation's",
    routed_to: [LENA],
    asked_at: at("09:41"),
    options: [
      {
        id: "accelerator",
        text: "An accelerator: 1.5× the rate above 100% of quota",
        consequence: consequence("behaviour"),
        priced: null,
        label: null,
      },
      {
        id: "cap",
        text: "A cap: no commission above 100% of quota",
        consequence: consequence("cap"),
        priced: null,
        label: null,
      },
      {
        id: "none",
        text: "Neither: the same rate on every dollar",
        consequence: consequence("noThreshold"),
        priced: null,
        label: null,
      },
    ],
    my_answer: answer,
    answers: answer ? [answer] : [],
    decision: answer ? D4_DECISION.decision : null,
    code: null,
    can_ask_department: false,
    can_assign: false,
    mentionable: false,
    rank: 0,
    consequence_unit: null,
    consequences_stale: false,
  };
}

/** D4 when two people in Compensation answered it differently: the requester settles it. */
export function d4Disputed(): S["QuestionOut"] {
  const answer = (person: S["PersonRef"], option: string, when: string): S["AnswerOut"] => ({
    person,
    option_id: option,
    other_text: null,
    at: at(when),
    card_version: 3,
  });
  return {
    ...d4(null),
    status: "disputed",
    answers: [answer(LENA, "accelerator", "10:12"), answer(TOMAS, "cap", "10:20")],
  };
}

const asked = (
  [label, text, department]: [string, string, string],
  by: S["PersonRef"],
): S["QuestionOut"] => ({
  ...d4(null),
  id: `Q-1042-0${label.slice(1, 2)}`,
  label,
  text,
  department: dept(department),
  routed_to: [by],
  status: "confirmed",
});

export const EARLY_QUESTIONS = [
  asked(
    [
      "D1",
      "Which policy applies to a deal booked in one quarter and closed in the next?",
      "Compensation",
    ],
    LENA,
  ),
  asked(
    ["D2", "Does an amendment after close change the commission basis?", "Sales Operations"],
    AISHA,
  ),
  asked(["D3a", "Do on-account credits reduce the basis too?", "Finance"], TOMAS),
];

// -- the CR's other tabs -------------------------------------------------------------------------

export const RISK: S["RiskOut"] = {
  level: 4,
  label: "High",
  phase: "provisional",
  impact: 5,
  likelihood: 3,
  score: 15,
  drivers: [
    { factor: "criticality", score: 5, evidence: "Commission expense is financial reporting." },
    {
      factor: "reversibility",
      score: 3,
      evidence: "A policy change can be undone next quarter, not this one.",
    },
    { factor: "open_answers", score: 2, evidence: "One blocking answer is open." },
  ],
  floors: [
    {
      floor: "financial_reporting",
      at_least: "High",
      reason: "Commission expense affects financial reporting",
      area: "risk.financial_reporting",
    },
    {
      floor: "employee_pay",
      at_least: "Medium",
      reason: "Commissions are pay, under wage law",
      area: "risk.employee_pay",
    },
  ],
  unmeasured: [
    "money",
    "people",
    "systems",
    "complexity",
    "test_gap",
    "defect_history",
    "coordination",
  ],
  duration_estimate: "2–3 weeks",
  at: "2026-11-13T09:40:12Z",
};

const onCr = (
  person: S["PersonRef"] | null,
  [kind, department, raci, reason]: [
    S["PersonOnCr"]["kind"],
    string | null,
    S["PersonOnCr"]["raci"],
    string,
  ],
  signs: boolean,
): S["PersonOnCr"] => ({
  person,
  kind,
  department: department ? dept(department) : null,
  signs_off: signs && kind === "department",
  raci,
  reason,
  signs,
  involved: raci !== "not_involved",
  signs_contract: null,
});

/** The People tab (ADR 0014 §6): the requester, the departments involved through their sign-off
 * people, a floor's department by policy, and one department not involved. */
export const PEOPLE_ON_CR: S["PersonOnCr"][] = [
  onCr(
    SOFIA,
    ["requirement-owner", null, "accountable", "Raised the request. Approves the behaviour."],
    true,
  ),
  onCr(
    LENA,
    ["department", "Compensation", "consulted", "Answers D1 and D4 for Compensation."],
    true,
  ),
  onCr(TOMAS, ["department", "Finance", "consulted", "Answered D3a. Credits are Finance's."], true),
  onCr(
    MARCUS,
    ["department", "Finance", "by_policy", "Financial reporting brings Finance in, by policy."],
    false,
  ),
  onCr(
    AISHA,
    [
      "department",
      "Sales Operations",
      "consulted",
      "Answered D2: deal amendments are Sales Operations'.",
    ],
    false,
  ),
  onCr(
    JOEL,
    ["tagged", "HR & Legal", "consulted", "Sofia mentioned Joel in the conversation."],
    false,
  ),
  onCr(null, ["department", "IT", "not_involved", "Nothing in this request is IT's."], false),
];
