"use client";

// Queries and actions for the Contract page: the contract, the simulation it pins (once the contract
// names it), and Run checks. Signing is in useSign.ts.
import { useEffect, useState } from "react";
import { useRerun } from "@/features/simulate/hooks";
import { useMutation, useQuery, useQueryClient } from "@/lib/query";
import { fetchContract, fetchPinnedSimulation, runConformance } from "./api";
import type { Contract } from "./schemas";

export const contractKey = (id: string) => ["contract", id] as const;

const POLL_MS = 3_000;
/** How long Run checks reads a re-derivation again before saying it's taking a while. */
export const REDERIVE_MS = 300_000;

export const useContract = (id: string) =>
  useQuery({ queryKey: contractKey(id), queryFn: () => fetchContract(id) });

/** The simulation the contract pins, once the contract names it. */
export const usePinnedSimulation = (id: string, simulationId: string | undefined) =>
  useQuery({
    queryKey: ["contract-simulation", id, simulationId],
    queryFn: () => fetchPinnedSimulation(id, simulationId ?? ""),
    enabled: Boolean(simulationId),
  });

const rederivingOf = (c: Contract | undefined) => c?.conformance?.rederiving ?? [];

/** Run checks (ADR 0012 §6, step 5): 200 or 202, both the contract, which goes in its query. While
 * `conformance.rederiving` lists a system (a 202, or someone else's run), the contract is read again
 * every 3 s until it's empty; past 5 minutes `stalled` stops reading, and `again` waits another 5. */
export function useRunChecks(id: string) {
  const client = useQueryClient();
  // Each run or Try again is a new round; the round the timer ran out on is the stalled one.
  const [round, setRound] = useState(0);
  const [outOfTime, setOutOfTime] = useState<number | null>(null);
  const stalled = outOfTime === round;
  const contract = useQuery({
    queryKey: contractKey(id),
    queryFn: () => fetchContract(id),
    refetchInterval: (q) => (!stalled && rederivingOf(q.state.data).length ? POLL_MS : false),
  });
  const waiting = rederivingOf(contract.data);
  const key = waiting.map((r) => `${r.system}@${r.commit}`).join(" ");
  useEffect(() => {
    if (!key) return;
    const timer = setTimeout(() => {
      setOutOfTime(round);
    }, REDERIVE_MS);
    return () => {
      clearTimeout(timer);
    };
  }, [key, round]);
  const run = useMutation({
    mutationFn: () => runConformance(id),
    onSuccess: (next) => {
      client.setQueryData(contractKey(id), next);
      setRound((r) => r + 1);
    },
  });
  return {
    run,
    waiting,
    stalled: stalled && waiting.length > 0,
    again: () => {
      setRound((r) => r + 1);
      void contract.refetch();
    },
  };
}

/** Run again from the sign-off hold (ADR 0015 §3): PROTOLAB's re-run, then the contract read again
 * (the version is superseded); `onStarted` announces it from a region that outlives the card. */
export function useHoldRerun(id: string, onStarted: () => void) {
  const client = useQueryClient();
  const rerun = useRerun(id);
  const start = () => {
    rerun.mutateAsync().then(
      () => {
        onStarted();
        return client.invalidateQueries({ queryKey: contractKey(id) });
      },
      () => undefined,
    );
  };
  return { rerun, start };
}
