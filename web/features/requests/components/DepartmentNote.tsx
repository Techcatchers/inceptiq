"use client";

// The note on a department's question for the people in it who aren't its sign-off people (ADR 0014
// §3): the assignee answers it for the department; anyone else sees who it waits on and the options,
// read only.
import { signersOf, useDirectory } from "../directory";
import { assigneeWords, memberWords } from "../question-words";
import type { Question } from "../schemas";
import { ReadOnlyOptions } from "./ReadOnlyOptions";
import { RoutingStrip } from "./RoutingStrip";

export function DepartmentNote({
  question,
  crId,
  assignee,
}: {
  question: Question;
  crId: string | undefined;
  /** The viewer is the assignee, rather than someone else in the department. */
  assignee: boolean;
}) {
  const directory = useDirectory(crId).data;
  if (assignee) {
    const w = assigneeWords(question, crId);
    // Who assigned it, as the strip's mark; else the department's.
    const by = question.assigned_by?.display_name;
    return <RoutingStrip icon={by ? { person: by } : w.icon} title={w.title} meta={w.meta} />;
  }
  const w = memberWords(question, signersOf(directory, question));
  return (
    <>
      <RoutingStrip icon={w.icon} title={w.title} meta={w.meta} />
      <ReadOnlyOptions question={question} />
    </>
  );
}
