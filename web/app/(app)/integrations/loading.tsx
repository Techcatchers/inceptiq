import { OverviewSkeleton } from "@/features/integrations/components/Overview.skeleton";
import { Page } from "@/ui/page";

export default function Loading() {
  return (
    <Page width="wide" busy>
      <OverviewSkeleton />
    </Page>
  );
}
