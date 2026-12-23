// The `waits` scene: a request through answers, approval and
// sign-off, with departments asked and reminded, and SIM-0047, which ran before calls were timed one
// by one (PROTOLAB before 0.7.0): its calls' stored ends are the job's, so nothing of it is drawn.
import type { TimelineEvent } from "@/features/requests/schemas";
import type { TimelineStep, TimelineSteps } from "@/features/requests/steps";
import { SOFIA } from "./cr1042";
import {
  agent,
  call,
  ev,
  model,
  on,
  inOrder,
  restartIds,
  sofia,
  stage,
  status,
  step,
  t,
} from "./timeline-build";

/** Its stored end is the job's, not the call's. */
const UNTIMED = { timed: false };

/** A finished simulation's two models. Every one in this scene ran before PROTOLAB 0.7.0 (SIM-0052
 * included: the design drew it a waterfall by mistake), so its calls all end at the job's finish and
 * none is timed. */
function sim(id: string, [from, to]: [string, string], refused = 0): TimelineStep {
  const mid = new Date((Date.parse(t(from)) + Date.parse(t(to))) / 2).toISOString().slice(11, 19);
  const half = `${from.slice(0, 2)} ${mid}`;
  return step(
    {
      id,
      agent: "PROTOLAB",
      label: "PROTOLAB simulated",
      simulation_id: id.replace("run", "SIM"),
      refused,
      timed: false,
    },
    [from, to],
    [
      model(
        "workhorse",
        [
          call([`${id}-1`, from, to], ["frame", 1, refused ? "schema_invalid" : "ok"], UNTIMED),
          call([`${id}-2`, half, to], ["logic", 1], UNTIMED),
        ],
        { seconds: null, cost: 900_000 },
      ),
      model("crosscheck", [call([`${id}-3`, half, to], ["cases", 2], UNTIMED)], {
        seconds: null,
        cost: 800_000,
      }),
    ],
  );
}

/** SIM-0047 ran before PROTOLAB 0.7.0: every call's stored end is the job's, so nothing is timed. */
const sim47 = step(
  {
    id: "run-47",
    agent: "PROTOLAB",
    label: "PROTOLAB simulated",
    simulation_id: "SIM-0047",
    timed: false,
  },
  ["24 06:43:13", "24 07:10:26"],
  [
    model(
      "workhorse",
      [
        call(["c47-1", "24 06:43:13", "24 07:10:26"], ["frame", 1], UNTIMED),
        call(["c47-2", "24 06:44:57", "24 07:10:26"], ["logic", 1], UNTIMED),
      ],
      { seconds: null, cost: 950_000 },
    ),
    model("crosscheck", [call(["c47-3", "24 06:44:57", "24 07:10:26"], ["cases", 2], UNTIMED)], {
      seconds: null,
      cost: 530_000,
    }),
    model(
      "evaluator",
      [call(["c47-4", "24 07:09:05", "24 07:10:26"], ["evaluate", null], UNTIMED)],
      {
        seconds: null,
        cost: 230_000,
      },
    ),
  ],
);

const dept = (name: string) => ({ id: name.toLowerCase().replace(" ", "-"), name });

function marks() {
  restartIds(100);
  const e = {
    received: status(["24 06:41:00", "received"]),
    understanding: status(["24 06:41:00", "understanding"]),
    answers: status(["24 06:41:40", "awaiting_answers"]),
    exploring: status(["24 06:43:05", "exploring"]),
    review: status(["24 06:43:12", "in_business_review"]),
    guess: status(["24 07:10:26", "awaiting_answers"], agent("PROTOLAB"), "guess_check"),
    explore2: status(["24 09:42:40", "exploring"]),
    answers3: status(["24 09:43:51", "awaiting_answers"]),
    explore3: status(["24 09:44:19", "exploring"]),
    review2: status(["24 09:44:19.4", "in_business_review"]),
    approvals: status(["24 10:06:32", "awaiting_approvals"], sofia),
    review3: status(["24 14:59:02", "in_business_review"], sofia),
  };
  e.received.actor = sofia;
  return e;
}
type Marks = ReturnType<typeof marks>;

function events(e: Marks): TimelineEvent[] {
  const asked = (when: string, d: string, label: string) =>
    ev(["department_asked", when], sofia, { department: dept(d), question_label: label });
  return inOrder(
    [
      e.received,
      e.understanding,
      e.answers,
      ev(["finding", "24 06:41:40"], agent("PACTIQ"), {
        reason: "Risk is 1 · Very Low, provisional.",
      }),
      ...["24 06:42:22", "24 06:42:34", "24 06:42:44", "24 06:42:58", "24 06:43:05"].map((w) =>
        ev(["message", w], sofia),
      ),
      e.exploring,
      ev(["finding", "24 06:43:12"], agent("LOGIQ"), {
        reason: "No code system is connected, so the impact isn't mapped",
      }),
      e.review,
      e.guess,
      asked("24 07:39:25", "Sales Ops", "D6"),
      asked("24 07:39:28", "Sales Ops", "D8"),
      asked("24 07:39:37", "Finance", "D7"),
      ev(["reminded", "24 09:41:49"], sofia, { question_label: "D6" }),
      ev(["reminded", "24 09:41:49"], sofia, { question_label: "D8" }),
      ...["24 09:42:00", "24 09:42:07", "24 09:42:28", "24 09:42:40"].map((w) =>
        ev(["message", w], sofia),
      ),
      e.explore2,
      ev(["finding", "24 09:43:51"], agent("LOGIQ"), {
        reason: "No code system is connected, so the impact isn't mapped",
      }),
      e.answers3,
      ev(["message", "24 09:44:19"], sofia),
      e.explore3,
      e.review2,
      ev(["behaviour_approved", "24 10:06:32"], sofia),
      ev(["contract_built", "24 10:06:32"], agent("PACTIQ"), { version: 1 }),
      e.approvals,
      ev(["contract_superseded", "24 14:59:02"], agent("PACTIQ"), { version: 1 }),
      e.review3,
    ],
    100,
  );
}

function stages(e: Marks) {
  const answers = on("answers", [SOFIA.display_name], ["Sales Ops", "Finance"]);
  const approval = on("approval", [SOFIA.display_name]);
  return [
    stage([e.understanding, "24 06:41:40"], { work_seconds: 40, wait_seconds: 0 }),
    stage([e.answers, "24 06:43:05"], {
      work_seconds: 0,
      wait_seconds: 85,
      waiting_on: on("answers", [SOFIA.display_name]),
    }),
    stage([e.exploring, "24 06:43:12"], { work_seconds: 7, wait_seconds: 0 }),
    stage([e.review, "24 07:10:26"], {
      work_seconds: 1634,
      wait_seconds: 0,
      waiting_on: approval,
      via: ["impact_mapped", "risk_assessed"],
    }),
    stage([e.guess, "24 09:42:40"], { work_seconds: 0, wait_seconds: 9134, waiting_on: answers }),
    stage([e.explore2, "24 09:43:51"], { work_seconds: 71, wait_seconds: 0 }),
    stage([e.answers3, "24 09:44:19"], {
      work_seconds: 0,
      wait_seconds: 28,
      waiting_on: on("answers", [SOFIA.display_name]),
    }),
    stage([e.explore3, "24 09:44:19.4"], { work_seconds: 0, wait_seconds: 0, seconds: 0.4 }),
    stage([e.review2, "24 10:06:32"], {
      work_seconds: 1048,
      wait_seconds: 285,
      waiting_on: approval,
      via: ["impact_mapped", "risk_assessed"],
    }),
    stage([e.approvals, "24 14:59:02"], {
      work_seconds: 0,
      wait_seconds: 17_550,
      waiting_on: on("signatures", [], ["Sales Ops", "Finance"]),
    }),
    stage([e.review3, null], { work_seconds: 490, wait_seconds: 54_768, waiting_on: approval }),
  ];
}

function steps(): TimelineStep[] {
  const link = step(
    { id: "run-link", agent: "LOGIQ", label: "LOGIQ linked your words to the code" },
    ["24 06:43:06", "24 06:43:12"],
    [
      model("fast", [call(["c-link", "24 06:43:06", "24 06:43:12"], ["link", null])], {
        seconds: 6,
        cost: 60_723,
      }),
    ],
  );
  const code = step(
    { id: "run-code", agent: "LOGIQ", label: "LOGIQ read the code" },
    ["24 09:42:42", "24 09:43:51"],
    [
      model("fast", [call(["c-link2", "24 09:42:42", "24 09:42:51"], ["link", null])], {
        seconds: 9,
        cost: 63_890,
      }),
      model("workhorse", [call(["c-explore", "24 09:42:51", "24 09:43:51"], ["explore", null])], {
        seconds: 60,
        cost: 202_260,
      }),
    ],
  );
  const readStep = step(
    { id: "run-read-64", agent: "LOGIQ", label: "LOGIQ read the request" },
    ["24 06:41:00", "24 06:41:40"],
    [
      model("workhorse", [call(["c-read64", "24 06:41:00", "24 06:41:40"], ["read", null])], {
        seconds: 40,
        cost: 90_000,
      }),
    ],
  );
  return [
    sim("run-52", ["24 14:59:03", "24 15:07:13"]),
    sim("run-51", ["24 09:51:10", "24 10:01:46"], 1),
    sim("run-50", ["24 09:44:20", "24 09:51:09"]),
    code,
    sim47,
    link,
    readStep,
  ];
}

export function waitsScene(): { events: TimelineEvent[]; steps: TimelineSteps } {
  const e = marks();
  const list = events(e); // numbered before the stages read their IDs
  return {
    events: list,
    steps: {
      note: "Estimated at list prices",
      steps: steps(),
      stages: stages(e),
      totals: {
        elapsed_seconds: 85_140,
        model_seconds: 3_283,
        waiting_seconds: 81_840,
        other_seconds: 7,
        microusd: 7_740_000,
        closed_at: null,
      },
    },
  };
}
