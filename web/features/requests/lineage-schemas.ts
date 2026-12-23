// ADR 0015's lineage shapes the CR page and the Contract page share, tied to the generated types
// (`declared`): a closed contract version a CR's simulation should have run against (`Baseline`).
import { z } from "zod";
import { declared, type Schemas } from "@/lib/api/client";

/** "CR-1042 was approved since you simulated": the version, its CR's title and when it closed. */
export const Baseline = declared<Schemas["Baseline"]>()(
  z.object({ cr: z.string(), version: z.number(), title: z.string(), closed_at: z.string() }),
);

/** One closed contract version a CR overlaps, for Impact's "Changes what CR-1042 signed" card. */
export const Signed = declared<Schemas["SignedOut"]>()(
  z.object({
    cr: z.string(),
    version: z.number(),
    title: z.string(),
    closed_at: z.string(),
    /** Its systems' known cases added up by the server; null when none is known yet. */
    cases: z.number().nullable(),
    systems: z.array(
      z.object({
        system: z.string(),
        label: z.string(),
        kind: z.enum(["code", "planning", "database"]).nullable(),
        /** Its roles in the signed contract, as the contract names them (the role chip). */
        roles: z.array(z.string()),
        /** The exact refs both cite, with the server's name and place for each. */
        cites: z.array(z.object({ ref: z.string(), name: z.string(), where: z.string() })),
        /** Signed scenarios run here; 0 when this CR only reads the system, null before any run. */
        cases: z.number().nullable(),
      }),
    ),
  }),
);
export type Signed = z.infer<typeof Signed>;

const PersonRef = declared<Schemas["PersonRef"]>()(
  z.object({ id: z.string(), display_name: z.string() }),
);

/** The closed contract version a follow-up changes: the header's lineage line. */
const Follows = declared<Schemas["Follows"]>()(
  z.object({ cr: z.string(), version: z.number(), title: z.string(), closed_at: z.string() }),
);

/** A follow-up of this CR, any status: an open or archived one is the parent's banner. */
const FollowedBy = declared<Schemas["FollowedBy"]>()(
  z.object({
    cr: z.string(),
    status: z.string(),
    archived: z.boolean(),
    /** Still changing the parent (the API's rule): its banner shows only this one. */
    open: z.boolean(),
    requester: PersonRef,
    created_at: z.string(),
    archived_by: PersonRef.nullable(),
    archived_at: z.string().nullable(),
  }),
);
export type FollowedBy = z.infer<typeof FollowedBy>;

/** Systems of this CR's contract a later close replaced; `whole` when all of them. */
const Replaced = declared<Schemas["Replaced"]>()(
  z.object({
    whole: z.boolean(),
    at: z.string(),
    systems: z.array(
      z.object({
        system: z.string(),
        label: z.string(),
        cr: z.string(),
        version: z.number(),
        at: z.string(),
      }),
    ),
    /** The systems still checked against this version. */
    kept: z.array(z.object({ system: z.string(), label: z.string() })),
  }),
);
export type Replaced = z.infer<typeof Replaced>;

/** Change this's composer, as CrIn takes it: the parent's text and mentions (ids). */
const ChangePrefill = declared<Schemas["ChangePrefill"]>()(
  z.object({
    text: z.string(),
    auto_route_departments: z.array(z.string()),
    auto_route_people: z.array(z.string()),
    /** The signed version a follow-up changes, and when it closed. */
    version: z.number(),
    closed_at: z.string(),
  }),
);

/** CrOut's lineage fields (ADR 0015 §8), spread into `Cr`. Defaults keep older fixtures valid. */
export const LINEAGE = {
  follows: Follows.nullable().default(null),
  followed_by: z.array(FollowedBy).default([]),
  /** Change this shows only with it: never derived here. */
  can_change: z.boolean().default(false),
  /** Set exactly when `can_change` is. */
  change_prefill: ChangePrefill.nullable().default(null),
  replaced: Replaced.nullable().default(null),
  /** How many closed contracts this CR overlaps: Impact's skeleton holds a card for it. */
  overlaps: z.number().default(0),
};
