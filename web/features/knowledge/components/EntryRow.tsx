// One Browse result (DESIGN.md, Knowledge base): a row-list row on `1.25rem minmax(0,1fr)`: the
// system icon, the name (mono for code) as the row's link, and one meta line (kind, test file, where,
// breaking only at `/`). Used for Links and for Browse, so they line up the same.
import { cn } from "@/ui/cn";
import { Breakable } from "@/ui/breakable";
import { TextLink } from "@/ui/link";
import { RowListItem } from "@/ui/row-list";
import { entryHref, isCode, rowMeta } from "../helpers";
import type { KbNode } from "../schemas";
import { KindIcon } from "./KindIcon";

export function EntryRow({
  node,
  extra,
  index,
}: {
  node: KbNode;
  /** After the meta, joined by `·`: "matched by name only". */
  extra?: string | null;
  /** Its place in the list, so Show more can move focus to the first new row. */
  index?: number;
}) {
  const code = isCode(node.kind);
  return (
    <RowListItem data-row={index}>
      <div className="grid grid-cols-[1.25rem_minmax(0,1fr)] gap-x-3 gap-y-0.5">
        <KindIcon kind={node.kind} />
        <TextLink
          href={entryHref(node.id)}
          stretched
          className={cn(
            "text-ink hover:text-ink min-w-0 font-medium break-words no-underline",
            code && "font-mono",
          )}
        >
          <span translate={code ? "no" : undefined}>{node.name}</span>
        </TextLink>
        <p className="text-meta text-ink-muted col-start-2 min-w-0">
          <Breakable text={rowMeta(node)} />
          {extra && <> · {extra}</>}
        </p>
      </div>
    </RowListItem>
  );
}
