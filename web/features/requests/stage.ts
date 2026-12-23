// The CR stage as pure helpers (the cr-stage-cta design): how its button looks on the tab
// on screen (one primary per view), where it goes, the meta line with its time, the words each step
// and row say, and the anchors the button jumps to. The stage itself is the API's (`CrOut.stage`);
// nothing here decides who gets which step.
import { contractHref } from "@/features/contract/helpers";
import { crHref, DOT, TABS, type TabId } from "./helpers";
import type { CrStage, StageAction, StageStep } from "./stage-schemas";

export const STEP_NAME: Record<StageStep, string> = {
  understand: "Understand",
  simulate: "Simulate",
  approve: "Approve",
  contract: "Contract",
};

/** The anchors the stage's button jumps to (`&at=`): each card heading takes focus (tabIndex -1). */
export const APPROVE_ID = "approve-behaviour";
export const NOLOGIC_ID = "no-logic";
export const questionAnchor = (id: string) => `question-${id}`;
/** A follow-up notice's heading on For you (`&at=notice-<id>`, from the bell). */
export const noticeAnchor = (id: number) => `notice-${String(id)}`;

/** The element id for an `at` on the CR page; null for one it doesn't hold. */
export function anchorOf(at: string): string | null {
  if (at === "approve") return APPROVE_ID;
  if (at === "nologic") return NOLOGIC_ID;
  if (at.startsWith("question:")) return questionAnchor(at.slice("question:".length));
  if (/^notice-\d+$/.test(at)) return at;
  return null;
}

export type Look = "primary" | "secondary" | "ghost";

/** The tab the action commits on, when it's one of the CR's own (the Contract page isn't). */
const onTab = (action: StageAction): TabId | null =>
  action.tab && action.tab !== "contract" ? action.tab : null;

/** The button rule: off the tab that commits the step it's the primary, on it secondary with the same
 * label; a quiet look is a ghost (secondary once the stage is done), left out on the tab it opens. */
export function lookOf(action: StageAction, stage: CrStage, tab: TabId): Look | null {
  if (action.kind !== "open") {
    // A primary that names a tab (Run again on a simulation that didn't hold) is secondary there,
    // beside that tab's own primary, as an `open` step's is.
    if (action.primary && onTab(action) === tab) return "secondary";
    return action.primary ? "primary" : "secondary";
  }
  const here = onTab(action) === tab;
  if (action.primary) return here ? "secondary" : "primary";
  if (here) return null;
  return stage.state === "done" ? "secondary" : "ghost";
}

/** An anchor that commits the step: the approve card, a question, the contract's Sign. */
const commits = (at: string | null) =>
  at === "approve" || at === "sign" || (at?.startsWith("question:") ?? false);

/** The button's words on the tab on screen. A primary that only opens where the
 * step is committed ("Approve the behaviour", "Answer 2 questions", "Sign contract v2") promises an
 * action the press doesn't take, so it names where it goes instead: "Review in Simulate", "Review in
 * For you", "Review contract v2". On the tab that holds the commit, beside that tab's own control,
 * it says it jumps there ("Go to approval", "Go to the question"). Any other action keeps the API's
 * words. */
export function labelOf(action: StageAction, tab: TabId): string {
  if (action.kind !== "open" || !action.primary || !commits(action.at)) return action.label;
  if (action.tab === "contract") {
    const v = action.contract_version;
    return v === null ? "Review the contract" : `Review contract v${String(v)}`;
  }
  const target = onTab(action);
  if (target !== tab) return `Review in ${TABS.find((t) => t.id === target)?.label ?? "For you"}`;
  return action.at === "approve" ? "Go to approval" : "Go to the question";
}

/** Where an "open" action goes: the Contract page at its version, another CR, or a tab here. */
export function hrefOf(crId: string, action: StageAction): string {
  const at = action.at;
  if (at?.startsWith("cr:")) return crHref(at.slice("cr:".length));
  if (action.tab === "contract") {
    const extra: Record<string, string> = {};
    if (action.contract_version !== null) extra.v = String(action.contract_version);
    if (at) extra.at = at;
    return contractHref(crId, "overview", extra);
  }
  return crHref(crId, action.tab ?? "foryou", at ? { at } : {});
}

/** The meta line's parts in order, around its time: `<detail> · <since_lead> <since>`, or
 * `<since> · <detail>` with no lead. The API never puts a time in `detail`. While running, the timer
 * beside the line is the time. */
export function metaOf(stage: CrStage): {
  before: string | null;
  after: string | null;
  time: boolean;
} {
  const { detail, since, since_lead: lead } = stage;
  if (!since || stage.state === "running") return { before: detail, after: null, time: false };
  if (lead)
    return { before: detail ? `${detail} · ${lead} ` : `${lead} `, after: null, time: true };
  return { before: null, after: detail ? ` · ${detail}` : null, time: true };
}

const NOW: Record<CrStage["state"], string> = {
  action: "now, your turn",
  waiting: "now, waiting",
  running: "now, running",
  failed: "now, didn't finish",
  stopped: "stopped here",
  done: "done",
};

/** A step's state in words, for screen readers. */
export function stepWords(step: CrStage["steps"][number], stage: CrStage): string {
  if (step.state === "done") return "done";
  if (step.state === "ahead") return "not yet";
  if (stage.mark === "unheld") return "now, didn't hold";
  return NOW[stage.state];
}

export const currentIndex = (stage: CrStage) =>
  Math.max(
    0,
    stage.steps.findIndex((s) => s.state === "current"),
  );

/** The next step is the caller's: a primary that isn't Stop. */
export const needsYou = (stage: CrStage) =>
  Boolean(stage.action?.primary && stage.action.kind !== "stop");

/** A Requests row's words: the button's label when the step is yours, else the stage's line. */
export function rowWords(stage: CrStage, archived: boolean): string {
  const words =
    stage.action && needsYou(stage) && stage.state === "action" ? stage.action.label : stage.label;
  // No-break spaces: "· at Approve" never starts a line, and the · never ends one (principle 7).
  return archived ? `${words}${DOT}at\u00a0${STEP_NAME[stage.step]}` : words;
}

/** What the header's polite region says once, when the stage moves. */
export function announceOf(stage: CrStage): string {
  return stage.state === "action" && stage.action ? `Now: ${stage.action.label}` : stage.label;
}

/** While the caller's own Approve is in flight: PACTIQ builds the next version. Never from the API. */
export function buildingStage(version: number | null): CrStage {
  const steps = (["understand", "simulate", "approve", "contract"] as const).map((key) => ({
    key,
    state: key === "contract" ? ("current" as const) : ("done" as const),
  }));
  return {
    step: "contract",
    state: "running",
    label: `PACTIQ is building contract v${String((version ?? 0) + 1)}`,
    mark: "running",
    detail: "From your approval",
    since: null,
    since_lead: null,
    agent: "PACTIQ",
    action: null,
    secondary: null,
    steps,
  };
}
