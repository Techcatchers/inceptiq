"use client";

// One system's drafts (DESIGN.md, Drafts card): the system with its roles and source, why, then
// Changes (each draft's kind tag and the system's name, "Not applied", the proposed structure's table
// where it adds any, and its text) and Assertions (each rendered line, in the app's own terms). A
// change target with no draft shows its assertions alone. Each text is a focusable, labelled region;
// it's shown as text, never run or rendered.
import { Card, CardHeader, CardTitle } from "@/ui/card";
import { cn } from "@/ui/cn";
import { Code, Database, Layers } from "@/ui/icons";
import { RoleChip } from "@/ui/role-chip";
import { SchemaTable } from "@/ui/schema-table";
import { useContractView, useFocusTarget } from "../context";
import { kindLabel, schemaRows, sourceLabel, sourceTitle } from "../helpers";
import type { ContractSystem, Draft } from "../schemas";
import { DecisionTags } from "./DecisionTags";
import { DraftAssertions } from "./DraftAssertions";
import { PRE, TAG } from "./draft-styles";

const ICONS = { code: Code, database: Database, planning: Layers };

/** Code and formulas keep their lines; change lists and sentences wrap. */
const wraps = (kind: Draft["kind"]) => kind === "planning_model" || kind === "db_schema";

export function DraftCard({ system, drafts }: { system: ContractSystem; drafts: Draft[] }) {
  const { contract } = useContractView();
  const id = `draft-${system.id}`;
  useFocusTarget(id);
  const Icon = ICONS[system.kind];
  const rows = schemaRows(
    contract.proposed.find((p) => p.system === system.id)?.objects ?? [],
    system.label,
  );
  const decisions = [...new Set(drafts.flatMap((d) => d.decisions))];
  const assertions = drafts.length ? drafts.flatMap((d) => d.assertions) : system.assertions;
  return (
    <Card
      id={id}
      tabIndex={-1}
      className="focus-visible:outline-accent outline-none focus-visible:outline-2 focus-visible:outline-offset-2"
    >
      <CardHeader className="pb-3">
        <Icon aria-hidden="true" className="text-ink-muted size-4 shrink-0" />
        <CardTitle>{system.label}</CardTitle>
        {system.roles.map((r) => (
          <RoleChip key={r} role={r} />
        ))}
        <span className="text-meta text-ink-muted ml-auto" title={sourceTitle(system.source)}>
          {sourceLabel(system.source)}
        </span>
        {drafts.length > 0 && (
          <p className="basis-full">
            <span className="text-ink-muted">Why: </span>
            <DecisionTags labels={decisions} /> {drafts.map((d) => d.why).join(" ")}
          </p>
        )}
      </CardHeader>
      {drafts.length > 0 && (
        <section aria-labelledby={`${id}-c`} className="border-hairline grid gap-3 border-t pt-3">
          <h3 id={`${id}-c`} className="px-card-x font-semibold">
            Changes
          </h3>
          {drafts.map((d) => (
            <div key={`${d.kind}-${d.target}`} className="grid gap-2">
              <p className="px-card-x text-meta text-ink-muted flex flex-wrap items-center gap-2">
                <span className={TAG}>{kindLabel(d.kind)}</span>
                <span className="text-ink">{system.label}</span>
                <span className="text-tag bg-surface-muted rounded-sm px-1.5">Not applied</span>
                <span translate="no">{d.target}</span>
              </p>
              {(d.kind === "planning_model" || d.kind === "db_schema") && rows.length > 0 && (
                <SchemaTable caption={`The proposed structure in ${system.label}`} rows={rows} />
              )}
              <pre
                tabIndex={0}
                role="region"
                aria-label={`${kindLabel(d.kind)} for ${system.label}: ${d.target}`}
                className={cn(
                  PRE,
                  wraps(d.kind) ? "break-words whitespace-pre-wrap" : "whitespace-pre",
                )}
              >
                <code>{d.changes}</code>
              </pre>
            </div>
          ))}
        </section>
      )}
      <DraftAssertions id={id} system={system} assertions={assertions} />
    </Card>
  );
}
