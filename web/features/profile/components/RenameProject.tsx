"use client";

// Rename in place (the People card's header; DESIGN.md: confirm in place, never a dialog): the
// project's name as a labelled field, prefilled, focused and selected, with Save and Cancel. Enter
// saves and Esc cancels. Refused as New project refuses (empty, over 60 characters, a name the org
// has in any case), inline, keeping the text. A 409 from the server reads through `projectConflict`,
// so a refusal that isn't about the name keeps its own reason. An unchanged name just closes. The
// slug never changes.
import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { ApiError, messageOf } from "@/lib/api/client";
import { Button } from "@/ui/button";
import { CircleX } from "@/ui/icons";
import { Input, Label, TextField } from "@/ui/text-field";
import type { Project } from "../api";
import { MAX_PROJECT_NAME, projectConflict, projectNameRefusal } from "../helpers";
import { useProjects, useRenameProject } from "../hooks";

const ERROR_ID = "rename-project-error";
const HINT_ID = "rename-project-hint";

interface Props {
  project: Project;
  /** Closed: the renamed project, or null for Cancel, Esc or an unchanged name. */
  onDone: (renamed: Project | null) => void;
}

/** The field's state, Save (with the name checks) and Esc. */
function useRename({ project, onDone }: Props) {
  const projects = useProjects().data ?? [];
  const rename = useRenameProject();
  const [name, setName] = useState(project.name);
  const [error, setError] = useState<string | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const pending = rename.isPending;

  useEffect(() => {
    input.current?.focus();
    input.current?.select();
  }, []);

  const refuse = (message: string) => {
    setError(message);
    input.current?.focus();
  };
  const submit = () => {
    const typed = name.trim();
    if (typed === project.name) {
      onDone(null);
      return;
    }
    const refusal = projectNameRefusal(projects, typed, project.id);
    if (refusal) {
      refuse(refusal);
      return;
    }
    rename.mutate(
      { id: project.id, name: typed },
      {
        onSuccess: onDone,
        onError: (failed) => {
          refuse(
            failed instanceof ApiError && failed.status === 409
              ? projectConflict(projects, typed, { detail: failed.message, except: project.id })
              : `The name wasn't saved. ${messageOf(failed)}`,
          );
        },
      },
    );
  };
  const onKeyDown = (event: KeyboardEvent) => {
    if (event.key !== "Escape" || pending) return;
    event.preventDefault();
    onDone(null);
  };
  const change = (next: string) => {
    setName(next);
    setError(null);
  };
  return { name, change, error, pending, input, submit, onKeyDown };
}

export function RenameProject({ project, onDone }: Props) {
  const { name, change, error, pending, input, submit, onKeyDown } = useRename({ project, onDone });
  return (
    <form
      noValidate
      aria-label={`Rename ${project.name}`}
      className="grid min-w-0 flex-1 basis-full gap-x-2 gap-y-1 sm:grid-cols-[minmax(0,1fr)_auto]"
      onKeyDown={onKeyDown}
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
    >
      <TextField
        value={name}
        onChange={change}
        isInvalid={Boolean(error)}
        isReadOnly={pending}
        isRequired
        name="project-name"
        className="grid min-w-0 gap-1"
      >
        <Label>Project name</Label>
        <Input
          ref={input}
          autoComplete="off"
          maxLength={MAX_PROJECT_NAME}
          aria-errormessage={error ? ERROR_ID : undefined}
          aria-describedby={error ? `${ERROR_ID} ${HINT_ID}` : HINT_ID}
        />
      </TextField>
      {/* Beside the field from 40rem; on phones under the error and hint, full width. */}
      <div className="flex gap-2 max-sm:order-last max-sm:mt-2 max-sm:*:flex-1 sm:col-start-2 sm:row-start-1 sm:self-end">
        <Button
          variant="ghost"
          isDisabled={pending}
          onPress={() => {
            onDone(null);
          }}
        >
          Cancel
        </Button>
        <Button type="submit" variant="primary" isPending={pending}>
          Save
        </Button>
      </div>
      {error && (
        <p id={ERROR_ID} role="alert" className="text-meta text-danger flex items-start gap-1.5">
          <CircleX aria-hidden="true" className="mt-px size-3.5 shrink-0" />
          {error}
        </p>
      )}
      <p id={HINT_ID} className="text-meta text-ink-muted">
        Its requests, integrations and people stay with it.
      </p>
    </form>
  );
}
