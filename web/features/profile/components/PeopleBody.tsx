"use client";

// The people card's body: the intro (with "choose it on Home", which opens Home's project picker),
// then the people didn't load, or the one notice for departments whose members have nobody who signs
// off and, for a project with only you, the empty state; then the table, or its skeleton.
import type { ReactNode } from "react";
import { Banner } from "@/ui/banner";
import { Button } from "@/ui/button";
import { CardBody } from "@/ui/card";
import { EmptyState } from "@/ui/empty-state";
import { TextLink } from "@/ui/link";
import type { BusinessUser } from "../api";
import { noSignOff } from "../helpers";
import { PeopleCardSkeleton } from "./PeopleCard.skeleton";
import { PeopleTable } from "./PeopleTable";

interface Props {
  project: string;
  /** Sorted, or null while they load or after they failed. */
  users: BusinessUser[] | null;
  me: string | null;
  /** The ErrorAlert, when they didn't load. */
  failure: ReactNode;
  onEdit: (user: BusinessUser) => void;
}

function notice(users: BusinessUser[], onEdit: Props["onEdit"]) {
  const missing = noSignOff(users);
  if (missing.length === 0) return null;
  return (
    <Banner tone="warning" row={{ label: "Departments with nobody who signs off" }}>
      <ul className="grid gap-2">
        {missing.map(({ department, first }) => (
          <li key={department.id} className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-ink">
              <b className="font-semibold">{department.name}</b> has nobody who signs off, so its
              questions go back to the requester.
            </span>
            <Button
              variant="secondary"
              onPress={() => {
                onEdit(first);
              }}
            >
              Edit {first.person.display_name || first.login}
            </Button>
          </li>
        ))}
      </ul>
    </Banner>
  );
}

function empty(users: BusinessUser[], me: string | null, project: string) {
  const alone = users.length === 0 || (users.length === 1 && users[0]?.login === me);
  if (!alone) return null;
  return (
    <EmptyState
      title={
        users.length === 0 ? `Nobody is in ${project} yet.` : `Only you are in ${project} so far.`
      }
    >
      Add the people who answer for this project, with their departments, and say who signs off for
      each. Until then, every question comes back to whoever raised the request.
    </EmptyState>
  );
}

export function PeopleBody({ project, users, me, failure, onEdit }: Props) {
  return (
    <>
      <CardBody>
        <p className="max-w-[64ch]">
          Who answers and signs off for this project, by department. Each project has its own
          people. To see another project&apos;s,{" "}
          <TextLink href="/?choose=project">choose it on Home</TextLink>.
        </p>
        {failure}
        {users && notice(users, onEdit)}
        {users && empty(users, me, project)}
      </CardBody>
      {!users && !failure && (
        <>
          <PeopleCardSkeleton />
          <p className="sr-only">Loading the people in {project}…</p>
        </>
      )}
      {users && users.length > 0 && (
        <PeopleTable users={users} me={me} project={project} onEdit={onEdit} />
      )}
    </>
  );
}
