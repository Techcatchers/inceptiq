"use client";

// One table in the picker (approved database-connect design): its box and name, its size, and once
// read its columns, how many are marked personal, and a Columns button that opens its preview in place.
import { useId, useState } from "react";
import { TextButton } from "@/ui/button";
import { ChevronDown, ChevronRight } from "@/ui/icons";
import type { Mark, Resource } from "../api";
import type { Column, Table } from "../database-api";
import { markOf, rowsWords } from "../database-helpers";
import { TablePreview } from "./TablePreview";

interface Props {
  resource: Resource;
  /** As last read; admins get its detail. */
  table: Table | undefined;
  picked: boolean;
  onPick: (refs: string[], on: boolean) => void;
  marks: Mark[];
  onMark: (table: string, column: Column, sensitive: boolean) => void;
  /** SQLite counts its rows exactly. */
  exact: boolean;
}

const BOX = "accent-accent size-4 shrink-0";

function meta(
  resource: Resource,
  { table, marks, exact }: Pick<Props, "table" | "marks" | "exact">,
) {
  const rows =
    typeof resource.attrs.rows_estimate === "number" ? resource.attrs.rows_estimate : null;
  const parts = [
    ...(resource.attrs.view === true ? ["view"] : []),
    rowsWords(table?.rows_estimate ?? rows, exact),
  ];
  const detail = table?.detail;
  if (detail) {
    const n = detail.columns.length;
    parts.push(`${String(n)} ${n === 1 ? "column" : "columns"}`);
    const marked = detail.columns.filter((c) => markOf(marks, resource.ref, c)).length;
    if (marked > 0) parts.push(`${String(marked)} marked personal`);
  }
  return parts.join(" · ");
}

export function TableRow(props: Props) {
  const { resource, table } = props;
  const [open, setOpen] = useState(false);
  const detail = table?.detail;
  const previewId = useId();
  const Chevron = open ? ChevronDown : ChevronRight;
  return (
    <li className="border-hairline grid py-2.5 pr-4 pl-8 not-first:border-t">
      <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
        <label className="flex min-w-0 cursor-pointer items-center gap-3">
          <input
            type="checkbox"
            className={BOX}
            checked={props.picked}
            onChange={(event) => {
              props.onPick([resource.ref], event.target.checked);
            }}
          />
          <code translate="no" className="[overflow-wrap:anywhere]">
            {resource.name}
          </code>
        </label>
        <span className="ml-auto flex flex-wrap items-center justify-end gap-x-3">
          <span className="text-meta text-ink-muted tabular-nums">{meta(resource, props)}</span>
          {detail && (
            <TextButton
              aria-expanded={open}
              aria-controls={previewId}
              aria-label={`Columns of ${resource.name}`}
              className="min-h-touch sm:min-h-0"
              onPress={() => {
                setOpen(!open);
              }}
            >
              Columns
              <Chevron aria-hidden="true" className="size-4" />
            </TextButton>
          )}
        </span>
      </div>
      {detail && open && (
        <TablePreview
          id={previewId}
          table={resource.ref}
          detail={detail}
          marks={props.marks}
          onMark={(column, on) => {
            props.onMark(resource.ref, column, on);
          }}
        />
      )}
    </li>
  );
}
