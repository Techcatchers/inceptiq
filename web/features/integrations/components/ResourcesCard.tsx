// What the project uses (approved OAuth delta, screen 4): each repo or model, when it was last read,
// and whether that's up to date. Admins change the choice; granted but unused is the empty state.
import { ButtonLink } from "@/ui/button";
import { Card, CardBody, CardHeader, CardTitle } from "@/ui/card";
import { EmptyState } from "@/ui/empty-state";
import type { Project } from "@/features/profile/api";
import type { Connection } from "../api";
import { connectHref, nounsOf, resourceRows } from "../helpers";
import { ResourceItem } from "./ResourceItem";

interface Props {
  connection: Connection;
  project: Project;
  isAdmin: boolean;
}

export function ResourcesCard({ connection: c, project, isAdmin }: Props) {
  const reads = nounsOf(c.plugin_id);
  const rows = resourceRows(c);
  const change = isAdmin && (
    <ButtonLink variant="secondary" href={connectHref(c.plugin_id, "scope")}>
      Change {reads.many}
    </ButtonLink>
  );
  return (
    <Card>
      <CardHeader>
        <CardTitle>
          {reads.many.charAt(0).toUpperCase()}
          {reads.many.slice(1)} {project.name} uses
        </CardTitle>
        {rows.length > 0 && <span className="ml-auto">{change}</span>}
      </CardHeader>
      <CardBody>
        {rows.length > 0 ? (
          <ul aria-label={`${reads.many} ${project.name} uses`}>
            {rows.map((row) => (
              <ResourceItem key={row.ref} row={row} connection={c} />
            ))}
          </ul>
        ) : c.scope.all ? (
          <p>Every {reads.one} the sign-in can read, now and later.</p>
        ) : (
          <EmptyState
            title={`${project.name} doesn't use any of these ${reads.many} yet`}
            action={change}
          >
            Requests in this project can&apos;t read {reads.what} until it uses at least one.
          </EmptyState>
        )}
      </CardBody>
    </Card>
  );
}
