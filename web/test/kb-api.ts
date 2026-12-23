// The Knowledge base's API as one pure reply function (ADR 0017 §2), over a world a test can change:
// the Vitest suites serve it through MSW (`serveKb`) and the Playwright specs through page.route
// (e2e/fixtures/knowledge.ts). Retire and Purge change what later reads return, as the API would.
import {
  KB_CONTRACTS,
  KB_D142,
  KB_DECISION,
  KB_DECISIONS,
  KB_ENTRY,
  KB_LINE_ITEM,
  KB_NEIGHBOURS,
  KB_NODES,
  KB_NODES_MORE,
  KB_RETIRED,
  KB_SOURCES,
} from "./kb-fixtures";

export interface KbWorld {
  /** 403 everywhere, as the API answers anyone but an admin. */
  forbidden?: boolean;
  /** No connection: "Nothing is stored yet". */
  empty?: boolean;
  /** Every read fails with a 500. */
  failing?: boolean;
  /** Reads never answer: the skeletons. */
  hold?: boolean;
  retired?: boolean;
  purged?: boolean;
  /** How many next-page reads (a `cursor`) fail with a 500 before one answers. */
  nextPageFails?: number;
  /** Sync now answers 409 (a Re-index still queues). */
  syncRefused?: boolean;
  /** What each write was sent, in order. */
  sent?: { path: string; body: unknown }[];
}

export const HOLD = -1;

interface Reply {
  status: number;
  body?: unknown;
}

const ok = (body: unknown): Reply => ({ status: 200, body });
const fail = (status: number, detail: string): Reply => ({ status, body: { detail } });

/** The org has 43 in force, 11 superseded and 0 or 1 retired, plus one stated answer, which only a
 * request with no status filter would count (the tab's total must not). */
function decisions(search: URLSearchParams, retired: boolean) {
  const statuses = new Set(search.getAll("status"));
  if (statuses.size === 0) {
    const stated = { ...KB_D142, id: "D-0190", status: "stated" };
    return {
      items: [stated, ...KB_DECISIONS.items],
      total: 55 + Number(retired),
      next_cursor: null,
    };
  }
  const inForce = statuses.has("confirmed") ? (search.get("project_id") ? 24 : 43) : 0;
  const total =
    inForce + (statuses.has("superseded") ? 11 : 0) + (statuses.has("retired") && retired ? 1 : 0);
  return { ...listed(statuses, search, retired), total };
}

/** The rows a status filter lists: the in-force page (none after its cursor), the retired one, or none. */
function listed(statuses: Set<string>, search: URLSearchParams, retired: boolean) {
  if (statuses.has("confirmed"))
    return search.get("cursor") === "d2" ? { items: [], next_cursor: null } : KB_DECISIONS;
  const items = statuses.has("retired") && retired ? [{ ...KB_D142, status: "retired" }] : [];
  return { items, next_cursor: null };
}

function nodes(search: URLSearchParams) {
  if (search.get("q") === "zzzz") return { items: [], total: 0, next_cursor: null };
  return search.get("cursor") === "c2" ? KB_NODES_MORE : KB_NODES;
}

function entry(id: number) {
  if (id === KB_ENTRY.node.id) return KB_ENTRY;
  if (id === KB_LINE_ITEM.node.id) return KB_LINE_ITEM;
  const neighbour = KB_NEIGHBOURS.groups.flatMap((g) => g.nodes).find((n) => n.id === id);
  if (!neighbour) return null;
  const node = { ...neighbour, heuristic: undefined };
  return {
    ...KB_ENTRY,
    node,
    findings: [],
    links: [],
    used_in: { contracts: [], explorations: [] },
  };
}

function write(world: KbWorld, path: string, body: unknown): Reply | null {
  world.sent?.push({ path, body });
  if (path.endsWith("/purge")) {
    world.purged = true;
    return ok({ objects: ["m_q3"], nodes: 412, edges: 980, chunks: 400 });
  }
  if (path.endsWith("/sync")) {
    const reindex = (body as { reindex?: boolean } | null)?.reindex;
    if (world.syncRefused && !reindex) return fail(409, "The connection is off.");
    return ok({ queued: ["m_comp", "m_q3"], already: [] });
  }
  if (path.endsWith("/retire")) {
    if ((body as { reason: string }).reason.includes("409"))
      return fail(409, "Already superseded by D-0177");
    world.retired = true;
    return ok(KB_RETIRED);
  }
  return null;
}

function sources(world: KbWorld): Reply {
  if (world.empty)
    return ok({ totals: { ...KB_SOURCES.totals, nodes: {}, edges: {} }, sources: [] });
  const all = KB_SOURCES.sources.map((s) => (world.purged ? { ...s, stale: [] } : s));
  return ok({ ...KB_SOURCES, sources: all });
}

function read(world: KbWorld, path: string, search: URLSearchParams): Reply | null {
  if (path.endsWith("/kb/sources")) return sources(world);
  if (path.endsWith("/kb/nodes")) return ok(nodes(search));
  const near = /\/kb\/nodes\/(\d+)\/neighbours$/.exec(path);
  if (near) return ok(Number(near[1]) === KB_ENTRY.node.id ? KB_NEIGHBOURS : { groups: [] });
  const one = /\/kb\/nodes\/(\d+)$/.exec(path);
  if (one) {
    const found = entry(Number(one[1]));
    return found ? ok(found) : fail(404, "This entry is gone since the last sync");
  }
  if (path.endsWith("/kb/contracts")) return ok(KB_CONTRACTS);
  if (path.endsWith("/kb/decisions")) return ok(decisions(search, Boolean(world.retired)));
  if (path.endsWith("/kb/decisions/D-0142")) return ok(world.retired ? KB_RETIRED : KB_DECISION);
  if (path.includes("/kb/decisions/")) return fail(404, "This decision doesn't exist");
  return null;
}

/** The reply for a request, or null when it isn't a Knowledge base route (another handler's). */
export function kbReply(
  world: KbWorld,
  {
    method,
    path,
    search,
    body,
  }: { method: string; path: string; search: URLSearchParams; body: unknown },
): Reply | null {
  const kb = /^\/api\/(projects\/[^/]+\/)?kb\//.test(path);
  const action = /^\/api\/projects\/[^/]+\/connections\/[^/]+\/(purge|sync)$/.test(path);
  if (!kb && !action) return null;
  if (world.hold) return { status: HOLD };
  if (world.forbidden) return fail(403, "Forbidden: admin only");
  if (method !== "GET") return write(world, path, body);
  if (world.failing) return fail(500, "The database is unavailable.");
  if (search.get("cursor") && (world.nextPageFails ?? 0) > 0) {
    world.nextPageFails = (world.nextPageFails ?? 0) - 1;
    return fail(500, "The database is unavailable.");
  }
  return read(world, path, search);
}
