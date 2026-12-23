// The Impact tab's shape (ADR 0007 §6, get_cr_impact), validated at the boundary and tied to the
// generated types. Paths and line numbers only: the API never sends source text, and nothing here
// would show it. ADR 0008 §4 adds each repo's sync time, the decisions a file bears on, why a reading
// is stale or failed, and the data models.
import { z } from "zod";
import { declared, type Schemas } from "@/lib/api/client";
import { LinkModel, PlanSystem } from "./impact-plan-schemas";
import { Signed } from "./lineage-schemas";

const Why = declared<Schemas["WhyOut"]>()(
  z.object({
    kind: z.enum([
      "text_hit",
      "contains",
      "calls",
      "called_by",
      "reads",
      "read_by",
      "semantic",
      "concept",
    ]),
    via: z.string().nullable(),
    /** text_hit: the request's terms that hit; concept: the Linker's terms that hit. */
    terms: z.array(z.string()),
    /** concept only: an index into `areas` (ADR 0016). */
    area: z.number().nullable(),
  }),
);
export type Why = z.infer<typeof Why>;

const Note = declared<Schemas["NoteOut"]>()(
  z.object({
    changes: z.enum(["likely", "unlikely", "unclear"]),
    why: z.string(),
    lines: z.array(z.number()),
    /** The cited lines at the snapshot commit, from the code plugin; null shows them as text. */
    url: z.string().nullable(),
  }),
);

const Symbol = declared<Schemas["SymbolOut"]>()(
  z.object({
    ref: z.string(),
    name: z.string(),
    start_line: z.number(),
    end_line: z.number(),
    rank: z.number(),
    /** How the index found it: text_hit and/or concept (both when fused). */
    why: z.array(Why),
    note: Note.nullable(),
  }),
);
export type ImpactSymbol = z.infer<typeof Symbol>;

const Owner = declared<Schemas["OwnerOut"]>()(
  z.object({
    kind: z.enum(["team", "author"]),
    name: z.string(),
    status: z
      .enum(["unknown", "member", "external_accountable", "external_not_accountable"])
      .nullable(),
    person: z.object({ id: z.string(), display_name: z.string() }).nullable(),
  }),
);
export type Owner = z.infer<typeof Owner>;

const File = declared<Schemas["FileOut"]>()(
  z.object({
    object: z.string(),
    path: z.string(),
    url: z.string().nullable(),
    rank: z.number(),
    why: z.array(Why),
    in_impact_set: z.boolean(),
    owners: z.array(Owner),
    /** Null is unmeasured: say nothing, never 0. */
    fix_commits_365d: z.number().nullable(),
    test_files: z.array(z.string()).nullable(),
    symbols: z.array(Symbol),
    /** This CR's questions LOGIQ raised from a function in the file: D1, D3a. Never guessed. */
    decisions: z.array(z.object({ key: z.string(), label: z.string(), question_id: z.string() })),
  }),
);
export type ImpactFile = z.infer<typeof File>;

const System = declared<Schemas["SystemOut"]>()(
  z.object({
    connection_id: z.string(),
    system: z.string(),
    object: z.string(),
    state: z.enum(["queued", "running", "done", "failed", "blocked_on_access"]),
    commit: z.string().nullable(),
    error: z.string().nullable(),
    /** When the repo last finished a sync; null on rows stored before ADR 0008. */
    synced_at: z.string().nullable(),
  }),
);
export type ImpactSystem = z.infer<typeof System>;

const Touch = declared<Schemas["TouchOut"]>()(
  z.object({
    ref: z.string(),
    name: z.string(),
    path: z.string(),
    start_line: z.number(),
    end_line: z.number(),
    why: z.array(Why),
  }),
);
export type Touch = z.infer<typeof Touch>;

const DataModel = declared<Schemas["DataModelOut"]>()(
  z.object({
    object: z.string(),
    path: z.string(),
    /** The file at the snapshot commit, from the code plugin; null shows the path as text. */
    url: z.string().nullable(),
    rank: z.number(),
    why: z.array(Why),
  }),
);
export type DataModel = z.infer<typeof DataModel>;

/** ADR 0016's Linker: whether the request's words linked to the code, and with which of the code's. */
const Link = declared<Schemas["LinkOut"]>()(
  z.object({
    state: z.enum(["linked", "text_only", "not_linked"]),
    at: z.string().nullable(),
    /** The request's own words searched, for "Your words". */
    query_terms: z.array(z.string()),
    repos: z.array(
      z.object({
        object: z.string(),
        tier: z.enum(["full", "symbols", "files", "dirs"]),
        terms: z.array(z.string()),
        terms_dropped: z.number(),
      }),
    ),
    /** The planning models whose maps the Linker read; empty with none. */
    models: z.array(LinkModel),
  }),
);

/** One area of the code a request reaches, in business words; its state is rolled up by the server. */
const Area = declared<Schemas["AreaOut"]>()(
  z.object({
    /** The Linker's number for the area, unique in the response: what a concept why's `area` names. */
    n: z.number(),
    label: z.string(),
    why: z.string(),
    state: z.enum(["likely", "unclear", "unlikely", "not_read"]),
    /** Keys into `files` by (object, path), in the area's order. */
    files: z.array(z.object({ object: z.string(), path: z.string() })),
    /** SymbolOut refs, in the area's order. */
    functions: z.array(z.string()),
    /** Where the Linker named it: code, planning or both. */
    kinds: z.array(z.enum(["code", "planning"])),
    /** PlanItemOut refs in `planning`; the state rolls up over these with `functions`. */
    line_items: z.array(z.string()),
  }),
);
export type Area = z.infer<typeof Area>;

/** Every figure How much of a change shows, counted by the server from the impact set. */
const Size = declared<Schemas["SizeOut"]>()(
  z.object({
    files: z.number(),
    functions: z.number(),
    functions_unread: z.number(),
    call_sites: z.number(),
    call_site_files: z.array(z.string()),
    call_sites_in_tests: z.number(),
    untested_files: z.number(),
    untested_paths: z.array(z.string()),
    owners: z.number(),
    owners_known: z.array(z.object({ name: z.string(), person_id: z.string().nullable() })),
    owners_unknown: z.number(),
    /** Repo → the short sha the counts are from. */
    commits: z.record(z.string(), z.string()),
  }),
);
export type Size = z.infer<typeof Size>;

export const Impact = declared<Schemas["ImpactOut"]>()(
  z.object({
    state: z.enum(["not_started", "exploring", "done", "failed"]),
    reading: z.enum(["not_run", "running", "done", "failed", "unreadable"]),
    /** Why the reading failed or was refused: a code; the web owns the words. */
    reading_reason: z
      .enum(["provider_error", "timeout", "cancelled", "reply_invalid", "model_auth"])
      .nullable(),
    at: z.string().nullable(),
    stale: z.boolean(),
    /** The repos synced past the commit the snapshot read. */
    stale_repos: z.array(
      z.object({ object: z.string(), read_commit: z.string(), latest_commit: z.string() }),
    ),
    unavailable: z
      .enum(["not_explored", "exploring", "no_code_connection", "read_failed"])
      .nullable(),
    systems: z.array(System),
    files: z.array(File),
    touches: z.array(Touch),
    data_models: z.array(DataModel),
    /** Null before the Linker ran (and on snapshots stored before ADR 0016). */
    link: Link.nullable(),
    areas: z.array(Area),
    /** Null until LOGIQ's notes exist, and when nothing links. */
    size: Size.nullable(),
    /** The kinds the project's connections hold, known before any exploration: the tab's shape. */
    kinds_connected: z.array(z.enum(["code", "planning"])),
    /** Each planning model the exploration chose, in its order; empty with none. */
    planning: z.array(PlanSystem),
    signed: z.array(Signed),
  }),
);
export type Impact = z.infer<typeof Impact>;
