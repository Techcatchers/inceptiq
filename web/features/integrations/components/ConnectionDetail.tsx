"use client";

// One of the project's connections (approved OAuth delta, screen 4). Admins re-check it on the vendor
// when the page opens, and again from "Check again" if that failed, and get its actions; everyone else
// sees the stored check, read-only. With no project chosen in this tab (and more than one), it asks
// for one on Home first.
import { messageOf } from "@/lib/api/client";
import { useCanEdit } from "@/lib/auth/can";
import { Banner } from "@/ui/banner";
import { ButtonLink } from "@/ui/button";
import { NeedsProject } from "@/ui/needs-project";
import { Page, PageHeader } from "@/ui/page";
import { useCurrentProject } from "@/features/profile/hooks";
import { useConnections } from "../hooks";
import { ConnectionDetailSkeleton } from "./ConnectionDetail.skeleton";
import { ConnectionView } from "./ConnectionView";

const back = (
  <ButtonLink variant="secondary" href="/integrations/">
    Back to Integrations
  </ButtonLink>
);

export function ConnectionDetail({ id, updated }: { id: string; updated: boolean }) {
  const isAdmin = useCanEdit("Integration");
  const { project, pending: projectsPending, needsChoice } = useCurrentProject();
  const connections = useConnections(project?.id, isAdmin, { follow: true });

  if (connections.isError) {
    return (
      <Page width="flow">
        <h1 className="text-headline font-semibold">Connection</h1>
        <Banner tone="danger" title="The connection didn't load" actions={back}>
          <p>{messageOf(connections.error)}</p>
        </Banner>
      </Page>
    );
  }
  if (projectsPending || (project && !connections.data)) {
    return (
      <Page width="flow" busy>
        <ConnectionDetailSkeleton />
        <p className="sr-only">Loading the connection…</p>
      </Page>
    );
  }
  if (needsChoice) {
    return (
      <Page width="flow">
        <PageHeader title="Connection" />
        <NeedsProject noun="Integrations" />
      </Page>
    );
  }
  const connection = connections.data?.rows.find((c) => c.id === id);
  if (!project || !connection) {
    return (
      <Page width="flow">
        <h1 className="text-headline font-semibold">Connection</h1>
        <Banner tone="neutral" title="This connection isn't here any more" actions={back}>
          <p>
            It may have been disconnected, or it belongs to another project. Integrations lists what
            this project uses now.
          </p>
        </Banner>
      </Page>
    );
  }
  return (
    <ConnectionView
      project={project}
      connection={connection}
      isAdmin={isAdmin}
      stale={connections.data?.stale.includes(id) ?? false}
      updated={updated}
      onCheckAgain={async () => {
        const { data } = await connections.refetch();
        return Boolean(data && !data.stale.includes(id));
      }}
      checking={connections.isFetching}
    />
  );
}
