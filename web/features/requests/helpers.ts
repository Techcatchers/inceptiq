// Pure logic for the change-request screens: the tabs in the URL, words for statuses, factors and
// events, and the engine's figures as lines of text. Formatting only: every figure is the API's.
import { formatCalendarDate } from "@/lib/dates";
import { formatEngineUsd, formatPercent } from "@/lib/numbers";
import type { StatusTone } from "@/ui/status-label";
import type { Example, Payout, Reading, Rules, Step } from "./engine-schemas";
import { laterEventText, routedText } from "./contract-events";
import type { PersonOnCr, Question, TimelineEvent } from "./schemas";

const TAB = {
  foryou: "For you",
  conversation: "Conversation",
  impact: "Impact",
  people: "People",
  risk: "Risk",
  simulate: "Simulate",
  contract: "Contract",
  timeline: "Timeline",
} as const;
export type TabId = keyof typeof TAB;

/** Simulate is a data tab, 72rem (`pageWidth("data")`: the shell inset by space-16);
 * the reading tabs keep the 52rem measure. Both are centred on the header's axis. */
export const isDataTab = (tab: TabId) => tab === "simulate";

/** The CR's tabs, in the approved order. Every CR has Simulate, whatever its change type: PROTOLAB
 * simulates any requirement (ADR 0012), and its code drafts are Simulate's Change view. */
export const TABS = (Object.keys(TAB) as TabId[]).map((id) => ({ id, label: TAB[id] }));

/** The tab in the URL, or For you: every person lands there. The retired Change tab's links open
 * Simulate. */
export function tabFrom(value: string | null): TabId {
  if (value === "change") return "simulate";
  return TABS.find((tab) => tab.id === value)?.id ?? "foryou";
}

export const CASES = [
  { id: "normal", label: "Normal" },
  { id: "boundary", label: "Boundary" },
  { id: "exception", label: "Exception" },
] as const;
export type CaseKind = (typeof CASES)[number]["id"];

export function casesFrom(value: string | null): CaseKind {
  return CASES.find((c) => c.id === value)?.id ?? "normal";
}

/** `/requests/?cr=CR-1042&tab=simulate`: a static export keeps runtime IDs in the query string. */
export function crHref(id: string, tab: TabId = "foryou", extra: Record<string, string> = {}) {
  const params = new URLSearchParams({ cr: id, tab, ...extra });
  return `/requests/?${params.toString()}`;
}

export const answerHref = (questionId: string) => `/inbox/?q=${encodeURIComponent(questionId)}`;

const STATUS: Record<string, { label: string; tone: StatusTone }> = {
  received: { label: "Received", tone: "waiting" },
  understanding: { label: "Understanding", tone: "running" },
  needs_clarification: { label: "Needs clarification", tone: "warn" },
  awaiting_answers: { label: "Awaiting answers", tone: "waiting" },
  ready_to_explore: { label: "Ready to explore", tone: "ok" },
  exploring: { label: "Exploring", tone: "running" },
  impact_mapped: { label: "Impact mapped", tone: "ok" },
  risk_assessed: { label: "Risk assessed", tone: "ok" },
  in_business_review: { label: "In business review", tone: "waiting" },
  awaiting_approvals: { label: "Awaiting approvals", tone: "waiting" },
  approved_for_dev: { label: "Approved for development", tone: "ok" },
  in_development: { label: "In development", tone: "running" },
  verifying: { label: "Verifying", tone: "running" },
  verified: { label: "Verified", tone: "ok" },
  released: { label: "Released", tone: "ok" },
  learned: { label: "Learned", tone: "ok" },
  on_hold: { label: "On hold", tone: "idle" },
  rejected: { label: "Rejected", tone: "bad" },
  withdrawn: { label: "Withdrawn", tone: "idle" },
  superseded: { label: "Superseded", tone: "idle" },
  reopened: { label: "Reopened", tone: "warn" },
};

export function statusOf(status: string): { label: string; tone: StatusTone } {
  return STATUS[status] ?? { label: status.replaceAll("_", " "), tone: "idle" };
}

const FACTORS: Record<string, string> = {
  money: "Money at stake",
  people: "People affected",
  systems: "Systems touched",
  criticality: "Criticality",
  reversibility: "Reversibility",
  complexity: "Complexity",
  open_answers: "Open or assumed answers",
  test_gap: "Test gap",
  defect_history: "Defect history",
  coordination: "Coordination",
};

export const factorLabel = (factor: string) => FACTORS[factor] ?? factor.replaceAll("_", " ");

/** "Money at stake and people affected": a list of factors in a sentence. */
export function factorList(factors: string[]): string {
  const words = factors.map((f, i) => (i === 0 ? factorLabel(f) : factorLabel(f).toLowerCase()));
  if (words.length <= 1) return words.join("");
  return `${words.slice(0, -1).join(", ")} and ${words.at(-1) ?? ""}`;
}

export const firstName = (name: string) => name.split(" ")[0] ?? name;

/** "Lena Brandt", "Lena Brandt and Aisha Karim", "Lena Brandt and 2 others". */
export function names(people: { display_name: string }[]): string {
  const [first, second, ...rest] = people.map((p) => p.display_name);
  if (!first) return "nobody";
  if (!second) return first;
  if (rest.length === 0) return `${first} and ${second}`;
  return `${first} and ${String(rest.length + 1)} others`;
}

/** What an event says on the Timeline. */
export function eventText(event: TimelineEvent): string {
  const reason = event.reason ? `: ${event.reason}` : "";
  switch (event.type) {
    case "status_changed":
      return `${event.to_status ? statusOf(event.to_status).label : "Status changed"}${reason}`;
    case "run_failed":
      return `${event.actor.name} didn't finish${reason}`;
    case "reminded":
      return `Reminder sent${reason}`;
    case "reroute_suggested":
      return `Someone else suggested${reason}`;
    case "behaviour_approved":
      return `Behaviour approved by ${event.actor.name}${reason}`;
    case "finding":
      return `Finding${reason}`;
    case "run_cancelled":
      return `Cancelled by ${event.actor.name}`;
    case "edited":
      return `Request edited by ${event.actor.name}`;
    default:
      return routedText(event) ?? laterEventText(event);
  }
}

/** The text of the caller's answer: the option they chose, or their own words. */
export function answerText(question: Question): string | null {
  const answer = question.my_answer;
  if (!answer) return null;
  if (answer.other_text) return answer.other_text;
  return question.options.find((o) => o.id === answer.option_id)?.text ?? null;
}

/** An option's consequence, as the engine computed it on one example: "BD-101 pays 8% × $252,500
 * + $100 above quota = $20,300." */
export function consequenceLine(c: Working & { example_id: string }): string {
  return `${c.example_id} pays ${formulaOf(c)}.`;
}

export interface Grouped {
  signs: PersonOnCr[];
  also: PersonOnCr[];
  notInvolved: PersonOnCr[];
}

/** People: who signs, who else is involved, and who isn't (with why). */
export function groupPeople(people: PersonOnCr[]): Grouped {
  return {
    signs: people.filter((p) => p.signs),
    also: people.filter((p) => !p.signs && p.involved),
    notInvolved: people.filter((p) => !p.signs && !p.involved),
  };
}

const FLOORS: Record<string, string> = {
  employee_pay: "Employee pay",
  financial_reporting: "Financial reporting",
  sensitive_attribute: "A sensitive attribute",
  change_type: "The change type",
};

/** A risk floor in words: "Financial reporting"; an unknown floor with its underscores spaced. */
export function floorName(floor: string): string {
  const known = FLOORS[floor];
  if (known) return known;
  const words = floor.replaceAll("_", " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

export const RACI_LABEL: Record<PersonOnCr["raci"], string> = {
  responsible: "Responsible",
  accountable: "Accountable",
  consulted: "Consulted",
  by_policy: "By policy",
  not_involved: "Not involved",
};

/** Every reading A–D across the project's examples, with the example it ran on, in order. */
export function readingsOf(examples: Example[]): { reading: Reading; example: Example }[] {
  return examples
    .flatMap((example) => example.readings.map((reading) => ({ reading, example })))
    .sort((a, b) => a.reading.id.localeCompare(b.reading.id));
}

/** "Deal DL-4471 closed on 12 Jan 2027 at $300,000 and was amended to $225,000 on 3 Feb 2027." */
export function dealLine(example: Example): string {
  const { deal } = example.inputs;
  const closed = `Deal ${deal.id} closed on ${formatCalendarDate(deal.closed_on)} at ${formatEngineUsd(deal.amount_cents)}`;
  if (deal.amended_on && deal.amended_amount_cents != null) {
    return `${closed} and was amended to ${formatEngineUsd(deal.amended_amount_cents)} on ${formatCalendarDate(deal.amended_on)}.`;
  }
  return `${closed}.`;
}

const CREDIT_KIND: Record<string, string> = { applied: "applied", on_account: "on-account" };

/** "Its customer has a $50,000 on-account credit (CM-2207)." Empty when the deal has none. */
export function creditLine(example: Example): string {
  return example.inputs.deal.credits
    .map(
      (c) =>
        `Its customer has a ${formatEngineUsd(c.amount_cents)} ${CREDIT_KIND[c.kind] ?? c.kind} credit (${c.id}).`,
    )
    .join(" ");
}

/** What the engine's working needs: the rate and basis it used, its payout, and its steps. */
export interface Working {
  rate_bp: number;
  basis_cents: number;
  payout_cents: number;
  steps: Step[];
}

/** "8% × $252,500 + $100 above quota = $20,300", "8% × $252,500 − $200 cap above quota = $20,000",
 * or "8% × $225,000 = $18,000" when no threshold moved the figure. Every figure is a field the engine
 * sent: the threshold clause is its step's signed `effect_cents`, shown without its sign. */
export function formulaOf(w: Working): string {
  const head = `${formatPercent(w.rate_bp)} × ${formatEngineUsd(w.basis_cents)}`;
  const effect = w.steps.find((s) => s.name === "threshold")?.effect_cents;
  const clause = !effect
    ? ""
    : effect > 0
      ? ` + ${formatEngineUsd(effect)} above quota`
      : ` − ${formatEngineUsd(-effect)} cap above quota`;
  return `${head}${clause} = ${formatEngineUsd(w.payout_cents)}`;
}

/** What the engine read: the policy version, then each step's references. */
export function sourcesOf(payout: Payout): string[] {
  const refs = payout.steps.flatMap((step) =>
    step.name === "policy" ? [] : step.refs.map((ref) => `${step.name}: ${ref}`),
  );
  return [`policy ${payout.policy_version}`, ...refs];
}

const FLAGS: Record<Payout["flags"][number], string> = {
  amended_after_close: "amended after close",
  credits_exceed_amount: "credits exceed the amount",
  // S9 (ADR 0008 §3): the payout stands and the difference is flagged, never clawed back.
  credit_after_payout: "variance flagged",
};

/** "$4,000 variance flagged": what credits posted after the payout would have taken off. Null
 * without the flag. */
export function varianceLine(payout: Pick<Payout, "flags" | "variance_cents">): string | null {
  if (!payout.flags.includes("credit_after_payout")) return null;
  return `${formatEngineUsd(payout.variance_cents)} variance flagged`;
}

/** "$24,000 stays paid · $4,000 variance flagged", or null without the flag (the design's S9). */
export function paidLine(payout: Pick<Payout, "flags" | "variance_cents" | "payout_cents">) {
  const variance = varianceLine(payout);
  return variance && `${formatEngineUsd(payout.payout_cents)} stays paid · ${variance}`;
}

const CREDITS: Record<Rules["credits"], string> = {
  none: "",
  applied: ", less credits applied to the invoice",
  applied_and_tagged: ", less applied and tagged credits",
};

/** What a reading's rules commission on: "the amount at close", "the amended amount, less applied
 * and tagged credits". Words for the rules, no figures. */
export const basisWords = (rules: Rules) =>
  `${rules.amount === "amended" ? "the amended amount" : "the amount at close"}${CREDITS[rules.credits]}`;

export const EXPENSE_TITLE = "What it does to commission expense";

/** The anchor of one side of an expense line's working. */
export const workingId = (example: string, side: "today" | "behaviour") =>
  `expense-${example}-${side}`;

/** Finance's total line (ADR 0008 §2, conflict 3): "Across these 3 deals, Forecast is overstated by
 * $8,000." `deltaCents` is the engine's behaviour less Forecast; null when a deal has no figure. */
export function expenseLine(deals: number, deltaCents: number | null): string {
  const across = `Across ${deals === 1 ? "this deal" : `these ${String(deals)} deals`}`;
  if (deltaCents === null) return `${across}, there's no total: the engine couldn't run every one.`;
  if (deltaCents === 0) return `${across}, Forecast already books what the behaviour pays.`;
  const by = formatEngineUsd(Math.abs(deltaCents));
  return `${across}, Forecast is ${deltaCents < 0 ? "overstated" : "understated"} by ${by}.`;
}

/** "$6,000 more than today", "$4,000 less than today", "Same as today": the engine's difference. */
export function deltaLine(deltaCents: number): string {
  if (deltaCents === 0) return "Same as today";
  return deltaCents > 0
    ? `${formatEngineUsd(deltaCents)} more than today`
    : `${formatEngineUsd(-deltaCents)} less than today`;
}

/** Decisions answered in words set no engine rule, so there's no figure: "Not priced yet: D2 was
 * answered in words, and the engine has no rule for it". Null when everything is priced. */
export function unpricedLine(labels: string[]): string | null {
  if (labels.length === 0) return null;
  const one = labels.length === 1;
  const list = one ? labels[0] : `${labels.slice(0, -1).join(", ")} and ${labels.at(-1) ?? ""}`;
  return `Not priced yet: ${list ?? ""} ${one ? "was" : "were"} answered in words, and the engine has no rule for ${one ? "it" : "them"}`;
}

export const flagLabel = (flag: Payout["flags"][number]) => FLAGS[flag];

/** The behaviour's rules with the what-if threshold and multiplier the person is trying. */
export function withThresholds(rules: Rules, thresholdBp: number, multiplierBp: number): Rules {
  return { ...rules, threshold_bp: thresholdBp, multiplier_bp: multiplierBp };
}

/** A fresh Idempotency-Key per request typed: the same key on a retry makes one CR. */
export const newKey = () => crypto.randomUUID();

export const shortFingerprint = (fingerprint: string) => fingerprint.slice(0, 7);

// -- code: lines and paths, as shown (ADR 0007 §6). Never the source text. ---------------------------

/** Cited lines as runs: [58, 61, 62, 63, 64] is [[58, 58], [61, 64]]. Sorted, repeats dropped. */
function lineRuns(lines: number[]): [number, number][] {
  const runs: [number, number][] = [];
  for (const n of [...new Set(lines)].sort((a, b) => a - b)) {
    const last = runs.at(-1);
    if (last && n === last[1] + 1) last[1] = n;
    else runs.push([n, n]);
  }
  return runs;
}

/** "L42", or "L42–L44" for a span. */
export const lineSpan = (a: number, b: number) =>
  a === b ? `L${String(a)}` : `L${String(a)}–L${String(b)}`;

/** ["L58", "L61–L64"]: consecutive lines collapse into a range; separate runs stay separate. */
export const formatLines = (lines: number[]): string[] =>
  lineRuns(lines).map(([a, b]) => lineSpan(a, b));

/** The same lines for a screen reader: "line 58" or "lines 58, 61 to 64". */
export function spokenLines(lines: number[]): string {
  const runs = lineRuns(lines);
  const words = runs.map(([a, b]) => (a === b ? String(a) : `${String(a)} to ${String(b)}`));
  return `${runs.length === 1 && runs[0]?.[0] === runs[0]?.[1] ? "line" : "lines"} ${words.join(", ")}`;
}

/** "Kestrel's", or "Kestrel Components'" for a name ending in s. */
export const possessive = (name: string) => (name.endsWith("s") ? `${name}'` : `${name}'s`);

/** A path as its directory (which truncates first) and its file name. */
export function splitPath(path: string): { dir: string; base: string } {
  const cut = path.lastIndexOf("/") + 1;
  return { dir: path.slice(0, cut), base: path.slice(cut) };
}

/** The author-membership question (ADR 0007 §5): its options are people, and it takes no Other. */
export const isAuthorQuestion = (key: string) => key.startsWith("code.author_membership.");
export const MEMBER_PREFIX = "member:";

/** "13th": an English ordinal, for a function's rank. */
export function ordinal(n: number): string {
  const suffix = { one: "st", two: "nd", few: "rd", other: "th" } as Record<string, string>;
  return `${String(n)}${suffix[new Intl.PluralRules("en", { type: "ordinal" }).select(n)] ?? "th"}`;
}

/** What Send answer sends: the chosen option, or Other's words; null until that's a real answer. */
export function answerBody(
  question: Question,
  choice: string | null,
  other: { id: string; text: string },
): { option_id: string } | { other_text: string } | null {
  if (choice === other.id) return other.text.trim() ? { other_text: other.text.trim() } : null;
  return question.options.some((o) => o.id === choice) && choice ? { option_id: choice } : null;
}

/** A `·` bound to the words on both sides by no-break spaces, so it never starts or ends a line
 * (DESIGN.md, principle 7). */
export const DOT = "\u00a0·\u00a0";
