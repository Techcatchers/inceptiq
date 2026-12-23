"use client";

// Back from changing repo access on GitHub (the callback's ?connect=github&updated=1): the project's
// GitHub page, which re-checks it and shows what's granted now. The URL is replaced, so Back doesn't
// return here.
import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { messageOf } from "@/lib/api/client";
import { Banner } from "@/ui/banner";
import { ButtonLink } from "@/ui/button";
import { Page } from "@/ui/page";
import { useCurrentProject } from "@/features/profile/hooks";
import { updatedTarget } from "../helpers";
import { useConnections } from "../hooks";
import { ConnectionDetailSkeleton } from "./ConnectionDetail.skeleton";

export function AccessUpdated() {
  const router = useRouter();
  const { project, pending } = useCurrentProject();
  const connections = useConnections(project?.id);
  const target = pending
    ? null
    : project
      ? connections.data && updatedTarget(connections.data.rows)
      : "/integrations/";

  useEffect(() => {
    if (target) router.replace(target);
  }, [target, router]);

  if (connections.isError) {
    return (
      <Page width="flow">
        <h1 className="text-headline font-semibold">GitHub</h1>
        <Banner
          tone="danger"
          title="The new access couldn't be checked"
          actions={
            <ButtonLink variant="secondary" href="/integrations/">
              Back to Integrations
            </ButtonLink>
          }
        >
          <p>
            {messageOf(connections.error)} The change on GitHub stands; INCEPTIQ checks it again
            next time.
          </p>
        </Banner>
      </Page>
    );
  }
  return (
    <Page width="flow" busy>
      <ConnectionDetailSkeleton />
      <p className="sr-only">Checking the new access on GitHub…</p>
    </Page>
  );
}
