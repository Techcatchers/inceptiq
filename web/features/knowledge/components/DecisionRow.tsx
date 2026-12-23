// One decision on the Decisions tab (DESIGN.md, Knowledge base): the decision in words as the title,
// then one meta line: ID · key (mono) · who for which department · when, in which request · its reuse
// or what superseded it · its project. No groups and no per-row badges.
import { Breakable } from "@/ui/breakable";
import { formatCount } from "@/lib/numbers";
import { TextLink } from "@/ui/link";
import { RowListItem } from "@/ui/row-list";
import { byLine } from "../decisions";
import { decisionHref } from "../helpers";
import type { KbDecisionRow } from "../schemas";
import { Ago } from "./Ago";

const SEP = <span aria-hidden="true"> · </span>;

export function DecisionRow({ row, index }: { row: KbDecisionRow; index: number }) {
  const by = byLine(row);
  return (
    <RowListItem data-row={index}>
      <TextLink
        href={decisionHref(row.id)}
        stretched
        className="text-ink hover:text-ink line-clamp-2 font-medium text-pretty no-underline"
      >
        {row.value}
      </TextLink>
      <p className="text-meta text-ink-muted mt-0.5">
        <span translate="no">{row.id}</span>
        {SEP}
        <code translate="no" className="font-mono">
          <Breakable text={row.key} />
        </code>
        {by && (
          <>
            {SEP}
            {by}
          </>
        )}
        {SEP}
        <Ago at={row.at} />
        {row.cr && <> in {row.cr}</>}
        {row.superseded_by && (
          <>
            {SEP}superseded by {row.superseded_by}
          </>
        )}
        {row.reuses > 0 && (
          <>
            {SEP}reused in {formatCount(row.reuses)} {row.reuses === 1 ? "request" : "requests"}
          </>
        )}
        {row.project && (
          <>
            {SEP}
            {row.project.name}
          </>
        )}
      </p>
    </RowListItem>
  );
}
