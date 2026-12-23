import { describe, expect, it } from "vitest";
import { subject } from "@casl/ability";
import { defineAbilityFor } from "./ability";
import type { Identity } from "./status";

const person = (role: Identity["role"], user = "eli"): Identity => ({
  user,
  role,
});
const cr = (createdBy: string) => subject("ChangeRequest", { createdBy });

describe("defineAbilityFor", () => {
  it("allows everything when auth is disabled, and for admins", () => {
    for (const ability of [defineAbilityFor(null), defineAbilityFor(person("admin"))]) {
      expect(ability.can("edit", "Settings")).toBe(true);
      expect(ability.can("delete", cr("someone"))).toBe(true);
    }
  });

  it("lets editors edit everything except admin-only areas", () => {
    const ability = defineAbilityFor(person("editor"));
    expect(ability.can("edit", "ChangeRequest")).toBe(true);
    expect(ability.can("edit", "Approval")).toBe(true);
    for (const area of ["Settings", "Integration", "Project"] as const) {
      expect(ability.can("edit", area)).toBe(false);
    }
  });

  it("lets editors delete only what they created", () => {
    const ability = defineAbilityFor(person("editor", "eli"));
    expect(ability.can("delete", cr("eli"))).toBe(true);
    expect(ability.can("delete", cr("ada"))).toBe(false);
  });

  it("keeps viewers read-only", () => {
    const ability = defineAbilityFor(person("viewer"));
    expect(ability.can("read", "Contract")).toBe(true);
    expect(ability.can("edit", "ChangeRequest")).toBe(false);
    expect(ability.can("delete", cr("eli"))).toBe(false);
  });
});
