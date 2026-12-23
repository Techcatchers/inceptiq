"use client";

// Home's first-visit ask: with nothing chosen in this tab
// and more than one project, Home asks which one before anything else. Every project in the org, A to
// Z, as a row list of stretched buttons, filterable above 6; admins can create one. Choosing a row
// shows Home for it, with focus in the composer. A stored choice that's gone is named above the list.
import { useEffect, useRef, useState } from "react";
import type { Project } from "@/features/profile/api";
import { useCurrentProject, useOrg } from "@/features/profile/hooks";
import { useCanEdit } from "@/lib/auth/can";
import { Button } from "@/ui/button";
import { ChevronRight, Info, Plus } from "@/ui/icons";
import { RowList, RowListItem } from "@/ui/row-list";
import { StretchedButton } from "@/ui/stretched-button";
import { Input, Label, TextField } from "@/ui/text-field";

/** Above this many projects, the list gets a filter. */
const FILTER_FROM = 7;

const byName = (a: Project, b: Project) => a.name.localeCompare(b.name);

interface Props {
  /** Arrived from "Choose a project": focus the headline. */
  focusOnArrival: boolean;
  onChosen: () => void;
  onNew: () => void;
}

function filterField(find: string, setFind: (text: string) => void) {
  return (
    <TextField value={find} onChange={setFind} type="search" className="mt-2 grid">
      <Label className="sr-only">Filter projects</Label>
      <Input
        placeholder="Filter projects"
        autoComplete="off"
        spellCheck={false}
        className="h-touch sm:h-9"
      />
    </TextField>
  );
}

/** The admin's last row: "Not listed? Create it." and New project. */
function createRow(onNew: () => void) {
  return (
    <RowListItem still className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
      <span className="text-meta text-ink-muted">Not listed? Create it.</span>
      <Button variant="secondary" onPress={onNew}>
        <Plus aria-hidden="true" />
        New project
      </Button>
    </RowListItem>
  );
}

export function ProjectAsk({ focusOnArrival, onChosen, onNew }: Props) {
  const { projects, gone, select } = useCurrentProject();
  const isAdmin = useCanEdit("Project");
  const org = useOrg().data?.name ?? "your organisation";
  const heading = useRef<HTMLHeadingElement>(null);
  const [find, setFind] = useState("");
  useEffect(() => {
    if (focusOnArrival) heading.current?.focus();
  }, [focusOnArrival]);
  const typed = find.trim().toLowerCase();
  const shown = [...projects].sort(byName).filter((p) => p.name.toLowerCase().includes(typed));
  return (
    <>
      <div className="grid gap-3">
        <h1
          ref={heading}
          tabIndex={-1}
          className="text-display text-center font-semibold tracking-tight text-balance outline-none"
        >
          Which project are you working in?
        </h1>
        <p className="text-ink-muted mx-auto max-w-[52ch] text-center text-pretty">
          Requests, integrations and people belong to a project. Choose yours to start. You can
          change it here on Home at any time.
        </p>
      </div>
      {gone && (
        <p className="text-meta text-ink-muted flex items-start justify-center gap-2 text-center">
          <Info aria-hidden="true" className="text-ink-subtle mt-[0.0625rem] size-3.5 shrink-0" />
          <span>
            {gone}, the project you had last time, isn&apos;t in {org} any more.
          </span>
        </p>
      )}
      <RowList
        title={`Projects in ${org}`}
        headingId="ask-projects-h"
        meta={`${String(projects.length)} projects`}
        line={projects.length >= FILTER_FROM && filterField(find, setFind)}
      >
        {shown.map((p) => (
          <RowListItem key={p.id}>
            <StretchedButton
              className="text-ink flex w-full items-center gap-3 font-medium"
              onPress={() => {
                select(p);
                onChosen();
              }}
            >
              <span className="min-w-0 flex-1 break-words">{p.name}</span>
              <ChevronRight aria-hidden="true" className="text-ink-subtle size-4 shrink-0" />
            </StretchedButton>
          </RowListItem>
        ))}
        {shown.length === 0 && (
          <RowListItem still>
            <p className="text-meta text-ink-muted">No project matches “{find.trim()}”.</p>
          </RowListItem>
        )}
        {isAdmin && createRow(onNew)}
      </RowList>
    </>
  );
}
