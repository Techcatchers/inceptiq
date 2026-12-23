// "In comp-fy27" (approved OAuth delta, screen 1): what the current project is connected to, who it
// reads as, its health and what it uses; or how to start. A connection belongs to this project only.
import { messageOf } from "@/lib/api/client";
import { ButtonLink } from "@/ui/button";
import { Card, CardHeader, CardTitle } from "@/ui/card";
import { EmptyState } from "@/ui/empty-state";
import { ErrorAlert } from "@/ui/error-alert";
import { Plug } from "@/ui/icons";
import { Table, TBody, Th, THead } from "@/ui/table";
import type { Person, Project } from "@/features/profile/api";
import type { Connection } from "../api";
import { connectableNames } from "../helpers";
import { ConnectionRow } from "./ConnectionRow";

interface Props {
  project: Project | null;
  connections: Connection[];
  people: Person[];
  isAdmin: boolean;
  failure: { error: unknown; retry: () => void } | null;
}

function body({ project, connections, people, isAdmin, failure }: Props) {
  if (failure) {
    return (
      <div className="px-card-x pb-card-y">
        <ErrorAlert
          title="What this project uses didn't load"
          message={messageOf(failure.error)}
          onRetry={failure.retry}
        />
      </div>
    );
  }
  if (!project) {
    return (
      <div className="px-card-x pb-card-y">
        <EmptyState
          title="No projects yet"
          action={
            isAdmin && (
              <ButtonLink variant="secondary" href="/settings/profile/">
                Set up the business profile
              </ButtonLink>
            )
          }
        >
          A project groups change requests and what they may read.{" "}
          {isAdmin ? "Create one in the business profile." : "An admin creates them."}
        </EmptyState>
      </div>
    );
  }
  if (connections.length === 0) {
    return (
      <p className="px-card-x pb-card-y flex items-start gap-2">
        <Plug aria-hidden="true" className="text-ink-muted mt-0.5 size-4 shrink-0" />
        {isAdmin
          ? `Connect ${connectableNames("or")} below. You sign in there, approve read-only access, and come straight back.`
          : "Nothing connected yet. An admin connects what this project reads, from the store below."}
      </p>
    );
  }
  return (
    <Table
      caption={`Integrations connected to ${project.name}`}
      className="border-hairline border-t"
    >
      <THead>
        <Th>Integration</Th>
        <Th>Connected as</Th>
        <Th>Health</Th>
        <Th>Uses</Th>
        <Th>
          <span className="sr-only">Actions</span>
        </Th>
      </THead>
      <TBody>
        {connections.map((c) => (
          <ConnectionRow
            key={c.id}
            projectName={project.name}
            projectId={project.id}
            connection={c}
            people={people}
            isAdmin={isAdmin}
          />
        ))}
      </TBody>
    </Table>
  );
}

export function ProjectConnections(props: Props) {
  const n = props.connections.length;
  return (
    <Card className="overflow-hidden">
      <CardHeader className="pb-4">
        <CardTitle>In {props.project ? props.project.name : "your project"}</CardTitle>
        {props.project && !props.failure && (
          <span className="text-meta text-ink-muted ml-auto tabular-nums">
            {n === 0 ? "Nothing connected yet" : `${String(n)} connected`}
          </span>
        )}
      </CardHeader>
      {body(props)}
    </Card>
  );
}
