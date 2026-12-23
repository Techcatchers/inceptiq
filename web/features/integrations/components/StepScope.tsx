"use client";

// Back from the vendor (approved OAuth delta): the connection the callback just stored, then one
// question, which repos or models this project uses. Who signed in comes first, so a wrong account
// is caught before anything is chosen. A reconnect keeps its scope and goes straight back to
// the page it started from.
import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { messageOf } from "@/lib/api/client";
import { Banner } from "@/ui/banner";
import { ButtonLink } from "@/ui/button";
import { Card, CardBody } from "@/ui/card";
import { ErrorAlert } from "@/ui/error-alert";
import { Skeleton } from "@/ui/skeleton";
import type { Project } from "@/features/profile/api";
import { isCredentials } from "../database-helpers";
import { connectHref, pluginName } from "../helpers";
import { useConnections } from "../hooks";
import { takeReturn } from "../storage";
import { AccountCard } from "./AccountCard";
import { ConnectButton } from "./ConnectButton";
import { DatabaseAccount } from "./DatabaseAccount";
import { ScopePicker } from "./ScopePicker";
import { TableScopePicker } from "./TableScopePicker";

export function StepScope({ plugin, project }: { plugin: string; project: Project }) {
  const router = useRouter();
  // Re-check on arrival: a new connection's resources are read by the check, and the flow is admin-only.
  const connections = useConnections(project.id, true);
  const connection = connections.data?.rows.find((c) => c.plugin_id === plugin);
  const reconnected = Boolean(connection?.enabled);

  useEffect(() => {
    if (!reconnected) return;
    const back = takeReturn();
    if (back) router.replace(back);
  }, [reconnected, router]);

  if (connections.isError) {
    return (
      <ErrorAlert
        title={`The ${pluginName(plugin)} connection didn't load`}
        message={messageOf(connections.error)}
        onRetry={() => void connections.refetch()}
      >
        Nothing was changed.
      </ErrorAlert>
    );
  }
  if (!connections.data) {
    return (
      <Card variant="focus" aria-busy="true">
        <CardBody className="pt-card-y">
          <div aria-hidden="true" className="grid gap-3">
            <Skeleton className="h-6 w-2/3 rounded-sm" />
            <Skeleton className="h-4 w-1/2 rounded-sm" />
            <Skeleton className="h-40 rounded-md" />
          </div>
          <p className="sr-only">Loading the connection…</p>
        </CardBody>
      </Card>
    );
  }
  if (!connection) {
    return (
      <Banner
        tone="neutral"
        title={`${pluginName(plugin)} isn't connected to ${project.name} yet`}
        actions={
          isCredentials(plugin) ? (
            <ButtonLink variant="primary" href={connectHref(plugin, "signin")}>
              Enter the connection details
            </ButtonLink>
          ) : (
            <ConnectButton projectId={project.id} plugin={plugin} variant="primary">
              Connect {pluginName(plugin)}
            </ConnectButton>
          )
        }
      >
        <p>
          {isCredentials(plugin)
            ? "Saving the details tests them; then you pick the tables here."
            : "You sign in there, approve read-only access, and come straight back here."}
        </p>
      </Banner>
    );
  }
  if (isCredentials(plugin)) {
    // Once its tables were read, this step checks the marks: the account was checked before.
    const review = connection.enabled && connection.scope.resources.length > 0;
    return (
      <>
        {!review && <DatabaseAccount connection={connection} />}
        <TableScopePicker connection={connection} project={project} review={review} />
      </>
    );
  }
  return (
    <>
      <AccountCard connection={connection} project={project} />
      <ScopePicker connection={connection} project={project} />
    </>
  );
}
