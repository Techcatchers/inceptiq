// "What's stored" (DESIGN.md, Knowledge base): one row per kind with entries, edge to edge in its
// card. The kind links to Browse filtered to it; From says which system; Entries and Embedded are
// right-aligned figures. Code is found by its text index on the worker; line items by text and
// embeddings, so only they count embeddings ("3,157 of 3,158" and a "1 failed" link).
import { formatCount } from "@/lib/numbers";
import { Card } from "@/ui/card";
import { TextLink } from "@/ui/link";
import { Table, TBody, Td, Th, THead, Tr } from "@/ui/table";
import {
  browseHref,
  countsLine,
  kindFrom,
  kindPlural,
  linkLabel,
  sourceHref,
  totalOf,
} from "../helpers";
import { NODE_KINDS, type EdgeKind, type KbSources } from "../schemas";

function embeddings(sources: KbSources["sources"]) {
  let embeddable = 0;
  let embedded = 0;
  let failedAt: string | null = null;
  for (const s of sources) {
    for (const r of s.resources) {
      if (!r.embeddings) continue;
      embeddable += r.embeddings.embeddable;
      embedded += r.embeddings.embedded;
      if (r.embeddings.embedded < r.embeddings.embeddable) failedAt ??= s.connection.id;
    }
  }
  return { embeddable, embedded, failedAt };
}

const notEmbedded = (
  <>
    <span aria-hidden="true">–</span>
    <span className="sr-only">Not embedded</span>
  </>
);

export function KindTable({ data }: { data: KbSources }) {
  const { nodes, edges } = data.totals;
  const kinds = NODE_KINDS.filter((k) => (nodes[k] ?? 0) > 0);
  const e = embeddings(data.sources);
  const failed = e.embeddable - e.embedded;
  return (
    <section aria-labelledby="kb-stored">
      <Card>
        <div className="px-card-x py-card-y flex min-h-8 flex-wrap items-center justify-between gap-x-4 gap-y-1">
          <h2 id="kb-stored" className="text-title font-semibold">
            What&apos;s stored
          </h2>
          <p className="text-meta text-ink-muted tabular-nums">
            {formatCount(totalOf(nodes))} entries · {formatCount(totalOf(edges))} links
          </p>
        </div>
        <Table
          stack={false}
          caption="Entries by kind"
          className="border-hairline [&_td:first-child]:pl-card-x [&_td:last-child]:pr-card-x [&_th:first-child]:pl-card-x [&_th:last-child]:pr-card-x border-t"
        >
          <THead>
            <Th>Kind</Th>
            <Th narrow>From</Th>
            <Th num>Entries</Th>
            <Th num>Embedded</Th>
          </THead>
          <TBody>
            {kinds.map((kind) => (
              <Tr key={kind}>
                <Td label="Kind" wide>
                  <TextLink href={browseHref({ kind })}>{kindPlural(kind)}</TextLink>
                </Td>
                <Td label="From" narrow>
                  {kindFrom(kind)}
                </Td>
                <Td label="Entries" num>
                  {formatCount(nodes[kind])}
                </Td>
                <Td label="Embedded" num className="text-meta">
                  {kindFrom(kind) === "Code" && "Text index"}
                  {kind === "line_item" && e.embeddable > 0 && (
                    <span className="text-body">
                      {formatCount(e.embedded)} of {formatCount(e.embeddable)}
                      {failed > 0 && e.failedAt && (
                        <>
                          {" "}
                          <TextLink href={sourceHref(e.failedAt)} className="text-meta">
                            {formatCount(failed)} failed
                          </TextLink>
                        </>
                      )}
                    </span>
                  )}
                  {kindFrom(kind) !== "Code" &&
                    !(kind === "line_item" && e.embeddable > 0) &&
                    notEmbedded}
                </Td>
              </Tr>
            ))}
          </TBody>
        </Table>
        <p className="border-hairline px-card-x text-meta text-ink-muted border-t py-3">
          Links: {countsLine(edges, (k) => linkLabel(k as EdgeKind, "out").toLowerCase())}. Code is
          found by its text index on the worker; line items by text and embeddings.
        </p>
      </Card>
    </section>
  );
}
