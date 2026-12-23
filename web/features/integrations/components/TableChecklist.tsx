// The tables to tick (approved database-connect design), grouped by schema: each with its size, and
// once read its columns, how many are marked personal, and a Columns button that opens its preview
// in place. A schema's box ticks the tables it shows, and shows "some" when only part
// of it is picked.
import type { Mark, Resource } from "../api";
import type { Column, Table } from "../database-api";
import { schemaOf } from "../database-helpers";
import { TableRow } from "./TableRow";

interface Props {
  resources: Resource[];
  /** The tables as last read, by ref (admins get their detail). */
  read: Map<string, Table>;
  picked: string[];
  onPick: (refs: string[], on: boolean) => void;
  marks: Mark[];
  onMark: (table: string, column: Column, sensitive: boolean) => void;
  /** SQLite counts its rows exactly. */
  exact: boolean;
}

const BOX = "accent-accent size-4 shrink-0";

function groups(resources: Resource[]): [string, Resource[]][] {
  const by = new Map<string, Resource[]>();
  for (const r of resources) {
    const schema = typeof r.attrs.schema === "string" ? r.attrs.schema : schemaOf(r.ref);
    by.set(schema, [...(by.get(schema) ?? []), r]);
  }
  return [...by];
}

export function TableChecklist(props: Props) {
  return (
    <div className="border-hairline border-y">
      {groups(props.resources).map(([schema, tables], i) => {
        const refs = tables.map((t) => t.ref);
        const on = refs.filter((r) => props.picked.includes(r)).length;
        const id = `schema-${String(i)}`;
        return (
          <div
            key={schema}
            role="group"
            aria-labelledby={id}
            className="not-first:border-hairline not-first:border-t"
          >
            <div className="bg-surface border-hairline flex flex-wrap items-center justify-between gap-2 border-b px-4 py-2.5">
              <label className="flex cursor-pointer items-center gap-3 font-semibold">
                <input
                  type="checkbox"
                  className={BOX}
                  checked={on === refs.length}
                  aria-describedby={`${id}-meta`}
                  ref={(el) => {
                    if (el) el.indeterminate = on > 0 && on < refs.length;
                  }}
                  onChange={(event) => {
                    props.onPick(refs, event.target.checked);
                  }}
                />
                <code id={id} translate="no">
                  {schema}
                </code>
              </label>
              <span id={`${id}-meta`} className="text-meta text-ink-muted tabular-nums">
                {refs.length} {refs.length === 1 ? "table" : "tables"}
              </span>
            </div>
            <ul>
              {tables.map((t) => (
                <TableRow
                  key={t.ref}
                  resource={t}
                  table={props.read.get(t.ref)}
                  picked={props.picked.includes(t.ref)}
                  onPick={props.onPick}
                  marks={props.marks}
                  onMark={props.onMark}
                  exact={props.exact}
                />
              ))}
            </ul>
          </div>
        );
      })}
    </div>
  );
}
