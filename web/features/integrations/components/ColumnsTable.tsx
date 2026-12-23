// A table's columns in the picker's preview (approved database-connect design, admins only): the name
// with its key, foreign key, comment and codes; the type in words over the database's type; and the
// personal-data mark, a checkbox that says whether it's the suggestion or the admin's change. A mark
// keeps the column's values from a model, so a marked column shows no codes. Below 40rem the type
// folds under the name, so the checkbox stays on screen.
import { KeyRound } from "@/ui/icons";
import type { Column, TableDetail } from "../database-api";
import { markOf, tableName } from "../database-helpers";
import type { Mark } from "../api";

const TYPE_WORDS: Record<Column["type"], string> = {
  int: "Number",
  decimal: "Decimal",
  str: "Text",
  date: "Date",
  datetime: "Date and time",
  bool: "Yes/no",
  other: "Other",
};
const SHOWN_CODES = 6;

function codesLine(column: Column): string | null {
  const codes = column.values ?? column.enum;
  if (!codes || codes.length === 0) return null;
  const shown = codes.slice(0, SHOWN_CODES).join(" · ");
  const more = codes.length > SHOWN_CODES ? ` · ${String(codes.length - SHOWN_CODES)} more` : "";
  return `${String(codes.length)} ${codes.length === 1 ? "code" : "codes"}: ${shown}${more}`;
}

function typeCell(column: Column) {
  return (
    <span className="grid">
      <span>{TYPE_WORDS[column.type]}</span>
      <code translate="no" className="text-ink-subtle text-meta">
        {column.db_type.toLowerCase()}
      </code>
    </span>
  );
}

interface Props {
  table: string;
  detail: TableDetail;
  marks: Mark[];
  onMark: (column: Column, sensitive: boolean) => void;
}

function nameCell({
  column,
  detail,
  marked,
}: {
  column: Column;
  detail: TableDetail;
  marked: boolean;
}) {
  const codes = marked ? null : codesLine(column);
  const other = column.type === "other";
  return (
    <span className="grid gap-0.5">
      <span className="flex flex-wrap items-center gap-2">
        <code translate="no" className={other ? "text-ink-subtle" : undefined}>
          {column.name}
        </code>
        {detail.primary_key.includes(column.name) && (
          <span className="text-tag text-ink-muted bg-surface-muted inline-flex items-center gap-1 rounded-sm px-1.5 py-0.5">
            <KeyRound aria-hidden="true" className="size-3" />
            Primary key
          </span>
        )}
      </span>
      {column.references && (
        <span className="text-meta text-ink-muted">
          → refers to{" "}
          <code translate="no">
            {tableName(column.references.table)}.{column.references.column}
          </code>
        </span>
      )}
      {column.comment && <span className="text-meta text-ink-muted">{column.comment}</span>}
      {codes && (
        <span translate="no" className="text-meta text-ink-muted">
          {codes}
        </span>
      )}
      {other && (
        <span className="text-meta text-ink-muted">
          Never read: only text, numbers, dates and yes/no are.
        </span>
      )}
      <span className="text-meta sm:hidden">{typeCell(column)}</span>
    </span>
  );
}

function markCell({ table, column, marks, onMark }: Omit<Props, "detail"> & { column: Column }) {
  if (column.type === "other") return <span className="text-ink-subtle">–</span>;
  const marked = markOf(marks, table, column);
  const note = marked !== column.suggested ? "Changed by you" : marked ? "Suggested" : null;
  return (
    <label className="flex min-h-6 cursor-pointer items-center gap-2">
      <input
        type="checkbox"
        className="accent-accent size-4 shrink-0"
        checked={marked}
        aria-label={`Personal data: ${column.name}`}
        onChange={(event) => {
          onMark(column, event.target.checked);
        }}
      />
      {note && <span className="text-meta text-ink-muted">{note}</span>}
    </label>
  );
}

export function ColumnsTable({ table, detail, marks, onMark }: Props) {
  const name = tableName(table);
  return (
    <div className="border-hairline overflow-hidden rounded-md border">
      <table className="w-full border-collapse text-left">
        <caption className="sr-only">Columns of {name}</caption>
        <thead>
          <tr className="bg-surface text-meta text-ink-muted">
            <th scope="col" className="px-3 py-2 font-medium">
              Column
            </th>
            <th scope="col" className="px-3 py-2 font-medium max-sm:hidden">
              Type
            </th>
            <th scope="col" className="w-36 px-3 py-2 font-medium">
              Personal data
            </th>
          </tr>
        </thead>
        <tbody>
          {detail.columns.map((column) => (
            <tr key={column.name} className="border-hairline border-t align-top">
              <td className="px-3 py-2.5">
                {nameCell({ column, detail, marked: markOf(marks, table, column) })}
              </td>
              <td className="px-3 py-2.5 max-sm:hidden">{typeCell(column)}</td>
              <td className="px-3 py-2.5">{markCell({ table, column, marks, onMark })}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
