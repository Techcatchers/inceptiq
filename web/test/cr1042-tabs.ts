// CR-1042's Conversation and Timeline, before and after every decision is in (test/cr-api.ts).
import { at, CR_TEXT, d4, d4Disputed, DECISIONS, EARLY_QUESTIONS, SOFIA } from "./cr1042";
import type { S } from "./fixtures";

const agent = (name: string): S["Actor"] => ({
  kind: "agent",
  id: `agent:${name}@0.1.0`,
  name,
  role: "0.1.0",
});
export const entry = (
  [id, when, status, text]: [number, string, S["Status"] | null, string],
  actor: S["Actor"],
  more: Partial<S["Entry"]> = {},
): S["Entry"] => ({
  id,
  type: "message",
  at: at(when),
  actor,
  status,
  text,
  understood: null,
  cant_tell: [],
  slots: [],
  questions: [],
  answers: [],
  mentions: [],
  source_system: null,
  read: null,
  ...more,
});

export function conversation(decided: boolean, disputed = false): S["Entry"][] {
  const sofia: S["Actor"] = {
    kind: "person",
    id: SOFIA.id,
    name: SOFIA.display_name,
    role: "requirement owner",
  };
  const list = [
    entry([1, "09:02", "received", `“${CR_TEXT}”`], sofia),
    entry(
      [
        2,
        "09:03",
        "needs_clarification",
        "Four phrases can be read more than one way. I asked Compensation, Sales Operations and Finance.",
      ],
      agent("LOGIQ"),
      {
        understood:
          "8% commission on closed deals, net of customer credits, starting next quarter.",
        cant_tell: [
          "Which policy applies to a deal booked in Q4 and closed in Q1",
          "Whether an amendment after close changes the basis",
          "Whether on-account credits count",
          "What happens above quota",
        ],
        questions: [...EARLY_QUESTIONS, disputed ? d4Disputed() : d4(null)],
      },
    ),
    entry([3, "09:38", null, "D3 is reused from CR-0991. Three answers are in."], agent("LOGIQ"), {
      answers: DECISIONS.filter((d) => !d.decision.reused_from).map((d) => ({
        label: d.label,
        text: d.decision.value,
        by: d.decision.by,
        at: d.decision.at,
      })),
    }),
    entry(
      [
        4,
        "09:40",
        "risk_assessed",
        "Risk is 4 · High, provisional. Commission expense is financial reporting, so Finance signs.",
      ],
      agent("PACTIQ"),
    ),
    entry(
      [
        5,
        "09:41",
        "awaiting_answers",
        "One more question, D4, for Compensation. Waiting for Lena Brandt since 09:41.",
      ],
      agent("LOGIQ"),
    ),
  ];
  if (decided)
    list.push(
      entry(
        [
          6,
          "10:34",
          "ready_to_explore",
          "Every blocking decision is in. Exploration waits for the code graph.",
        ],
        agent("LOGIQ"),
      ),
    );
  return list;
}

const event = (
  [id, when, to, reason = null]: [number, string, S["Status"], (string | null)?],
  actor: S["Actor"],
): S["EventOut"] => ({
  id,
  type: "status_changed",
  at: at(when),
  actor,
  reason,
  evidence: [],
  from_status: null,
  to_status: to,
  roles: null,
  department: null,
  person: null,
  question_label: null,
  version: null,
});

export function timeline(decided: boolean): S["EventOut"][] {
  const list = [
    event([1, "09:02", "received"], {
      kind: "person",
      id: SOFIA.id,
      name: SOFIA.display_name,
      role: null,
    }),
    event([2, "09:02", "understanding"], agent("LOGIQ")),
    event([3, "09:03", "needs_clarification", "4 questions"], agent("LOGIQ")),
    event([4, "09:20", "awaiting_answers"], agent("LOGIQ")),
    event([5, "09:40", "risk_assessed", "4 · High, provisional"], agent("PACTIQ")),
    event([6, "09:41", "awaiting_answers", "D4"], agent("LOGIQ")),
  ];
  if (decided)
    list.push(
      event(
        [7, "10:34", "ready_to_explore", "exploration waits for the code graph"],
        agent("LOGIQ"),
      ),
    );
  return list.reverse();
}
