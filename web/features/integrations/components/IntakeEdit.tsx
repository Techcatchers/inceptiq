"use client";

// "Make CRs from" while an admin edits it: the filter, Check filter,
// then Cancel or Save filter. Saving restarts the clock; an empty save removes the rule. A filter the
// vendor refuses keeps the edit open, its words under the field, and focus in it.
import { useEffect, useRef, useState } from "react";
import { Button } from "@/ui/button";
import { CardBody, CardFooter } from "@/ui/card";
import type { Person, Project } from "@/features/profile/api";
import type { Connection } from "../api";
import { refusal, savedLine, scopeKeys } from "../tickets-helpers";
import { useSaveIntake } from "../tickets-hooks";
import { IntakeFilter } from "./IntakeFilter";

interface Props {
  connection: Connection;
  project: Project;
  people: Person[];
  /** The filter to start from: the saved one, or "" for "Add a filter". */
  start: string;
  onCancel: () => void;
  /** Saved: `removed` when the save was empty. */
  onSaved: (removed: boolean) => void;
}

export function IntakeEdit({ connection: c, project, people, start, onCancel, onSaved }: Props) {
  const [filter, setFilter] = useState(start);
  const save = useSaveIntake(project.id, c);
  const refused = refusal(save.error);
  const field = useRef<HTMLTextAreaElement>(null);
  const rule = c.scope.intake;

  useEffect(() => {
    field.current?.focus();
  }, []);

  const submit = () => {
    const removed = !filter.trim();
    save.mutate(filter, {
      onSuccess: () => {
        onSaved(removed);
      },
      onError: (error) => {
        if (refusal(error)) field.current?.focus();
      },
    });
  };

  return (
    <>
      <CardBody>
        <IntakeFilter
          connection={c}
          projectId={project.id}
          resources={c.scope.resources}
          label="Filter (JQL)"
          hint={`Applied inside ${scopeKeys(c)}. Saving starts the clock again: only issues created or updated after you save become requests. Empty it and save to stop making requests.`}
          value={filter}
          onChange={(value) => {
            setFilter(value);
            if (refused) save.reset();
          }}
          onCheck={() => {
            if (refused) save.reset();
          }}
          saveRefusal={refused}
          fieldRef={field}
        />
      </CardBody>
      <CardFooter>
        <span className="text-meta text-ink-muted">{rule && savedLine(rule, people)}</span>
        <span className="flex flex-wrap gap-2">
          <Button variant="secondary" onPress={onCancel}>
            Cancel
          </Button>
          <Button variant="primary" isPending={save.isPending} onPress={submit}>
            Save filter
          </Button>
        </span>
      </CardFooter>
    </>
  );
}
