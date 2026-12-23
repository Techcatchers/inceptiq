// The CR-1042 world's archive routes (the cr-stage-cta design), for test/cr-api.ts:
// archive_cr and unarchive_cr (the requester only: 403 for anyone else; 409 when already archived,
// or not), and the lists' `scope=archived` (an archived request is on no other list). Archiving stops
// a running LOGIQ, as the backend does (the run reads cancelled, by the requester), and a running
// PROTOLAB (its simulation reads didn't finish).
import { at, SOFIA } from "./cr1042";
import type { S } from "./fixtures";
import { crList, needsYou } from "./cr-list";
import { stageAt } from "./stage";

export interface ArchiveWorld {
  /** Who archived it, and when. */
  archived?: S["Stamp"] | null;
  /** Archive stopped LOGIQ: its run reads cancelled. */
  stoppedByArchive?: boolean;
}

interface Reply {
  status: number;
  body?: unknown;
}

const OWNER = "sofia.lindqvist";

/** POST archive or unarchive; `cr` reads the world after the change. */
export function archiveReply(
  w: ArchiveWorld & {
    user: string;
    stageHints?: { simulation?: "running" | "failed" | null };
  },
  { undo, cr }: { undo: boolean; cr: () => S["CrOut"] },
): Reply {
  if (w.user !== OWNER)
    return { status: 403, body: { detail: "Only the requester archives a request." } };
  if (Boolean(w.archived) !== undo)
    return {
      status: 409,
      body: { detail: undo ? "This request isn't archived." : "This request is archived." },
    };
  if (undo) {
    w.archived = null;
  } else {
    if (cr().run.state === "running") w.stoppedByArchive = true;
    if (w.stageHints?.simulation === "running") w.stageHints.simulation = "failed";
    w.archived = { by: SOFIA, at: at("11:20") };
  }
  return { status: 200, body: cr() };
}

/** A list for its `?scope=`: the archived list holds only archived requests, the others none. */
export function listed(w: ArchiveWorld, query: string, rows: S["CrSummary"][]): S["CrList"] {
  const archivedList = new URLSearchParams(query).get("scope") === "archived";
  return crList(archivedList === Boolean(w.archived) ? rows : []);
}

/** A request's row on a list. */
export const summaryOf = (cr: S["CrOut"]): S["CrSummary"] => ({
  id: cr.id,
  title: cr.title,
  status: cr.status,
  status_at: cr.status_at,
  created_at: cr.created_at,
  updated_at: cr.stage.since ?? cr.status_at,
  risk: cr.risk,
  departments: [],
  stage: cr.stage,
  needs_you: needsYou(cr.stage),
  external: cr.external,
});

/** A CR's archive fields at rest, and a stage the world computes last (test/cr-api.ts `cr`). */
export const UNARCHIVED = {
  archived: null,
  can_archive: false,
  can_unarchive: false,
  stage: stageAt({ step: "understand", state: "running", label: "" }),
};

/** The CR as the archive leaves it: who archived it, the requester's Archive or Unarchive, and its
 * run (a running LOGIQ stopped, by the requester). */
export function archivedCr(w: ArchiveWorld & { user: string }, cr: S["CrOut"]): S["CrOut"] {
  const owner = w.user === OWNER;
  return {
    ...cr,
    archived: w.archived ?? null,
    can_archive: owner && !w.archived,
    can_unarchive: owner && Boolean(w.archived),
    run: archivedRun(w, cr.run),
  };
}

function archivedRun(w: ArchiveWorld, r: S["Run"]): S["Run"] {
  if (!w.stoppedByArchive) return r;
  return {
    ...r,
    state: "cancelled",
    cancelled: { by: SOFIA, at: at("11:20") },
    can_cancel: false,
    can_run_again: !w.archived,
    can_edit: !w.archived,
  };
}
