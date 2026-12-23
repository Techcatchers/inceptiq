// After sending (approved screen 6, "Saved"): the answer, when it was saved and the card version it's
// pinned to, that it can change until sign-off, and the way back to the request. Focus moves to the
// heading, so the change is announced.
import { useEffect, useRef } from "react";
import { formatTime } from "@/lib/dates";
import { ButtonLink } from "@/ui/button";
import { Card, CardBody, CardFooter, CardHeader } from "@/ui/card";
import { CircleCheck, Pencil } from "@/ui/icons";
import { Page } from "@/ui/page";
import { answerText, crHref } from "../helpers";
import type { Question } from "../schemas";

export function AnswerSaved({ question, crId }: { question: Question; crId: string }) {
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    heading.current?.focus();
  }, []);
  const answer = question.my_answer;
  return (
    <Page width="thread">
      <Card variant="focus">
        <CardHeader className="flex-nowrap items-start">
          <CircleCheck aria-hidden="true" className="text-success mt-0.5 size-6 shrink-0" />
          <div className="grid gap-0.5">
            <h1 ref={heading} tabIndex={-1} className="text-headline font-semibold outline-none">
              Answer saved
            </h1>
            {answer && (
              <p className="text-meta text-ink-muted tabular-nums">
                {formatTime(answer.at)} · pinned to card v{answer.card_version}
              </p>
            )}
          </div>
        </CardHeader>
        <CardBody>
          <div className="bg-surface-muted grid w-fit gap-0.5 rounded-md px-3 py-2">
            <p className="text-meta text-ink-muted">
              <span className="font-mono">{question.label}</span> · your answer
            </p>
            <p className="font-semibold">{answerText(question)}</p>
          </div>
          <p className="flex gap-2">
            <Pencil aria-hidden="true" className="text-ink-muted mt-0.5 size-4 shrink-0" />
            You can change your answer until sign-off; it would make a new version.
          </p>
        </CardBody>
        <CardFooter className="grid justify-stretch">
          <ButtonLink variant="secondary" href={crHref(crId)} className="h-touch w-full">
            Open {crId}
          </ButtonLink>
        </CardFooter>
      </Card>
    </Page>
  );
}
