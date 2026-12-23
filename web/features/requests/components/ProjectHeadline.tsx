"use client";

// Home's headline, "What should we change in <project>?", where the project's name is the project
// picker (DESIGN.md, Home's project picker). Every project
// in the org, A to Z; New project for admins in its footer. Choosing another one keeps focus on the
// name, scrolls Home to the top and says so politely; choosing the current one only closes. With one
// project and nothing to create, the name is plain text.
import { useState } from "react";
import type { Project } from "@/features/profile/api";
import { useCurrentProject, useOrg } from "@/features/profile/hooks";
import { useCanEdit } from "@/lib/auth/can";
import { Button } from "@/ui/button";
import { Plus } from "@/ui/icons";
import { Picker } from "@/ui/picker";

const byName = (a: Project, b: Project) => a.name.localeCompare(b.name);

export function ProjectHeadline({
  project,
  openOnArrival,
  onSay,
  onNew,
}: {
  project: Project;
  /** Arrived from "Change on Home" (`?choose=project`): open the picker at once. */
  openOnArrival: boolean;
  /** Home's polite live region. */
  onSay: (text: string) => void;
  /** Open New project (admins). */
  onNew: () => void;
}) {
  const { projects, select } = useCurrentProject();
  const isAdmin = useCanEdit("Project");
  const org = useOrg().data?.name ?? "your organisation";
  const [open, setOpen] = useState(openOnArrival);
  const sentence = `What should we change in ${project.name}?`;
  const heading = "text-display text-center font-semibold tracking-tight text-balance";

  if (projects.length <= 1 && !isAdmin) {
    return <h1 className={heading}>What should we change in {project.name}?</h1>;
  }
  const items = [...projects]
    .sort(byName)
    .map((p) => ({ id: p.slug, name: p.name, kind: "project" as const }));
  return (
    <h1 aria-label={sentence} className={heading}>
      What should we change in{" "}
      <Picker
        mode="choose"
        current={project.slug}
        onChoose={(item) => {
          if (item.id === project.slug) return;
          select({ slug: item.id, name: item.name });
          window.scrollTo({ top: 0, behavior: "instant" });
          onSay(`Now in ${item.name}.`);
        }}
        isOpen={open}
        onOpenChange={setOpen}
        title="Choose a project"
        filterLabel="Search projects"
        groups={[{ label: `Projects in ${org}`, items }]}
        placement="bottom"
        noMatch={(text) =>
          `No project matches “${text}”.${isAdmin ? " Create it with New project." : ""}`
        }
        footerAction={
          isAdmin && (
            <Button
              variant="ghost"
              className="w-full justify-start"
              onPress={() => {
                setOpen(false);
                onNew();
              }}
            >
              <Plus aria-hidden="true" />
              New project
            </Button>
          )
        }
        trigger={
          <Button
            variant="inline"
            aria-label={`Project: ${project.name}, change`}
            aria-haspopup="dialog"
          >
            {project.name}
            <span aria-hidden="true" className="inline-block no-underline">
              ?
            </span>
          </Button>
        }
      />
    </h1>
  );
}
