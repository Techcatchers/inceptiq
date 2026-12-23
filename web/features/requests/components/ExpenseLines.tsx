"use client";

// Finance's card with the engine's figures (ADR 0008 §2): what each side commissions on, the deals,
// the difference across them, and each figure's working behind "How it's computed". A deal the engine
// refuses under the behaviour says why, and there's no total over it.
import { useState, type MouseEvent } from "react";
import { formatTime } from "@/lib/dates";
import { Card, CardBody, CardFooter, CardHeader, CardTitle } from "@/ui/card";
import { EvidenceList } from "@/ui/evidence-list";
import { ShowMore } from "@/ui/show-more";
import type { Expense } from "../engine-schemas";
import {
  basisWords,
  EXPENSE_TITLE,
  expenseLine,
  formulaOf,
  sourcesOf,
  workingId,
} from "../helpers";
import { ExpenseTable } from "./ExpenseTable";

export function ExpenseLines({ expense, sign }: { expense: Expense; sign: string | null }) {
  const [open, setOpen] = useState(false);
  const showWorking = (id: string) => (event: MouseEvent) => {
    event.preventDefault();
    setOpen(true);
    requestAnimationFrame(() => document.getElementById(id)?.focus());
  };
  const refused = expense.lines.filter((l) => !l.behaviour);
  return (
    <Card>
      <CardHeader>
        <CardTitle>{EXPENSE_TITLE}</CardTitle>
      </CardHeader>
      <CardBody>
        <p className="max-w-[62ch]">
          Forecast books commission on {basisWords(expense.today_rules)} today. The behaviour books
          it on {basisWords(expense.behaviour_rules)}.
        </p>
      </CardBody>
      <ExpenseTable expense={expense} onShowWorking={showWorking} />
      <CardBody className="pt-3">
        <p className="max-w-[62ch] font-medium tabular-nums">
          {expenseLine(expense.lines.length, expense.delta_cents)}
        </p>
        {refused.length > 0 && (
          <p className="text-ink-muted max-w-[62ch]">
            {refused.map((l) => `${l.example_id}: ${l.error ?? "no figure"}`).join(" · ")}
          </p>
        )}
      </CardBody>
      <CardFooter className="grid justify-stretch">
        <ShowMore label="How it's computed" open={open} onOpenChange={setOpen}>
          <EvidenceList
            rows={expense.lines.flatMap((line) => [
              {
                id: workingId(line.example_id, "today"),
                label: <span className="font-mono">{line.example_id}</span>,
                formula: `Forecast: ${formulaOf(line.today)}`,
                sources: sourcesOf(line.today),
              },
              ...(line.behaviour
                ? [
                    {
                      id: workingId(line.example_id, "behaviour"),
                      label: <span className="font-mono">{line.example_id}</span>,
                      formula: `Behaviour: ${formulaOf(line.behaviour)}`,
                      sources: sourcesOf(line.behaviour),
                    },
                  ]
                : []),
            ])}
          />
        </ShowMore>
        <p className="text-meta text-ink-muted">
          Every figure computed by the engine · {formatTime(expense.computed_at)}
        </p>
        {sign && <p className="text-meta text-ink-muted">{sign}</p>}
      </CardFooter>
    </Card>
  );
}
