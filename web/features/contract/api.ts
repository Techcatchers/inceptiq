// The Contract page's API (ADR 0012 §9): the CR's current contract version, the simulation it pins
// (its runs and scenarios), signing, and Run checks. Every
// call goes through the typed client; the backend is the real gate.
import { api, type Schemas } from "@/lib/api/client";
import { Contract, CrSimulation } from "./schemas";

const cr = (id: string) => `/api/crs/${encodeURIComponent(id)}`;

/** 404 until the owner approves a behaviour and PACTIQ builds the contract. */
export const fetchContract = (id: string) => api(`${cr(id)}/contract`, Contract);

/** The simulation a contract pins, even after newer ones; 404 unless it's this CR's. */
export const fetchPinnedSimulation = (id: string, simulationId: string) =>
  api(`${cr(id)}/simulation?simulation_id=${encodeURIComponent(simulationId)}`, CrSimulation);

/** Pinned to what the signer saw, with the departments they sign for (ADR 0014 §4): 409 when the
 * version or fingerprint moved; 403 when a listed department isn't theirs or has signed, or nothing
 * is theirs to sign. A mentioned caller's press counts for them as a person too. */
export const signContract = (id: string, body: Schemas["SignIn"]) =>
  api(`${cr(id)}/contract/signatures`, Contract, { method: "POST", body });

/** Run checks: 200 with the contract re-checked from stored data, or 202 with the contract as it stands
 * while act 6 re-derives the systems `conformance.rederiving` names (poll `fetchContract`); 409 before
 * the contract is signed. */
export const runConformance = (id: string) =>
  api(`${cr(id)}/contract/conformance`, Contract, { method: "POST" });
