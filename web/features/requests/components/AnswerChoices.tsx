"use client";

// A question's options and, for Other, the person's own words. The author question (ADR 0007 §5)
// takes its own options: people, with no Other.
import { TextArea } from "@/ui/text-area";
import { isAuthorQuestion } from "../helpers";
import type { Question } from "../schemas";
import { OTHER, type useAnswerChoice } from "../useAnswerChoice";
import { AuthorOptions } from "./AuthorOptions";
import { RuleOptions } from "./RuleOptions";

export function AnswerChoices({
  question,
  state,
  phone,
}: {
  question: Question;
  state: ReturnType<typeof useAnswerChoice>;
  phone?: boolean;
}) {
  return (
    <>
      {isAuthorQuestion(question.key) ? (
        <AuthorOptions
          question={question}
          value={state.choice}
          onChange={state.setChoice}
          phone={phone}
        />
      ) : (
        <RuleOptions
          question={question}
          value={state.choice}
          onChange={state.setChoice}
          other={OTHER}
          tag={state.tag}
        />
      )}
      {state.choice === OTHER && (
        <TextArea
          label="Your answer, in your own words"
          value={state.other}
          onChange={state.setOther}
          rows={3}
        />
      )}
    </>
  );
}
