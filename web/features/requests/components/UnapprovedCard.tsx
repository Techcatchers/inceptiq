"use client";

// On the Contract tab, above the contract's card (ADR 0010 §3): the answers the requester stated that
// a department hasn't approved. The contract can't be approved for development until each is. One row
// each: its label, what was stated (from Conversation's questions), who is asked to approve it and
// when. Hidden when nothing is outstanding.
import { formatWhen } from "@/lib/dates";
import { Card, CardBody, CardHeader, CardTitle } from "@/ui/card";
import { StatusLabel } from "@/ui/status-label";
import { firstName, names } from "../helpers";
import { useConversation } from "../hooks";
import type { Cr } from "../schemas";

export function UnapprovedCard({ cr }: { cr: Cr }) {
  const questions = useConversation(cr.id).data?.flatMap((e) => e.questions) ?? [];
  const count = cr.unapproved.length;
  if (count === 0) return null;
  return (
    <Card>
      <CardHeader>
        <CardTitle>
          {count} {count === 1 ? "answer waits" : "answers wait"} for their department&apos;s
          approval
        </CardTitle>
        <StatusLabel tone="stated" className="text-meta ml-auto">
          Not final yet
        </StatusLabel>
      </CardHeader>
      <CardBody>
        <p className="max-w-[62ch]">
          The contract can&apos;t be approved for development until each department approves the
          answer {firstName(cr.owner.display_name)} stated for it.
        </p>
        <ul className="grid">
          {cr.unapproved.map((u) => {
            const value = questions.find((q) => q.id === u.question_id)?.decision?.value;
            return (
              <li
                key={u.question_id}
                className="border-hairline grid grid-cols-[2.5rem_minmax(0,1fr)_auto] items-baseline gap-x-2 border-t py-2"
              >
                <span className="text-mono font-mono font-medium">{u.label}</span>
                <span className="grid gap-0.5">
                  {value && <span>{value}</span>}
                  <span className="text-meta text-ink-muted">
                    {u.asked.length > 0
                      ? `${names(u.asked)}${u.department ? ` · ${u.department.name}` : ""}`
                      : `Nobody signs off for ${u.department?.name ?? "it"} yet`}
                  </span>
                </span>
                <span className="text-meta text-ink-muted tabular-nums">
                  {u.asked_at ? `Asked ${formatWhen(u.asked_at)}` : "Not asked yet"}
                </span>
              </li>
            );
          })}
        </ul>
      </CardBody>
    </Card>
  );
}
