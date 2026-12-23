"use client";

// The conformance matrix (the 13 Nov notes, changed 15 Nov): scenarios down, systems across, each
// column titled by its system and labelled with its role and source. Every cell is an icon and a
// label, never colour alone: Pass, Fail · <decisions>, or Not checked (the not-run look) with why.
// On HeroUI's Table (React Aria's grid, PRD 12 §12): one tab stop, the arrow keys move between cells,
// and a cell's button takes focus; pressing it opens the cell's evidence, marked aria-current. A
// left-out scenario is one cell across every system. Under 40rem each row stacks, every cell
// labelled with its system. A system a later contract replaced (ADR 0015 §6) has a note under its
// column title, and its cells are a flat "Replaced" mark (no fill), so a column of them stays quiet.
import {
  TableBody,
  TableCell,
  TableColumn,
  TableContent,
  TableHeader,
  TableRoot,
  TableRow,
  TableScrollContainer,
} from "@heroui/react";
import type { ReactNode } from "react";
import { cn } from "./cn";
import { Check, CircleDashed, CircleMinus, CircleX, type LucideIcon } from "./icons";

export type MatrixStatus = "pass" | "fail" | "waits" | "not_run" | "replaced";

export interface MatrixColumn {
  id: string;
  /** The system: "ERPNext". */
  title: string;
  /** Its role and source: "change target · code @ a41c9e2". */
  sub: string;
  /** The hover on `sub`: a relative revision time's exact moment. */
  subTitle?: string;
  /** Under the title, in ink: "Replaced by CR-1061 v1 · 40 minutes ago", with its link. */
  note?: ReactNode;
}

export interface MatrixCell {
  status: MatrixStatus;
  /** "Pass", "Fail · D1", "Not checked · needs the model change first". */
  label: string;
  /** Said after the label to screen readers only: "by CR-1061 v1, not checked here". */
  hint?: string;
}

export interface MatrixRow {
  id: string;
  title: string;
  /** "expected $4,066.00", or "left out of the contract". */
  sub: string;
  cells: Record<string, MatrixCell | undefined>;
  /** Shown across every column in place of cells: "Not checked · the runs disagree". */
  leftOut?: ReactNode;
}

const LOOKS: Record<MatrixStatus, { icon: LucideIcon; className: string }> = {
  pass: { icon: Check, className: "bg-success-tint text-success" },
  fail: { icon: CircleX, className: "bg-danger-tint text-danger" },
  waits: { icon: CircleDashed, className: "bg-surface-muted text-ink-subtle" },
  not_run: { icon: CircleDashed, className: "bg-surface-muted text-ink-subtle" },
  replaced: { icon: CircleMinus, className: "bg-transparent text-ink-muted" },
};

// HeroUI's secondary table styles its header as a rounded grey card; the matrix sits edge to edge
// in its card, so the header is flat on surface, as ui/table's.
const COLUMN =
  "bg-surface! text-meta text-ink-muted border-hairline rounded-none! border-b px-3 py-2 align-bottom font-medium after:hidden";
const CELL =
  "border-hairline! bg-transparent! p-3 align-middle max-sm:block max-sm:border-b-0! max-sm:p-0 outline-none data-[focus-visible=true]:shadow-none";
const ROW =
  "border-hairline hover:bg-surface border-b last:border-b-0 max-sm:grid max-sm:grid-cols-2 max-sm:gap-x-3 max-sm:gap-y-2 max-sm:p-3";

export function ConformanceMatrix({
  caption,
  columns,
  rows,
  selected,
  onSelect,
}: {
  caption: string;
  columns: MatrixColumn[];
  rows: MatrixRow[];
  /** `<row>.<column>`, the cell whose evidence is open. */
  selected?: string | null;
  onSelect: (row: string, column: string) => void;
}) {
  return (
    <TableRoot variant="secondary" className="rounded-none">
      <TableScrollContainer>
        <TableContent
          aria-label={caption}
          keyboardNavigationBehavior="arrow"
          className="text-body w-full text-left"
        >
          <TableHeader className="max-sm:sr-only">
            <TableColumn id="scenario" isRowHeader className={COLUMN}>
              Scenario · expected
            </TableColumn>
            {columns.map((c) => (
              <TableColumn key={c.id} id={c.id} className={COLUMN}>
                <span className="text-ink block">{c.title}</span>{" "}
                <span className="block font-normal" title={c.subTitle}>
                  {c.sub}
                </span>
                {c.note && <span className="text-ink block font-normal">{c.note}</span>}
              </TableColumn>
            ))}
          </TableHeader>
          <TableBody>
            {rows.map((row) => (
              <TableRow key={row.id} id={row.id} textValue={row.title} className={ROW}>
                <TableCell className={cn(CELL, "min-w-48 max-sm:col-span-2")}>
                  <span className="text-meta block">{row.title}</span>{" "}
                  <span className="text-meta text-ink-muted block">{row.sub}</span>
                </TableCell>
                {row.leftOut ? (
                  <TableCell
                    colSpan={columns.length}
                    className={cn(CELL, "bg-surface! max-sm:col-span-2 max-sm:p-2")}
                  >
                    {row.leftOut}
                  </TableCell>
                ) : (
                  columns.map((c) => (
                    <TableCell key={c.id} className={CELL}>
                      <span
                        aria-hidden="true"
                        className="text-meta text-ink-muted mb-0.5 block sm:hidden"
                      >
                        {c.title}
                      </span>
                      <MatrixButton
                        cell={row.cells[c.id]}
                        context={`${row.title}, ${c.title}`}
                        current={selected === `${row.id}.${c.id}`}
                        onPress={() => {
                          onSelect(row.id, c.id);
                        }}
                      />
                    </TableCell>
                  ))
                )}
              </TableRow>
            ))}
          </TableBody>
        </TableContent>
      </TableScrollContainer>
    </TableRoot>
  );
}

function MatrixButton({
  cell,
  context,
  current,
  onPress,
}: {
  cell: MatrixCell | undefined;
  context: string;
  current: boolean;
  onPress: () => void;
}) {
  if (!cell) return <span className="text-ink-muted">–</span>;
  const { icon: Icon, className } = LOOKS[cell.status];
  return (
    <button
      type="button"
      aria-current={current || undefined}
      onClick={onPress}
      className={cn(
        "text-meta inline-flex max-w-56 items-start gap-1.5 rounded-md px-2 py-1.5 text-left font-medium",
        "focus-visible:outline-accent outline-none focus-visible:outline-2 focus-visible:outline-offset-2",
        className,
        current ? "ring-accent ring-2" : "hover:ring-border-strong hover:ring-1",
      )}
    >
      <Icon aria-hidden="true" className="mt-px size-3.5 shrink-0" />
      <span>
        <span className="sr-only">{context}:</span> {cell.label}
        {cell.hint && (
          <>
            {" "}
            <span className="sr-only">{cell.hint}</span>
          </>
        )}
      </span>
    </button>
  );
}
