// "Make CRs from" at rest: the saved filter in mono, inside which
// projects, who saved it and when (only issues created or updated from then on become requests, never
// the backlog), and how many matched then. No filter: the projects are read for context only, with
// "Add a filter" for admins.
import { Button } from "@/ui/button";
import { CardBody } from "@/ui/card";
import type { Person } from "@/features/profile/api";
import type { Connection } from "../api";
import { pluginName } from "../helpers";
import { savedLine, scopeKeys } from "../tickets-helpers";

interface Props {
  connection: Connection;
  people: Person[];
  /** Admins only: opens the filter, empty. */
  onAdd: (() => void) | null;
}

export function IntakeSaved({ connection: c, people, onAdd }: Props) {
  const rule = c.scope.intake;
  const keys = scopeKeys(c);
  if (!rule) {
    return (
      <CardBody>
        <p>
          No filter. {keys} {c.scope.resources.length === 1 ? "is" : "are"} read for context only,
          and no requests are made from {pluginName(c.plugin_id)}.
        </p>
        {onAdd && (
          <div>
            <Button variant="secondary" onPress={onAdd}>
              Add a filter
            </Button>
          </div>
        )}
      </CardBody>
    );
  }
  const saved = savedLine(rule, people);
  return (
    <CardBody>
      <p
        translate="no"
        className="bg-surface border-hairline text-mono rounded-md border px-3 py-2 font-mono [overflow-wrap:anywhere]"
      >
        {rule.filter}
      </p>
      <p className="text-meta text-ink-muted max-w-prose tabular-nums">
        Inside {keys}.{" "}
        {saved
          ? `${saved}: only issues created or updated from then on become requests, never the backlog.`
          : "Only issues created or updated after it was saved become requests, never the backlog."}
        {rule.matches != null && ` ${String(rule.matches)} matched when it was saved.`}
      </p>
    </CardBody>
  );
}
