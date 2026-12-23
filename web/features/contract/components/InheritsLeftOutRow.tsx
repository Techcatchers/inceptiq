// A signed scenario this contract couldn't re-assert (ADR 0015 §4): a surface row, its title and
// signed ID, why, and that the parent version stops asserting it for the system once this one closes.
import { leftOutWords, wasIn } from "@/features/simulate/inherited";
import { CircleMinus } from "@/ui/icons";
import { Td } from "@/ui/table";
import type { Inherits } from "../schemas";

export function InheritsLeftOutRow({
  entry,
  left,
  signed,
}: {
  entry: Inherits;
  left: Inherits["left_out"][number];
  /** This contract closed: the parent already stopped asserting it. */
  signed: boolean;
}) {
  const why = leftOutWords(left.reason);
  const v = `${entry.cr} v${String(entry.version)}`;
  return (
    <tr className="bg-surface border-hairline border-b last:border-b-0 max-sm:group-data-stack/table:grid max-sm:group-data-stack/table:gap-y-2 max-sm:group-data-stack/table:p-3">
      <Td>
        <span className="block font-medium break-words">{left.title}</span>
        <span className="text-meta text-ink-muted block">
          {wasIn(left.signed_id, entry.cr, entry.version)}
        </span>
      </Td>
      <Td colSpan={3} label="Why">
        <span className="text-meta text-ink-muted">
          <CircleMinus aria-hidden="true" className="mr-1.5 inline size-3.5 align-[-0.125rem]" />
          Left out ·{" "}
          {why.field ? (
            <>
              the new record has no{" "}
              <code translate="no" className="font-mono">
                {why.field}
              </code>
              , so it can&apos;t run against this change.
            </>
          ) : (
            `${why.text.charAt(0).toLowerCase()}${why.text.slice(1)}`
          )}{" "}
          {signed
            ? `${v} doesn't assert it for ${entry.label} any more.`
            : `${v} stops asserting it for ${entry.label} once this is approved.`}
        </span>
      </Td>
    </tr>
  );
}
