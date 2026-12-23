// The Knowledge base's shapes (ADR 0017 §2), validated at the boundary with zod and tied to the
// generated types (`declared`), so a backend change fails the typecheck. Only the fields the pages read
// are listed; zod drops the rest. Admins only: every route answers 403 to anyone else.
import { z } from "zod";
import { declared, type Schemas } from "@/lib/api/client";
import { ConnectionSchema } from "@/features/integrations/api";

const Counts = z.record(z.string(), z.number());
const Json = z.record(z.string(), z.unknown());

export const NODE_KINDS = [
  "file",
  "symbol",
  "model",
  "module",
  "line_item",
  "list",
  "action",
  "issue",
  "component",
  "table",
] as const;
export type NodeKind = (typeof NODE_KINDS)[number];
export const EDGE_KINDS = ["calls", "contains", "imports", "implements", "reads"] as const;
export type EdgeKind = (typeof EDGE_KINDS)[number];
export type Direction = "in" | "out";

const Checks = declared<Schemas["KbChecks"]>()(
  z.object({
    indexer: z.string().nullable(),
    name_only: z.number().nullable(),
    cross_language: z.number().nullable(),
    refs: Counts.nullable(),
    embedded: z.number().nullable(),
  }),
);

const Resource = declared<Schemas["KbResource"]>()(
  z.object({
    ref: z.string(),
    name: z.string(),
    kind: z.enum(["repo", "model", "tickets", "table"]),
    /** Null with `synced_at` null: never read. */
    status: z.string().nullable(),
    version: z.string().nullable(),
    synced_at: z.string().nullable(),
    seconds: z.number().nullable(),
    /** A failed read's fixed text for its reason (never a plugin's message). */
    error: z.string().nullable(),
    reason: z.string().nullable(),
    missing: z.boolean(),
    nodes: Counts,
    edges: Counts,
    versions: z.array(z.object({ version: z.string(), nodes: z.number() })),
    drift: z.boolean(),
    embeddings: z
      .object({ embeddable: z.number(), embedded: z.number(), stale: z.number() })
      .nullable(),
    checks: Checks,
  }),
);
export type KbResource = z.infer<typeof Resource>;

const Stale = declared<Schemas["KbStale"]>()(
  z.object({
    object: z.string(),
    why: z.enum(["out_of_scope", "unreadable"]),
    nodes: z.number(),
    edges: z.number(),
    chunks: z.number(),
    read_at: z.string().nullable(),
  }),
);
export type KbStale = z.infer<typeof Stale>;

const Source = declared<Schemas["KbSource"]>()(
  z.object({ connection: ConnectionSchema, resources: z.array(Resource), stale: z.array(Stale) }),
);
export type KbSource = z.infer<typeof Source>;

export const SourcesSchema = declared<Schemas["KbSources"]>()(
  z.object({
    totals: z.object({
      nodes: Counts,
      edges: Counts,
      chunks: z.number(),
      decisions: z.number(),
      contracts: z.number(),
    }),
    sources: z.array(Source),
  }),
);
export type KbSources = z.infer<typeof SourcesSchema>;

const nodeFields = {
  id: z.number(),
  kind: z.enum(NODE_KINDS),
  name: z.string(),
  ref: z.string(),
  system: z.string(),
  object: z.string(),
  path: z.string().nullable(),
  start_line: z.number().nullable(),
  end_line: z.number().nullable(),
  symbol_kind: z.string().nullable(),
  is_test: z.boolean().nullable(),
  source_version: z.string(),
  observed_at: z.string(),
};
const Node = declared<Schemas["KbNode"]>()(z.object(nodeFields));
export type KbNode = z.infer<typeof Node>;

const pageOf = <T extends z.ZodType>(item: T) =>
  z.object({ items: z.array(item), total: z.number(), next_cursor: z.string().nullable() });

export const NodePageSchema = declared<Schemas["KbNodePage"]>()(pageOf(Node));

export const EntrySchema = declared<Schemas["KbEntry"]>()(
  z.object({
    node: Node,
    signature: z.string().nullable(),
    docstring: z.string().nullable(),
    attrs: Json,
    source: z.object({
      connection_id: z.string(),
      plugin_id: z.string(),
      object: z.string(),
      version: z.string(),
      path: z.string().nullable(),
      lines: z.array(z.number()),
      observed_at: z.string(),
      url: z.string().nullable(),
    }),
    // `stale` is null when the API can't tell (the text it was embedded from isn't comparable).
    chunk: z
      .object({ text: z.string(), created_at: z.string(), stale: z.boolean().nullable() })
      .nullable(),
    links: z.array(
      z.object({
        direction: z.enum(["in", "out"]),
        kind: z.enum(EDGE_KINDS),
        total: z.number(),
        heuristic: z.number(),
      }),
    ),
    findings: z.array(
      z.object({
        kind: z.enum(["name_only", "cross_language"]),
        direction: z.enum(["in", "out"]),
        count: z.number(),
        of: z.number(),
      }),
    ),
    used_in: z.object({
      contracts: z.array(
        z.object({ cr: z.string(), version: z.number(), status: z.string(), system: z.string() }),
      ),
      explorations: z.array(z.object({ cr: z.string(), title: z.string() })),
    }),
  }),
);
export type KbEntry = z.infer<typeof EntrySchema>;

const Neighbour = declared<Schemas["KbNeighbour"]>()(
  z.object({ ...nodeFields, heuristic: z.boolean() }),
);

export const NeighboursSchema = declared<Schemas["KbNeighbours"]>()(
  z.object({
    groups: z.array(
      z.object({
        direction: z.enum(["in", "out"]),
        kind: z.enum(EDGE_KINDS),
        total: z.number(),
        nodes: z.array(Neighbour),
      }),
    ),
  }),
);
export type KbGroup = z.infer<typeof NeighboursSchema>["groups"][number];

const Ref = z.object({ id: z.string(), name: z.string() });
const Person = z.object({ id: z.string(), display_name: z.string() });

const DecisionRow = declared<Schemas["KbDecisionRow"]>()(
  z.object({
    id: z.string(),
    key: z.string(),
    scope: Json,
    value: z.string(),
    status: z.string(),
    department: Ref.nullable(),
    by: Person.nullable(),
    at: z.string(),
    valid_until: z.string().nullable(),
    cr: z.string().nullable(),
    project: Ref.nullable(),
    reuses: z.number(),
    superseded_by: z.string().nullable(),
  }),
);
export type KbDecisionRow = z.infer<typeof DecisionRow>;

export const DecisionPageSchema = declared<Schemas["KbDecisionPage"]>()(pageOf(DecisionRow));

export const DecisionSchema = declared<Schemas["KbDecision"]>()(
  z.object({
    decision: DecisionRow,
    given_against: Json,
    rules: z.unknown(),
    decided_on: z.object({ cr: z.string(), question_id: z.string(), label: z.string() }).nullable(),
    reused_by: z.array(
      z.object({
        cr: z.string(),
        title: z.string(),
        question_id: z.string(),
        label: z.string(),
        at: z.string(),
        cr_status: z.string(),
      }),
    ),
    holders_open: z.array(z.string()),
    on_key: z.array(DecisionRow),
    events: z.array(
      z.object({
        type: z.string(),
        by: Person.nullable(),
        at: z.string(),
        reason: z.string(),
        superseded_by: z.string().nullable(),
      }),
    ),
  }),
);
export type KbDecision = z.infer<typeof DecisionSchema>;

const Contract = declared<Schemas["KbContract"]>()(
  z.object({
    cr: z.string(),
    title: z.string(),
    version: z.number(),
    status: z.enum(["in_sign_off", "signed", "superseded"]),
    created_at: z.string(),
    signed_at: z.string().nullable(),
    approved_alone: z.boolean(),
    systems: z.array(
      z.object({
        id: z.string(),
        label: z.string(),
        roles: z.array(z.string()),
        refs: z.array(z.string()),
      }),
    ),
    decisions: z.number(),
    scenarios: z.number(),
    signers: z.number(),
  }),
);
export type KbContract = z.infer<typeof Contract>;

export const ContractPageSchema = declared<Schemas["KbContractPage"]>()(pageOf(Contract));

export const PurgeSchema = declared<Schemas["PurgeOut"]>()(
  z.object({
    objects: z.array(z.string()),
    nodes: z.number(),
    edges: z.number(),
    chunks: z.number(),
  }),
);
export type PurgeOut = z.infer<typeof PurgeSchema>;
