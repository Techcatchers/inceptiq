"use client";

// Under the requester's stated answer (ADR 0010 §3, ADR 0014): who approves it, asked already ("Priya
// Shah was asked to approve it at 17:41"), or its department's sign-off people once the request is
// clear; or that nobody signs off for the department yet.
import { formatAt } from "@/lib/dates";
import { signersOf, useDirectory } from "../directory";
import { names } from "../helpers";
import type { Cr, Question } from "../schemas";

/** Who approves a stated answer: asked already, or once the request is clear. */
export function ApproverLine({
  question,
  owner,
  crId,
}: {
  question: Question;
  owner: Cr["owner"] | undefined;
  crId: string;
}) {
  const directory = useDirectory(crId).data;
  const asked = question.routed_to.filter((p) => p.id !== owner?.id);
  if (asked.length > 0) {
    const at = question.asked_at ? ` ${formatAt(question.asked_at)}` : "";
    return (
      <p className="text-meta text-ink-muted">
        {names(asked)} {asked.length > 1 ? "were" : "was"} asked to approve it{at}.
      </p>
    );
  }
  const dept = question.department;
  const signers = signersOf(directory, question, [owner?.id]);
  return (
    <p className="text-meta text-ink-muted">
      {signers.length > 0
        ? `${names(signers)} ${signers.length > 1 ? "are" : "is"} asked to approve it once the request is clear.`
        : `Nobody signs off for ${dept?.name ?? "its department"} yet: add someone who does in the business profile.`}
    </p>
  );
}
