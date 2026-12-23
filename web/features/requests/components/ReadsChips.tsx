"use client";

// What the project can read, under the composer: each connected integration with its health, and a
// pointer to Integrations (the headline above names the project). The composer never offers a source
// it can't read. With nothing connected it's left out: the composer says what to do instead.
import type { Connection } from "@/features/integrations/api";
import { nounsOf, resourceLabel, resourceRows } from "@/features/integrations/helpers";
import { useConnections, useManifests } from "@/features/integrations/hooks";
import type { Project } from "@/features/profile/api";
import { TextLink } from "@/ui/link";
import { Skeleton } from "@/ui/skeleton";
import { StatusLabel } from "@/ui/status-label";

/** What the connection reads, as a chip says it: one resource by its name, several as a count. */
export function usedLabel(c: Connection): { text: string; mono: boolean } | null {
  const used = c.scope.resources;
  const first = used[0];
  if (first === undefined) return null;
  if (used.length > 1)
    return { text: `${String(used.length)} ${nounsOf(c.plugin_id).many}`, mono: false };
  const row = resourceRows(c).find((r) => r.ref === first);
  const name = row?.resource ? resourceLabel(row, c.plugin_id).name : null;
  return name ? { text: name, mono: false } : { text: first, mono: true };
}

export function ReadsChips({ project }: { project: Project }) {
  const connections = useConnections(project.id);
  const manifests = useManifests();
  const on = (connections.data?.rows ?? []).filter((c) => c.enabled);
  const nameOf = (id: string) => manifests.data?.find((m) => m.id === id)?.name ?? id;
  // While they load: one line the chips' height, so nothing flashes or shifts.
  if (connections.isPending)
    return (
      <div aria-hidden="true" className="flex justify-center">
        <Skeleton className="h-[1.55rem] w-56 rounded-full" />
      </div>
    );
  // Nothing connected: the composer's own line says what to do (ProjectHome's useBlocked).
  if (connections.data?.rows.length === 0) return null;
  return (
    <div
      role="group"
      aria-label={`What ${project.name} can read`}
      className="text-meta text-ink-muted flex flex-wrap items-center justify-center gap-x-3 gap-y-2"
    >
      {on.map((c) => {
        const used = usedLabel(c);
        return (
          <span key={c.id} className="bg-surface-muted rounded-full px-2.5 py-1">
            <StatusLabel tone={c.health === "ok" ? "ok" : "warn"} className="[&_svg]:size-3.5">
              <span className="text-ink-muted">
                {nameOf(c.plugin_id)}
                <span className="sr-only">
                  , {c.health === "ok" ? "healthy" : "needs attention"}
                </span>
                {used && (
                  <>
                    {" "}
                    · <span className={used.mono ? "font-mono" : undefined}>{used.text}</span>
                  </>
                )}
              </span>
            </StatusLabel>
          </span>
        );
      })}
      <span>
        More integrations arrive one at a time ·{" "}
        <TextLink href="/integrations/">Integrations</TextLink>
      </span>
    </div>
  );
}
