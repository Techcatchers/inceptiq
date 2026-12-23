import { renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { describe, expect, it } from "vitest";
import { defineAbilityFor } from "./ability";
import { AbilityProvider, useCanEdit } from "./can";

const as = (role: "admin" | "editor" | "viewer" | null) =>
  function Wrapper({ children }: { children: ReactNode }) {
    const identity = role ? { user: "u", role } : null;
    return <AbilityProvider value={defineAbilityFor(identity)}>{children}</AbilityProvider>;
  };

describe("useCanEdit", () => {
  it("lets admins (and auth-off development) edit the admin-only areas", () => {
    expect(
      renderHook(() => useCanEdit("Integration"), { wrapper: as("admin") }).result.current,
    ).toBe(true);
    expect(renderHook(() => useCanEdit("Settings"), { wrapper: as(null) }).result.current).toBe(
      true,
    );
  });

  it("keeps editors and viewers out of them", () => {
    expect(
      renderHook(() => useCanEdit("Integration"), { wrapper: as("editor") }).result.current,
    ).toBe(false);
    expect(renderHook(() => useCanEdit("Project"), { wrapper: as("viewer") }).result.current).toBe(
      false,
    );
  });
});
