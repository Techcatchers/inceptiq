"use client";

// The open "Create department" box (inside the person dialog, never a nested dialog): a dashed
// surface box with the "New department" field, Cancel and Create. Enter creates; Esc or Cancel
// closes it. An empty name, or a name the org has in any case, is refused under the field; for the
// latter, "Choose Finance" chooses that department instead.
import { useState, type KeyboardEvent } from "react";
import { messageOf } from "@/lib/api/client";
import { Button, TextButton } from "@/ui/button";
import { CircleX } from "@/ui/icons";
import { Input, Label, TextField } from "@/ui/text-field";
import { DepartmentTaken, type Department } from "../api";
import { useCreateDepartment } from "../hooks";

interface Props {
  org: string;
  departments: Department[];
  /** Created (`isNew`) or an existing one chosen instead; the box closes either way. */
  onChoose: (department: Department, isNew: boolean) => void;
  onCancel: () => void;
}

interface Refusal {
  text: string;
  existing?: Department;
}

const ERROR_ID = "new-department-error";

/** A department the org already has, by name in any case, or by the 409's ID. */
const taken = (existing: Department): Refusal => ({
  text: `${existing.name} already exists.`,
  existing,
});

/** The refusal under the field, with "Choose Finance" for a department the org has. */
function refusalLine(refusal: Refusal, onChoose: Props["onChoose"]) {
  const { existing } = refusal;
  return (
    <p id={ERROR_ID} role="alert" className="text-meta text-danger flex items-start gap-1.5">
      <CircleX aria-hidden="true" className="mt-px size-3.5 shrink-0" />
      <span>
        {refusal.text}
        {existing && (
          <>
            {" "}
            <TextButton
              className="text-meta underline underline-offset-2"
              onPress={() => {
                onChoose(existing, false);
              }}
            >
              Choose {existing.name}
            </TextButton>
          </>
        )}
      </span>
    </p>
  );
}

export function NewDepartmentBox({ org, departments, onChoose, onCancel }: Props) {
  const [name, setName] = useState("");
  const [refusal, setRefusal] = useState<Refusal | null>(null);
  const create = useCreateDepartment();

  const submit = () => {
    const typed = name.trim();
    const known = departments.find((d) => d.name.toLowerCase() === typed.toLowerCase());
    if (!typed || known) {
      setRefusal(known ? taken(known) : { text: "Enter a name for the department." });
      return;
    }
    create.mutate(typed, {
      onSuccess: (made) => {
        onChoose(made, true);
      },
      onError: (error) => {
        const existing =
          error instanceof DepartmentTaken ? departments.find((d) => d.id === error.id) : undefined;
        setRefusal(existing ? taken(existing) : { text: messageOf(error) });
      },
    });
  };
  const onKeyDown = (event: KeyboardEvent) => {
    if (event.key !== "Enter" && event.key !== "Escape") return;
    // Enter never submits the dialog's form; Esc closes the box first, not the dialog.
    event.preventDefault();
    event.stopPropagation();
    if (event.key === "Enter") submit();
    else onCancel();
  };

  return (
    <div className="border-border-strong bg-surface grid gap-2 rounded-md border border-dashed p-3">
      <div className="flex flex-wrap items-end gap-2">
        <TextField
          value={name}
          onChange={(next) => {
            setName(next);
            setRefusal(null);
          }}
          isInvalid={Boolean(refusal)}
          isReadOnly={create.isPending}
          className="min-w-48 flex-1"
        >
          <Label>New department</Label>
          <Input
            autoFocus
            placeholder="e.g. Revenue Operations"
            autoComplete="off"
            aria-errormessage={refusal ? ERROR_ID : undefined}
            onKeyDown={onKeyDown}
          />
        </TextField>
        <Button variant="ghost" onPress={onCancel}>
          Cancel
        </Button>
        <Button variant="secondary" isPending={create.isPending} onPress={submit}>
          {create.isPending ? "Creating…" : "Create"}
        </Button>
      </div>
      {refusal && refusalLine(refusal, onChoose)}
      <p className="text-meta text-ink-muted">
        Departments are shared by every project in {org}. It&apos;s chosen for this person once
        created.
      </p>
    </div>
  );
}
