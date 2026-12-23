"use client";

// The app frame (approved screen 2): the top bar on the card tone over the paper page, where the cards sit
// (the card system, 12 Nov 2026). If the org or projects can't load, the bar says so and offers a retry.
// `banner` is a project-wide notice under the top bar, passed in by the route layout (the integrations
// feature's reconnect banner), so the frame doesn't reach into features it doesn't own.
import type { ReactNode } from "react";
import { messageOf } from "@/lib/api/client";
import { combine } from "@/lib/query";
import { ErrorAlert } from "@/ui/error-alert";
import { useOrg, useProjects } from "@/features/profile/hooks";
import { TopBar } from "./TopBar";

export function AppFrame({ children, banner }: { children: ReactNode; banner?: ReactNode }) {
  const org = useOrg();
  const projects = useProjects();
  const { failure } = combine([org, projects]);
  return (
    <div className="bg-canvas min-h-screen">
      <a
        href="#main"
        className="bg-card border-border-strong sr-only z-50 rounded-md border px-3 py-2 focus:not-sr-only focus:fixed focus:top-4 focus:left-4"
      >
        Skip to content
      </a>
      <header className="bg-card border-hairline relative z-10 border-b">
        <TopBar />
      </header>
      {failure && (
        <div className="max-w-shell mx-auto px-4 pt-4 sm:px-6">
          <ErrorAlert
            tone="warning"
            title="Your organisation didn't load"
            message={messageOf(failure.error)}
            onRetry={failure.retry}
          >
            The page below may be missing its projects until it does.
          </ErrorAlert>
        </div>
      )}
      {banner}
      <main id="main" tabIndex={-1} className="outline-none">
        {children}
      </main>
    </div>
  );
}
