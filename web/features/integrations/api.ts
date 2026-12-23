// The integrations API (ADR 0003 §2). A connection belongs to one project: an admin's sign-in on the
// vendor, its scope, and whether it's on. Shapes are validated at the boundary with zod; no response
// holds a token. Writes are admin-only on the backend, which is the real gate.
import { z } from "zod";
import { api, apiSend, declared, type Schemas } from "@/lib/api/client";
import { HttpsUrl } from "@/lib/navigate";
import { host } from "./tickets-helpers";

// GET /api/integrations: each installed plugin's manifest, and whether this deployment enables it.
const IntegrationSchema = declared<Schemas["Integration"]>()(
  z
    .object({
      manifest: z.object({
        id: z.string(),
        name: z.string(),
        version: z.string(),
        capabilities: z.array(z.string()),
        /** "api_key": a token an admin pastes is taken beside the sign-in (ADR 0019 §1). */
        fallback_auth: z.string().nullish(),
      }),
      enabled: z.boolean(),
      /** False: this deployment has no app for the sign-in, so only the token connects. */
      sign_in: z.boolean(),
    })
    .transform(({ manifest, enabled, sign_in }) => ({ ...manifest, enabled, sign_in })),
);
export type Manifest = z.infer<typeof IntegrationSchema>;

const ResourceSchema = z.object({
  ref: z.string(),
  name: z.string(),
  attrs: z.record(z.string(), z.unknown()).default({}),
});
export type Resource = z.infer<typeof ResourceSchema>;

/** One issue against a CR, at a time: stored but not re-read, or released. */
const EntrySchema = z.object({ key: z.string(), cr_id: z.string().nullish(), at: z.string() });

const ReadSchema = z.object({
  status: z.enum(["queued", "running", "ok", "unchanged", "failed"]),
  finished_at: z.string().nullish(),
  /** A failed read's fixed text for its reason code (ADR 0002 §7): safe to show as is. */
  error: z.string().nullish(),
  /** A ticket project's counts, after a read that loaded something (ADR 0011 §6). */
  issues: z.number().nullish(),
  components: z.number().nullish(),
  /** Edits and comments stored on a CR but not re-read: its questions had closed (ADR 0011 §5). */
  stored: z.array(EntrySchema).nullish(),
  /** Held issues the last checks made CRs from, kept 10 min (ADR 0011 §6). */
  released: z.array(EntrySchema).nullish(),
  /** A database table's read (ADR 0013 §6): its counts, and a failure's code, which the page words
   * (`schema_changed` may sit on an `ok` read: a simulation found a column gone). */
  columns: z.number().nullish(),
  rows_estimate: z.number().nullish(),
  error_code: z.string().nullish(),
});
export type ResourceRead = z.infer<typeof ReadSchema>;

/** Which issues become CRs (ADR 0011 §4): `since`, `matches` and `saved_by` are the server's. */
const IntakeSchema = z.object({
  filter: z.string(),
  since: z.string().nullish(),
  matches: z.number().nullish(),
  saved_by: z.string().nullish(),
});
export type Intake = z.infer<typeof IntakeSchema>;

const ScopeSchema = z.object({
  all: z.boolean(),
  resources: z.array(z.string()).default([]),
  /** A tickets connection's rule; none: its issues are read for context only. */
  intake: IntakeSchema.nullish(),
  /** A database connection's personal-data marks: the admin's overrides of the suggestion only. */
  marks: z
    .array(z.object({ table: z.string(), column: z.string(), sensitive: z.boolean() }))
    .optional(),
});
export type Scope = z.infer<typeof ScopeSchema>;
export type Mark = NonNullable<Scope["marks"]>[number];

/** A credentials connection's details (ADR 0013 §9), admins only: never a secret. */
const CredentialsSchema = declared<Schemas["CredentialsOut"]>()(
  z.object({
    /** What the admin gave: engine, host, port, database, user, tls. */
    config: z.record(z.string(), z.unknown()),
    ca_set: z.boolean(),
    server_version: z.string().nullable(),
    /** Codes the page words, such as `create_on_schema`. */
    warnings: z.array(z.string()),
    secrets_set: z.object({ by: z.string(), at: z.string() }).nullable(),
    file: z
      .object({
        name: z.string(),
        size: z.number(),
        uploaded_by: z.string(),
        uploaded_at: z.string(),
      })
      .nullable(),
    /** Why the last health check failed, as a code. */
    health_code: z.string().nullable(),
    /** For `role_can_write`: the write privileges found. */
    privileges: z.array(z.string()),
  }),
);
export type Credentials = z.infer<typeof CredentialsSchema>;

// `sync` is declared as free-form JSON (ADR 0002 §7 gives its shape), so it's checked at runtime only.
export const ConnectionSchema = declared<Omit<Schemas["ConnectionOut"], "sync">>()(
  z.object({
    id: z.string(),
    project_id: z.string(),
    plugin_id: z.string(),
    plugin_version: z.string(),
    /** The authorizing user in the system (GitHub login, Anaplan email). Admins only. */
    account: z.string().nullable(),
    scopes: z.array(z.string()),
    manage_url: z.string().nullable(),
    health: z.enum(["ok", "failed", "needs_reconnect"]).nullable(),
    health_detail: z.string(),
    checked_at: z.string().nullable(),
    /** Admins only: everything the sign-in can read. */
    resources: z.array(ResourceSchema).nullable(),
    resources_at: z.string().nullable(),
    /** The INCEPTIQ login that connected it. */
    created_by: z.string(),
    created_at: z.string(),
    /** Where the sign-in reads: the tenant, or the accounts a GitHub app is installed on
     * ("kestrel-co, kestrel-labs"). Admins only: never a client's (ADR 0003 §5). Shown without
     * "https://": Jira's sites come as URLs, and the host is what an admin checks. */
    tenant: z
      .string()
      .nullable()
      .transform((t) => t?.split(", ").map(host).join(", ") ?? null),
    /** Someone asked an admin to reconnect it; everyone in the project sees who and when. */
    reconnect_request: z.object({ by: z.string(), at: z.string() }).nullable(),
    scope: ScopeSchema,
    enabled: z.boolean(),
    sync: z
      .object({ resources: z.record(z.string(), ReadSchema).default({}) })
      .nullish()
      .transform((sync) => sync ?? { resources: {} }),
    /** In the scope, but the sign-in can no longer read them. */
    missing: z.array(z.string()),
    /** How it was connected, sent to everyone: a sign-in on the vendor, or a form an admin filled
     * (a database's details, a pasted token; ADR 0019 §1). */
    via: z.enum(["sign_in", "credentials"]),
    credentials: CredentialsSchema.nullish(),
  }),
);
export type Connection = z.infer<typeof ConnectionSchema>;

const enc = encodeURIComponent;
const base = (projectId: string) => `/api/projects/${enc(projectId)}`;

export const fetchManifests = () => api("/api/integrations", z.array(IntegrationSchema));

export const fetchConnections = (projectId: string) =>
  api(`${base(projectId)}/connections`, z.array(ConnectionSchema));

/** Admin: checks health and re-reads the grant on the vendor. A dead sign-in answers 409
 * `reconnect_needed` and is stored as `needs_reconnect`. */
export const refreshConnection = (projectId: string, id: string) =>
  api(`${base(projectId)}/connections/${enc(id)}/refresh`, ConnectionSchema, { method: "POST" });

/** Admin: the project's scope on its connection, and whether it's on. `dry_run` only checks the
 * intake filter with the vendor and answers with its match count (422: the vendor's words). */
export const putConnection = (
  projectId: string,
  id: string,
  body: Omit<Schemas["ScopeIn"], "dry_run"> & Partial<Pick<Schemas["ScopeIn"], "dry_run">>,
) => api(`${base(projectId)}/connections/${enc(id)}`, ConnectionSchema, { method: "PUT", body });

// Only an https: URL becomes a link out.
const HeldSchema = declared<Schemas["HeldIssue"]>()(
  z.object({
    resource: z.string(),
    key: z.string(),
    summary: z.string(),
    url: HttpsUrl,
    reporter_name: z.string().nullable(),
    /** Admins only: what "This is…" saves to the person's identities. */
    reporter_account: z.string().nullable(),
    reason: z.string(),
    held_since: z.string().nullable(),
  }),
);
export type HeldIssue = z.infer<typeof HeldSchema>;

/** A tickets connection's issues waiting for an owner (ADR 0011 §6); empty for any other. */
export const fetchHeld = (projectId: string, id: string) =>
  api(`${base(projectId)}/connections/${enc(id)}/held`, z.array(HeldSchema));

/** Admin: deletes our row and its tokens; nothing is revoked at the vendor. */
export const deleteConnection = (projectId: string, id: string) =>
  apiSend(`${base(projectId)}/connections/${enc(id)}`, { method: "DELETE" });

/** "Ask an admin to reconnect": records who asked and when (asking again updates it); 204. Only while the
 * connection needs reconnecting. */
export const requestReconnect = (projectId: string, id: string) =>
  apiSend(`${base(projectId)}/connections/${enc(id)}/reconnect-request`, { method: "POST" });

const SyncOutSchema = declared<Schemas["SyncOut"]>()(
  z.object({ queued: z.array(z.string()), already: z.array(z.string()) }),
);

/** Admins and editors: read these repos or models again; 202 with what was queued, and what already
 * was. 409 when the connection is off, holds nothing to sync, or needs a reconnect. */
export const syncConnection = (projectId: string, id: string, refs: string[]) =>
  api(`${base(projectId)}/connections/${enc(id)}/sync`, SyncOutSchema, {
    method: "POST",
    body: { refs },
  });

// Only an https: URL is a place to send the browser (lib/navigate.ts).
const ConnectStartedSchema = declared<Schemas["ConnectStarted"]>()(
  z.object({ redirect_url: HttpsUrl }),
);

/** Admin: connect or reconnect. The page then leaves for `redirect_url`, the vendor's sign-in. */
export const startConnect = (projectId: string, pluginId: string) =>
  api(`${base(projectId)}/integrations/${enc(pluginId)}/connect`, ConnectStartedSchema, {
    method: "POST",
  });
