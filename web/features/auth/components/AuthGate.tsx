"use client";

// Wrap the app in it once, in app/layout.tsx (PRD 12 §8).
import { useMemo, type ReactNode } from "react";
import { defineAbilityFor } from "@/lib/auth/ability";
import { AbilityProvider } from "@/lib/auth/can";
import { IdentityContext } from "@/lib/auth/identity";
import { logout } from "@/lib/auth/logout";
import { useAuthSession } from "../useAuthSession";
import { Forbidden403 } from "./Forbidden403";
import { LoginForm } from "./LoginForm";

function statusScreen(text: string, role?: "alert") {
  return (
    <main className="bg-canvas flex min-h-screen items-center justify-center">
      <p role={role} className="text-body text-ink-muted">
        {text}
      </p>
    </main>
  );
}

export function AuthGate({ children }: { children: ReactNode }) {
  const { session, login } = useAuthSession();
  const identity = session?.kind === "signed-in" ? session.identity : null;
  const ability = useMemo(() => defineAbilityFor(identity), [identity]);

  if (!session) return statusScreen("Checking your session…");
  if (session.kind === "redirect") return statusScreen("Redirecting to sign in…");
  if (session.kind === "error") return statusScreen(session.message, "alert");
  if (session.kind === "login") return <LoginForm onSubmit={login} />;
  if (session.kind === "forbidden") return <Forbidden403 onSignOut={() => void logout()} />;
  return (
    <IdentityContext value={identity}>
      <AbilityProvider value={ability}>{children}</AbilityProvider>
    </IdentityContext>
  );
}
