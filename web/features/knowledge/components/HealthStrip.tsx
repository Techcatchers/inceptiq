// The health page's fact strip (ui/status-strip): the last sync and its own result, the entries by
// kind, the embedding coverage (planning) or the text index (code), and the problems.
import { count, nounsOf } from "@/features/integrations/helpers";
import { formatCount } from "@/lib/numbers";
import { StatusStrip } from "@/ui/status-strip";
import { hasProblem, lastRead, sourceChecks } from "../health";
import { kindCount, sourceEntries } from "../helpers";
import { NODE_KINDS, type KbSource } from "../schemas";
import { Ago } from "./Ago";

const RESULT: Record<string, string> = {
  ok: "it read something new",
  unchanged: "it found nothing new",
  failed: "it didn't finish",
  running: "reading now",
  queued: "queued",
};

export function HealthStrip({ source }: { source: KbSource }) {
  const { resources, connection: c } = source;
  const last = lastRead(resources);
  const latest = resources.find((r) => r.synced_at === last);
  const nodes: Record<string, number> = {};
  for (const r of resources)
    for (const [k, n] of Object.entries(r.nodes)) nodes[k] = (nodes[k] ?? 0) + n;
  const kinds = NODE_KINDS.filter((k) => (nodes[k] ?? 0) > 0)
    .map((k) => kindCount(k, nodes[k] ?? 0))
    .join(" · ");
  const e = sourceChecks(resources).embeddings;
  const problems = resources.filter(hasProblem).length;
  return (
    <StatusStrip
      items={[
        {
          label: "Last sync",
          value: last ? <Ago at={last} /> : "Not read yet",
          sub: latest?.status ? RESULT[latest.status] : undefined,
        },
        { label: "Entries", value: formatCount(sourceEntries(source)), sub: kinds || undefined },
        e
          ? {
              label: "Embedded",
              value: `${formatCount(e.embedded)} of ${formatCount(e.embeddable)}`,
              sub:
                e.embedded < e.embeddable
                  ? `${formatCount(e.embeddable - e.embedded)} failed`
                  : "line items",
            }
          : { label: "Search", value: "Text index", sub: "on the worker" },
        {
          label: "Problems",
          value: problems
            ? `${formatCount(problems)} of ${count(resources.length, nounsOf(c.plugin_id))}`
            : "None",
          sub: problems ? undefined : `every ${nounsOf(c.plugin_id).one} read`,
        },
      ]}
    />
  );
}
