"use client";

// One department in the person dialog (the question-option look): a checkbox labelled by its name,
// who is in it in this project under it, and once chosen, the "Signs off" switch on its right (under
// the name below 40rem). Turning off its last sign-off warns inside the row; it never blocks.
import { cn } from "@/ui/cn";
import { TriangleAlert } from "@/ui/icons";
import { Switch } from "@/ui/switch";
import type { Department, Pick } from "../api";

export const departmentBoxId = (id: string) => `department-${id}`;

interface Props {
  department: Department;
  pick: Pick | undefined;
  meta: { text: string; warn: boolean };
  /** This edit turns off the department's last sign-off. */
  warn: boolean;
  /** Created in this dialog: tagged New. */
  isNew: boolean;
  isReadOnly: boolean;
  onToggle: (id: string, on: boolean) => void;
  onSignsOff: (id: string, on: boolean) => void;
}

export function DepartmentRow(props: Props) {
  const { department: d, pick, meta, warn, isNew, isReadOnly, onToggle, onSignsOff } = props;
  const metaId = `${departmentBoxId(d.id)}-meta`;
  return (
    <li
      className={cn(
        "grid min-h-11 grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 gap-y-1 rounded-md border px-4 py-3 max-sm:grid-cols-1",
        pick ? "border-accent bg-accent-tint" : "border-hairline bg-card",
      )}
    >
      <span className="grid min-w-0 gap-0.5">
        <label className="flex cursor-pointer items-center gap-3 font-medium">
          <input
            id={departmentBoxId(d.id)}
            type="checkbox"
            checked={Boolean(pick)}
            disabled={isReadOnly}
            aria-describedby={metaId}
            onChange={(event) => {
              onToggle(d.id, event.target.checked);
            }}
            className="accent-accent size-4 shrink-0"
          />
          {d.name}
          {isNew && (
            <span className="text-tag text-ink-muted border-hairline bg-card rounded-sm border px-1.5 font-normal">
              New
            </span>
          )}
        </label>
        <span
          id={metaId}
          className={cn(
            "text-meta flex items-center gap-1 pl-7",
            meta.warn ? "text-warning" : "text-ink-muted",
          )}
        >
          {meta.warn && <TriangleAlert aria-hidden="true" className="size-3.5 shrink-0" />}
          {meta.text}
        </span>
      </span>
      {pick && (
        <Switch
          isSelected={pick.signs_off}
          isReadOnly={isReadOnly}
          srSuffix={` for ${d.name}`}
          className="max-sm:pl-7"
          onChange={(on) => {
            onSignsOff(d.id, on);
          }}
        >
          Signs off
        </Switch>
      )}
      {warn && (
        <p className="text-meta text-warning col-span-full flex items-start gap-1.5 pl-7">
          <TriangleAlert aria-hidden="true" className="mt-px size-3.5 shrink-0" />
          Nobody else signs off for {d.name}. Its questions will go back to the requester.
        </p>
      )}
    </li>
  );
}
