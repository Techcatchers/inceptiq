import type { Metadata } from "next";
import { Suspense } from "react";
import { IntegrationsPage } from "@/features/integrations/components/IntegrationsPage";
import { OverviewSkeleton } from "@/features/integrations/components/Overview.skeleton";
import { Page } from "@/ui/page";

export const metadata: Metadata = { title: "Integrations · INCEPTIQ" };

// useSearchParams needs a Suspense boundary in a static export (PRD 12 §5).
export default function Integrations() {
  return (
    <Suspense
      fallback={
        <Page width="wide" busy>
          <OverviewSkeleton />
        </Page>
      }
    >
      <IntegrationsPage />
    </Suspense>
  );
}
