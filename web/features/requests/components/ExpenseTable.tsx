// Finance's deals as a table: Forecast today and under the behaviour, each figure a link to its
// working, then the engine's totals. A deal the engine refuses under the behaviour says so, and then
// there's no total for that column (no total over a gap).
import type { MouseEvent } from "react";
import { formatEngineUsd } from "@/lib/numbers";
import { StatusLabel } from "@/ui/status-label";
import { Table, TBody, Td, Th, THead, Tr } from "@/ui/table";
import type { Expense } from "../engine-schemas";
import { workingId } from "../helpers";

type Line = Expense["lines"][number];

const LINK =
  "text-accent hover:text-accent-strong font-medium underline underline-offset-[0.2em] tabular-nums";

export function ExpenseTable({
  expense,
  onShowWorking,
}: {
  expense: Expense;
  onShowWorking: (id: string) => (event: MouseEvent) => void;
}) {
  const working = (line: Line, side: "today" | "behaviour") => {
    const id = workingId(line.example_id, side);
    const payout = line[side];
    return (
      payout && (
        <a href={`#${id}`} onClick={onShowWorking(id)} className={LINK}>
          {formatEngineUsd(payout.payout_cents)}
          <span className="sr-only">
            : how {line.example_id} is computed{" "}
            {side === "today" ? "under Forecast" : "under the behaviour"}
          </span>
        </a>
      )
    );
  };
  return (
    <Table caption="Commission expense, Forecast today and under the behaviour">
      <THead>
        <Th>Deal</Th>
        <Th num>Forecast today</Th>
        <Th num>Under the behaviour</Th>
      </THead>
      <TBody>
        {expense.lines.map((line) => (
          <Tr key={line.example_id}>
            <Td label="Deal" wide className="pl-card-x">
              <span className="block font-mono font-semibold">{line.example_id}</span>
              <span className="text-meta text-ink-muted">{line.title}</span>
            </Td>
            <Td label="Forecast today" num>
              {working(line, "today")}
            </Td>
            <Td label="Under the behaviour" num className="pr-card-x">
              {line.behaviour ? (
                working(line, "behaviour")
              ) : (
                <StatusLabel tone="warn">No figure</StatusLabel>
              )}
            </Td>
          </Tr>
        ))}
        <Tr>
          <Td label="Deal" wide className="pl-card-x font-semibold">
            Total
          </Td>
          <Td label="Forecast today" num className="font-semibold">
            {formatEngineUsd(expense.today_cents)}
          </Td>
          <Td label="Under the behaviour" num className="pr-card-x font-semibold">
            {expense.behaviour_cents === null ? (
              <>
                <span aria-hidden="true">–</span>
                <span className="sr-only">No total</span>
              </>
            ) : (
              formatEngineUsd(expense.behaviour_cents)
            )}
          </Td>
        </Tr>
      </TBody>
    </Table>
  );
}
