"use client";

// "Waiting for an owner" (ADR 0011 §6): issues that match the filter
// but whose reporter is linked to nobody, so no request was made. Admins say who each reporter is;
// the list is then re-read every 10 s for up to 60 s, and a row that leaves it is released, kept on
// screen until the page reloads. Shown only when something is waiting (or was just released).
import { useEffect, useState } from "react";
import { messageOf } from "@/lib/api/client";
import { Card, CardBody, CardHeader, CardTitle } from "@/ui/card";
import { ErrorAlert } from "@/ui/error-alert";
import type { Person, Project } from "@/features/profile/api";
import type { Connection, HeldIssue } from "../api";
import { pluginName } from "../helpers";
import {
  advance,
  expire,
  heldRows,
  nextExpiry,
  releasedEntry,
  releaseOf,
  type Release,
} from "../tickets-helpers";
import { useHeld } from "../tickets-hooks";
import { HeldIssueRow } from "./HeldIssueRow";

interface Props {
  connection: Connection;
  project: Project;
  isAdmin: boolean;
  people: Person[];
  /** "Sofia Lindqvist": who to ask, for non-admins. */
  admins: string | null;
  /** The row's button goes once saved: focus lands on the page's heading. */
  onSaved: () => void;
}

/** The held list and what this page saved: re-read every 10 s while an issue is releasing, and for
 * no more than 60 s after its save, read or not; each fresh read moves the releases on (adjusted
 * during render, as React advises for derived state). */
function useReleases(projectId: string, c: Connection) {
  const [releases, setReleases] = useState<Record<string, Release>>({});
  const [said, setSaid] = useState("");
  const releasing = Object.values(releases).some((r) => r.state === "releasing");
  const held = useHeld(projectId, c, releasing);
  const [seen, setSeen] = useState<{ at: number; rows: HeldIssue[] }>({ at: 0, rows: [] });
  if (held.data && held.dataUpdatedAt !== seen.at) {
    const { issues, released } = held.data;
    const keys = issues.map((h) => h.key);
    const next = advance(releases, {
      held: keys,
      now: held.dataUpdatedAt,
      released: (key) => released.find((r) => r.key === key) ?? null,
    });
    const left = Object.values(next.releases)
      .filter((r) => r.state === "left")
      .map((r) => r.key);
    setSeen({
      at: held.dataUpdatedAt,
      rows: heldRows(seen.rows, { held: issues, released: left }),
    });
    setReleases(next.releases);
    if (next.said) setSaid(next.said);
  }
  useEffect(() => {
    const due = nextExpiry(releases);
    if (due === null) return;
    const timer = setTimeout(
      () => {
        setReleases((all) => expire(all, Date.now()));
      },
      Math.max(0, due - Date.now()),
    );
    return () => {
      clearTimeout(timer);
    };
  }, [releases]);
  const release = (issue: HeldIssue, person: Person) => {
    const r = releaseOf(issue, { person: person.display_name ?? person.login, now: Date.now() });
    setReleases((all) => ({ ...all, [issue.key]: r }));
    setSaid(`Saved. ${issue.key} is released at the next check, within 30 s.`);
  };
  return { held, rows: seen.rows, releases, said, release };
}

export function HeldIssues({ connection: c, project, isAdmin, people, admins, onSaved }: Props) {
  const [open, setOpen] = useState<string | null>(null);
  const { held, rows, releases, said, release } = useReleases(project.id, c);

  // A failed re-read keeps the list it had; only a list that never loaded says so.
  if (held.isError && !held.data) {
    return (
      <ErrorAlert
        title="The issues waiting for an owner didn't load"
        message={messageOf(held.error)}
        onRetry={() => void held.refetch()}
      >
        The rest of the connection is as shown.
      </ErrorAlert>
    );
  }
  const n = held.data?.issues.length ?? 0;
  if (rows.length === 0) return null;
  return (
    <Card>
      <CardHeader>
        <CardTitle>Waiting for an owner</CardTitle>
        {n > 0 && (
          <span className="text-meta text-ink-muted ml-auto tabular-nums">
            {n} {n === 1 ? "issue" : "issues"}
          </span>
        )}
      </CardHeader>
      <CardBody className="gap-3">
        <p className="max-w-prose">
          These issues match the filter, but no one in {project.name} is linked to their
          reporter&apos;s {pluginName(c.plugin_id)} account, so no request was made.{" "}
          {isAdmin
            ? "Say who each reporter is, and the issue becomes their request at the next check, within 30 s."
            : `An admin says who each reporter is${admins ? `: ${admins}` : ""}.`}
        </p>
        <ul aria-label="Issues waiting for an owner">
          {rows.map((issue) => (
            <HeldIssueRow
              key={issue.key}
              issue={issue}
              release={releases[issue.key]}
              released={
                held.data?.released.find((r) => r.key === issue.key) ?? releasedEntry(c, issue.key)
              }
              plugin={c.plugin_id}
              project={project.name}
              canLink={isAdmin}
              people={people}
              open={open === issue.key}
              onOpen={(on) => {
                setOpen(on ? issue.key : null);
              }}
              onSaved={(person) => {
                release(issue, person);
                setOpen(null);
                onSaved();
              }}
            />
          ))}
        </ul>
        <p role="status" className="sr-only">
          {said}
        </p>
      </CardBody>
    </Card>
  );
}
