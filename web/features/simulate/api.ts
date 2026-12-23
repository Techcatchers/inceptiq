// The generic Simulate tab's API (ADR 0012 §9): the CR's newest simulation, Re-run, and Try your own
// with Keep and Remove. Every call goes through the typed client; the backend is the real gate.
import { api, apiSend, type Schemas } from "@/lib/api/client";
import { CrSimulation, KeptOut, TryOut, type SimRecord } from "./schemas";

const sim = (id: string) => `/api/crs/${encodeURIComponent(id)}/simulation`;

/** 404 until PROTOLAB has started one. With `simulationId`, that one (a failed run's `last_ok_id`). */
export const fetchSimulation = (id: string, simulationId?: string) =>
  api(
    simulationId ? `${sim(id)}?simulation_id=${encodeURIComponent(simulationId)}` : sim(id),
    CrSimulation,
  );

/** 202: PROTOLAB runs again at the same fingerprint. The owner or an admin; 409 out of review. */
export const rerunSimulation = (id: string) => apiSend(sim(id), { method: "POST" });

/** Every run's code on one record; nothing stored. 409 with no ok simulation, 422 for a record that
 * doesn't fit the schema, 503 with the worker or sandbox down, 504 past 20 s. */
export const tryRecord = (id: string, record: SimRecord) =>
  api(`${sim(id)}/try`, TryOut, { method: "POST", body: { record } });

export type KeepBody = Schemas["KeepIn"];

/** 202 with the example's ID: kept as a scenario, the fingerprint moves and PROTOLAB runs again.
 * 409 for a stale simulation, the cap of 10, the CR's status or a signed contract; 422. */
export const keepRecord = (id: string, body: KeepBody) =>
  api(`${sim(id)}/records`, KeptOut, { method: "POST", body });

/** Remove a kept record (`kept:<cr>:<sha>`): 202 with its ID, then the same re-run as Keep; 404. */
export const removeRecord = (id: string, exampleId: string) =>
  api(`${sim(id)}/records/${encodeURIComponent(exampleId)}`, KeptOut, { method: "DELETE" });
