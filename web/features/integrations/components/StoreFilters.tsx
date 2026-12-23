"use client";

// The store's category filter: one choice, radio pills, kept in the URL (?filter=code) so a link opens
// it. The URL is replaced, not pushed, so Back leaves the page rather than stepping through filters.
// Arrow keys move between pills, as native radios do.
import { cn } from "@/ui/cn";
import { CATEGORIES, type Category } from "../catalog";

interface Props {
  value: Category | "all";
  counts: Record<Category | "all", number>;
  onChange: (value: Category | "all") => void;
}

export function StoreFilters({ value, counts, onChange }: Props) {
  const options = [{ id: "all" as const, label: "All" }, ...CATEGORIES];
  return (
    <fieldset className="flex flex-wrap gap-2">
      <legend className="sr-only">Filter the store by category</legend>
      {options.map((option) => {
        const checked = value === option.id;
        return (
          <label
            key={option.id}
            className={cn(
              "text-meta relative inline-flex h-8 cursor-pointer items-center gap-1 rounded-full border px-3",
              "has-focus-visible:outline-accent has-focus-visible:outline-2 has-focus-visible:outline-offset-2",
              checked
                ? "border-accent bg-accent-tint text-accent-strong font-medium"
                : "border-hairline bg-card text-ink-muted hover:border-border-strong hover:text-ink",
            )}
          >
            <input
              type="radio"
              name="store-filter"
              value={option.id}
              checked={checked}
              onChange={() => {
                onChange(option.id);
              }}
              className="absolute inset-0 m-0 cursor-pointer opacity-0"
            />
            {option.label}
            <span className="tabular-nums">{counts[option.id]}</span>
          </label>
        );
      })}
    </fieldset>
  );
}
