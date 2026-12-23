// A step's words and whether its calls can be drawn. A step or a model that
// wasn't timed is never drawn, whatever ends its calls carry: SIM-0047's are the job's end.
import { describe, expect, it } from "vitest";
import { scene } from "@/test/timeline-scenes";
import { must } from "@/test/timeline-build";
import {
  callName,
  drawable,
  kindWords,
  retriedWords,
  stepNote,
  stopWords,
  type Call,
} from "./steps";

const failedSim = () => must(scene("failed").steps.steps[0]);
const step = (id: string) => {
  const found = scene("waits").steps.steps.find((s) => s.id === id);
  if (!found) throw new Error(id);
  return found;
};

describe("a Timeline step", () => {
  it("never draws calls from an untimed step, model or call", () => {
    const untimed = step("run-47");
    // Its calls carry ends, but they're the job's: still not drawn.
    expect(must(untimed.models).every((m) => m.calls_detail.every((c) => c.ended_at))).toBe(true);
    expect(drawable(untimed)).toBe(false);
    const timed = must(scene("failed").steps.steps[1]); // SIM-0053, on PROTOLAB 0.7.0
    expect(drawable(timed)).toBe(true);
    const [first, ...rest] = must(timed.models);
    expect(drawable({ ...timed, models: [{ ...must(first), seconds: null }, ...rest] })).toBe(
      false,
    );
    // One call whose end is the job's is enough.
    const [call, ...calls] = must(first).calls_detail;
    const oneUntimed = [{ ...must(call), timed: false }, ...calls];
    expect(
      drawable({ ...timed, models: [{ ...must(first), calls_detail: oneUntimed }, ...rest] }),
    ).toBe(false);
  });

  it("says why a step stopped, what failed, and what the reader can do", () => {
    const sim = failedSim();
    expect(stopWords(sim, { admin: true, owner: "Sofia Lindqvist", stoppedBy: null })).toBe(
      "Stopped: the model service refused INCEPTIQ's sign-in, so its last 3 calls failed. Check the model credentials, then Try again.",
    );
    expect(stopWords(sim, { admin: false, owner: "Sofia Lindqvist", stoppedBy: null })).toBe(
      "Stopped: the model service refused INCEPTIQ's sign-in, so its last 3 calls failed. Sofia Lindqvist, who raised it, can try again from the stage bar.",
    );
    const timeout = { ...sim, error_kind: "Timeout", models: must(sim.models).slice(1, 2) };
    expect(stopWords(timeout, { admin: true, owner: null, stoppedBy: null })).toBe(
      "Stopped: the model didn't answer in time, so its last call failed. Try again from the stage bar.",
    );
    const cancelled = { ...sim, error_kind: "cancelled" };
    expect(stopWords(cancelled, { admin: false, owner: null, stoppedBy: "Lena Brandt" })).toBe(
      "Stopped by Lena Brandt.",
    );
  });

  it("says quietly when a step went on after a refusal, found no logic, or is running with its calls to come", () => {
    expect(stepNote(must(scene("failed").steps.steps[1]))).toBe("1 reply refused, the run went on");
    expect(stepNote({ ...step("run-50"), refused: 2 })).toBe("2 replies refused, the run went on");
    expect(stepNote({ ...step("run-50"), outcome: "no_logic" })).toBe("Found no logic to run");
    expect(stepNote(must(scene("running").steps.steps[0]))).toBe(
      "Running · any calls are recorded when it finishes",
    );
    expect(stepNote(failedSim())).toBeNull(); // its failure line says it
    // Both runs' calls are in and the evaluator scores (ADR 0012 §12.15): they open; its own don't.
    const scoring = must(scene("evaluating").steps.steps[0]);
    expect(stepNote(scoring)).toBe(
      "Evaluating which run to pick · the evaluator's calls are recorded when it finishes",
    );
    expect(drawable(scoring)).toBe(true);
    expect(stepNote(step("run-50"))).toBeNull();
  });

  it("names each call by its run and purpose, and its retries in words", () => {
    const c = (over: Partial<Call>): Call => ({
      id: "c",
      started_at: "",
      ended_at: null,
      outcome: "ok",
      error_kind: null,
      purpose: null,
      run: null,
      timed: true,
      tries: 1,
      refusals: 0,
      ...over,
    });
    expect(callName(c({ purpose: "frame", run: 1 }), 1)).toBe("Run 1 · frame");
    expect(callName(c({ purpose: "evaluate" }), 6)).toBe("Evaluation");
    expect(callName(c({ purpose: "explore" }), 2)).toBe("Read the code");
    expect(callName(c({ purpose: "new_thing", run: 2 }), 2)).toBe("Run 2 · new thing");
    expect(callName(c({}), 3)).toBe("Call 3");
    expect(retriedWords(c({}))).toBeNull();
    expect(retriedWords(c({ tries: 2 }))).toBe("retried once");
    expect(retriedWords(c({ tries: 3, error_kind: "Timeout" }))).toBe(
      "retried twice after the model didn't answer in time",
    );
    expect(retriedWords(c({ tries: 5 }))).toBe("retried 4 times");
  });

  it("puts every error kind in plain words, an unknown one with its underscores spaced", () => {
    expect(kindWords("RateLimitError")).toBe("the model service was busy");
    expect(kindWords("APIConnectionError")).toBe("INCEPTIQ couldn't reach the model service");
    expect(kindWords("runs_failed")).toBe("neither run finished");
    expect(kindWords("sandbox_down")).toBe("sandbox down");
  });
});
