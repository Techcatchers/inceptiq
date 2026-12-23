// list_crs's answer for the mocks: rows filled in as the API
// fills them (updated_at from the stage, needs_you by the web's old rule), and a CrList around them.
// `crList` neither searches nor filters: a test that needs those serves its own counts and facets.
import type { S } from "./fixtures";

type Row = S["CrSummary"];

/** The next step is the caller's: a primary that isn't Stop (core/cr/stage.py's rule). */
export const needsYou = (stage: S["CrStage"]) =>
  Boolean(stage.action?.primary && stage.action.kind !== "stop");

/** A row from what a test sets; `updated_at` is the stage's time, else the status's. */
export function summary(
  o: Pick<Row, "id" | "title" | "stage"> & Partial<Omit<Row, "id" | "title" | "stage">>,
): Row {
  const statusAt = o.status_at ?? "2026-11-13T09:41:00Z";
  return {
    status: "in_business_review",
    status_at: statusAt,
    created_at: statusAt,
    updated_at: o.stage.since ?? statusAt,
    risk: null,
    departments: [],
    needs_you: needsYou(o.stage),
    external: null,
    match: null,
    ...o,
  };
}

/** One page holding every row (no search, no filters): each tab counted as `counts` says, else as
 * this tab's rows. */
export function crList(rows: Row[], over: Partial<S["CrList"]> = {}): S["CrList"] {
  const n = rows.length;
  return {
    rows,
    total: n,
    counts: { mine: n, involved: n, completed: n, archived: n },
    needs_you: rows.filter((r) => r.needs_you).length,
    facets: { waiting: [], raised_by: [] },
    ...over,
  };
}
