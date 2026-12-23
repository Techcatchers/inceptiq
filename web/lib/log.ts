// Client logging (PRD 16 §6): never console. Errors go to FastAPI's POST /api/client-logs, which logs
// them as `ui.client_error` with `service: web`. Fire and forget: a failed log never breaks the page.
import { apiFetch } from "@/lib/api/fetch";

export function logClientError(error: unknown, where: string): void {
  const err = error instanceof Error ? error : new Error(String(error));
  const body = {
    event: "ui.client_error",
    message: err.message,
    stack: err.stack?.slice(0, 4000),
    where,
    route: window.location.pathname, // the path only: query strings can carry IDs
  };
  void apiFetch("/api/client-logs", {
    method: "POST",
    keepalive: true,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  }).catch(() => undefined);
}
