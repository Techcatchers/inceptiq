"use client";

// The generic Simulate tab's queries and actions. The simulation is read again every 2 s while
// PROTOLAB runs (polled, as the CR is; ADR 0004 §10). The last `ok` simulation rides along with each
// read, so a failed run keeps the last results on screen, marked stale. It's the one the API names
// (`last_ok_id`), read by ID when the page hasn't got it, so a reload after a failure still shows it.
//
// **The gap after a 202.** Re-run, Keep and Remove are accepted before the worker starts the new run
// (`core/cr/prototype/store.start` makes its row only then). Until it does, the API answers the old row
// (after Re-run) or 404 (after Keep or Remove: the fingerprint moved), possibly for minutes. So an
// accepted action marks the read `queued` from the simulation on screen: a 404 or that same ID reads as
// still queued, polled every 2 s, until a different simulation arrives. Past 3 minutes it's `stalled`,
// said calmly, with Try again.
import { ApiError } from "@/lib/api/client";
import { logClientError } from "@/lib/log";
import { useMutation, useQuery, useQueryClient } from "@/lib/query";
import { fetchSimulation, keepRecord, removeRecord, rerunSimulation, tryRecord } from "./api";
import type { KeepBody } from "./api";
import type { CrSimulation, SimRecord } from "./schemas";

const POLL_MS = 2_000;
/** How long a queued run waits before the page says it hasn't started. */
export const QUEUE_MS = 180_000;

/** Under the CR's tab prefix, so a status move reads it again with the other tabs. */
const simulationKey = (id: string) => ["cr-tab", id, "simulation"] as const;

export interface Queued {
  /** The simulation on screen when the action was accepted; null when there was none. */
  from: string | null;
  /** When it was accepted (or Try again was pressed), in ms. */
  since: number;
  stalled: boolean;
}

export interface SimulationRead {
  sim: CrSimulation;
  /** The newest `ok` simulation this page has seen: the current one, or the one before a failure. */
  lastOk: CrSimulation | null;
  /** An accepted Re-run, Keep or Remove whose run hasn't started yet. */
  queued: Queued | null;
}

const waited = (q: Queued): Queued => ({ ...q, stalled: Date.now() - q.since > QUEUE_MS });

/** The read, or the one on screen while queued and the API answers 404 (the run isn't made yet). */
async function fetchOrQueued(id: string, before: SimulationRead | undefined) {
  try {
    return await fetchSimulation(id);
  } catch (error) {
    if (before?.queued && error instanceof ApiError && error.status === 404) return null;
    throw error;
  }
}

/** The newest ok simulation at this one's fingerprint: itself when ok, else the one the API names
 * (`last_ok_id`, sent while running or failed), kept from the last read when it's the same, so an
 * earlier fingerprint's results (before a Keep) never show. A failed read is logged and leaves only
 * the failure on screen. */
async function lastOkOf(
  id: string,
  sim: CrSimulation,
  before: CrSimulation | null | undefined,
): Promise<CrSimulation | null> {
  if (sim.state === "ok") return sim;
  if (!sim.last_ok_id) return null;
  if (before?.id === sim.last_ok_id) return before;
  try {
    return await fetchSimulation(id, sim.last_ok_id);
  } catch (error) {
    logClientError(error, "simulate.last_ok");
    return null;
  }
}

/** One read, against what was on screen: a 404 or the same simulation while queued stays queued. */
async function readSimulation(
  id: string,
  before: SimulationRead | undefined,
): Promise<SimulationRead> {
  const sim = await fetchOrQueued(id, before);
  const queued = before?.queued ?? null;
  if (!sim && before && queued) return { ...before, queued: waited(queued) };
  if (!sim) throw new Error("unreachable: a 404 is queued only with a read on screen");
  const lastOk = await lastOkOf(id, sim, before?.lastOk);
  if (queued && sim.id === queued.from) return { sim, lastOk, queued: waited(queued) };
  return { sim, lastOk, queued: null };
}

/** The CR's newest simulation, the last ok one, and whether an accepted action waits for its run. */
export function useCrSimulation(id: string) {
  const client = useQueryClient();
  return useQuery({
    queryKey: simulationKey(id),
    queryFn: (): Promise<SimulationRead> =>
      readSimulation(id, client.getQueryData<SimulationRead>(simulationKey(id))),
    retry: false,
    refetchInterval: (query) => {
      const data = query.state.data;
      const waiting = data?.queued && !data.queued.stalled;
      return data?.sim.state === "running" || waiting ? POLL_MS : false;
    },
  });
}

/** Mark the read queued from what's on screen (or restart the wait), then read it and the CR again. */
function useQueue(id: string) {
  const client = useQueryClient();
  return () => {
    client.setQueryData<SimulationRead>(simulationKey(id), (now) =>
      now ? { ...now, queued: { from: now.sim.id, since: Date.now(), stalled: false } } : now,
    );
    return Promise.all([
      client.invalidateQueries({ queryKey: simulationKey(id) }),
      client.invalidateQueries({ queryKey: ["cr", id] }),
    ]);
  };
}

/** Try again on a stalled queue: wait another 3 minutes, polling. */
export function useRequeue(id: string) {
  const client = useQueryClient();
  return () => {
    client.setQueryData<SimulationRead>(simulationKey(id), (now) =>
      now?.queued ? { ...now, queued: { ...now.queued, since: Date.now(), stalled: false } } : now,
    );
    return client.invalidateQueries({ queryKey: simulationKey(id) });
  };
}

export function useRerun(id: string) {
  const queue = useQueue(id);
  return useMutation({ mutationFn: () => rerunSimulation(id), onSuccess: queue });
}

export function useTryRecord(id: string) {
  return useMutation({ mutationFn: (record: SimRecord) => tryRecord(id, record) });
}

export function useKeepRecord(id: string) {
  const queue = useQueue(id);
  return useMutation({ mutationFn: (body: KeepBody) => keepRecord(id, body), onSuccess: queue });
}

export function useRemoveRecord(id: string) {
  const queue = useQueue(id);
  return useMutation({
    mutationFn: (exampleId: string) => removeRecord(id, exampleId),
    onSuccess: queue,
  });
}
