// A version's What changed, behind Show more: the decisions new or changed, those no longer in force,
// and the scenarios added.
import { ShowMore } from "@/ui/show-more";
import type { Version } from "../schemas";

export function WhatChanged({ v }: { v: Version }) {
  const changed = [...new Set([...v.changed, ...v.reason.decisions])];
  const { added } = v.reason;
  if (!changed.length && !v.removed.length && !added.length) return null;
  return (
    <ShowMore label="What changed">
      <ul className="grid gap-1">
        {changed.length > 0 && <li>New or changed decisions: {changed.join(", ")}</li>}
        {v.removed.length > 0 && <li>Decisions no longer in force: {v.removed.join(", ")}</li>}
        {added.length > 0 && <li>Scenarios added: {added.join(", ")}</li>}
      </ul>
    </ShowMore>
  );
}
