"use client";

// "Connected" (approved OAuth delta, screens 2 and 3): what's now true for everyone in the project:
// who it reads as, what it uses, that it's read-only, and that the sign-in refreshes by itself. Never a
// token time. Change requests are the way on; the connection's page is the other. It follows the first
// read of each repo or model live, and only says "Connected" once they're all read; a failed one
// raises the alert above, with the way back to change them.
import { messageOf } from "@/lib/api/client";
import { formatClock } from "@/lib/dates";
import { ButtonLink } from "@/ui/button";
import { Card, CardBody, CardFooter, CardHeader } from "@/ui/card";
import { ErrorAlert } from "@/ui/error-alert";
import { ArrowRight } from "@/ui/icons";
import { Skeleton } from "@/ui/skeleton";
import { StatusLabel } from "@/ui/status-label";
import type { Project } from "@/features/profile/api";
import { isCredentials } from "../database-helpers";
import { connectionHref, nounsOf, pluginName } from "../helpers";
import { useConnections } from "../hooks";
import { failures, reading } from "../reads";
import { DatabaseDoneFacts } from "./DatabaseDoneFacts";
import { DoneFacts } from "./DoneFacts";
import { FocusTitle } from "./FocusTitle";
import { ReadsFailedBanner } from "./ReadsFailedBanner";

export function StepDone({ plugin, project }: { plugin: string; project: Project }) {
  const connections = useConnections(project.id, false, { follow: true });
  const c = connections.data?.rows.find((row) => row.plugin_id === plugin);
  if (connections.isError) {
    return (
      <ErrorAlert
        title="The connection didn't load"
        message={messageOf(connections.error)}
        onRetry={() => void connections.refetch()}
      >
        It was saved; this page couldn&apos;t read it back.
      </ErrorAlert>
    );
  }
  if (!c) {
    return (
      <Card variant="focus" aria-busy={connections.isPending || undefined}>
        <CardBody className="pt-card-y">
          {connections.isPending ? (
            <Skeleton aria-hidden="true" className="h-64 rounded-md" />
          ) : (
            <p>
              {pluginName(plugin)} isn&apos;t connected to {project.name}.
            </p>
          )}
        </CardBody>
      </Card>
    );
  }
  const busy = reading([c]);
  const failed = Boolean(failures(c));
  return (
    <>
      <ReadsFailedBanner connection={c} projectId={project.id} />
      <Card variant="focus">
        <CardHeader>
          <FocusTitle>
            {isCredentials(plugin) ? "The database" : pluginName(plugin)} is connected to{" "}
            {project.name}
          </FocusTitle>
          <span role="status" className="text-meta ml-auto">
            {busy ? (
              <StatusLabel tone="running">Reading {nounsOf(plugin).many}…</StatusLabel>
            ) : failed ? (
              <StatusLabel tone="warn">Needs attention</StatusLabel>
            ) : (
              <StatusLabel tone="ok">
                Connected
                {c.checked_at && (
                  <>
                    {" · "}
                    <time dateTime={c.checked_at}>{formatClock(c.checked_at)}</time>
                  </>
                )}
              </StatusLabel>
            )}
          </span>
        </CardHeader>
        <CardBody className="pt-1">
          {isCredentials(plugin) ? (
            <DatabaseDoneFacts connection={c} projectId={project.id} projectName={project.name} />
          ) : (
            <DoneFacts connection={c} projectName={project.name} />
          )}
        </CardBody>
        <CardFooter>
          <ButtonLink variant="secondary" href={connectionHref(c.id)}>
            View the connection
          </ButtonLink>
          <ButtonLink variant="primary" href="/">
            Describe a change
            <ArrowRight aria-hidden="true" />
          </ButtonLink>
        </CardFooter>
      </Card>
    </>
  );
}
