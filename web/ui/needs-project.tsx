// A project-scoped page with no project chosen in this tab:
// a muted card under the page's header that sends the person to Home's ask. `noun` names
// what belongs to the project ("Requests", "Integrations").
import { ButtonLink } from "./button";
import { EmptyState } from "./empty-state";

export function NeedsProject({ noun }: { noun: string }) {
  return (
    <EmptyState
      title="Choose a project first"
      className="justify-items-center text-center"
      action={
        <ButtonLink variant="secondary" href="/?choose=project">
          Choose a project
        </ButtonLink>
      }
    >
      {noun} belong to a project, and you haven&apos;t chosen one in this browser yet.
    </EmptyState>
  );
}
