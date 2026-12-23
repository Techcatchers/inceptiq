"use client";

// The proposed structure (DESIGN.md): the system list's last row, on surface. Why the objects exist
// and that their values are generated, the schema table with whether the runs agreed, then View DDL
// (a system's `db_schema` draft) or View model change (its `planning_model` draft), each opening the
// draft's `changes` inline as a focusable, labelled region. Code renders them; shown as text.
import { useState } from "react";
import { Button } from "@/ui/button";
import { Box, ChevronDown, ChevronUp } from "@/ui/icons";
import { SchemaTable } from "@/ui/schema-table";
import { useSimulateView } from "../context";
import { proposedRows, structureDrafts } from "../helpers";
import type { Proposed } from "../schemas";

export function ProposedStructure({ proposed }: { proposed: Proposed[] }) {
  const { sim } = useSimulateView();
  const [open, setOpen] = useState<string | null>(null);
  const rows = proposed.flatMap((p) => proposedRows(sim, p));
  const drafts = structureDrafts(sim);
  const shown = drafts.find((d) => d.key === open);
  return (
    <li className="bg-surface px-card-x grid grid-cols-[minmax(0,1fr)] gap-3 py-4">
      <h3 className="flex items-center gap-2 font-semibold">
        <Box aria-hidden="true" className="text-ink-muted size-4" />
        Proposed structure
      </h3>
      <p className="max-w-[68ch]">
        New objects the change needs. No real data exists for them yet, so PROTOLAB generates their
        values for the simulation, marked “proposed · generated” on each record.
      </p>
      <div className="bg-card border-hairline overflow-hidden rounded-md border">
        <SchemaTable caption="The new objects the change needs" rows={rows} />
      </div>
      {drafts.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {drafts.map((d) => (
            <Button
              key={d.key}
              variant="secondary"
              aria-label={drafts.length > 1 ? `View ${d.word} for ${d.label}` : undefined}
              aria-expanded={open === d.key}
              onPress={() => {
                setOpen(open === d.key ? null : d.key);
              }}
            >
              View {d.word}
              {open === d.key ? (
                <ChevronUp aria-hidden="true" />
              ) : (
                <ChevronDown aria-hidden="true" />
              )}
            </Button>
          ))}
        </div>
      )}
      {shown && (
        <pre
          tabIndex={0}
          role="region"
          aria-label={`The ${shown.word} for ${shown.label}`}
          className="bg-card border-hairline text-mono focus-visible:outline-accent overflow-x-auto rounded-md border p-3 font-mono whitespace-pre outline-none focus-visible:outline-2"
        >
          <code>{shown.changes}</code>
        </pre>
      )}
    </li>
  );
}
