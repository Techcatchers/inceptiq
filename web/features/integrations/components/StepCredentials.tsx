"use client";

// "Connection details" (approved database-connect design): step 1 for a plugin that connects by a
// form saving tests, in place of "Sign in with …". Back from the tables step with "Change details",
// the form is filled from the stored connection, and a blank password keeps the stored one.
import { useRouter } from "next/navigation";
import { messageOf } from "@/lib/api/client";
import { Card, CardBody, CardHeader } from "@/ui/card";
import { ErrorAlert } from "@/ui/error-alert";
import { Skeleton } from "@/ui/skeleton";
import type { Project } from "@/features/profile/api";
import { formFrom } from "../database-helpers";
import { connectHref } from "../helpers";
import { useConnections } from "../hooks";
import { CredentialsForm } from "./CredentialsForm";
import { FocusTitle } from "./FocusTitle";

export function StepCredentials({ plugin, project }: { plugin: string; project: Project }) {
  const router = useRouter();
  const connections = useConnections(project.id);
  if (connections.isError) {
    return (
      <ErrorAlert
        title="The project's connections didn't load"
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
            <Skeleton className="h-72 rounded-md" />
          </div>
          <p className="sr-only">Loading…</p>
        </CardBody>
      </Card>
    );
  }
  const stored = connections.data.rows.find((c) => c.plugin_id === plugin)?.credentials;
  const toScope = () => {
    router.push(connectHref(plugin, "scope"));
  };
  return (
    <Card variant="focus">
      <CardHeader>
        <FocusTitle>Which database does {project.name} read?</FocusTitle>
      </CardHeader>
      <CredentialsForm
        projectId={project.id}
        pluginId={plugin}
        projectName={project.name}
        edit={
          stored ? { initial: formFrom(stored), credentials: stored, onCancel: toScope } : undefined
        }
        onSaved={toScope}
      />
    </Card>
  );
}
