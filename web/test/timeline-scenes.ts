// The Timeline's scenes from the design, as the API serves
// them to an admin (test/cr-steps-api.ts strips the costs for anyone else): `failed`, PROTOLAB
// stopped on the model service's sign-in and the request waiting on a retry; `running`, the same
// with a simulation running again (its calls recorded only when it finishes); `waits`, a request through sign-off whose oldest simulation ran
// before calls were timed one by one. Now is 25 Nov, 06:20 UTC (NOW).
import type { TimelineEvent } from "@/features/requests/schemas";
import type { Stage, TimelineSteps } from "@/features/requests/steps";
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
} from "./timeline-build";
import { waitsScene } from "./timeline-waits";

export { NOW } from "./timeline-build";
export type Scene = "failed" | "running" | "evaluating" | "waits" | "empty" | "closed";

/** LOGIQ's first read, with its title folded in. */
const read = step(
  { id: "run-read", agent: "LOGIQ", label: "LOGIQ read the request" },
  ["24 21:51:00", "24 21:51:40"],
  [
    model("workhorse", [call(["c-read", "24 21:51:00", "24 21:51:40"], ["read", null])], {
      seconds: 40,
      cost: 84_908,
    }),
    model("fast", [call(["c-title", "24 21:51:01", "24 21:51:05"], ["title", null])], {
      seconds: 4,
      cost: 8_600,
    }),
  ],
);

const sim53 = step(
  {
    id: "run-53",
    agent: "PROTOLAB",
    label: "PROTOLAB simulated",
    simulation_id: "SIM-0053",
    refused: 1,
  },
  ["24 21:53:12", "24 22:06:36"],
  [
    model(
      "workhorse",
      [
        call(["c53-1", "24 21:53:12", "24 21:55:15"], ["frame", 1, "schema_invalid"]),
        call(["c53-3", "24 22:00:28", "24 22:01:10"], ["logic", 1]),
        call(["c53-4", "24 22:00:28", "24 22:01:53"], ["logic", 1]),
      ],
      { seconds: 208, cost: 950_000 },
    ),
    model(
      "crosscheck",
      [
        call(["c53-2", "24 21:55:15", "24 22:00:28"], ["frame", 1]),
        call(["c53-5", "24 22:00:28", "24 22:05:16"], ["cases", 2], {
          tries: 3,
          error_kind: "Timeout",
        }),
      ],
      { seconds: 601, cost: 1_220_000 },
    ),
    model(
      "evaluator",
      [
        call(["c53-6", "24 22:05:17", "24 22:06:35"], ["evaluate", null]),
        call(["c53-7", "24 22:05:17", "24 22:06:36"], ["evaluate", null]),
      ],
      { seconds: 79, cost: 260_000 },
    ),
  ],
);

const sim54 = step(
  {
    id: "run-54",
    agent: "PROTOLAB",
    label: "PROTOLAB didn't finish",
    simulation_id: "SIM-0054",
    outcome: "error",
    error_kind: "model_auth",
  },
  ["24 22:14:16", "24 22:25:50"],
  [
    model(
      "workhorse",
      [
        call(["c54-1", "24 22:14:16", "24 22:16:54"], ["frame", 1, "schema_invalid"]),
        call(["c54-3", "24 22:25:44", "24 22:25:50"], ["logic", 1, "error"], {
          error_kind: "model_auth",
        }),
        call(["c54-4", "24 22:25:44", "24 22:25:50"], ["logic", 1, "error"], {
          error_kind: "model_auth",
        }),
      ],
      { seconds: 165, cost: 590_000 },
    ),
    model(
      "crosscheck",
      [
        call(["c54-2", "24 22:16:54", "24 22:25:43"], ["frame", 1]),
        call(["c54-5", "24 22:25:44", "24 22:25:50"], ["cases", 2, "error"], {
          error_kind: "model_auth",
        }),
      ],
      { seconds: 536, cost: 1_090_000 },
    ),
  ],
);

const running55 = step(
  { id: "sim-55", agent: "PROTOLAB", label: "PROTOLAB is simulating", simulation_id: "SIM-0055" },
  ["25 06:09:47", null],
  [],
);

/** SIM-0055 once both runs finished (ADR 0012 §12.15): its runs' calls recorded and openable, the
 * evaluator's still to come, the step still running. */
const evaluating55 = step(
  { id: "sim-55", agent: "PROTOLAB", label: "PROTOLAB simulated", simulation_id: "SIM-0055" },
  ["25 06:09:47", null],
  [
    model(
      "workhorse",
      [
        call(["c55-1", "25 06:09:47", "25 06:12:10"], ["frame", 1]),
        call(["c55-3", "25 06:12:11", "25 06:14:02"], ["logic", 1]),
      ],
      { seconds: 254, cost: 610_000 },
    ),
    model("crosscheck", [call(["c55-2", "25 06:12:11", "25 06:16:30"], ["cases", 2])], {
      seconds: 259,
      cost: 720_000,
    }),
  ],
);

type Marks = Record<
  "understanding" | "answers" | "exploring" | "review" | "guess" | "explore2" | "review2",
  TimelineEvent
>;

function failedStages(e: Marks, running: boolean): Stage[] {
  return [
    stage([e.understanding, "24 21:51:40"], { work_seconds: 40, wait_seconds: 0 }),
    stage([e.answers, "24 21:53:05"], {
      work_seconds: 0,
      wait_seconds: 85,
      waiting_on: on("answers", [SOFIA.display_name]),
      via: ["needs_clarification"],
    }),
    stage([e.exploring, "24 21:53:12"], { work_seconds: 7, wait_seconds: 0 }),
    stage([e.review, "24 22:06:36"], {
      work_seconds: 804,
      wait_seconds: 0,
      waiting_on: on("approval", [SOFIA.display_name]),
      via: ["impact_mapped", "risk_assessed"],
    }),
    stage([e.guess, "24 22:14:11"], {
      work_seconds: 0,
      wait_seconds: 455,
      waiting_on: on("answers", [SOFIA.display_name]),
    }),
    stage([e.explore2, "24 22:14:11.4"], { work_seconds: 0, wait_seconds: 0, seconds: 0.4 }),
    stage([e.review2, null], {
      work_seconds: running ? 1307 : 694,
      wait_seconds: running ? 27_837 : 28_455,
      stopped_seconds: running ? 27_837 : 28_455, // from SIM-0054 to the next start, or now
      stopped_after: "run-54",
      waiting_on: on("retry"),
      via: ["impact_mapped", "risk_assessed"],
    }),
  ];
}

const FAILED_TOTALS = {
  elapsed_seconds: 30_540,
  model_seconds: 1_601,
  waiting_seconds: 28_920,
  other_seconds: 23,
  microusd: 4_460_000,
  closed_at: null,
};

function failedScene(mode: "failed" | "running" | "evaluating"): {
  events: TimelineEvent[];
  steps: TimelineSteps;
} {
  const running = mode !== "failed";
  restartIds(0);
  const e = {
    received: status(["24 21:51:00", "received"], agent("LOGIQ")),
    understanding: status(["24 21:51:00", "understanding"]),
    answers: status(["24 21:51:40", "awaiting_answers"]),
    exploring: status(["24 21:53:05", "exploring"]),
    review: status(["24 21:53:12", "in_business_review"]),
    guess: status(["24 22:06:36", "awaiting_answers"], agent("PROTOLAB"), "guess_check"),
    explore2: status(["24 22:14:11", "exploring"]),
    review2: status(["24 22:14:11", "in_business_review"]),
  };
  e.received.actor = sofia;
  const events = inOrder(
    [
      e.received,
      e.understanding,
      ev(["finding", "24 21:51:40"], agent("PACTIQ"), {
        reason: "Risk is 1 · Very Low, provisional.",
      }),
      e.answers,
      ...["24 21:52:30", "24 21:52:41", "24 21:52:55", "24 21:53:04"].map((w) =>
        ev(["message", w], sofia),
      ),
      e.exploring,
      e.review,
      e.guess,
      ...["24 22:13:30", "24 22:13:41", "24 22:13:52", "24 22:14:10"].map((w) =>
        ev(["message", w], sofia),
      ),
      e.explore2,
      ev(["finding", "24 22:14:11"], agent("LOGIQ"), {
        reason: "No code system is connected, so the impact isn't mapped",
      }),
      e.review2,
    ],
    0,
  );
  const stages = failedStages(e, running);
  const now = mode === "evaluating" ? evaluating55 : running55;
  const steps = mode === "failed" ? [sim54, sim53, read] : [now, sim54, sim53, read];
  return {
    events,
    steps: {
      note: "Estimated at list prices",
      steps,
      stages,
      totals: FAILED_TOTALS,
    },
  };
}

const EMPTY: TimelineSteps = {
  note: "Estimated at list prices",
  steps: [],
  stages: [],
  totals: {
    elapsed_seconds: 0,
    model_seconds: 0,
    waiting_seconds: 0,
    other_seconds: 0,
    microusd: 0,
    closed_at: null,
  },
};

/** A scene's events and steps, as served to an admin. */
export function scene(name: Scene): { events: TimelineEvent[]; steps: TimelineSteps } {
  if (name === "empty") return { events: [], steps: EMPTY };
  if (name === "closed") {
    // Approved for development: the clock stopped where that closing stage began, and the stage
    // stays open (the backend's `stages.DONE`).
    const waits = waitsScene();
    const last = waits.steps.stages.at(-1);
    const closed_at = last?.started_at ?? null;
    const stages = waits.steps.stages.map((s) =>
      s === last ? { ...s, status: "approved_for_dev", waiting_on: null, wait_seconds: 0 } : s,
    );
    const totals = { ...waits.steps.totals, closed_at };
    return { ...waits, steps: { ...waits.steps, stages, totals } };
  }
  return name === "waits" ? waitsScene() : failedScene(name);
}
