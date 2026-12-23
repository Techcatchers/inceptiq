"use client";

// One system (DESIGN.md, System row): its icon and name, its source truncated directory-first, its
// role and need chips, then Today and After in body text with their decision tags. View code (or
// View formula) opens its change inline below the row, with its sandbox code under that, kept in
// the URL (&code=<system>). A consumer reads "No change suggested". Lines are model-written text: shown as text.
import { commitTitle } from "@/features/contract/helpers";
import { Button } from "@/ui/button";
import { ChevronDown, ChevronUp, Code, Database, Layers, type LucideIcon } from "@/ui/icons";
import { NeedChip, RoleChip } from "@/ui/role-chip";
import { useSimulateView } from "../context";
import { afterLabel, codeRuns, needOf, sourceLine } from "../helpers";
import { systemRowId } from "../two-runs";
import type { System } from "../schemas";
import { useUrlState } from "../useUrlState";
import { SystemCode } from "./SystemCode";
import { SystemLines } from "./SystemLines";

const ICONS: Record<System["kind"], LucideIcon> = {
  code: Code,
  planning: Layers,
  database: Database,
};

const VIEW: Record<System["kind"], string> = {
  code: "code",
  planning: "formula",
  database: "schema",
};

/** The row's heading, which View the draft scrolls to and focuses. */
/** The row's heading, which View the draft scrolls to and focuses: `systemRowId` (two-runs). */

export function SystemRow({ system }: { system: System }) {
  const { sim } = useSimulateView();
  const url = useUrlState();
  const open = url.params.get("code") === system.id;
  const Icon = ICONS[system.kind];
  const need = needOf(system, sim.proposed);
  const consumer = system.roles.includes("consumer");
  const panel = `code-${system.id}`;
  const viewable = Boolean(system.sources?.length) || codeRuns(sim, system.id).length > 0;
  return (
    <li>
      <div className="px-card-x grid grid-cols-[minmax(0,1fr)] gap-2 py-4">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
          <Icon aria-hidden="true" className="text-ink-muted size-4 shrink-0" />
          <h3
            id={systemRowId(system.id)}
            tabIndex={-1}
            className="focus-visible:outline-accent scroll-mt-4 rounded-sm font-semibold outline-none focus-visible:outline-2 focus-visible:outline-offset-2"
          >
            {system.label}
          </h3>
          <code
            translate="no"
            className="text-meta text-ink-muted min-w-0 truncate font-mono"
            title={commitTitle(system.commit)}
          >
            {sourceLine(system)}
          </code>
          {system.roles.map((r) => (
            <RoleChip key={r} role={r} />
          ))}
          {need && <NeedChip change={need} />}
          {viewable && (
            <Button
              variant="secondary"
              className="ml-auto"
              aria-expanded={open}
              aria-controls={open ? panel : undefined}
              onPress={() => {
                url.set({
                  code: open ? null : system.id,
                  run: null,
                  fn: null,
                  sandbox: null,
                  pane: null,
                });
              }}
            >
              View {VIEW[system.kind]}
              {open ? <ChevronUp aria-hidden="true" /> : <ChevronDown aria-hidden="true" />}
            </Button>
          )}
        </div>
        <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-4 gap-y-1">
          <dt className="text-meta text-ink-muted pt-0.5">Today</dt>
          <dd className="max-w-[72ch]">
            <SystemLines items={system.today} empty="Not stated for this run." />
          </dd>
          <dt className="text-meta text-ink-muted pt-0.5">{afterLabel(sim)}</dt>
          <dd className="max-w-[72ch]">
            <SystemLines
              items={system.after}
              empty={consumer ? "No change suggested." : "Not stated for this run."}
            />
          </dd>
        </dl>
      </div>
      {open && viewable && (
        <div id={panel}>
          <SystemCode system={system} />
        </div>
      )}
    </li>
  );
}
