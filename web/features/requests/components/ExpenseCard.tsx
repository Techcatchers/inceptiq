"use client";

// "What it does to commission expense" (the simulate-contract design; ADR 0008 §2, ADR
// 0014): each normal deal under Forecast today and under the behaviour, the totals, and the difference
// "across these N deals", for whoever the API says sees it (`sees_expense`: the requester, and the
// department the financial-reporting rule matched). Every figure is get_cr_expense's, the engine's
// sums; each one links to its working. While the route answers 404 the card keeps the placeholder.
import { ApiError, messageOf } from "@/lib/api/client";
import { formatClock } from "@/lib/dates";
import { Card, CardBody, CardHeader, CardTitle } from "@/ui/card";
import { ErrorAlert } from "@/ui/error-alert";
import type { Behaviour } from "../engine-schemas";
import { EXPENSE_TITLE } from "../helpers";
import { useExpense, useMe } from "../hooks";
import type { Cr } from "../schemas";
import { ExpenseCardSkeleton } from "./ExpenseCard.skeleton";
import { ExpenseLines } from "./ExpenseLines";

/** What happens next, for someone other than the requester (who has Approve above it). */
function nextLine(cr: Cr, behaviour: Behaviour, me: string | null): string | null {
  if (me === cr.owner.id) return null;
  const { approval } = behaviour;
  return approval
    ? `${approval.by.display_name} approved the behaviour at ${formatClock(approval.at)}. The contract goes to sign-off next.`
    : `The contract goes to sign-off once ${cr.owner.display_name} approves the behaviour.`;
}

export function ExpenseCard({ cr, behaviour }: { cr: Cr; behaviour: Behaviour }) {
  const expense = useExpense(cr.id);
  const sign = nextLine(cr, behaviour, useMe());
  if (expense.isPending) return <ExpenseCardSkeleton />;
  if (expense.isError) {
    // No figures yet: the design's placeholder, never a figure of the web's.
    if (expense.error instanceof ApiError && expense.error.status === 404)
      return (
        <Card variant="muted">
          <CardHeader>
            <CardTitle>{EXPENSE_TITLE}</CardTitle>
          </CardHeader>
          <CardBody>
            <p className="max-w-[62ch]">
              Forecast today against this behaviour, across the project&apos;s deals:{" "}
              <span className="font-mono">⟨$⟩</span> · the engine fills this in once the behaviour
              and a Forecast reading are both in place.
            </p>
            {sign && <p className="max-w-[62ch]">{sign}</p>}
          </CardBody>
        </Card>
      );
    return (
      <ErrorAlert
        title="Commission expense didn't load"
        message={messageOf(expense.error)}
        onRetry={() => void expense.refetch()}
      >
        The readings and the cases still work.
      </ErrorAlert>
    );
  }
  return <ExpenseLines expense={expense.data} sign={sign} />;
}
