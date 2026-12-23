"use client";

// A system's sandbox code, under its change, for everyone: View sandbox code
// opens two tabs, one at a time, full width. Cited source (first) is every slice PROTOLAB was sent,
// as it is at the snapshot; Sandbox code is the Python each run wrote for the sandbox to compute the
// figures, as one diff, today against after, with the run picker. Cited source is the default while
// the picked run has a draft; with none, the change above already lists the cited sources, so it
// opens on Sandbox code. In the URL: &sandbox=<system> opens it, &pane=code or &pane=source picks a tab
// (&tab is the CR page's); the default tab drops &pane. Said plainly to be how the figures were
// computed, not a change to the system. All of it is untrusted text: ui/code-compare and
// ui/source-lines show it as text.
import { commitTitle, withCommit } from "@/features/contract/helpers";
import { Button } from "@/ui/button";
import { CodeCompare } from "@/ui/code-compare";
import { ChevronDown, ChevronUp, FileCode } from "@/ui/icons";
import { SourceLines } from "@/ui/source-lines";
import { TabBar, TabPanel, Tabs } from "@/ui/tabs";
import { citedLines, type codeRuns, shortPath } from "../helpers";
import type { System } from "../schemas";
import { useUrlState } from "../useUrlState";

const TABS = [
  { id: "source", label: "Cited source" },
  { id: "code", label: "Sandbox code" },
];

const NOTE = "text-meta text-ink-muted px-card-x border-hairline border-t py-2";

/** Every cited slice as it is at the snapshot, or that none was kept. */
function citedSources(system: System) {
  const sources = system.sources ?? [];
  if (!sources.length)
    return <p className={NOTE}>This run didn&apos;t keep the cited source for {system.label}.</p>;
  return sources.map((s) => (
    <SourceLines
      key={s.ref}
      system={system.label}
      className="border-t"
      source={{
        label: withCommit(shortPath(s.path), system.commit),
        title: commitTitle(system.commit),
        startLine: s.start_line,
        text: s.text,
        cited: citedLines(system, s.ref),
        formula: system.kind === "planning",
      }}
    />
  ));
}

export function SandboxCode({
  system,
  runs,
  at,
  onPick,
}: {
  system: System;
  runs: ReturnType<typeof codeRuns>;
  at: number;
  onPick: (at: number) => void;
}) {
  const url = useUrlState();
  const open = url.params.get("sandbox") === system.id;
  const fallback = runs[at]?.draft ? "source" : "code";
  const asked = url.params.get("pane");
  const tab = asked === "code" || asked === "source" ? asked : fallback;
  const panel = `sandbox-${system.id}`;
  return (
    <div className="grid grid-cols-[minmax(0,1fr)]">
      <div className="px-card-x border-hairline border-t py-2">
        <Button
          variant="secondary"
          aria-expanded={open}
          aria-controls={open ? panel : undefined}
          onPress={() => {
            url.set({ sandbox: open ? null : system.id, pane: null });
          }}
        >
          <FileCode aria-hidden="true" />
          {open ? "Hide sandbox code" : "View sandbox code"}
          {open ? <ChevronUp aria-hidden="true" /> : <ChevronDown aria-hidden="true" />}
        </Button>
      </div>
      {open && (
        <div id={panel}>
          <Tabs
            selected={tab}
            onSelect={(id) => {
              url.set({ pane: id === fallback ? null : id });
            }}
          >
            <div className="px-card-x border-hairline border-t">
              <TabBar label={`${system.label}: cited source or sandbox code`} items={TABS} />
            </div>
            <TabPanel id="source" className="rounded-none">
              {citedSources(system)}
            </TabPanel>
            <TabPanel id="code" className="rounded-none">
              {runs.length ? (
                <>
                  <p className={NOTE}>
                    The functions the sandbox ran to compute the figures, today and after. They
                    aren&apos;t a change to {system.label}: that&apos;s above.
                  </p>
                  <CodeCompare system={system.label} runs={runs} run={at} onRun={onPick} />
                </>
              ) : (
                <p className={NOTE}>
                  This run didn&apos;t keep the generated code for {system.label}.
                </p>
              )}
            </TabPanel>
          </Tabs>
        </div>
      )}
    </div>
  );
}
