"use client";

// The stage's action slot (DESIGN.md, The CR stage; it took over the header's action slot). Stop LOGIQ,
// Try again and PROTOLAB's Re-run (beside Approve, or a stale snapshot's Run again, ADR 0015 §3) confirm in place (Stop LOGIQ's pattern); Esc or the way out returns focus to them, and
// while LOGIQ stops the slot says "Stopping…". Otherwise the buttons (StageSlot). Whether each shows
// is the API's stage and flags, never an app role.
import { useState } from "react";
import { Button } from "@/ui/button";
import { CircleStop } from "@/ui/icons";
import { useRerun } from "@/features/simulate/hooks";
import { rerunsSimulation, staleRerunWords } from "../approve-generic";
import type { TabId } from "../helpers";
import { useRetry } from "../hooks";
import type { Cr } from "../schemas";
import type { RunControl } from "../useRunControl";
import { STAGE_ACTIONS_ID } from "./ArchiveConfirm";
import { StageConfirm } from "./StageConfirm";
import { StageSlot } from "./StageSlot";

/** Re-run beside Approve the behaviour: a fresh simulation, the current one kept until it ends. */
const RERUN_WORDS =
  "It calls the models again on the same request. These results stay until it finishes.";

const RETRY_WORDS = {
  understand: "It reads the request from the start.",
  simulate: "It calls the models again, about 2 minutes.",
} as const;

/** Try again: retry_cr for LOGIQ, a re-run for PROTOLAB (a stale snapshot's Run again too), with its
 * confirm's words; null words where the step has no Try again (approve, contract). */
function useTryAgain(cr: Cr) {
  const logiq = useRetry(cr.id);
  const protolab = useRerun(cr.id);
  const step = cr.stage.step;
  if (rerunsSimulation(cr)) {
    const stale = cr.stale_baselines.length > 0;
    return {
      mutation: protolab,
      agent: "PROTOLAB",
      words: stale ? staleRerunWords(cr) : RERUN_WORDS,
      cancel: stale ? "Keep these" : "Not now",
    };
  }
  const words = step === "understand" || step === "simulate" ? RETRY_WORDS[step] : null;
  const agent = step === "simulate" ? "PROTOLAB" : "LOGIQ";
  return { mutation: step === "simulate" ? protolab : logiq, agent, words, cancel: "Not now" };
}

type Props = { cr: Cr; ctl: RunControl; tab: TabId };

export function StageActions({ cr, ctl, tab }: Props) {
  const [retrying, setRetrying] = useState<"closed" | "open" | "returned">("closed");
  const { mutation: tryAgain, agent, words, cancel } = useTryAgain(cr);
  if (ctl.editing) return null;
  if (ctl.stopping)
    return (
      <div id={STAGE_ACTIONS_ID} className="flex justify-end max-sm:col-span-full">
        <Button variant="secondary" isDisabled className="max-sm:h-11 max-sm:w-full">
          <CircleStop aria-hidden="true" />
          Stopping…
        </Button>
      </div>
    );
  if (cr.stage.action?.kind === "stop" && cr.run.can_cancel && ctl.confirm === "open")
    return (
      <StageConfirm
        question={
          <>
            <strong className="font-semibold">Stop LOGIQ?</strong> Work so far is kept; nothing more
            is spent.
          </>
        }
        confirmLabel="Stop now"
        cancelLabel="Keep running"
        onConfirm={ctl.stopNow}
        onCancel={ctl.keepRunning}
      />
    );
  if (retrying === "open" && words)
    return (
      <StageConfirm
        question={
          <>
            <strong className="font-semibold">Run {agent} again?</strong> {words}
          </>
        }
        confirmLabel="Run again"
        cancelLabel={cancel}
        onConfirm={() => {
          setRetrying("closed");
          tryAgain.mutate();
        }}
        onCancel={() => {
          setRetrying("returned");
        }}
      />
    );
  return (
    <StageSlot
      cr={cr}
      ctl={ctl}
      tab={tab}
      retry={{
        open: () => {
          tryAgain.reset();
          setRetrying("open");
        },
        returned: retrying === "returned",
        pending: tryAgain.isPending,
        error: tryAgain.isError ? { agent, error: tryAgain.error } : null,
      }}
    />
  );
}
