"use client";

// "Which repos (or models) does comp-fy27 use?" (approved OAuth delta, screens 2 and 3): one question,
// then "Use 2 repos" saves the scope, switches it on and runs the health check behind it. A check that
// doesn't pass stays here and says why; a sign-in that already ended asks for a reconnect. A tickets
// connection (Jira) also takes "Make CRs from", an optional filter: a
// filter Jira refuses keeps everything on screen, says so under the field, and moves focus there.
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";
import { Button } from "@/ui/button";
import { Card, CardBody, CardFooter, CardHeader } from "@/ui/card";
import type { Project } from "@/features/profile/api";
import type { Connection, Scope } from "../api";
import {
  capitalised,
  connectHref,
  connectReads,
  count,
  defaultPick,
  groupsBy,
  modelGroups,
} from "../helpers";
import { useSaveScope } from "../hooks";
import { isTickets, refusal, siteGroups } from "../tickets-helpers";
import { FocusTitle } from "./FocusTitle";

import { ModelChecklist } from "./ModelChecklist";
import { RepoChecklist } from "./RepoChecklist";
import { ScopeChoice } from "./ScopeChoice";
import { ScopeEmpty } from "./ScopeEmpty";
import { ScopeIntake } from "./ScopeIntake";
import { ScopeProblems } from "./ScopeProblems";

/** "3 repos", "4 models in 2 workspaces" or "3 projects on 1 site"; null when nothing is granted. */
function summary(c: Connection): string | null {
  const granted = c.resources ?? [];
  const reads = connectReads(c.plugin_id);
  if (granted.length === 0) return null;
  if (reads.checklist !== "grouped") return count(granted.length, reads);
  if (isTickets(c.plugin_id)) {
    const n = siteGroups(granted).length;
    return `${count(granted.length, reads)} on ${String(n)} ${n === 1 ? "site" : "sites"}`;
  }
  if (reads.what === "code") {
    const n = groupsBy(granted, reads.item.where, "").length;
    return `${count(granted.length, reads)} in ${String(n)} ${n === 1 ? "project" : "projects"}`;
  }
  const n = modelGroups(granted).length;
  return `${count(granted.length, reads)} in ${String(n)} ${n === 1 ? "workspace" : "workspaces"}`;
}

interface ListProps {
  connection: Connection;
  picked: string[];
  all: boolean;
  toggle: (refs: string[], on: boolean) => void;
}

/** The checklist: flat by ref, or grouped (by workspace, or by site). */
function checklist({ connection, picked, all, toggle }: ListProps) {
  const reads = connectReads(connection.plugin_id);
  const granted = connection.resources ?? [];
  if (reads.checklist === "grouped") {
    return (
      <ModelChecklist
        plugin={connection.plugin_id}
        resources={granted}
        picked={picked}
        all={all}
        onChange={toggle}
      />
    );
  }
  return (
    <RepoChecklist
      label={`${capitalised(reads.many)} the sign-in can read`}
      resources={granted}
      picked={picked}
      all={all}
      onToggle={(ref, on) => {
        toggle([ref], on);
      }}
    />
  );
}

/** "Use N projects": saves, then the Connected step once the check passes; a refused filter puts
 * focus back in its field. */
function useSubmit(connection: Connection, project: Project) {
  const router = useRouter();
  const save = useSaveScope(project.id, connection.id);
  const field = useRef<HTMLTextAreaElement>(null);
  const submit = (scope: Scope) => {
    save.mutate(scope, {
      onSuccess: (checked) => {
        if (checked.health === "ok") router.push(connectHref(connection.plugin_id, "done"));
      },
      onError: (error) => {
        if (refusal(error)) field.current?.focus();
      },
    });
  };
  const checked = save.data && save.data.health !== "ok" ? save.data : null;
  const refused = refusal(save.error);
  const clearRefusal = () => {
    if (refused) save.reset();
  };
  return { save, field, submit, checked, refused, clearRefusal };
}

export function ScopePicker({ connection, project }: { connection: Connection; project: Project }) {
  const plugin = connection.plugin_id;
  const reads = connectReads(plugin);
  const granted = connection.resources ?? [];
  const [all, setAll] = useState(Boolean(reads.all) && connection.scope.all);
  const [picked, setPicked] = useState<string[]>(
    connection.scope.resources.length > 0
      ? connection.scope.resources
      : defaultPick(plugin, granted),
  );
  const tickets = isTickets(plugin);
  const [filter, setFilter] = useState(connection.scope.intake?.filter ?? "");
  const { save, field, submit, checked, refused, clearRefusal } = useSubmit(connection, project);
  const n = all ? granted.length : picked.length;
  const meta = summary(connection);
  const toggle = (refs: string[], on: boolean) => {
    setPicked((p) => (on ? [...new Set([...p, ...refs])] : p.filter((r) => !refs.includes(r))));
  };

  return (
    <Card variant="focus">
      <CardHeader>
        <FocusTitle>
          Which {reads.many} does {project.name} use?
        </FocusTitle>
        {meta && <span className="text-meta text-ink-muted ml-auto tabular-nums">{meta}</span>}
      </CardHeader>
      <CardBody className="gap-4">
        {granted.length === 0 ? (
          <ScopeEmpty connection={connection} />
        ) : (
          <>
            {reads.all && (
              <ScopeChoice copy={reads.all} all={all} granted={granted.length} onChange={setAll} />
            )}
            {checklist({ connection, picked, all, toggle })}
            {tickets && (
              <ScopeIntake
                connection={connection}
                projectId={project.id}
                resources={picked}
                value={filter}
                onChange={(value) => {
                  setFilter(value);
                  clearRefusal();
                }}
                onCheck={clearRefusal}
                saveRefusal={refused}
                fieldRef={field}
              />
            )}
          </>
        )}
        <ScopeProblems
          plugin={plugin}
          projectId={project.id}
          checked={checked}
          error={refused ? null : save.error}
        />
      </CardBody>
      <CardFooter>
        <p className="text-meta text-ink-muted tabular-nums">
          {n} of {granted.length} selected · change this any time
        </p>
        <Button
          variant="primary"
          isDisabled={n === 0}
          isPending={save.isPending}
          onPress={() => {
            const resources = all ? [] : picked;
            const intake = filter.trim() ? { filter: filter.trim() } : null;
            submit({ all, resources, ...(tickets && { intake }) });
          }}
        >
          Use {count(n, reads)}
        </Button>
      </CardFooter>
    </Card>
  );
}
