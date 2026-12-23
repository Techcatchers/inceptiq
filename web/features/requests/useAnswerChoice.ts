"use client";

// A question card's choice (DESIGN.md question card): the option picked, or Other's words, starting on
// the caller's own answer; on an approval, on the requester's stated one, which approving keeps as it
// is (ADR 0010 §3). Also what Send says, and what it sends.
import { useState } from "react";
import { answerBody, firstName } from "./helpers";
import { statedAnswer, type QuestionView } from "./question-words";
import type { Question } from "./schemas";

/** The value Other selects. */
export const OTHER = "__other";

function submitLabel(a: {
  view: QuestionView;
  mine: boolean;
  approving: string | null;
  same: boolean;
}) {
  if (a.approving) return a.same ? `Approve ${a.approving}'s answer` : "Send this answer instead";
  if (a.view === "department") return "Send my answer";
  return a.mine ? "Change my answer" : "Send answer";
}

/** Where the choice starts: the caller's answer, or on an approval the requester's stated one. */
function seedOf(question: Question, view: QuestionView) {
  const stated = view === "approval" ? statedAnswer(question) : null;
  const seed = question.my_answer ?? stated;
  return {
    choice: seed ? (seed.option_id ?? OTHER) : null,
    other: seed?.other_text ?? "",
    approving: stated ? firstName(stated.person.display_name) : null,
  };
}

export function useAnswerChoice(question: Question, view: QuestionView) {
  const mine = question.my_answer;
  const seed = seedOf(question, view);
  const seedChoice = seed.choice;
  const [choice, setChoice] = useState<string | null>(seedChoice);
  const [other, setOther] = useState(seed.other);
  const { approving } = seed;
  const same = choice === seedChoice && (choice !== OTHER || other === seed.other);
  return {
    choice,
    setChoice,
    other,
    setOther,
    /** The requester whose stated answer this approves, by first name. */
    approving,
    /** The stated answer's option, tagged with its author's name. */
    tag: approving && seedChoice ? { value: seedChoice, label: `${approving}'s answer` } : null,
    /** Another answer than the stated one: it replaces it. */
    replacing: Boolean(approving) && !same,
    body: answerBody(question, choice, { id: OTHER, text: other }),
    label: submitLabel({ view, mine: Boolean(mine), approving, same }),
  };
}
