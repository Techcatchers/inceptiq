// The typed JSON client feature api.ts modules call (PRD 12 §7). Responses are validated with zod at
// the boundary, and each schema is tied to its generated type (`declared`), so a backend shape change
// fails the typecheck instead of a page.
import type { z } from "zod";
import { apiFetch, errorDetail } from "./fetch";
import type { components } from "./schema";

/** The API's declared shapes, generated from FastAPI's OpenAPI (`make gen-api`). */
export type Schemas = components["schemas"];

/**
 * Returns the schema unchanged, and compiles only if every value the API declares parses with it:
 * `const OrgSchema = declared<Schemas["Org"]>()(z.object({ ... }))`.
 */
// eslint-disable-next-line @typescript-eslint/no-unnecessary-type-parameters -- a phantom type: the check is the point
export function declared<Declared>() {
  return <S extends z.ZodType>(schema: S & (Declared extends z.input<S> ? unknown : never)): S =>
    schema;
}

/** A failed response: the HTTP status, the backend's `detail` as the message, its RFC 9457
 * problem `type` when it sent one (e.g. "reconnect_needed"), and the parsed body, for a feature that
 * reads a problem's extension members (validated there, with zod). */
export class ApiError extends Error {
  /** The response's parsed JSON, set where it's thrown; null when it had none. */
  body: unknown = null;

  constructor(
    readonly status: number,
    message: string,
    readonly type: string | null = null,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

interface Send {
  method: "PUT" | "POST" | "PATCH" | "DELETE";
  /** JSON-encoded, unless it's a Blob (a file upload goes as is, with its own type) or FormData
   * (multipart: the browser sets the type and its boundary). */
  body?: unknown;
  /** Extra request headers, e.g. `Idempotency-Key`. */
  headers?: Record<string, string>;
}

function init(send?: Send): RequestInit {
  if (!send) return {};
  const extra = send.headers ?? {};
  if (send.body === undefined) return { method: send.method, headers: extra };
  if (send.body instanceof FormData)
    return { method: send.method, body: send.body, headers: extra };
  if (send.body instanceof Blob) {
    return {
      method: send.method,
      body: send.body,
      headers: { "Content-Type": send.body.type, ...extra },
    };
  }
  return {
    method: send.method,
    body: JSON.stringify(send.body),
    headers: { "Content-Type": "application/json", ...extra },
  };
}

async function call(path: string, send?: Send): Promise<Response> {
  const response = await apiFetch(path, init(send));
  if (!response.ok) {
    const body: unknown = await response
      .clone()
      .json()
      .catch(() => null);
    const type =
      body && typeof body === "object" && "type" in body && typeof body.type === "string"
        ? body.type
        : null;
    const error = new ApiError(
      response.status,
      await errorDetail(response, "The request failed"),
      type,
    );
    error.body = body;
    throw error;
  }
  return response;
}

/** GET (or send) and parse the JSON response. Throws ApiError, or zod's error on a shape mismatch. */
export async function api<S extends z.ZodType>(
  path: string,
  schema: S,
  send?: Send,
): Promise<z.infer<S>> {
  const response = await call(path, send);
  return schema.parse(await response.json());
}

/** Send, and expect no body back (204). */
export async function apiSend(path: string, send: Send): Promise<void> {
  await call(path, send);
}

/** The message to show for any thrown error. */
export function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : "Something went wrong.";
}
