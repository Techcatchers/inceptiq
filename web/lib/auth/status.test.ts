import { describe, expect, it } from "vitest";
import { AuthStatusSchema, deriveSession } from "./status";

const status = (raw: object) => AuthStatusSchema.parse(raw);

describe("deriveSession", () => {
  it("is open when auth is disabled", () => {
    expect(deriveSession(status({ enabled: false }))).toEqual({ kind: "open" });
  });

  it("signs in with the user and their app role", () => {
    const session = deriveSession(
      status({
        enabled: true,
        authenticated: true,
        user: "priya",
        role: "editor",
      }),
    );
    expect(session).toEqual({
      kind: "signed-in",
      identity: { user: "priya", role: "editor" },
    });
  });

  it("shows the built-in form when there's no valid token", () => {
    expect(deriveSession(status({ enabled: true, mode: "builtin" }))).toEqual({ kind: "login" });
  });

  it("is forbidden when a vendor session maps to no role", () => {
    const raw = { enabled: true, mode: "custom", authenticated: true, user: "sam", role: null };
    expect(deriveSession(status(raw))).toEqual({ kind: "forbidden" });
  });

  it("redirects to the vendor login when not signed in", () => {
    const raw = { enabled: true, mode: "custom", loginUrl: "/vendor/login" };
    expect(deriveSession(status(raw))).toEqual({ kind: "redirect", url: "/vendor/login" });
  });

  it("fails loudly when custom auth has no loginUrl", () => {
    expect(deriveSession(status({ enabled: true, mode: "custom" })).kind).toBe("error");
  });
});

describe("AuthStatusSchema", () => {
  it("rejects an unknown role and a missing enabled flag", () => {
    expect(AuthStatusSchema.safeParse({ enabled: true, role: "owner" }).success).toBe(false);
    expect(AuthStatusSchema.safeParse({ mode: "builtin" }).success).toBe(false);
  });
});
