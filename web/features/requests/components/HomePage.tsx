"use client";

// Home (approved screen 4): "What should we change in
// <project>?", where the name is the project picker, then the composer, what the project can read, and
// its recent requests or the examples. With nothing chosen and several projects it asks for one first;
// with none it says how the first one is made. `?choose=project` (Change on Home, Choose a project)
// opens the picker, or focuses the ask, on arrival, and leaves the URL so Back doesn't reopen it.
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import { NewProjectDialog } from "@/features/app-frame/components/NewProjectDialog";
import { useCurrentProject, useProjects } from "@/features/profile/hooks";
import { messageOf } from "@/lib/api/client";
import { useDocumentTitle } from "@/lib/title";
import { ErrorAlert } from "@/ui/error-alert";
import { HomePageSkeleton } from "./HomePage.skeleton";
import { NoProjects } from "./NoProjects";
import { ProjectAsk } from "./ProjectAsk";
import { ProjectHeadline } from "./ProjectHeadline";
import { ProjectHome } from "./ProjectHome";

/** Arrived with `?choose=project`: true for this visit, and the parameter is dropped. */
function useChooseOnArrival(): boolean {
  const router = useRouter();
  const params = useSearchParams();
  const [choosing] = useState(() => params.get("choose") === "project");
  useEffect(() => {
    if (choosing) router.replace("/");
  }, [choosing, router]);
  return choosing;
}

export function HomePage() {
  const choosing = useChooseOnArrival();
  const { project, pending, error, needsChoice, projects } = useCurrentProject();
  const retry = useProjects().refetch;
  const [said, say] = useState("");
  const [creating, setCreating] = useState(false);
  const [chosenHere, setChosenHere] = useState(false);
  useDocumentTitle(project ? [project.name, "Home"] : null);
  if (pending) return <HomePageSkeleton />;

  const onNew = () => {
    setCreating(true);
  };
  let body: ReactNode = null;
  if (error) {
    body = (
      <>
        <h1 className="sr-only">Home</h1>
        <ErrorAlert
          title="Your projects didn't load"
          message={messageOf(error)}
          onRetry={() => void retry()}
        />
      </>
    );
  } else if (project) {
    body = (
      <>
        <ProjectHeadline project={project} openOnArrival={choosing} onSay={say} onNew={onNew} />
        <ProjectHome project={project} focusComposer={chosenHere} />
      </>
    );
  } else if (needsChoice) {
    body = (
      <ProjectAsk
        focusOnArrival={choosing}
        onNew={onNew}
        onChosen={() => {
          setChosenHere(true);
        }}
      />
    );
  } else if (projects.length === 0) {
    body = <NoProjects onNew={onNew} />;
  }
  return (
    <div className="bg-canvas min-h-[calc(100dvh-3.25rem)]">
      <div className="max-w-thread mx-auto grid grid-cols-[minmax(0,1fr)] gap-6 px-4 pt-12 pb-16 sm:px-6 sm:pt-16">
        {body}
      </div>
      <p role="status" className="sr-only">
        {said}
      </p>
      {creating && (
        <NewProjectDialog
          onClose={() => {
            setCreating(false);
          }}
        />
      )}
    </div>
  );
}
