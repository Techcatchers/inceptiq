"use client";

// For you's question card (approved screen 5), and the phone's answer view: the head, the routing
// strip (ADR 0010 §6), the options and the footer. Who is looking decides the view: the requester's
// own, a proposal, a question already with a department, a holder's, or a holder's approval of the
// requester's stated answer; a sign-off person's Assign; the assignee's; and someone else in the
// department, who sees it read only, with no footer. The owner's footer link is "Ask a department or
// person", an anchored picker; everyone else who can answer keeps "Not mine? Suggest who should answer".
// A close call between PROTOLAB's two runs (ADR 0012 §12.8) is the requester's alone: their footer
// says so and links to both runs' scores for that system on Simulate's Evaluation view (§5).
import { useState } from "react";
import { Card } from "@/ui/card";
import { TextLink } from "@/ui/link";
import { evalSystemId } from "@/features/simulate/two-runs";
import { crHref, DOT } from "../helpers";
import { useMe } from "../hooks";
import { isCloseCall, viewOf } from "../question-words";
import type { Question } from "../schemas";
import { AskPicker } from "./AskPicker";
import { ProposeDepartment } from "./ProposeDepartment";
import { QuestionForm } from "./QuestionForm";
import { QuestionHead } from "./QuestionHead";
import { SuggestWho } from "./SuggestWho";

/** Both runs' scores for a close call's system (its `reading.<system>` key) on Simulate's Evaluation. */
const bothRunsHref = (crId: string, key: string) =>
  `${crHref(crId, "simulate", { view: "evaluation" })}#${evalSystemId(key.slice("reading.".length))}`;

/** The footer's link: Ask a department or person (the owner's picker), or Suggest who should answer. */
function footerLink({
  question,
  crId,
  owner,
  isOwner,
  suggest,
  onAsked,
}: {
  question: Question;
  crId: string;
  owner: string | undefined;
  isOwner: boolean;
  /** Not the requester's own question: the picker suggests. */
  suggest: boolean;
  onAsked: ((said: string) => void) | undefined;
}) {
  if (isOwner && isCloseCall(question.key)) {
    return (
      <p className="text-meta text-ink-muted">
        Asked you, the requester{DOT}see both runs on{" "}
        <TextLink href={bothRunsHref(crId, question.key)}>Simulate</TextLink>
      </p>
    );
  }
  if (!isOwner) return <SuggestWho questionId={question.id} />;
  if (!question.can_ask_department) return null;
  return (
    <AskPicker question={question} crId={crId} owner={owner} suggest={suggest} onAsked={onAsked} />
  );
}

export function QuestionCard({
  question,
  crId,
  owner,
  onSaved,
  onAsked,
  phone,
  readOnly: paused,
}: {
  question: Question;
  crId: string;
  /** The requester: their view differs from everyone else's. */
  owner: { id: string; display_name: string } | undefined;
  onSaved?: (saved: Question) => void;
  /** A department or person was asked, or someone assigned: what to announce. */
  onAsked?: (said: string) => void;
  phone?: boolean;
  /** Archived: nothing to answer, ask or assign while it's paused. */
  readOnly?: boolean;
}) {
  const me = useMe();
  const view = viewOf(question, me, owner?.id);
  const [answering, setAnswering] = useState(false);
  const isOwner = Boolean(me && me === owner?.id);
  const readOnly = view === "member" || paused === true;
  const link = readOnly
    ? null
    : footerLink({
        question,
        crId,
        owner: owner?.id,
        isOwner,
        suggest: view !== "own",
        onAsked,
      });
  return (
    <Card variant={readOnly ? "default" : "focus"}>
      <QuestionHead question={question} view={view} />
      <QuestionForm
        question={question}
        crId={crId}
        view={view}
        phone={phone}
        onSaved={onSaved}
        hidden={readOnly || (view === "proposal" && !answering)}
        link={link}
        lead={
          <ProposeDepartment
            question={question}
            crId={crId}
            view={view}
            owner={owner?.id}
            answering={answering}
            onAnswer={setAnswering}
            onAsked={onAsked}
            phone={phone}
          />
        }
      />
    </Card>
  );
}
