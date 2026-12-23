import { SourcesTabSkeleton } from "@/features/knowledge/components/SourcesTab.skeleton";
import { Page } from "@/ui/page";

export default function Loading() {
  return (
    <Page width="wide" busy>
      <SourcesTabSkeleton />
    </Page>
  );
}
