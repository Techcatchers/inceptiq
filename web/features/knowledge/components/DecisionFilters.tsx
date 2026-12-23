"use client";

// The Decisions tab's filter row: the search (key, words or request) and "This project's requests", a
// native checkbox in a 2.25rem labelled control (a filter, not a setting, so not a switch). It keeps
// the focus after it filters, since the list filters in place.
import { CheckboxControl } from "@/ui/checkbox-control";
import { Input, Label, TextField } from "@/ui/text-field";

export function DecisionFilters({
  text,
  onText,
  project,
  onProject,
}: {
  text: string;
  onText: (text: string) => void;
  project: boolean;
  onProject: (on: boolean) => void;
}) {
  return (
    <div className="grid gap-2 sm:grid-cols-[minmax(0,1fr)_auto]">
      <TextField value={text} onChange={onText} className="grid min-w-0">
        <Label className="sr-only">Search decisions</Label>
        <Input
          type="search"
          autoComplete="off"
          spellCheck={false}
          placeholder="Search by key, words or request, like CR-1042"
        />
      </TextField>
      <CheckboxControl checked={project} onChange={onProject}>
        This project&apos;s requests
      </CheckboxControl>
    </div>
  );
}
