"use client";

// Home before the org has a project: an admin is asked
// to create the first, with New project as the view's one primary; anyone else is told who to ask.
// It shows here as soon as one exists: the projects refetch when the tab comes back into focus.
import { adminNames } from "@/features/profile/helpers";
import { usePeople } from "@/features/profile/hooks";
import { useCanEdit } from "@/lib/auth/can";
import { Button } from "@/ui/button";
import { Plus } from "@/ui/icons";

const HEADING = "text-display text-center font-semibold tracking-tight text-balance";
const LINE = "text-ink-muted mx-auto max-w-[52ch] text-center text-pretty";

export function NoProjects({ onNew }: { onNew: () => void }) {
  const isAdmin = useCanEdit("Project");
  const admin = adminNames(usePeople().data ?? []) ?? "an admin";
  if (isAdmin) {
    return (
      <div className="grid justify-items-center gap-3">
        <h1 className={HEADING}>Create your first project</h1>
        <p className={LINE}>
          Requests, integrations and people all belong to a project. Name it after the plan or
          process that&apos;s changing, like Comp plan FY27.
        </p>
        <Button variant="primary" onPress={onNew} className="mt-1">
          <Plus aria-hidden="true" />
          New project
        </Button>
      </div>
    );
  }
  return (
    <div className="grid gap-3">
      <h1 className={HEADING}>There&apos;s no project yet</h1>
      <p className={LINE}>
        Requests belong to a project, and only an admin can create one. Ask {admin}. It shows here
        as soon as it exists.
      </p>
    </div>
  );
}
