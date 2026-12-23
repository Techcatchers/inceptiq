// Render a feature inside what the app frame provides: queries (no retries, so failures show at once),
// the signed-in identity, and its ability. `role: null` is auth disabled (everything allowed).
import { render } from "@testing-library/react";
import type { ReactNode } from "react";
import { defineAbilityFor } from "@/lib/auth/ability";
import { AbilityProvider } from "@/lib/auth/can";
import { IdentityContext } from "@/lib/auth/identity";
import type { Identity } from "@/lib/auth/status";
import { QueryProvider } from "@/lib/query";

export function renderApp(
  ui: ReactNode,
  {
    role = "admin",
    user = "sofia.lindqvist",
  }: { role?: Identity["role"] | null; user?: string } = {},
) {
  const identity = role ? { user, role } : null;
  return render(
    <QueryProvider retry={false}>
      <IdentityContext value={identity}>
        <AbilityProvider value={defineAbilityFor(identity)}>{ui}</AbilityProvider>
      </IdentityContext>
    </QueryProvider>,
  );
}
