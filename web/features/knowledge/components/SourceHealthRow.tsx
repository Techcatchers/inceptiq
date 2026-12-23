// One connection on the Sources tab: its health over its repos, models or tables, their versions and
// the newest read, and the first problem in the stored reason's fixed words (ADR 0017 §3). The row
// opens the source's health page.
import { count, nounsOf, pluginName } from "@/features/integrations/helpers";
import { sentence } from "@/features/integrations/reads";
import { formatCount } from "@/lib/numbers";
import { Plug } from "@/ui/icons";
import { hasProblem, sourceStatus } from "../health";
import { resourceIcon, sourceEntries, sourceHref } from "../helpers";
import type { KbSource } from "../schemas";
import { ReadLine } from "./ReadLine";
import { SourceRow } from "./SourceRow";

function problemOf(source: KbSource) {
  const r = source.resources.find(hasProblem);
  if (!r) return null;
  const why = r.missing ? "access to it was removed" : (r.error ?? r.reason ?? "it needs a look");
  return `${r.name}: ${sentence(why)}`;
}

export function SourceHealthRow({ source }: { source: KbSource }) {
  const c = source.connection;
  const first = source.resources[0];
  return (
    <SourceRow
      icon={first ? resourceIcon(first.kind) : Plug}
      name={pluginName(c.plugin_id)}
      suffix={count(source.resources.length, nounsOf(c.plugin_id))}
      entries={`${formatCount(sourceEntries(source))} entries`}
      status={sourceStatus(source)}
      line={<ReadLine resources={source.resources} named />}
      problem={problemOf(source)}
      href={sourceHref(c.id)}
    />
  );
}
