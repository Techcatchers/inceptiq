"use client";

// "Make CRs from" on a tickets connection's page: the saved filter at
// rest, or, for admins, the filter being edited in place. Saving says so politely and puts focus back
// on Edit filter (or on the card's heading once the rule is removed); Cancel returns to where it began.
// Everyone else sees it read-only (the page's lock note names the admin).
import { useEffect, useRef, useState } from "react";
import { Button } from "@/ui/button";
import { Card, CardHeader } from "@/ui/card";
import { Pencil } from "@/ui/icons";
import type { Person, Project } from "@/features/profile/api";
import type { Connection } from "../api";
import { pluginName } from "../helpers";
import { isTickets } from "../tickets-helpers";
import { IntakeEdit } from "./IntakeEdit";
import { IntakeSaved } from "./IntakeSaved";

interface Props {
  connection: Connection;
  project: Project;
  isAdmin: boolean;
  people: Person[];
}

export function IntakeCard({ connection: c, project, isAdmin, people }: Props) {
  const rule = c.scope.intake ?? null;
  // The filter being edited starts from this; null at rest.
  const [editing, setEditing] = useState<string | null>(null);
  const [said, setSaid] = useState("");
  const heading = useRef<HTMLHeadingElement>(null);
  const edit = useRef<HTMLButtonElement>(null);
  const open = (start: string) => {
    setSaid("");
    setEditing(start);
  };
  // Where focus goes once the edit closes: Edit filter may only mount when the saved row arrives.
  const focusTo = useRef<"edit" | "heading" | null>(null);
  useEffect(() => {
    const target = focusTo.current === "edit" ? edit.current : heading.current;
    if (!focusTo.current || !target) return;
    focusTo.current = null;
    target.focus();
  });
  const close = (to: "edit" | "heading") => {
    focusTo.current = to;
    setEditing(null);
  };

  if (!isTickets(c.plugin_id)) return null;
  return (
    <Card>
      <CardHeader>
        <h2 ref={heading} tabIndex={-1} className="text-title min-w-0 font-semibold">
          Make CRs from
        </h2>
        {isAdmin && rule && editing === null && (
          <span className="ml-auto">
            <Button
              ref={edit}
              variant="secondary"
              onPress={() => {
                open(rule.filter);
              }}
            >
              <Pencil aria-hidden="true" />
              Edit filter
            </Button>
          </span>
        )}
      </CardHeader>
      {editing !== null ? (
        <IntakeEdit
          connection={c}
          project={project}
          people={people}
          start={editing}
          onCancel={() => {
            close(rule ? "edit" : "heading");
          }}
          onSaved={(removed) => {
            setSaid(
              removed
                ? `Filter removed. No requests are made from ${pluginName(c.plugin_id)}.`
                : "Filter saved. Issues updated from now on become requests.",
            );
            close(removed ? "heading" : "edit");
          }}
        />
      ) : (
        <IntakeSaved
          connection={c}
          people={people}
          onAdd={
            isAdmin
              ? () => {
                  open("");
                }
              : null
          }
        />
      )}
      <p role="status" className="sr-only">
        {said}
      </p>
    </Card>
  );
}
