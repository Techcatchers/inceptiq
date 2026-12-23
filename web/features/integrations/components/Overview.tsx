"use client";

// Integrations (approved OAuth delta, screen 1): what the current project is connected to, then the
// store. A connection belongs to the project: everyone in it uses it, and only admins connect. With no
// project chosen in this tab (and more than one), the page asks for one on Home first.
import { useCanEdit } from "@/lib/auth/can";
import { combine } from "@/lib/query";
import { useDocumentTitle } from "@/lib/title";
import { NeedsProject } from "@/ui/needs-project";
import { Page, PageHeader } from "@/ui/page";
import { adminNames } from "@/features/profile/helpers";
import { useCurrentProject, usePeople, useProjects } from "@/features/profile/hooks";
import type { Category } from "../catalog";
import { useConnections, useManifests } from "../hooks";
import { OverviewSkeleton } from "./Overview.skeleton";
import { ProjectConnections } from "./ProjectConnections";
import { Store } from "./Store";

export function Overview({ filter }: { filter: Category | "all" }) {
  const isAdmin = useCanEdit("Integration");
  const projects = useProjects();
  const { project, needsChoice } = useCurrentProject();
  const connections = useConnections(project?.id, isAdmin);
  const people = usePeople().data ?? []; // names only: the page works without them
  const { failure, pending } = combine(project ? [projects, connections] : [projects]);
  // Until the manifests settle a tile can't tell "not enabled" from "loading"; their failure is the
  // store's own error, below, so it isn't the page's. One observer, passed down: a second one mounting
  // after an error would refetch, and loop through the skeleton.
  const manifests = useManifests();
  useDocumentTitle(project ? [project.name, "Integrations"] : null);

  if (!failure && (pending || manifests.isPending)) {
    return (
      <Page width="wide" busy>
        <OverviewSkeleton />
        <p className="sr-only">Loading integrations…</p>
      </Page>
    );
  }
  if (needsChoice) {
    return (
      <Page width="wide">
        <PageHeader title="Integrations" />
        <NeedsProject noun="Integrations" />
      </Page>
    );
  }
  const rows = connections.data?.rows ?? [];
  return (
    <Page width="wide">
      <PageHeader
        title="Integrations"
        project={project}
        meta={
          <>
            What {project ? "it" : "a project"} reads. An integration belongs to the project:
            everyone in it uses it, and only admins connect or disconnect. INCEPTIQ only reads.
          </>
        }
      />
      <ProjectConnections
        project={project}
        connections={rows}
        people={people}
        isAdmin={isAdmin}
        failure={failure}
      />
      <Store
        manifests={manifests}
        filter={filter}
        project={project}
        connections={rows}
        isAdmin={isAdmin}
        admins={adminNames(people)}
      />
    </Page>
  );
}
