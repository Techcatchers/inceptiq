import { ProfilePageSkeleton } from "@/features/profile/components/ProfilePage.skeleton";
import { Page } from "@/ui/page";

export default function Loading() {
  return (
    <Page width="form" busy>
      <ProfilePageSkeleton />
    </Page>
  );
}
