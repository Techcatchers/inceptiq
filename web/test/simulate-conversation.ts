// CR-1061's conversation, for the rule's decision tags: LOGIQ's questions D1–D3 with the decisions in
// force (test/simulate-api.ts serves it). Synthetic only.
import { d4, SOFIA } from "./cr1042";
import { entry } from "./cr1042-tabs";
import type { S } from "./fixtures";
import { at } from "./simulate1061";

const decided = ([id, label, text, value]: [string, string, string, string]): S["QuestionOut"] => ({
  ...d4(null),
  id,
  label,
  text,
  status: "confirmed",
  decision: {
    id: `dec-${label}`,
    value,
    by: SOFIA,
    at: at("13:52"),
    reused_from: null,
    awaiting: null,
  },
});

const SIM_QUESTIONS: S["QuestionOut"][] = [
  decided([
    "Q-1061-01",
    "D1",
    "Who counts as a repeat customer?",
    "A customer with at least one earlier paid order.",
  ]),
  decided(["Q-1061-02", "D2", "Does a returned order count as an earlier paid order?", "No."]),
  decided(["Q-1061-03", "D3", "Does the plan take the same discount?", "Yes, the same 5%."]),
];

export const SIM_CONVERSATION: S["Entry"][] = [
  entry(
    [1, "13:41", "needs_clarification", "Three phrases can be read more than one way."],
    { kind: "agent", id: "agent:LOGIQ@0.6.0", name: "LOGIQ", role: "0.6.0" },
    { questions: SIM_QUESTIONS },
  ),
];

/** D1 asked again after its answer (a later entry, undecided): its old answer no longer shows. */
export const reasked = (): S["Entry"][] => [
  ...SIM_CONVERSATION,
  entry(
    [2, "14:20", "needs_clarification", "The request changed, so I asked D1 again."],
    { kind: "agent", id: "agent:LOGIQ@0.6.0", name: "LOGIQ", role: "0.6.0" },
    { questions: [{ ...SIM_QUESTIONS[0], status: "asked", decision: null } as S["QuestionOut"]] },
  ),
];
