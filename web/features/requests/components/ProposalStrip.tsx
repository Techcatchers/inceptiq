"use client";

// LOGIQ's proposal on the requester's question (ADR 0010 §2, ADR 0014): "This needs Finance to decide.
// Ask Priya?" with Ask and I'll answer, where Ask asks the department's sign-off people; the proposal
// nobody can take (add someone who signs off, or answer it); and, once they answer for the department
// (or change an answer they stated), what that means: it counts for this request, and the department
// approves it before the contract is final.
import { ApiError, messageOf } from "@/lib/api/client";
import { Button, ButtonLink, TextButton } from "@/ui/button";
import { signersOf, useDirectory } from "../directory";
import { isAuthorQuestion, names } from "../helpers";
import { useAskDepartment } from "../hooks";
import { firstNames, notWaiting, stripWords } from "../question-words";
import type { Question } from "../schemas";
import { RoutingStrip } from "./RoutingStrip";

/** Who Ask asks (the department's sign-off people), as the strip names them. */
function askWords(asked: { display_name: string }[], dept: string) {
  if (asked.length > 2) return { who: dept, button: "Ask them" };
  const who = firstNames(asked);
  return { who, button: asked.length === 2 ? "Ask both" : `Ask ${who}` };
}

/** "Its answer sets a commission rule, and Priya Shah signs off for Finance." */
function whyWords(question: Question, signers: { display_name: string }[], dept: string) {
  const what = isAuthorQuestion(question.key) ? "says who owns the code" : "sets a commission rule";
  const plural = signers.length > 1 ? "sign" : "signs";
  return `Its answer ${what}, and ${names(signers)} ${plural} off for ${dept}.`;
}

type Props = {
  question: Question;
  crId: string | undefined;
  owner: string | undefined;
  /** "I'll answer" was chosen, or this is an answer the requester stated. */
  answering: boolean;
  /** Null when there's no going back to the proposal (a stated answer). */
  onAnswer: ((answering: boolean) => void) | null;
  /** Asked: what to announce. */
  onAsked?: (said: string) => void;
  phone?: boolean;
};

/** Why Ask failed. A 409 means it isn't waiting on the requester any more: said from the question
 * as read again (who answered, when), never the raw detail. */
function failure(error: unknown, question: Question, owner: string | undefined): string {
  if (error instanceof ApiError && error.status === 409) return notWaiting(question, owner);
  return `Not asked: ${messageOf(error)} Your choice is kept.`;
}

/** "I'll answer": the options open; nothing is called until the answer. */
function answerButton(a: { by: string; primary: boolean; onAnswer: (answering: boolean) => void }) {
  return (
    <Button
      variant={a.primary ? "primary" : "secondary"}
      aria-describedby={a.by}
      onPress={() => {
        a.onAnswer(true);
      }}
    >
      I&apos;ll answer
    </Button>
  );
}

/** The requester answering for the department: it counts now, and the department approves it. From
 * a proposal, "Ask Priya instead" goes back to it. */
function answeringStrip(a: {
  question: Question;
  owner: string | undefined;
  approver: string;
  back: { who: string; onPress: (answering: boolean) => void } | null;
}) {
  const view = a.back ? "proposal" : "stated";
  const w = stripWords(a.question, view, { owner: a.owner, approver: a.approver });
  if (!w) return null;
  const { back } = a;
  return (
    <RoutingStrip
      icon={w.icon}
      title={w.title}
      meta={
        <>
          {w.meta}{" "}
          {back && (
            <TextButton
              className="text-meta"
              onPress={() => {
                back.onPress(false);
              }}
            >
              Ask {back.who} instead
            </TextButton>
          )}
        </>
      }
    />
  );
}

export function ProposalStrip({
  question,
  crId,
  owner,
  answering,
  onAnswer,
  onAsked,
  phone,
}: Props) {
  const directory = useDirectory(crId).data;
  const askIt = useAskDepartment(question.id, crId);
  const onAsk = () => {
    const departmentId = question.department?.id;
    if (!departmentId) return;
    askIt.mutate(
      { department_id: departmentId },
      { onSuccess: (q) => onAsked?.(`Asked ${names(q.routed_to)} about ${q.label}.`) },
    );
  };
  const failed = askIt.isError && (
    <p role="alert" className="text-meta text-danger w-full">
      {failure(askIt.error, question, owner)}
    </p>
  );
  const pending = askIt.isPending;
  const dept = question.department?.name ?? "a department";
  const asked = signersOf(directory, question, [owner]);
  const ask = askWords(asked, dept);
  if (answering || !onAnswer) {
    // Approvals go to the department's sign-off people, as Ask does.
    const back = onAnswer && asked.length > 0 ? { who: ask.who, onPress: onAnswer } : null;
    return answeringStrip({ question, owner, approver: asked.length > 0 ? ask.who : dept, back });
  }
  const answer = (by: string, primary: boolean) => answerButton({ by, primary, onAnswer });
  if (asked.length === 0) {
    return (
      <RoutingStrip
        phone={phone}
        icon="building"
        title={`This needs ${dept} to decide, and nobody signs off for ${dept} yet.`}
        meta={`Add someone who signs off in the business profile, or answer it yourself: ${dept} approves it once someone signs off.`}
        actions={(by) => (
          <>
            <ButtonLink variant="secondary" href="/settings/profile/" aria-describedby={by}>
              Add someone who signs off
            </ButtonLink>
            {answer(by, true)}
          </>
        )}
      />
    );
  }
  return (
    <RoutingStrip
      phone={phone}
      icon="building"
      title={`This needs ${dept} to decide. Ask ${ask.who}?`}
      meta={whyWords(question, asked, dept)}
      actions={(by) => (
        <>
          <Button variant="primary" aria-describedby={by} isPending={pending} onPress={onAsk}>
            {ask.button}
          </Button>
          {answer(by, false)}
          {failed}
        </>
      )}
    />
  );
}
