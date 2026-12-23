// The CR stage for the mock worlds (test/cr-api.ts, contract-api.ts, simulate-api.ts): `stageAt` builds
// one by hand (its four steps from the current one), `act` one of its buttons, and `stageOf` reads a
// world's CrOut the way core/cr/stage.py would, for the rows the tests drive (archived; LOGIQ stopped,
// running or failed; questions for you or for others; PROTOLAB running or failed; the owner's approval;
// sign-off; done). A world that needs any other row sets its stage outright.
import { PEOPLE, type S } from "./fixtures";

type Stage = S["CrStage"];
type Action = S["StageAction"];
const STEPS = ["understand", "simulate", "approve", "contract"] as const;
const NAME = {
  understand: "Understand",
  simulate: "Simulate",
  approve: "Approve",
  contract: "Contract",
};

export const act = (label: string, over: Partial<Action> = {}): Action => ({
  label,
  kind: "open",
  tab: null,
  at: null,
  contract_version: null,
  primary: false,
  ...over,
});

/** Each state's usual mark; a stopped LOGIQ run passes `mark: "stopped_run"`, a rejected one
 * `"rejected"`. */
const MARK: Record<Stage["state"], Stage["mark"]> = {
  action: "turn",
  running: "running",
  waiting: "waiting",
  failed: "failed",
  done: "done",
  stopped: "closed",
};

export function stageAt(
  o: Pick<Stage, "step" | "state" | "label"> & Partial<Omit<Stage, "steps">>,
): Stage {
  const at = STEPS.indexOf(o.step);
  return {
    mark: MARK[o.state],
    detail: null,
    since: null,
    since_lead: null,
    agent: null,
    action: null,
    secondary: null,
    waiting_on: [],
    ...o,
    steps: STEPS.map((key, i) => ({
      key,
      state: i < at ? "done" : i === at ? "current" : "ahead",
    })),
  };
}

/** What the mock world knows beyond its CrOut. */
export interface StageHints {
  /** The signed-in person's id. */
  me: string;
  /** The caller's first open question, for Answer's anchor. */
  question?: string;
  /** PROTOLAB: running, or its run didn't finish. */
  simulation?: "running" | "failed" | null;
  /** The caller signs the contract in sign-off. */
  signs?: boolean;
  /** PROTOLAB's Re-run beside Approve (core/cr/stage_rows.py `_rerun`: in business review). */
  rerun?: boolean;
  /** The simulation didn't hold (core/cr/stage_contract.py `unheld`): Run again, primary off
   * Simulate. */
  unheld?: boolean;
  /** Archive stopped LOGIQ's run, and the request is back: Run again as written comes first. */
  byArchive?: boolean;
}

type Out = Omit<S["CrOut"], "stage">;

/** A CR world's hints: who's signed in, a re-read, a run Archive stopped, then the world's own. */
export function hintsOf(
  w: {
    user: string;
    stoppedByArchive?: boolean;
    stageHints?: Partial<Omit<StageHints, "me">>;
  },
  question: string | undefined,
): StageHints {
  return {
    me: PEOPLE.find((p) => p.login === w.user)?.id ?? "",
    byArchive: Boolean(w.stoppedByArchive),
    question,
    ...w.stageHints,
  };
}

/** Row 5 after Unarchive: LOGIQ stopped when its owner archived it, Run again as written first. */
function byArchive(cr: Out, h: StageHints, at: string): Stage {
  const owner = cr.owner.id === h.me;
  return stageAt({
    step: "understand",
    state: "stopped",
    label: `LOGIQ stopped when ${owner ? "you" : cr.owner.display_name} archived this`,
    mark: "stopped_run",
    detail: "Run it again to carry on",
    since_lead: "unarchived",
    since: at,
    action: owner ? act("Run again as written", { kind: "run_again", primary: true }) : null,
    secondary: owner && cr.run.can_edit ? act("Edit request", { kind: "edit" }) : null,
  });
}

function cancelled(cr: Out, h: StageHints): Stage | null {
  const r = cr.run;
  if (r.state !== "cancelled" || !r.cancelled) return null;
  if (h.byArchive) return byArchive(cr, h, r.cancelled.at);
  const owner = cr.owner.id === h.me;
  const edit = r.can_edit ? act("Edit request", { kind: "edit", primary: true }) : null;
  const again = r.can_run_again
    ? act("Run again as written", { kind: "run_again", primary: !edit })
    : null;
  return stageAt({
    step: "understand",
    state: "stopped",
    mark: "stopped_run",
    label: `On hold: ${r.cancelled.by.id === h.me ? "you" : r.cancelled.by.display_name} stopped LOGIQ`,
    detail: owner ? "nothing more is spent" : `It runs again when ${cr.owner.display_name} runs it`,
    since: r.cancelled.at,
    action: edit ?? again,
    secondary: edit ? again : null,
  });
}

function running(cr: Out, h: StageHints): Stage | null {
  const r = cr.run;
  if (r.state !== "running") return null;
  const whose = cr.owner.id === h.me ? "your" : `${cr.owner.display_name}'s`;
  return stageAt({
    step: "understand",
    state: "running",
    label: r.rereading
      ? `LOGIQ is reading ${whose} reply`
      : `LOGIQ is reading ${r.stage === "explore" ? "the code" : "the request"}`,
    since: r.started_at,
    agent: "LOGIQ",
    action: r.can_cancel ? act("Stop LOGIQ", { kind: "stop" }) : null,
  });
}

function failed(cr: Out, h: StageHints): Stage | null {
  const r = cr.run;
  const owner = cr.owner.id === h.me;
  if (r.state !== "failed") return null;
  return stageAt({
    step: "understand",
    state: "failed",
    label: `LOGIQ didn't finish reading ${r.stage === "explore" ? "the code" : "the request"}`,
    detail: owner ? "The model didn't answer in time · nothing is lost" : "The model didn't answer",
    action: owner ? act("Try again", { kind: "retry", primary: true }) : null,
    secondary: owner && r.can_edit ? act("Edit request", { kind: "edit" }) : null,
  });
}

function questions(cr: Out, h: StageHints): Stage | null {
  const n = cr.counts.needs_you;
  if (n > 0)
    return stageAt({
      step: "understand",
      state: "action",
      label: cr.owner.id === h.me ? `LOGIQ has ${String(n)} questions for you` : "LOGIQ asks you",
      since_lead: "asked",
      since: cr.status_at,
      agent: "LOGIQ",
      action: act(`Answer ${String(n)} ${n === 1 ? "question" : "questions"}`, {
        tab: "foryou",
        at: h.question ? `question:${h.question}` : null,
        primary: true,
      }),
    });
  if (cr.status !== "awaiting_answers" && cr.status !== "needs_clarification") return null;
  return stageAt({
    step: "understand",
    state: "waiting",
    label: "Waiting on answers from Compensation",
    detail: `${String(cr.counts.answered)} of ${String(cr.counts.questions)} answered`,
  });
}

function unheld(cr: Out, h: StageHints): Stage {
  const owner = cr.owner.id === h.me;
  if (!owner)
    return stageAt({
      step: "simulate",
      state: "waiting",
      label: `Waiting on ${cr.owner.display_name} to run the simulation again`,
      detail: "1 of 3 runs finished · SIM-0027",
      since_lead: "ended",
      since: cr.status_at,
      agent: "PROTOLAB",
    });
  return stageAt({
    step: "simulate",
    state: "action",
    label: "The simulation didn't hold",
    detail: "1 of 3 runs finished · SIM-0027",
    since_lead: "ended",
    since: cr.status_at,
    agent: "PROTOLAB",
    mark: "unheld",
    action: act("Run again", { kind: "rerun_simulation", tab: "simulate", primary: true }),
  });
}

function simulation(cr: Out, h: StageHints): Stage | null {
  if (h.unheld && h.simulation !== "running") return unheld(cr, h);
  if (h.simulation === "running")
    return stageAt({
      step: "simulate",
      state: "running",
      label: "PROTOLAB is simulating",
      detail: "3 runs in the sandbox",
      agent: "PROTOLAB",
    });
  if (h.simulation !== "failed") return null;
  const owner = cr.owner.id === h.me;
  return stageAt({
    step: "simulate",
    state: "failed",
    label: "PROTOLAB's run didn't finish",
    detail: owner ? "A model didn't answer in time" : `${cr.owner.display_name} can run it again`,
    since: cr.status_at,
    action: owner ? act("Try again", { kind: "retry", primary: true }) : null,
  });
}

function contract(cr: Out, h: StageHints): Stage | null {
  const v = cr.contract_version;
  const open = (primary: boolean) =>
    act(`Open contract v${String(v)}`, { tab: "contract", contract_version: v, primary });
  if (["approved_for_dev", "in_development", "verifying", "released"].includes(cr.status))
    return stageAt({
      step: "contract",
      state: "done",
      label: `Contract v${String(v ?? 1)} signed`,
      detail: "Approved for development",
      since: cr.status_at,
      action: v === null ? null : open(false),
    });
  if (cr.status !== "awaiting_approvals" || v === null) return null;
  if (h.signs)
    return stageAt({
      step: "contract",
      state: "action",
      label: `Contract v${String(v)} is ready for Finance to sign`,
      detail: "You sign for Finance · 0 of 2 signed",
      since_lead: "sent",
      since: cr.status_at,
      agent: "PACTIQ",
      action: act(`Sign contract v${String(v)}`, {
        tab: "contract",
        at: "sign",
        contract_version: v,
        primary: true,
      }),
    });
  return stageAt({
    step: "contract",
    state: "waiting",
    label: "Waiting on Finance and Engineering to sign",
    detail: `0 of 2 signed · contract v${String(v)}`,
    since_lead: "sent",
    since: cr.status_at,
    action: cr.owner.id === h.me ? open(false) : null,
  });
}

function approve(cr: Out, h: StageHints): Stage | null {
  if (cr.behaviour_approval || !cr.fingerprint) return null;
  if (!["ready_to_explore", "in_business_review"].includes(cr.status)) return null;
  if (cr.owner.id === h.me)
    return stageAt({
      step: "approve",
      state: "action",
      label: "PROTOLAB's results are ready for you to approve",
      detail: "Results agree on 3 of 4 scenarios",
      since_lead: "finished",
      since: cr.status_at,
      agent: "PROTOLAB",
      action: act("Approve the behaviour", { tab: "simulate", at: "approve", primary: true }),
      secondary: h.rerun ? act("Re-run", { kind: "rerun_simulation" }) : null,
    });
  return stageAt({
    step: "approve",
    state: "waiting",
    label: `Waiting on ${cr.owner.display_name} to approve the behaviour`,
    detail: "PROTOLAB finished",
    since: cr.status_at,
  });
}

function live(cr: Out, h: StageHints): Stage {
  for (const row of [cancelled, running, failed, questions, simulation, contract, approve]) {
    const found = row(cr, h);
    if (found) return found;
  }
  return stageAt({ step: "approve", state: "waiting", label: "At Approve", since: cr.status_at });
}

/** The world's stage, as the API would compute it for `h.me`. */
export function stageOf(cr: Out, h: StageHints): Stage {
  const stage = live(cr, h);
  if (!cr.archived) return stage;
  const owner = cr.owner.id === h.me;
  return stageAt({
    step: stage.step,
    state: "stopped",
    label: `Archived by ${owner ? "you" : cr.owner.display_name}`,
    detail: `Nothing runs or asks while it's archived · it was at ${NAME[stage.step]}`,
    since: cr.archived.at,
    action: owner ? act("Unarchive", { kind: "unarchive" }) : null,
  });
}
