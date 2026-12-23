"use client";

// One, several or all (approved OAuth delta, screens 2 and 3): the project's scope over what the
// sign-in can read. With "all", the scope follows the grant, including what's granted later.
// Shown only where the catalog offers it: never for a planning connection (ADR 0006 §8).
import { cn } from "@/ui/cn";
import type { Reads } from "../catalog";

interface Props {
  copy: NonNullable<Reads["all"]>;
  all: boolean;
  granted: number;
  onChange: (all: boolean) => void;
}

export function ScopeChoice({ copy, all, granted, onChange }: Props) {
  const options = [
    { all: false, ...copy.pick },
    { all: true, ...copy.all(granted) },
  ];
  return (
    <fieldset className="grid gap-2">
      <legend className="sr-only">What this project uses</legend>
      {options.map((option) => (
        <label
          key={String(option.all)}
          className={cn(
            "flex cursor-pointer items-start gap-3 rounded-md border p-3",
            "has-focus-visible:outline-accent has-focus-visible:outline-2 has-focus-visible:outline-offset-2",
            all === option.all
              ? "border-accent bg-accent-tint"
              : "border-hairline hover:bg-surface",
          )}
        >
          <input
            type="radio"
            name="scope"
            checked={all === option.all}
            onChange={() => {
              onChange(option.all);
            }}
            className="accent-accent mt-1 size-4 shrink-0"
          />
          <span className="grid gap-0.5">
            <strong className="font-semibold">{option.title}</strong>
            <span className="text-meta text-ink-muted">{option.hint}</span>
          </span>
        </label>
      ))}
    </fieldset>
  );
}
