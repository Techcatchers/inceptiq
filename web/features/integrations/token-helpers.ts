// Pure logic for a token pasted beside the sign-in (ADR 0019 §1, §11): whether a plugin offers one,
// where its form is, what a refused save says, and how a token row reads on its page. A row's route
// is the API's `via`, sent to everyone; why a check failed is `credentials.health_code`, sent to
// admins only. The words are the catalog's. No React.
import { ApiError } from "@/lib/api/client";
import type { Connection, Manifest } from "./api";
import { CATALOG, type TokenCopy } from "./catalog";
import { problemOf } from "./database-api";
import { connectHref } from "./helpers";

/** The plugin's token words, when the catalog has them. */
export const tokenCopy = (pluginId: string): TokenCopy | undefined =>
  CATALOG.find((e) => e.id === pluginId)?.token;

/** The catalog words a token, and the manifest takes one (`fallback_auth: "api_key"`). Until the
 * manifests load, the catalog decides, so the link doesn't appear late and move the card. */
export function offersToken(pluginId: string, manifests: Manifest[] | undefined): boolean {
  if (!tokenCopy(pluginId)) return false;
  const manifest = manifests?.find((m) => m.id === pluginId);
  return !manifest || manifest.fallback_auth === "api_key";
}

/** The deployment offers the plugin's sign-in. Until the manifests load it's assumed, as above. */
export function signsIn(pluginId: string, manifests: Manifest[] | undefined): boolean {
  return manifests?.find((m) => m.id === pluginId)?.sign_in ?? true;
}

/** The sign-in step with its token form in place of the sign-in. */
export const tokenHref = (pluginId: string) => `${connectHref(pluginId, "signin")}&with=token`;

/** A row connected by a pasted token, for every role. */
export const isTokenRow = (c: Connection) =>
  c.via === "credentials" && Boolean(tokenCopy(c.plugin_id));

/** The organization the token reads, as stored. */
export function tokenAccount(c: Connection): string | null {
  const key = tokenCopy(c.plugin_id)?.account.key;
  const value = key ? c.credentials?.config[key] : null;
  return typeof value === "string" ? value : null;
}

/** Why a token row's last check failed: the token was refused, or the vendor didn't answer (any
 * other code). `unknown` for non-admins, who aren't sent the code. Null when it didn't fail, or for
 * a sign-in's row, which has the reconnect banner. */
export function tokenProblem(c: Connection): "refused" | "unanswered" | "unknown" | null {
  if (c.health !== "failed" || !isTokenRow(c)) return null;
  if (!c.credentials) return "unknown";
  return c.credentials.health_code === "auth_refused" ? "refused" : "unanswered";
}

export type TokenField = "account" | "secret";

/** What a failed save says: inline under a field, or in the form's banner. */
export type TokenRefusal = { at: TokenField; message: string } | { at: "banner"; message: string };

const OTHER = "INCEPTIQ couldn't save the token. Reload the page and try again; nothing was saved.";

/** A refused save in the catalog's words: never the server's text. */
export function tokenRefusal(error: unknown, copy: TokenCopy): TokenRefusal {
  const problem = problemOf(error);
  if (!problem) {
    if (error instanceof ApiError) return { at: "banner", message: OTHER };
    return {
      at: "banner",
      message: "INCEPTIQ couldn't be reached. Check your connection and try again.",
    };
  }
  if (problem.reason === "auth_refused") return { at: "banner", message: copy.refused };
  if (problem.reason === "unreachable") return { at: "banner", message: copy.unreachable };
  if (problem.reason === "invalid_field" && problem.fields.includes(copy.account.key)) {
    return { at: "account", message: copy.unknownAccount };
  }
  if (problem.reason === "invalid_field" && problem.fields.includes(copy.secret.key)) {
    return { at: "banner", message: copy.refused };
  }
  return { at: "banner", message: OTHER };
}

/** A blank field, before anything is sent. */
export function missingToken(
  values: { account: string; secret: string },
  copy: TokenCopy,
): TokenRefusal | null {
  if (!values.account.trim()) {
    return { at: "account", message: `Enter the ${copy.account.label.toLowerCase()}.` };
  }
  if (!values.secret.trim()) {
    return { at: "secret", message: `Paste the ${copy.secret.label.toLowerCase()}.` };
  }
  return null;
}
