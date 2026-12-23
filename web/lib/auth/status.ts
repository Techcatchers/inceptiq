// The /api/auth/status contract (PRD 06 §5), validated at the boundary, and the pure mapping from it
// to what AuthGate shows.
import { z } from "zod";

const RoleSchema = z.enum(["viewer", "editor", "admin"]);
type Role = z.infer<typeof RoleSchema>;

/** The app role in words, wherever a person's role is shown. */
export const ROLE_LABEL: Record<Role, string> = {
  admin: "Admin",
  editor: "Editor",
  viewer: "Viewer",
};

export const AuthStatusSchema = z.object({
  enabled: z.boolean(),
  mode: z.enum(["builtin", "custom"]).default("builtin"),
  authenticated: z.boolean().default(false),
  user: z.string().nullish(),
  role: RoleSchema.nullish(),
  loginUrl: z.string().nullish(),
  logoutUrl: z.string().nullish(),
});
export type AuthStatus = z.infer<typeof AuthStatusSchema>;

export interface Identity {
  user: string;
  role: Role;
}

export type Session =
  | { kind: "open" } // auth disabled (development only): everything is allowed
  | { kind: "signed-in"; identity: Identity }
  | { kind: "login" } // built-in auth, no valid token: show the form
  | { kind: "forbidden" } // vendor session is valid, but no group maps to a role
  | { kind: "redirect"; url: string } // vendor auth, not signed in
  | { kind: "error"; message: string };

export function deriveSession(status: AuthStatus): Session {
  if (!status.enabled) return { kind: "open" };
  if (status.authenticated && status.user && status.role) {
    const { user, role } = status;
    return { kind: "signed-in", identity: { user, role } };
  }
  if (status.mode === "builtin") return { kind: "login" };
  if (status.authenticated) return { kind: "forbidden" };
  if (status.loginUrl) return { kind: "redirect", url: status.loginUrl };
  return { kind: "error", message: "Custom auth is on, but no loginUrl is configured." };
}
