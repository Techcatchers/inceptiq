// Impact's planning side (ADR 0016 §7, as amended 25 Nov: planning shows on Impact the way code
// does), validated at the boundary and tied to the generated types. Each model the exploration chose,
// its line items in the stored rank order, what reads them, and the server's counts. A line item
// carries only what the model map sends: its module, name, format and a formula's start, never a cell.
import { z } from "zod";
import { declared, type Schemas } from "@/lib/api/client";

const PlanNote = declared<Schemas["PlanNoteOut"]>()(
  z.object({ changes: z.enum(["likely", "unlikely", "unclear"]), why: z.string() }),
);

const PlanItem = declared<Schemas["PlanItemOut"]>()(
  z.object({
    ref: z.string(),
    module: z.string(),
    name: z.string(),
    format: z.string(),
    /** The formula's start, one line, at most the map's length; null with no formula. */
    formula: z.string().nullable(),
    /** The notes' first line, only when there's no formula. */
    notes: z.string().nullable(),
    rank: z.number(),
    /** The `AreaOut.n` of each area that chose it; empty when words or meaning alone did. */
    areas: z.array(z.number()),
    in_impact_set: z.boolean(),
    note: PlanNote.nullable(),
    reads: z.number(),
    read_by: z.number(),
    downstream: z.number(),
    downstream_modules: z.number(),
  }),
);
export type PlanItem = z.infer<typeof PlanItem>;

const PlanTouch = declared<Schemas["PlanTouchOut"]>()(
  z.object({
    ref: z.string(),
    module: z.string(),
    name: z.string(),
    /** `reads`: it reads `via`; `read_by`: `via` reads it. `via` is a line item's ref. */
    why: z.array(z.object({ kind: z.enum(["reads", "read_by"]), via: z.string() })),
  }),
);

const PlanSize = declared<Schemas["PlanSizeOut"]>()(
  z.object({
    line_items: z.number(),
    line_items_unread: z.number(),
    modules: z.number(),
    readers: z.number(),
    reader_modules: z.array(z.string()),
    downstream: z.number(),
  }),
);
export type PlanSize = z.infer<typeof PlanSize>;

const Unmeasured = z.enum(["churn_365d", "defect_history", "test_gap", "coordination", "owners"]);
export type Unmeasured = z.infer<typeof Unmeasured>;

export const PlanSystem = declared<Schemas["PlanSystemOut"]>()(
  z.object({
    /** The plugin's ID, named from its manifest; null once the graph no longer holds the model. */
    system: z.string().nullable(),
    object: z.string(),
    label: z.string(),
    /** The version the snapshot read (the model's last change); null on a row that didn't pin it. */
    version: z.string().nullable(),
    latest_version: z.string().nullable(),
    state: z.enum(["done", "stale", "removed"]),
    /** While Explore again runs: this is the last run's reading, until the new run stores its own. */
    rereading: z.boolean(),
    /** The Linker areas named in this model, each with its state over this model's line items. */
    areas: z.array(
      z.object({ n: z.number(), state: z.enum(["likely", "unclear", "unlikely", "not_read"]) }),
    ),
    items: z.array(PlanItem),
    touches: z.array(PlanTouch),
    /** Null until LOGIQ's notes exist, as `ImpactOut.size`. */
    size: PlanSize.nullable(),
    /** Code's risk factors a planning model has no measure for: not measured, never failed. */
    unmeasured: z.array(Unmeasured),
  }),
);
export type PlanSystem = z.infer<typeof PlanSystem>;

export const LinkModel = declared<Schemas["LinkModelOut"]>()(
  z.object({
    object: z.string(),
    label: z.string(),
    tier: z.enum(["full", "names", "modules"]),
    terms: z.array(z.string()),
    terms_dropped: z.number(),
  }),
);
