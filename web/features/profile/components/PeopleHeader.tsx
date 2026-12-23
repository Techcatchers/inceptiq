"use client";

// The people card's header: "People in Comp plan FY27" (the project's name, never its ID), how many,
// who owns it (who created it: whom to ask), and Add a person, the card's one primary. Admins also get a quiet Rename, which swaps the header
// for the name's field in place (RenameProject) and gives focus back to Rename when it closes.
import { useEffect, useRef, useState, type Ref } from "react";
import { useCanEdit } from "@/lib/auth/can";
import { Button } from "@/ui/button";
import { CardHeader, CardTitle } from "@/ui/card";
import { PenLine, UserPlus } from "@/ui/icons";
import type { Project } from "../api";
import { ownerLine } from "../helpers";
import { RenameProject } from "./RenameProject";

interface Props {
  project: Project;
  /** How many people, or null while they load. */
  count: number | null;
  addRef: Ref<HTMLButtonElement>;
  onAdd: () => void;
  /** Announce politely ("Renamed to Comp plan FY28"). */
  onSay: (said: string) => void;
}

export function PeopleHeader({ project, count, addRef, onAdd, onSay }: Props) {
  const isAdmin = useCanEdit("Project");
  const [renaming, setRenaming] = useState(false);
  const renameButton = useRef<HTMLButtonElement>(null);
  const closed = useRef(false);
  // Once Rename is back in the page (a save closes it outside any event, so not by a frame's time).
  useEffect(() => {
    if (renaming || !closed.current) return;
    closed.current = false;
    renameButton.current?.focus();
  }, [renaming]);

  if (renaming) {
    return (
      <CardHeader>
        <RenameProject
          project={project}
          onDone={(renamed) => {
            closed.current = true;
            setRenaming(false);
            if (renamed) onSay(`Renamed to ${renamed.name}`);
          }}
        />
      </CardHeader>
    );
  }
  return (
    <CardHeader>
      <CardTitle>People in {project.name}</CardTitle>
      {count !== null && (
        <span className="text-meta text-ink-muted tabular-nums">
          {count} {count === 1 ? "person" : "people"}
        </span>
      )}
      <span className="text-meta text-ink-muted">{ownerLine(project)}</span>
      {isAdmin && (
        <Button
          ref={renameButton}
          variant="ghost"
          onPress={() => {
            setRenaming(true);
          }}
        >
          <PenLine aria-hidden="true" />
          Rename <span className="sr-only">{project.name}</span>
        </Button>
      )}
      <Button
        ref={addRef}
        variant="primary"
        className="ml-auto"
        isDisabled={count === null}
        onPress={onAdd}
      >
        <UserPlus aria-hidden="true" />
        Add a person
      </Button>
    </CardHeader>
  );
}
