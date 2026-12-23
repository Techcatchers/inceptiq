"use client";

// A filter toggle (DESIGN.md: Decisions' "This project's requests", Requests' Needs you): a native
// checkbox in a 2.25rem labelled control (a filter, not a setting, so not a switch), border-strong,
// radius md; checked, the accent tint, accent border and accent-strong words, the tick saying it's on.
// An optional count follows in tabular meta, ink-muted, held at 2ch so the control never changes
// width, and describes the checkbox.
import { useId, type ReactNode } from "react";
import { cn } from "./cn";

export function CheckboxControl({
  checked,
  onChange,
  count,
  className,
  children,
}: {
  checked: boolean;
  onChange: (on: boolean) => void;
  /** Read after the name, as its description ("9"); null holds its place while it loads. */
  count?: number | null;
  className?: string;
  children: ReactNode;
}) {
  const id = useId();
  return (
    <label
      className={cn(
        "group/cb border-border-strong bg-canvas hover:bg-surface-muted inline-flex h-9 cursor-pointer items-center gap-2 rounded-md border px-3 whitespace-nowrap",
        "has-checked:bg-accent-tint has-checked:border-accent has-checked:text-accent-strong",
        "has-focus-visible:outline-accent has-focus-visible:outline-2 has-focus-visible:outline-offset-2",
        className,
      )}
    >
      <input
        type="checkbox"
        checked={checked}
        aria-describedby={typeof count === "number" ? id : undefined}
        onChange={(e) => {
          onChange(e.target.checked);
        }}
        className="accent-accent size-4 outline-none"
      />
      {children}
      {count !== undefined && (
        // Its description, not its name: "Needs you", described by "9".
        <span
          id={id}
          aria-hidden="true"
          className="text-ink-muted group-has-checked/cb:text-accent-strong min-w-[2ch] font-normal tabular-nums"
        >
          {count}
        </span>
      )}
    </label>
  );
}
