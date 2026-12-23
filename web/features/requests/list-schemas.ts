// Requests' list and Home's Recent (list_crs): one page of rows,
// the tab counts as searched, the Needs you count, and each filter option's count. The order, the
// row's time and whether a row needs you are the API's; the web never computes them.
import { z } from "zod";
import { declared, type Schemas } from "@/lib/api/client";
import { DepartmentRef, PersonRef, RiskBadge } from "./schemas";
import { CrStage } from "./stage-schemas";

export const CrSummary = declared<Schemas["CrSummary"]>()(
  z.object({
    id: z.string(),
    title: z.string(),
    status: z.string(),
    status_at: z.string(),
    created_at: z.string(),
    /** The stage's time, else the status's: the row's time and the list's order. */
    updated_at: z.string(),
    risk: RiskBadge.nullable(),
    /** Who raised it, and the departments it involves: on Requests' Involved list only. */
    raised_by: PersonRef.nullable().optional(),
    departments: z.array(DepartmentRef),
    stage: CrStage,
    /** The next step is the caller's: Requests' tag and toggle. */
    needs_you: z.boolean(),
    external: z.object({ system: z.string(), key: z.string(), url: z.string() }).nullable(),
    /** Where a search hit that the title doesn't show is; `snippet` is code's, never cut here. */
    match: z
      .object({ field: z.enum(["text", "external_key", "owner"]), snippet: z.string().nullable() })
      .nullable()
      .optional(),
  }),
);
export type CrSummary = z.infer<typeof CrSummary>;

const Count = z.object({ id: z.string(), count: z.number() });

export const CrList = declared<Schemas["CrList"]>()(
  z.object({
    rows: z.array(CrSummary),
    /** Every row on the tab under the search and filters, not the page. */
    total: z.number(),
    /** Each tab's rows under the search only. */
    counts: z.object({
      mine: z.number(),
      involved: z.number(),
      completed: z.number(),
      archived: z.number(),
    }),
    /** The tab's rows that need you, as searched, before the filters. */
    needs_you: z.number(),
    facets: z.object({
      waiting: z.array(Count.extend({ label: z.string() })),
      raised_by: z.array(Count.extend({ name: z.string() })),
    }),
  }),
);
export type CrList = z.infer<typeof CrList>;
