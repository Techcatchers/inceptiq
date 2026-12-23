"use client";

// Keep this scenario's flow: while a contract is in sign-off it waits for the confirm in place
// (focus returns to the row's Keep on Esc or Cancel); otherwise it goes at once. Once the API accepts
// it the tried row goes (it's a scenario now), the keep is announced and the drafting card takes focus.
import { useRef, useState } from "react";
import { useSimulateView, type Tried } from "./context";
import { inSignOff } from "./try-record";
import { useKeepRecord } from "./hooks";

export function useKeepFlow(onKept: (t: Tried) => void) {
  const { id, cr, sim, say, focusDrafting } = useSimulateView();
  const [confirm, setConfirm] = useState<Tried | null>(null);
  const [keeping, setKeeping] = useState<string | null>(null);
  const returnTo = useRef<HTMLElement | null>(null);
  const keep = useKeepRecord(id);
  const go = (t: Tried) => {
    setConfirm(null);
    setKeeping(t.n);
    keep.mutate(
      { record: t.record, kind: t.kind, title: t.title, simulation_id: sim.id },
      {
        onSuccess: () => {
          onKept(t);
          say(`Kept ${t.n}. PROTOLAB runs again, about 30 seconds.`);
          focusDrafting();
        },
        onSettled: () => {
          setKeeping(null);
        },
      },
    );
  };
  return {
    confirm,
    keeping,
    returnTo,
    error: keep.error,
    /** Keep pressed on a row: confirm first while a contract is in sign-off. */
    start: (t: Tried) => {
      keep.reset();
      returnTo.current =
        document.activeElement instanceof HTMLElement ? document.activeElement : null;
      if (inSignOff(cr.status)) setConfirm(t);
      else go(t);
    },
    go,
    cancel: () => {
      setConfirm(null);
    },
  };
}
