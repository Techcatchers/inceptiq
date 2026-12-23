"use client";

// /settings/profile/: admin only. The page header, the
// organisation card (which saves itself), then the current project's people as the focus card. Each
// loads on its own. Editors and viewers see why they can't edit it.
import { messageOf } from "@/lib/api/client";
import { useCanEdit } from "@/lib/auth/can";
import { useIdentity } from "@/lib/auth/identity";
import { Banner } from "@/ui/banner";
import { ErrorAlert } from "@/ui/error-alert";
import { Page, PageHeader } from "@/ui/page";
import { ownerName } from "../helpers";
import { useCurrentProject, useLogoUrl, useOrg } from "../hooks";
import { OrgCard } from "./OrgCard";
import { OrgCardSkeleton } from "./OrgCard.skeleton";
import { PeopleCard } from "./PeopleCard";

const TITLE = "Business profile";
const META = "Your organisation, and who answers for each project.";

function orgSection(org: ReturnType<typeof useOrg>, logo: string | null) {
  if (org.isError) {
    return (
      <ErrorAlert
        title="Your organisation didn't load"
        message={messageOf(org.error)}
        onRetry={() => void org.refetch()}
      />
    );
  }
  if (org.data === undefined) {
    return (
      <div aria-busy="true">
        <OrgCardSkeleton />
        <p className="sr-only">Loading your organisation…</p>
      </div>
    );
  }
  return <OrgCard org={org.data} storedLogo={logo} />;
}

export function ProfilePage() {
  const canEdit = useCanEdit("Settings");
  const identity = useIdentity();
  const org = useOrg();
  const logo = useLogoUrl(Boolean(org.data?.has_logo));
  const { project } = useCurrentProject();
  const owner = project && ownerName(project);

  if (!canEdit) {
    return (
      <Page width="form">
        <h1 className="text-headline font-semibold">{TITLE}</h1>
        <Banner tone="neutral" title="Only admins edit the business profile">
          <p>Ask an admin to change the organisation, its people or their departments.</p>
          {project && owner && (
            <p>
              Questions about {project.name}? Ask its owner, {owner}.
            </p>
          )}
        </Banner>
      </Page>
    );
  }

  return (
    <Page width="form">
      <PageHeader title={TITLE} meta={META} />
      {orgSection(org, logo)}
      <PeopleCard me={identity?.user ?? null} />
    </Page>
  );
}
