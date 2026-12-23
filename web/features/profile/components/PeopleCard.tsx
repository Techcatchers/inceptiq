"use client";

// The people card for the current project (ADR 0014): a skeleton while projects load, a muted card
// saying how to make the first project or to choose one on Home, or the project's people.
import { Card, CardBody, CardHeader, CardTitle } from "@/ui/card";
import { TextLink } from "@/ui/link";
import { useCurrentProject } from "../hooks";
import { PeopleCardSkeleton } from "./PeopleCard.skeleton";
import { ProjectPeople } from "./ProjectPeople";

export function PeopleCard({ me }: { me: string | null }) {
  const { project, pending, needsChoice } = useCurrentProject();
  if (pending) {
    return (
      <div aria-busy="true" className="bg-card shadow-lifted-strong rounded-lg">
        <PeopleCardSkeleton />
      </div>
    );
  }
  if (!project) {
    return (
      <Card variant="muted">
        <CardHeader>
          <CardTitle>People</CardTitle>
        </CardHeader>
        <CardBody>
          <p className="text-ink-muted max-w-[64ch]">
            {needsChoice ? (
              <>
                People are added per project, and you haven&apos;t chosen one in this browser yet.{" "}
                <TextLink href="/">Choose a project on Home</TextLink>.
              </>
            ) : (
              <>
                No project yet. People are added per project. Create the first one on{" "}
                <TextLink href="/">Home</TextLink> (New project), then add its people here.
              </>
            )}
          </p>
        </CardBody>
      </Card>
    );
  }
  // Keyed: another project's people start from a fresh card.
  return <ProjectPeople key={project.id} project={project} me={me} />;
}
