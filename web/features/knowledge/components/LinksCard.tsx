"use client";

// Links (DESIGN.md, Knowledge base's entry page): every link in and out, grouped by kind under a
// surface band ("Called by 4"), 10 a group, then "Show all N in Browse" for a group with more. Each
// row says when it's matched by name only. The neighbourhood's "N more" lands here (#links).
import { formatCount } from "@/lib/numbers";
import { TextLink } from "@/ui/link";
import { RowGroup } from "@/ui/row-group";
import { RowList } from "@/ui/row-list";
import { browseHref, linkLabel } from "../helpers";
import { useKbNeighbours } from "../hooks";
import type { KbNode } from "../schemas";
import { EntryRow } from "./EntryRow";

const PER_GROUP = 10;

export function LinksCard({ projectId, entry }: { projectId: string; entry: KbNode }) {
  const groups = (useKbNeighbours(projectId, entry.id).data?.groups ?? []).filter(
    (g) => g.total > 0,
  );
  if (groups.length === 0) return null;
  const total = groups.reduce((n, g) => n + g.total, 0);
  return (
    <div id="links" className="scroll-mt-4">
      <RowList
        title="Links"
        headingId="kb-links"
        meta={`${formatCount(total)} · in and out, by kind`}
        groups={groups.map((g, i) => (
          <RowGroup
            key={`${g.direction}-${g.kind}`}
            title={linkLabel(g.kind, g.direction)}
            count={g.total}
            first={i === 0}
          >
            {g.nodes.slice(0, PER_GROUP).map((n) => (
              <EntryRow key={n.id} node={n} extra={n.heuristic ? "matched by name only" : null} />
            ))}
            {g.total > PER_GROUP && (
              <li className="px-card-x py-2">
                <TextLink
                  href={browseHref({
                    linked: { id: entry.id, edge: g.kind, direction: g.direction },
                  })}
                >
                  Show all {formatCount(g.total)} in Browse
                </TextLink>
                <span className="text-meta text-ink-muted ml-3">
                  Showing {PER_GROUP} of {formatCount(g.total)}
                </span>
              </li>
            )}
          </RowGroup>
        ))}
      />
    </div>
  );
}
