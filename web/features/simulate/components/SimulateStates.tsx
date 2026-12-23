"use client";

// The tab once the simulation is read: the drafting card while PROTOLAB runs, the failed run's
// banner, no logic found, then the results (the current ok run, or the last ok one, chipped Stale
// after a failure), and the approve slot, last. Holds the tab's live region, Try your own's open
// form and where focus goes after Re-run, Keep or Remove (or a run the stage started, while focus
// was nowhere or in the stage): to the drafting card at once, then, when
// the run ends, to the run summary's heading (or the failed run's banner, or the didn't-hold card),
// announced. A simulation that didn't hold (the API's `held`) shows its card alone: no results and no
// approve slot. With no results and no run going (failed, no logic or didn't hold, and the approve
// card) it keeps the header's 52rem measure.
import { useState, type ReactNode } from "react";
import { useCanEdit } from "@/lib/auth/can";
import { MEASURE } from "@/ui/page";
import { STAGE_HEADING } from "@/features/requests/components/StageBar";
import type { Cr } from "@/features/requests/schemas";
import { SimulateContext, type ApproveSlot, type TryForm } from "../context";
import { headline, phaseOf } from "../helpers";
import { useRequeue, type SimulationRead } from "../hooks";
import type { CrSimulation } from "../schemas";
import { useAfterRun, useRunStart } from "../useAfterRun";
import { isEvaluating } from "../evaluating";
import { isTwoRun } from "../two-runs";
import { DraftingCard } from "./DraftingCard";
import { GenericSimulateSkeleton } from "./GenericSimulate.skeleton";
import { HELD_ID, HeldCard } from "./HeldCard";
import { NoLogicCard } from "./NoLogicCard";
import { FAILED_ID, RunFailedBanner } from "./RunFailedBanner";
import { SUMMARY_ID } from "./RunSummaryCard";
import { SimulateResults } from "./SimulateResults";

/** What a finished run says, politely, after an action. Results that didn't hold never stay. */
function finishedWords(failed: boolean, sim: CrSimulation | null, unheld: boolean): string {
  if (failed && !unheld && sim)
    return "PROTOLAB's run didn't finish. The last results that finished stay, marked stale.";
  if (failed) return "PROTOLAB's run didn't finish.";
  if (unheld) return "PROTOLAB finished, but the simulation didn't hold.";
  return sim ? `PROTOLAB finished: ${headline(sim)}.` : "PROTOLAB finished.";
}

/** Focus is nowhere (a confirm that started the run unmounted) or in the stage bar: a run starting
 * then takes it to the drafting card. Focus the person put elsewhere stays. */
function focusUnowned(): boolean {
  const el = document.activeElement;
  if (!el || el === document.body) return true;
  return el.closest(`[aria-labelledby="${STAGE_HEADING}"]`) !== null;
}

/** The evaluator's finish swaps the view in place (§12.15): it's announced, whoever started the run,
 * so a screen-reader user hears the provisional results became final; a row focus was in may leave,
 * so focus nobody owns goes to the run summary. */
function useFinishFocus(evaluating: boolean, say: (words: string) => void, words: string) {
  useRunStart(!evaluating, () => {
    say(words);
    if (focusUnowned()) document.getElementById(SUMMARY_ID)?.focus();
  });
}

/** Where focus goes when a run this page started ends. */
function landing(failed: boolean, sim: CrSimulation | null): string {
  if (failed) return FAILED_ID;
  return sim?.held?.held === false ? HELD_ID : SUMMARY_ID;
}

/** The tab's width: the results' 80rem, or the header's 52rem measure with nothing wide to show. */
const frameOf = (p: { shown: CrSimulation | null; running: boolean; unheld: boolean }) =>
  (p.shown || p.running) && !p.unheld ? "contents" : `gap-card-gap grid ${MEASURE}`;

/** The results, or the didn't-hold card alone (nothing while PROTOLAB runs again: the drafting card
 * takes its place). A two-run row places the approve card in its own section. */
const resultsOf = (unheld: boolean, running: boolean, approve: ReactNode) => {
  if (!unheld) return <SimulateResults approve={approve} />;
  return running ? null : <HeldCard />;
};

/** The approve card, and whether a two-run row's results hold it in their Approve section, untitled.
 * None when the results didn't hold. */
function approveOf(
  approve: ApproveSlot | undefined,
  p: {
    sim: CrSimulation;
    shown: CrSimulation | null;
    unheld: boolean;
    failed: boolean;
    running: boolean;
  },
) {
  const sectioned = Boolean(p.shown && !p.unheld && isTwoRun(p.shown));
  // Never while the evaluator scores (§12.15): Approve isn't reachable.
  if (p.unheld || !approve || isEvaluating(p.sim)) return { sectioned, approveCard: null };
  const state = { sim: p.shown ?? p.sim, stale: p.failed, running: p.running, untitled: sectioned };
  return { sectioned, approveCard: approve(state) };
}

export function SimulateStates({
  id,
  cr,
  read,
  approve,
}: {
  id: string;
  cr: Cr;
  read: SimulationRead;
  approve: ApproveSlot | undefined;
}) {
  const edit = useCanEdit("ChangeRequest");
  const requeue = useRequeue(id);
  const [message, setMessage] = useState("");
  const [tryForm, setTryForm] = useState<TryForm | null>(null);
  const [focusDraft, setFocusDraft] = useState(false);
  const { sim, queued } = read;
  const { running, failed, shown, unheld } = phaseOf(read);
  const arm = useAfterRun(running, () => {
    setMessage(finishedWords(failed, shown, unheld));
    document.getElementById(landing(failed, shown))?.focus();
  });
  const focusNext = () => {
    setFocusDraft(true);
    arm();
  };
  useRunStart(running, () => {
    if (focusUnowned()) focusNext();
  });
  useFinishFocus(isEvaluating(sim), setMessage, finishedWords(failed, shown, unheld));
  const base = { id, cr, stale: failed, running, steer: sim.can_rerun, edit };
  const { sectioned, approveCard } = approveOf(approve, { sim, shown, unheld, failed, running });
  return (
    <div className={frameOf({ shown, running, unheld })}>
      <p role="status" className="sr-only">
        {message}
      </p>
      {running && (
        <DraftingCard
          sim={sim}
          queued={queued}
          onRetry={() => void requeue()}
          focus={focusDraft}
          onFocused={() => {
            setFocusDraft(false);
          }}
        />
      )}
      {failed && (
        <RunFailedBanner sim={sim} steer={sim.can_rerun} stale={Boolean(shown) && !unheld} />
      )}
      {sim.state === "no_logic" && !queued && (
        <NoLogicCard id={id} sim={sim} steer={sim.can_rerun} onAccepted={focusNext} />
      )}
      {shown ? (
        <SimulateContext
          value={{
            ...base,
            sim: shown,
            say: setMessage,
            tryForm,
            openTry: (copy) => {
              setTryForm((now) => ({ key: (now?.key ?? 0) + 1, copy }));
            },
            closeTry: () => {
              setTryForm(null);
            },
            focusDrafting: focusNext,
          }}
        >
          {resultsOf(unheld, running, sectioned ? approveCard : null)}
        </SimulateContext>
      ) : (
        running && <GenericSimulateSkeleton results />
      )}
      {!sectioned && approveCard}
    </div>
  );
}
