"use client";

// What the sign-in can read, by ref, to tick for this project (approved OAuth delta, screen 2): GitHub's
// repos, and any plugin's flat list. Each shows what the plugin knows about it; with "all granted"
// they're shown ticked and fixed.
import type { Resource } from "../api";

interface Props {
  /** The list's name for a screen reader: "Repos the sign-in can read". */
  label: string;
  resources: Resource[];
  picked: string[];
  all: boolean;
  onToggle: (ref: string, on: boolean) => void;
}

function facts(resource: Resource): string {
  const { default_branch: branch, language, visibility } = resource.attrs;
  return [
    typeof branch === "string" && `default branch ${branch}`,
    typeof language === "string" && language,
    typeof visibility === "string" && visibility,
  ]
    .filter(Boolean)
    .join(" · ");
}

export function RepoChecklist({ label, resources, picked, all, onToggle }: Props) {
  return (
    <ul aria-label={label} className="border-hairline border-y">
      {resources.map((resource) => {
        const id = `repo-${resource.ref}-facts`;
        const on = all || picked.includes(resource.ref);
        return (
          <li
            key={resource.ref}
            className="border-hairline grid grid-cols-[minmax(0,1fr)_auto] items-start gap-3 px-4 py-3 not-first:border-t"
          >
            <span className="grid min-w-0 gap-0.5">
              {/* The checkbox sits in its label: one hit target for both. */}
              <label className="text-mono flex cursor-pointer items-start gap-3 font-mono font-medium [overflow-wrap:anywhere]">
                <input
                  type="checkbox"
                  checked={on}
                  disabled={all}
                  aria-describedby={id}
                  onChange={(event) => {
                    onToggle(resource.ref, event.target.checked);
                  }}
                  className="accent-accent mt-1 size-4 shrink-0"
                />
                {resource.ref}
              </label>
              <span id={id} className="text-meta text-ink-muted pl-7">
                {facts(resource) || resource.name}
              </span>
            </span>
            <span className="text-meta text-ink-muted">{on ? "Used" : "Not used"}</span>
          </li>
        );
      })}
    </ul>
  );
}
