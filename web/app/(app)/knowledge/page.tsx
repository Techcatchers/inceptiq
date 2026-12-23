import type { Metadata } from "next";
import { Suspense } from "react";
import { KnowledgePage } from "@/features/knowledge/components/KnowledgePage";
import { SourcesTabSkeleton } from "@/features/knowledge/components/SourcesTab.skeleton";
import { Page } from "@/ui/page";

export const metadata: Metadata = { title: "Knowledge base · INCEPTIQ" };

// useSearchParams needs a Suspense boundary in a static export (PRD 12 §5).
export default function Knowledge() {
  return (
    <Suspense
      fallback={
        <Page width="wide" busy>
          <SourcesTabSkeleton />
        </Page>
      }
    >
      <KnowledgePage />
    </Suspense>
  );
}
