"use client";

// The one CASL entry point the app imports. @casl/react v7 has a
// single built-in context: <AbilityProvider value={ability}> above, <Can I="approve" this={...}> below.
import { AbilityProvider, Can, useAbility } from "@casl/react";
import { subject } from "@casl/ability";
import type { AppAbility, SubjectName } from "./ability";

/** @public */
export { AbilityProvider, Can, subject };

/** Whether the signed-in user may edit an area: `useCanEdit("Integration")` is true for admins only. */
export function useCanEdit(area: SubjectName): boolean {
  return useAbility<AppAbility>().can("edit", area);
}
