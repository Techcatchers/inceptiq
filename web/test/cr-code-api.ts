// The CR-1042 world's code stage (ADR 0007), for test/cr-api.ts: get_cr_impact in the world's view,
// moving one step per poll while it explores; retry_cr exploring again; and the two questions the code
// raised, D3a for Tomás and the author question for Kenji, on For you, in the inbox and answered.
import { CR_TEXT, PID, SOFIA, at } from "./cr1042";
import {
  authorQuestion,
  d3aFromCode,
  exploreCr,
  impactOut,
  KENJI_LOGIN,
  NEXT,
  retried,
  TOMAS_LOGIN,
  type ImpactView,
} from "./cr1042-impact";
import { PEOPLE, type S } from "./fixtures";

export interface CodeWorld {
  user: string;
  /** The exploration's view; unset, the CR hasn't been explored. */
  impact?: ImpactView;
  /** Tomás and Kenji each have a question the code raised. */
  fromCode?: boolean;
  authorAnswer?: S["AnswerOut"] | null;
  /** How often get_cr_impact served the current view: it moves on at the second read. */
  impactReads?: number;
  /** retry_cr answers 409 with this reason, as when the CR's status isn't explorable. */
  refuseRetry?: string;
  /** retry_cr answers 202 but the stage never moves. */
  stuckRetry?: boolean;
  /** get_cr_impact's data models, in place of the fixture's five (ADR 0008 §4). */
  dataModels?: S["DataModelOut"][];
}

type Reply = { status: number; body?: unknown };

/** get_cr's status, run and unavailable reasons for the world's view, over the base CR. */
export function explored(w: CodeWorld, base: S["CrOut"]): S["CrOut"] {
  if (!w.impact) return base;
  const out = impactOut(w.impact);
  return {
    ...base,
    ...exploreCr(w.impact),
    unavailable: { ...base.unavailable, impact: out.unavailable, responsible: out.unavailable },
  };
}

export function impactReply(w: CodeWorld): Reply {
  const view = w.impact ?? "not_started";
  const next = NEXT[view];
  w.impactReads = (w.impactReads ?? 0) + 1;
  if (next && w.impactReads > 1) {
    w.impact = next; // a poll later, the stage has moved on
    w.impactReads = 0;
  }
  const out = impactOut(view);
  return { status: 200, body: w.dataModels ? { ...out, data_models: w.dataModels } : out };
}

/** retry_cr in the code stage: 409 unless the view allows it, as the API does. */
export function retryExplore(w: CodeWorld): Reply {
  if (w.refuseRetry) return { status: 409, body: { detail: w.refuseRetry } };
  if (!w.impact || !["lqfail", "syncfail", "blocked", "stale"].includes(w.impact))
    return { status: 409, body: { detail: "Nothing to retry." } };
  if (w.stuckRetry) return { status: 202, body: { id: "CR-1042", status: "in_business_review" } };
  w.impact = retried();
  w.impactReads = 0;
  return { status: 202, body: { id: "CR-1042", status: "exploring" } };
}

const asking = (w: CodeWorld): S["QuestionOut"] | null => {
  if (!w.fromCode) return null;
  if (w.user === KENJI_LOGIN) return authorQuestion(w.authorAnswer ?? null);
  return w.user === TOMAS_LOGIN ? d3aFromCode() : null;
};

export function codeForYou(w: CodeWorld): S["ForYou"] | null {
  const question = asking(w);
  if (!question) return null;
  return {
    acting_as: "Engineering",
    cards: [{ kind: question.my_answer ? "answered" : "question", question }],
  };
}

export function codeInbox(w: CodeWorld, title: string): S["InboxItem"][] | null {
  const question = asking(w);
  if (!question) return null;
  return question.my_answer
    ? []
    : [
        {
          can_answer: true,
          cr_id: "CR-1042",
          project_id: PID,
          cr_title: title,
          cr_text: CR_TEXT,
          raised_by: SOFIA,
          raised_at: at("09:02"),
          question,
        },
      ];
}

/** Kenji's answer to the author question: options only, as the API (422 for Other). */
export function codeAnswer(w: CodeWorld, body: S["AnswerIn"]): Reply | null {
  if (!w.fromCode || w.user !== KENJI_LOGIN) return null;
  if (!body.option_id)
    return { status: 422, body: { detail: "This question takes one of its options." } };
  const kenji = PEOPLE.find((p) => p.login === KENJI_LOGIN);
  w.authorAnswer = {
    person: { id: kenji?.id ?? "", display_name: kenji?.display_name ?? "" },
    option_id: body.option_id,
    other_text: null,
    at: "2026-11-13T10:03:40Z",
    card_version: 4,
  };
  return { status: 200, body: authorQuestion(w.authorAnswer) };
}
