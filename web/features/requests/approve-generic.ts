// The generic approve card's pure logic (ADR 0012 §8.2, §8.7; the generic-simulate design):
// why Approve waits, the scenarios left out because the runs disagree, the outcome once approved, and
// the API's refusals in plain words. Counts are counted from the API's rows; no figure is computed.
import { ApiError, messageOf } from "@/lib/api/client";
import type { Contract } from "@/features/contract/schemas";
import { ownSim } from "@/features/simulate/inherited";
import type { CrSimulation } from "@/features/simulate/schemas";
import { shortFingerprint } from "./helpers";
import { andList } from "./question-words";
import type { Cr } from "./schemas";

/** Where approval is taken (core/cr/approval.py `APPROVABLE`, minus the closed statuses, where the
 * card shows the approval instead). */
const APPROVABLE = new Set(["in_business_review", "awaiting_approvals"]);

/** Why Approve waits, in plain words; null when it's ready: an ok simulation, current, finished, with
 * nothing LOGIQ asked still open, on a request in business review or sign-off. */
function waitReason(
  cr: Cr,
  sim: CrSimulation,
  { stale, running }: { stale: boolean; running: boolean },
): string | null {
  if (cr.archived) return "Archived: no one approves while it's archived.";
  if (running || sim.state === "running")
    return "PROTOLAB is still simulating. Approve waits for it to finish.";
  if (stale)
    return "This simulation is out of date: PROTOLAB's last run didn't finish. Approve waits for one that does.";
  // ADR 0015 §3: a contract closed since this snapshot; its cases run only after Run again.
  if (cr.stale_baselines.length > 0) return "Approve waits for Run again";
  // Two runs: an open close call's question waits too.
  const calls = sim.picks.flatMap((p) =>
    p.verdict === "close_call" && p.question?.state === "open" ? [p.question.label] : [],
  );
  const waits = [...new Set([...sim.asked, ...calls])];
  if (waits.length > 0) return `Approve waits for ${andList(waits)}.`;
  // The user, 24 Nov: no contract until every rule the requester stated is approved.
  if (cr.unapproved.length > 0) {
    const names = [...new Set(cr.unapproved.map((u) => u.department?.name ?? "its department"))];
    const rules = andList(cr.unapproved.map((u) => u.label));
    return `Approve waits for ${andList(names)} to approve ${rules}.`;
  }
  if (sim.state !== "ok") return "This simulation is out of date. Approve waits for a fresh run.";
  if (!APPROVABLE.has(cr.status)) return "Approve waits until the request is in business review.";
  if (!cr.fingerprint) return "Approve waits for LOGIQ to finish reading the request.";
  return null;
}

/** The approve card's footer: why Approve waits (null when ready), and the line beside it. */
export function footerWords(
  cr: Cr,
  sim: CrSimulation,
  { owner, stale, running }: { owner: boolean; stale: boolean; running: boolean },
): { why: string | null; line: string } {
  const why = waitReason(cr, sim, { stale, running });
  if (why) return { why, line: why };
  const builds =
    cr.contract_version === null
      ? "builds the contract for its signers"
      : "builds a new contract version, and its signers sign again";
  const line = owner
    ? `Approving pins it to ${sim.id} and fingerprint ${shortFingerprint(cr.fingerprint ?? "")}. PACTIQ then ${builds}.`
    : `Once they approve, PACTIQ ${builds}.`;
  return { why: null, line };
}

/** The request's own scenarios with any cell the runs disagree on: shown, never part of what's
 * approved (a signed contract's are in their own note). */
export function leftOut(sim: CrSimulation): CrSimulation["scenarios"] {
  const own = ownSim(sim);
  // Two runs: only a close call left out after the round; an open one is asked, and Approve waits.
  const out = new Set(sim.picks.filter((p) => p.left_out).map((p) => p.system));
  const split = new Set(
    own.cells
      .filter((c) =>
        c.two ? c.two === "close_call" && out.has(c.system) : c.agreement === "disagree",
      )
      .map((c) => c.scenario),
  );
  return own.scenarios.filter((s) => split.has(s.id));
}

/** The stale snapshot's first line (ADR 0015 §3): "CR-1042 was approved since you simulated." and
 * what happens next; null when nothing closed since. */
export function staleLine(cr: Cr, owner: boolean): { lead: string; next: string } | null {
  const crs = [...new Set(cr.stale_baselines.map((b) => b.cr))];
  if (crs.length === 0) return null;
  const one = crs.length === 1;
  const since = owner ? "you simulated" : "this request was simulated";
  return {
    lead: `${andList(crs)} ${one ? "was" : "were"} approved since ${since}.`,
    next: owner
      ? `Run again, at the top, to include ${one ? "its" : "their"} cases. Approve waits until then.`
      : `${cr.owner.display_name} runs PROTOLAB again to include ${one ? "its" : "their"} cases, and Approve waits until then.`,
  };
}

/** The stage offers PROTOLAB's re-run, as its action (a stale snapshot, ADR 0015 §3) or beside Approve
 * the behaviour: its own action kind, never LOGIQ's `run_again` (Run again as written). */
export const rerunsSimulation = (cr: Cr) =>
  cr.stage.action?.kind === "rerun_simulation" || cr.stage.secondary?.kind === "rerun_simulation";

/** "Run PROTOLAB again?" on a stale snapshot: what it does, naming each CR that closed since. */
export const staleRerunWords = (cr: Cr) =>
  `It calls the models again and adds the scenarios ${andList([...new Set(cr.stale_baselines.map((b) => b.cr))])} signed. These results stay until it finishes.`;

/** Approve's 409 for a stale snapshot: the problem `type` "stale_snapshot" (core/api/problems.py's
 * convention, as `reconnect_needed`), shown as the server says. */
export const isStaleRefusal = (error: unknown): error is ApiError =>
  error instanceof ApiError && error.status === 409 && error.type === "stale_snapshot";

/** The CR's approval names this simulation, at the CR's current fingerprint. */
const approvedHere = (cr: Cr, sim: CrSimulation) =>
  cr.behaviour_approval?.simulation_id === sim.id &&
  cr.behaviour_approval.fingerprint === cr.fingerprint;

/** What the card shows for an approval: "approved" (the contract PACTIQ built, or is building just
 * after this page's Approve: `justApproved`), "again" when approved but no contract is live
 * (core/cr/stage_rows.py row 14a: the version was superseded with the fingerprint unchanged, a signer
 * joined, so only a second Approve builds the next one), or null before any approval. */
export function approvalView(
  cr: Cr,
  sim: CrSimulation,
  justApproved: boolean,
): "approved" | "again" | null {
  if (justApproved) return "approved";
  if (!approvedHere(cr, sim)) return null;
  return cr.contract_version === null ? "again" : "approved";
}

/** Why the card asks again, from the stage's detail (the superseded event's reason). */
export function againLine(cr: Cr, owner: boolean): string {
  const why = cr.stage.detail?.replace(/\.$/, "");
  const next = owner
    ? "Approve again to build the next version."
    : `${cr.owner.display_name} approves it again to build the next version.`;
  if (why) return `${why[0]?.toUpperCase() ?? ""}${why.slice(1)}. ${next}`;
  return owner ? `No contract was built from your approval. ${next}` : next;
}

/** What approving did, from the contract PACTIQ built: who signs it, if anyone (a contract with no
 * signer role closes at once; `close_signing` also closes one once every signer has signed). */
export function outcomeLine(cr: Cr, sim: CrSimulation, contract: Contract | undefined): string {
  const version = contract?.version ?? cr.contract_version;
  if (version === null) return "PACTIQ is building the contract from it.";
  const built = `PACTIQ built contract v${String(version)} from ${sim.id}.`;
  if (!contract) return built;
  if (contract.signers.length === 0) return `${built} No signatures needed at this risk level.`;
  if (contract.status === "signed") return `${built} Signed: every signer has signed it.`;
  return `${built} Its signers sign it next.`;
}

/** A decision label, as `DecisionTags` reads one ("D1", "D12b"). */
const LABEL = /^D\d+[a-z]?$/;
/** contract.py `_refusals`: "PROTOLAB asked {question label or param}: it needs an answer first". */
const ASKED = /PROTOLAB asked ([^:;]+): it needs an answer first/g;

/** What PROTOLAB asked, as labels; a guess with no question label is never named by its param. */
function askedWords(said: string): string | null {
  const asked = [...said.matchAll(ASKED)].map((m) => m[1]?.trim() ?? "");
  if (asked.length === 0) return null;
  const labels = asked.filter((a) => LABEL.test(a));
  const unnamed = asked.length - labels.length;
  const words = [...labels];
  if (unnamed === 1) words.push("a value nobody decided");
  if (unnamed > 1) words.push(`${String(unnamed)} values nobody decided`);
  return `PROTOLAB asked about ${andList(words)}, and it needs an answer first. Answer it on For you, then approve.`;
}

const CHANGED =
  "The simulation changed since you opened it. What's shown now is the current one: review it, then approve.";

/** The API's refusal (403, 404, 409) in plain words, ending with what to do. The strings are
 * core/cr/approval.py's (`_pinned`, `_checked`, `approve`) and core/cr/contract.py's (`_refusals`). */
export function refusalWords(error: unknown): string {
  if (!(error instanceof ApiError)) return messageOf(error);
  if (error.status === 403) return "Only the requirement owner approves the behaviour.";
  const said = error.message;
  if (error.status === 404) return "Not every blocking decision is in yet. Answer them first.";
  if (error.status !== 409) return said;
  if (said === "PROTOLAB is still simulating")
    return "PROTOLAB is still simulating. Approve once its run finishes.";
  if (said === "The behaviour changed: review it again") return CHANGED;
  if (said.includes("simulation at its fingerprint")) return CHANGED;
  const asked = askedWords(said);
  if (asked) return asked;
  if (said.endsWith("approve it in business review"))
    return "This request isn't in business review any more, so its behaviour can't be approved now.";
  return `${said.replace(/\.$/, "")}. It wasn't approved.`;
}
