// A database connection's own calls (ADR 0013 §2, §6): the credentials form, sent as multipart (saving
// is the test, nothing is stored on a refusal), and the indexed tables. Shapes are validated at the
// boundary; a refusal's codes are read from the problem body, never its text.
import { z } from "zod";
import { api, ApiError, declared, type Schemas } from "@/lib/api/client";
import { ConnectionSchema } from "./api";
import type { Problem } from "./database-refusals";

const enc = encodeURIComponent;

const ColumnSchema = declared<Schemas["ColumnOut"]>()(
  z.object({
    name: z.string(),
    type: z.enum(["int", "decimal", "str", "date", "datetime", "bool", "other"]),
    db_type: z.string(),
    nullable: z.boolean(),
    comment: z.string().nullable(),
    references: z.object({ table: z.string(), column: z.string() }).nullable(),
    enum: z.array(z.string()).nullable(),
    /** The code list; never for a marked column. */
    values: z.array(z.string()).nullable(),
    /** Marked as personal data: the admin's mark, else the suggestion. */
    sensitive: z.boolean(),
    suggested: z.boolean(),
  }),
);
export type Column = z.infer<typeof ColumnSchema>;

const TableSchema = declared<Schemas["TableOut"]>()(
  z.object({
    ref: z.string(),
    name: z.string(),
    rows_estimate: z.number().nullable(),
    /** Admins only: columns, marks, code lists and 5 sample rows, as read. */
    detail: z
      .object({
        schema: z.string(),
        view: z.boolean(),
        comment: z.string().nullable(),
        primary_key: z.array(z.string()),
        columns: z.array(ColumnSchema),
        sample: z.array(
          z.record(z.string(), z.union([z.string(), z.number(), z.boolean(), z.null()])),
        ),
      })
      .nullable(),
  }),
);
export type Table = z.infer<typeof TableSchema>;
export type TableDetail = NonNullable<Table["detail"]>;

/** The in-scope tables as last read; empty before the first read. */
export const fetchTables = (projectId: string, connectionId: string) =>
  api(
    `/api/projects/${enc(projectId)}/connections/${enc(connectionId)}/tables`,
    z.array(TableSchema),
  );

/** Admin: connect, or edit the details. A blank password and no file keep the stored ones. */
/** The credentials form's multipart parts. */
export interface CredentialParts {
  config: Record<string, unknown>;
  secrets: Record<string, string>;
  file: File | null;
}

export function postCredentials(projectId: string, pluginId: string, parts: CredentialParts) {
  const form = new FormData();
  form.append("config", JSON.stringify(parts.config));
  if (Object.keys(parts.secrets).length > 0) form.append("secrets", JSON.stringify(parts.secrets));
  if (parts.file) form.append("file", parts.file, parts.file.name);
  return api(
    `/api/projects/${enc(projectId)}/connections/${enc(pluginId)}/credentials`,
    ConnectionSchema,
    { method: "POST", body: form },
  );
}

const ProblemSchema = z
  .object({
    type: z.literal("credentials_refused"),
    reason: z.string(),
    code: z.string().nullish(),
    privileges: z.array(z.string()).default([]),
    errors: z.array(z.object({ field: z.string() })).default([]),
  })
  .transform((p): Problem => ({
    reason: p.reason,
    code: p.code ?? null,
    privileges: p.privileges,
    fields: p.errors.map((e) => e.field),
  }));

/** A 422 `credentials_refused`'s codes, or null for any other failure. */
export function problemOf(error: unknown): Problem | null {
  if (!(error instanceof ApiError) || error.status !== 422) return null;
  const parsed = ProblemSchema.safeParse(error.body);
  return parsed.success ? parsed.data : null;
}

/** The API's 413: the file is over 20 MB. */
export const isTooBig = (error: unknown) => error instanceof ApiError && error.status === 413;
