// A table's 5 sample rows from the last read (approved database-connect design; rows aren't masked):
// admins only, never sent to a model. A focusable, labelled region that
// scrolls sideways; values in mono as read, numbers on the right, an empty value as "–". A column
// marked as personal data says so in its header.
import type { Mark } from "../api";
import type { TableDetail } from "../database-api";
import { markOf, tableName } from "../database-helpers";

const NUMERIC = new Set(["int", "decimal"]);

export function SampleTable({
  table,
  detail,
  marks,
}: {
  table: string;
  detail: TableDetail;
  marks: Mark[];
}) {
  const name = tableName(table);
  const columns = detail.columns.filter((c) => c.type !== "other");
  if (detail.sample.length === 0) {
    return <p className="text-ink-muted">No rows: the table was empty when it was read.</p>;
  }
  return (
    <div
      role="region"
      aria-label={`Sample rows of ${name}`}
      // Focusable, so a keyboard can scroll it sideways.
      tabIndex={0}
      className="border-hairline overflow-x-auto rounded-md border"
    >
      <table className="w-full border-collapse text-left whitespace-nowrap">
        <caption className="sr-only">Sample rows of {name}</caption>
        <thead>
          <tr className="bg-surface text-meta text-ink-muted">
            {columns.map((c) => (
              <th
                key={c.name}
                scope="col"
                className={`px-3 py-2 font-medium ${NUMERIC.has(c.type) ? "text-right" : ""}`}
              >
                <code translate="no">{c.name}</code>
                {markOf(marks, table, c) && (
                  <span className="text-tag bg-surface-muted ml-1.5 rounded-sm px-1.5 py-0.5">
                    personal
                  </span>
                )}
              </th>
            ))}
          </tr>
        </thead>
        <tbody translate="no" className="text-mono font-mono">
          {detail.sample.map((row, i) => (
            // Sample rows have no key of their own; their order is the read's.
            <tr key={i} className="border-hairline border-t">
              {columns.map((c) => {
                const value = row[c.name];
                return (
                  <td
                    key={c.name}
                    className={`px-3 py-2 ${NUMERIC.has(c.type) ? "text-right tabular-nums" : ""}`}
                  >
                    {value == null || value === "" ? "–" : String(value)}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
