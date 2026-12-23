"use client";

// Browse's filter from an entry's Show all (ADR 0017 §2, `linked_to`): a removable chip, "Calls flt"
// for flt's callers, "Called by flt" for what flt calls. Remove keeps the search and the other filters.
import { IconButton } from "@/ui/button";
import { X } from "@/ui/icons";
import type { NodeFilter } from "../api";
import { isCode, linkSentence } from "../helpers";
import { useKbEntry } from "../hooks";

/** What the listed entries do to the named one: "Calls" (its callers), "Called by" (what it calls). */
function verb(linked: NonNullable<NodeFilter["linked"]>) {
  const words = linkSentence(
    { kind: linked.edge, direction: linked.direction, heuristic: false },
    "",
  );
  return `${words.charAt(0).toUpperCase()}${words.slice(1)}`.trim();
}

export function LinkedChip({
  projectId,
  linked,
  onRemove,
}: {
  projectId: string;
  linked: NonNullable<NodeFilter["linked"]>;
  onRemove: () => void;
}) {
  const entry = useKbEntry(projectId, linked.id).data?.node;
  const code = entry ? isCode(entry.kind) : false;
  return (
    <p className="bg-surface-muted text-meta inline-flex w-fit max-w-full items-center gap-1 rounded-full py-0.5 pr-1 pl-2.5">
      <span className="min-w-0 truncate">
        <span className="text-ink-muted">{verb(linked)} </span>
        {entry ? (
          <span translate={code ? "no" : undefined} className={code ? "font-mono" : undefined}>
            {entry.name}
          </span>
        ) : (
          <>entry {linked.id}</>
        )}
      </span>
      <IconButton label="Remove this filter" icon={X} onPress={onRemove} />
    </p>
  );
}
