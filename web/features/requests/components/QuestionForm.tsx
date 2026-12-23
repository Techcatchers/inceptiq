"use client";

// The answer to one question (DESIGN.md question card): the options, each with its consequence from the
// engine, plus "Other" in the person's own words; why it matters behind Show more; Send answer, and the
// footer's link ("Not mine? Suggest who", or the owner's "Ask a department"). Used on For you and on
// the phone. A failed save keeps the choice and says why (a 403 when it isn't routed to them, a 409 once
// it's closed); sending again retries. `lead` is the routing strip (ADR 0010 §6), above the options; a
// proposal hides the options (`hidden`) until the requester says they'll answer. An approval starts on
// the requester's stated answer, and choosing another says what that replaces (ADR 0010 §3).
import type { ReactNode } from "react";
import { messageOf } from "@/lib/api/client";
import { Banner } from "@/ui/banner";
import { Button } from "@/ui/button";
import { CardBody, CardFooter } from "@/ui/card";
import { Info } from "@/ui/icons";
import { ShowMore } from "@/ui/show-more";
import { isAuthorQuestion } from "../helpers";
import { useAnswer } from "../hooks";
import { isCloseCall, type QuestionView } from "../question-words";
import type { Question } from "../schemas";
import { useAnswerChoice } from "../useAnswerChoice";
import { AnswerChoices } from "./AnswerChoices";

type Props = {
  question: Question;
  crId: string | undefined;
  view: QuestionView;
  onSaved?: (saved: Question) => void;
  /** Full-width, touch-height actions. */
  phone?: boolean;
  /** The routing strip, or the department picker, above the options. */
  lead?: ReactNode;
  /** The footer's link: "Not mine?", or the owner's "Ask a department". */
  link?: ReactNode;
  /** The options and Send stay hidden (a proposal, or while asking a department). */
  hidden?: boolean;
};

export function QuestionForm({ question, crId, view, onSaved, phone, lead, link, hidden }: Props) {
  const state = useAnswerChoice(question, view);
  const answer = useAnswer(question.id, crId);
  const { body, approving } = state;
  return (
    <form
      className="contents"
      onSubmit={(event) => {
        event.preventDefault();
        if (body) answer.mutate(body, { onSuccess: (saved) => onSaved?.(saved) });
      }}
    >
      <CardBody>
        {lead}
        {!hidden && <AnswerChoices question={question} state={state} phone={phone} />}
        <ShowMore label="Why it matters">
          <p className="max-w-[62ch]">
            {question.why}
            {!isAuthorQuestion(question.key) &&
              !isCloseCall(question.key) &&
              " Figures come from the engine."}
          </p>
        </ShowMore>
        {!hidden && state.replacing && (
          <p className="text-meta text-ink-muted flex items-start gap-2">
            <Info aria-hidden="true" className="mt-[0.0625rem] size-3.5 shrink-0" />
            Your answer replaces {approving}&apos;s, and the behaviour {approving} approved on
            Simulate needs approving again.
          </p>
        )}
        {answer.isError && (
          <Banner tone="danger" title="Your answer wasn't saved">
            <p>{messageOf(answer.error)} Your choice is kept; send it again to retry.</p>
          </Banner>
        )}
      </CardBody>
      {(link ?? !hidden) && (
        <CardFooter className={phone ? "grid justify-stretch" : undefined}>
          {link}
          {!hidden && (
            <Button
              type="submit"
              variant="primary"
              isDisabled={!body}
              isPending={answer.isPending}
              className={phone ? "h-touch row-start-1 w-full" : "ml-auto"}
            >
              {state.label}
            </Button>
          )}
        </CardFooter>
      )}
    </form>
  );
}
