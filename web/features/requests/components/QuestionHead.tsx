// The question card's header: who LOGIQ asks, in plain words (ADR 0010 §6, ADR 0014 §3: "asks you",
// "asks Finance · you sign off for Finance", "asks you, for Finance", "asked Finance · for its sign-off
// people", "asked Priya Shah · Finance"), the question's label (D4), whether it holds up the request,
// then the question itself in headline size, and where in the code it came from when the code raised
// it (ADR 0007).
import { AgentMark } from "@/ui/agent-mark";
import { Badge } from "@/ui/badge";
import { CardHeader, CardTitle } from "@/ui/card";
import { names } from "../helpers";
import { forWhom, type QuestionView } from "../question-words";
import { questionAnchor } from "../stage";
import type { Question } from "../schemas";
import { Breakable } from "@/ui/breakable";
import { FromTheCode } from "./FromTheCode";

const ink = (text: string) => <span className="text-ink">{text}</span>;

/** Who LOGIQ asks, by who is looking. */
function askedWho(question: Question, view: QuestionView) {
  const dept = forWhom(question);
  if (view === "department") {
    return (
      <>
        asked {ink(names(question.routed_to))}
        {dept && <> · {dept}</>}
      </>
    );
  }
  if (!dept) return <>asks you</>;
  switch (view) {
    case "signer":
      return (
        <>
          asks {ink(dept)} · you sign off for {dept}
        </>
      );
    case "member":
      return <>asked {ink(dept)} · for its sign-off people</>;
    case "assignee":
    case "holder":
    case "approval":
      return <>asks you, for {ink(dept)}</>;
    default:
      return <>asks you</>;
  }
}

export function QuestionHead({ question, view }: { question: Question; view: QuestionView }) {
  return (
    <CardHeader className="grid gap-3">
      <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1">
        <AgentMark agent="LOGIQ" />
        <span className="text-title font-semibold">LOGIQ</span>
        <span className="text-meta text-ink-muted">{askedWho(question, view)}</span>
        <span className="ml-auto flex items-center gap-2">
          {!question.blocking && <Badge>Doesn&apos;t hold up the request</Badge>}
          <span className="text-mono font-mono font-medium">{question.label}</span>
        </span>
      </div>
      <CardTitle id={questionAnchor(question.id)} tabIndex={-1} className="max-w-[40ch]">
        <Breakable text={question.text} />
      </CardTitle>
      {question.code && <FromTheCode code={question.code} />}
    </CardHeader>
  );
}
