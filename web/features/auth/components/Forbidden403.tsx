"use client";

// A valid vendor session whose groups map to no role. Signing out runs the shared
// logout(), which revokes the vendor session when a logout URL is configured.
import { Button } from "@/ui/button";
import { Card } from "@/ui/card";

export function Forbidden403({ onSignOut }: { onSignOut: () => void }) {
  return (
    <main className="bg-canvas flex min-h-screen items-center justify-center">
      <Card className="w-full max-w-md p-8 text-center">
        <h1 className="text-title text-ink font-semibold">No access</h1>
        <p className="text-body text-ink-muted mt-2">
          You&apos;re signed in, but your account isn&apos;t in a group with access to INCEPTIQ. Ask
          your administrator, or sign in with a different account.
        </p>
        <Button variant="primary" onPress={onSignOut} className="mt-6 w-full">
          Sign in with a different account
        </Button>
      </Card>
    </main>
  );
}
