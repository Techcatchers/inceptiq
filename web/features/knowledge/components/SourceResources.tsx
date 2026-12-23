// A source's repos, models or tables on its health page, problems first, as Sources rows: the version
// and its age, a drift line when its entries span versions, and the stored reason when it failed.
import { capitalised, nounsOf } from "@/features/integrations/helpers";
import { sentence } from "@/features/integrations/reads";
import { formatCount } from "@/lib/numbers";
import { EmptyState } from "@/ui/empty-state";
import { TextLink } from "@/ui/link";
import { RowList } from "@/ui/row-list";
import { problemsFirst, resourceStatus } from "../health";
import { entriesOf, resourceIcon } from "../helpers";
import type { KbResource, KbSource } from "../schemas";
import { ReadLine } from "./ReadLine";
import { SourceRow } from "./SourceRow";

/** Line 2 and, when its entries span versions, the drift line under it. */
const line = (r: KbResource) => (
  <>
    <ReadLine resources={[r]} />
    {r.drift && (
      <span className="text-ink block">
        Entries span {formatCount(Math.max(2, r.versions.length))} versions. Re-index reads them
        again.
      </span>
    )}
  </>
);

export function SourceResources({ source }: { source: KbSource }) {
  const nouns = nounsOf(source.connection.plugin_id);
  if (source.resources.length === 0)
    return (
      <EmptyState
        title="Nothing is in scope"
        action={<TextLink href="/integrations/">Choose what to read in Integrations</TextLink>}
      >
        This connection reads no {nouns.many} for the project yet.
      </EmptyState>
    );
  return (
    <RowList title={capitalised(nouns.many)} headingId="kb-resources" meta="Problems first">
      {problemsFirst(source.resources).map((r) => (
        <SourceRow
          key={r.ref}
          icon={resourceIcon(r.kind)}
          name={r.name}
          mono={r.kind === "repo"}
          entries={`${formatCount(entriesOf(r))} entries`}
          status={resourceStatus(r)}
          line={line(r)}
          problem={r.error && sentence(r.error)}
        />
      ))}
    </RowList>
  );
}
