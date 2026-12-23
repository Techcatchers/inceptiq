"use client";

// After answering (approved screen 5, "D4 answered"): nothing waits for you, what you answered and when,
// and that it can change until sign-off. "Change my answer" opens the question again. The requester's
// answer on a department's question is stated (ADR 0010 §3): it counts for this request, its
// department approves it once the request is clear, and it can change until then; once the department
// has decided it, it can't.
import { useState } from "react";
import { formatClock } from "@/lib/dates";
import { Button } from "@/ui/button";
import { Card, CardBody, CardFooter, CardHeader, CardTitle } from "@/ui/card";
import { StatusLabel } from "@/ui/status-label";
import { answerText } from "../helpers";
import { useMe } from "../hooks";
import type { Cr, Question } from "../schemas";
import { ApproverLine } from "./ApproverLine";
import { QuestionCard } from "./QuestionCard";
import { StatedLine } from "./StatedLine";

/** The department decided it (the requester's stated answer approved, or another chosen): it no
 * longer changes from here (a 409 at the API). */
const decidedByOthers = (q: Question, me: string | null) =>
  q.status === "confirmed" && Boolean(q.decision?.by && q.decision.by.id !== me);

function footerWords(q: Question, me: string | null): string {
  const awaiting = q.decision?.awaiting;
  if (awaiting) return `You can change it until ${awaiting.name} approves it.`;
  if (decidedByOthers(q, me))
    return `${q.decision?.by?.display_name ?? "Its department"} decided it.`;
  return "You can change it until sign-off.";
}

export function AnsweredCard({
  question,
  crId,
  focus,
  owner,
}: {
  question: Question;
  crId: string;
  focus: boolean;
  owner: Cr["owner"] | undefined;
}) {
  const [changing, setChanging] = useState(false);
  const me = useMe();
  if (changing) {
    return (
      <QuestionCard
        question={question}
        crId={crId}
        owner={owner}
        onSaved={() => {
          setChanging(false);
        }}
      />
    );
  }
  const at = question.my_answer?.at;
  const awaiting = question.decision?.awaiting;
  return (
    <Card variant={focus ? "focus" : "default"}>
      <CardHeader>
        <CardTitle>Nothing waiting for you</CardTitle>
        <StatusLabel tone={awaiting ? "stated" : "ok"} className="text-meta ml-auto">
          {awaiting ? "Stated" : "Answered"}
        </StatusLabel>
      </CardHeader>
      <CardBody>
        <p>
          You answered <span className="font-mono">{question.label}</span>
          {at && <> at {formatClock(at)}</>}: {answerText(question)}.
        </p>
        {awaiting && question.decision && (
          <>
            <StatedLine decision={{ ...question.decision, awaiting }} />
            <ApproverLine question={question} owner={owner} crId={crId} />
          </>
        )}
      </CardBody>
      <CardFooter>
        <span className="text-meta text-ink-muted">{footerWords(question, me)}</span>
        {!decidedByOthers(question, me) && (
          <Button
            variant="secondary"
            onPress={() => {
              setChanging(true);
            }}
          >
            Change my answer
          </Button>
        )}
      </CardFooter>
    </Card>
  );
}
