// The Knowledge base API (ADR 0017 §2): a project's index, sources and contracts under
// /api/projects/{pid}/kb/…, the org's decisions under /api/kb/…. Admins only; the backend is the gate.
import { z } from "zod";
import { api, declared, type Schemas } from "@/lib/api/client";
import {
  ContractPageSchema,
  DecisionPageSchema,
  DecisionSchema,
  EntrySchema,
  NeighboursSchema,
  NodePageSchema,
  PurgeSchema,
  SourcesSchema,
  type Direction,
  type EdgeKind,
  type NodeKind,
} from "./schemas";

const enc = encodeURIComponent;
const kb = (projectId: string) => `/api/projects/${enc(projectId)}/kb`;

/** `?a=1&b=2`, leaving out empty values; arrays repeat their key. */
function query(params: Record<string, string | number | string[] | null | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === null || value === undefined || value === "") continue;
    for (const v of Array.isArray(value) ? value : [value]) search.append(key, String(v));
  }
  const text = search.toString();
  return text ? `?${text}` : "";
}

export const fetchSources = (projectId: string) => api(`${kb(projectId)}/sources`, SourcesSchema);

export interface NodeFilter {
  q?: string | null;
  kind?: NodeKind | null;
  connectionId?: string | null;
  linked?: { id: number; edge: EdgeKind; direction: Direction } | null;
}

export const fetchNodes = (projectId: string, filter: NodeFilter, cursor: string | null) =>
  api(
    `${kb(projectId)}/nodes${query({
      q: filter.q,
      kind: filter.kind,
      connection_id: filter.connectionId,
      linked_to: filter.linked?.id,
      edge: filter.linked?.edge,
      direction: filter.linked?.direction,
      cursor,
      limit: 50,
    })}`,
    NodePageSchema,
  );

export const fetchEntry = (projectId: string, nodeId: number) =>
  api(`${kb(projectId)}/nodes/${String(nodeId)}`, EntrySchema);

export const fetchNeighbours = (projectId: string, nodeId: number) =>
  api(`${kb(projectId)}/nodes/${String(nodeId)}/neighbours?per_group=12`, NeighboursSchema);

export interface DecisionFilter {
  q?: string | null;
  statuses: string[];
  projectId?: string | null;
}

export const fetchDecisions = (filter: DecisionFilter, cursor: string | null, limit = 50) =>
  api(
    `/api/kb/decisions${query({
      q: filter.q,
      status: filter.statuses,
      project_id: filter.projectId,
      cursor,
      limit,
    })}`,
    DecisionPageSchema,
  );

export const fetchDecision = (id: string) => api(`/api/kb/decisions/${enc(id)}`, DecisionSchema);

export const retireDecision = (id: string, body: { reason: string; superseded_by?: string }) =>
  api(`/api/kb/decisions/${enc(id)}/retire`, DecisionSchema, { method: "POST", body });

export const fetchContracts = (projectId: string, cursor: string | null) =>
  api(`${kb(projectId)}/contracts${query({ cursor, limit: 200 })}`, ContractPageSchema);

/** Admins: remove the stale entries of these objects (all stale ones when omitted). */
export const purgeConnection = (projectId: string, connectionId: string, objects?: string[]) =>
  api(`/api/projects/${enc(projectId)}/connections/${enc(connectionId)}/purge`, PurgeSchema, {
    method: "POST",
    body: objects ? { objects } : {},
  });

const SyncOutSchema = declared<Schemas["SyncOut"]>()(
  z.object({ queued: z.array(z.string()), already: z.array(z.string()) }),
);

/** Admins: Re-index, every ref read and loaded again even at the same commit or revision. */
export const reindexConnection = (projectId: string, connectionId: string) =>
  api(`/api/projects/${enc(projectId)}/connections/${enc(connectionId)}/sync`, SyncOutSchema, {
    method: "POST",
    body: { reindex: true },
  });
