"use client";

// The question card's routing, between the question and its options (ADR 0010 §2, §6; ADR 0014 §3):
// LOGIQ's proposal and its states (ProposalStrip), where Ask asks the department's sign-off people;
// a sign-off person's Assign (AssignStrip); the assignee's note; someone else in the department, who
// sees what it waits on and the options, read only; the requester on a question already with someone
// ("Waiting on Priya since 17:02. You can answer it yourself."); and an approval of the requester's
// stated answer.
import { signersOf, useDirectory } from "../directory";
import { names } from "../helpers";
import { useMe } from "../hooks";
import { stripWords, type QuestionView } from "../question-words";
import type { Question } from "../schemas";
import { AssignStrip } from "./AssignStrip";
import { DepartmentNote } from "./DepartmentNote";
import { ProposalStrip } from "./ProposalStrip";
import { RoutingStrip } from "./RoutingStrip";

type Props = {
  question: Question;
  crId: string | undefined;
  view: QuestionView;
  owner: string | undefined;
  /** The requester chose "I'll answer" on a proposal: a UI step, nothing is called. */
  answering: boolean;
  onAnswer: (answering: boolean) => void;
  /** Asked or assigned: what to announce. */
  onAsked?: (said: string) => void;
  phone?: boolean;
};

export function ProposeDepartment(props: Props) {
  const { question, crId, view, owner } = props;
  const me = useMe();
  const directory = useDirectory(crId).data;
  if (view === "signer") {
    return (
      <AssignStrip question={question} crId={crId} onAssigned={props.onAsked} phone={props.phone} />
    );
  }
  if (view === "member" || view === "assignee") {
    return <DepartmentNote question={question} crId={crId} assignee={view === "assignee"} />;
  }
  if (view === "proposal" || view === "stated") {
    return (
      <ProposalStrip
        question={question}
        crId={crId}
        owner={owner}
        answering={props.answering}
        onAnswer={view === "proposal" ? props.onAnswer : null}
        onAsked={props.onAsked}
        phone={props.phone}
      />
    );
  }
  const signers = signersOf(directory, question, [owner, me]);
  const approver = signers.length > 0 ? names(signers) : (question.department?.name ?? "it");
  const w = stripWords(question, view, { owner, approver });
  return w && <RoutingStrip icon={w.icon} title={w.title} meta={w.meta} />;
}
