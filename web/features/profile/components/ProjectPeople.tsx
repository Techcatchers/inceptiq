"use client";

// One project's people (ADR 0014): the profile's focus card.
// Who answers and signs off for this project, by department, with Add a person as the one primary,
// and the person dialog, for Add and Edit. Every outcome is announced once, politely.
import { useEffect, useRef, useState, type RefObject } from "react";
import { messageOf } from "@/lib/api/client";
import { combine } from "@/lib/query";
import { Card, CardFooter } from "@/ui/card";
import { ErrorAlert } from "@/ui/error-alert";
import { Info } from "@/ui/icons";
import type { BusinessUser, Project } from "../api";
import { sortUsers } from "../helpers";
import { takeAddFocus, useBusinessUsers, useDepartments } from "../hooks";
import type { Opened } from "../usePersonForm";
import { PeopleBody } from "./PeopleBody";
import { PeopleHeader } from "./PeopleHeader";
import { PersonDialog } from "./PersonDialog";

const FOOTER =
  "Sign-off people get their department's questions and can assign one to anyone in it; one signature counts for the department. Someone not signed in yet still gets their questions at first sign-in. App roles come from sign-in.";

/** Arrived from New project: focus Add a person and say what happened, here, where it's heard. */
function useArrival(
  ready: boolean,
  add: RefObject<HTMLButtonElement | null>,
  say: (s: string) => void,
) {
  useEffect(() => {
    if (!ready) return;
    const arrived = takeAddFocus();
    if (arrived === null) return;
    add.current?.focus();
    // A frame later, so the region is in the page before its text changes.
    requestAnimationFrame(() => {
      say(arrived);
    });
  }, [ready, add, say]);
}

export function ProjectPeople({ project, me }: { project: Project; me: string | null }) {
  const users = useBusinessUsers(project.id);
  const departments = useDepartments();
  const [opened, setOpened] = useState<Opened | null>(null);
  const [said, say] = useState("");
  const add = useRef<HTMLButtonElement>(null);
  const { failure } = combine([users, departments]);
  const sorted = users.data && departments.data ? sortUsers(users.data, me) : null;
  const ready = sorted !== null;
  const edit = (user: BusinessUser) => {
    setOpened({ mode: "edit", user });
  };

  useArrival(ready, add, say);

  return (
    <Card
      variant="focus"
      className="overflow-hidden"
      aria-busy={!ready && !failure ? true : undefined}
    >
      <PeopleHeader
        project={project}
        count={sorted ? sorted.length : null}
        addRef={add}
        onAdd={() => {
          setOpened({ mode: "add" });
        }}
        onSay={say}
      />
      <PeopleBody
        project={project.name}
        users={sorted}
        me={me}
        onEdit={edit}
        failure={
          failure && (
            <ErrorAlert
              title={`${project.name}'s people didn't load`}
              message={messageOf(failure.error)}
              onRetry={failure.retry}
            />
          )
        }
      />
      <CardFooter className="justify-start">
        <p className="text-meta text-ink-muted flex gap-2">
          <Info aria-hidden="true" className="mt-px size-3.5 shrink-0" />
          {FOOTER}
        </p>
      </CardFooter>
      <p role="status" className="sr-only">
        {said}
      </p>
      {opened && users.data && departments.data && (
        <PersonDialog
          key={opened.mode === "edit" ? opened.user.id : "add"}
          opened={opened}
          project={project}
          users={users.data}
          departments={departments.data}
          onSwitch={setOpened}
          onClose={(outcome) => {
            setOpened(null);
            if (!outcome) return;
            say(outcome.said);
            // A removed person's row is gone, so focus goes to Add a person: a frame after the
            // dialog's own focus restore, which would otherwise land on the page.
            if (outcome.removed) {
              requestAnimationFrame(() => {
                requestAnimationFrame(() => add.current?.focus());
              });
            }
          }}
        />
      )}
    </Card>
  );
}
