"use client";

// The generic Simulate tab (ADR 0012 §9; the approved generic-simulate design),
// for a CR with no seeded examples. Order: the run summary (the focus card), how
// it works today and after, the flow, the scenarios, Try your own, then the approve slot, last.
// States: not started (404), drafting (with a timer), runs agree, disagreement with LOGIQ asked, no
// logic found, refused or timed-out runs, and a failed run, whose last ok results stay chipped Stale.
import { ApiError } from "@/lib/api/client";
import type { Cr } from "@/features/requests/schemas";
import { TabError } from "@/features/requests/components/TabError";
import { MEASURE } from "@/ui/page";
import type { ApproveSlot } from "../context";
import { useCrSimulation } from "../hooks";
import { GenericSimulateSkeleton } from "./GenericSimulate.skeleton";
import { NotStartedCard } from "./NotStartedCard";
import { SimulateStates } from "./SimulateStates";

export function GenericSimulate({
  id,
  cr,
  approve,
}: {
  id: string;
  cr: Cr | undefined;
  /** The approve card (features/requests'), rendered last with the simulation it approves. */
  approve?: ApproveSlot;
}) {
  const read = useCrSimulation(id);
  if (!cr || read.isPending) return <GenericSimulateSkeleton />;
  // A failed poll with a read on screen keeps it; the next poll or action reads again.
  if (read.data) return <SimulateStates id={id} cr={cr} read={read.data} approve={approve} />;
  // The empty and error states keep the header's 52rem measure; only results widen the tab.
  return (
    <div className={MEASURE}>
      {read.error instanceof ApiError && read.error.status === 404 ? (
        <NotStartedCard />
      ) : (
        <TabError what="The simulation" error={read.error} onRetry={() => void read.refetch()} />
      )}
    </div>
  );
}
