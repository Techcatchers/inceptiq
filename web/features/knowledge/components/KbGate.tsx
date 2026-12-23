// /knowledge/ before its data: the "For admins only" card for anyone but an admin, a skeleton while
// the projects load, or Home's ask when none is chosen.
import { NeedsProject } from "@/ui/needs-project";
import { Page, PageHeader } from "@/ui/page";
import { AdminOnly } from "./AdminOnly";
import { SourcesTabSkeleton } from "./SourcesTab.skeleton";

export function KbGate({
  admin,
  pending,
  projectName,
}: {
  admin: boolean;
  pending: boolean;
  projectName: string | null;
}) {
  const state = !admin ? "admins" : pending ? "loading" : "project";
  return (
    <Page width="flow" busy={state === "loading"}>
      <PageHeader title="Knowledge base" />
      {state === "admins" && <AdminOnly projectName={projectName} />}
      {state === "loading" && <SourcesTabSkeleton />}
      {state === "project" && <NeedsProject noun="Knowledge base entries" />}
    </Page>
  );
}
