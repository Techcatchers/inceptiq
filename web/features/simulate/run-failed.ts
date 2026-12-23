// Why PROTOLAB's run didn't finish, in words: the API sends a kind, never a message.
import { andList } from "@/features/requests/question-words";
import type { CrSimulation } from "./schemas";

const REASONS: Record<string, string> = {
  schema_invalid: "PROTOLAB's record definition didn't pass its checks, so nothing ran.",
  frame_invalid: "PROTOLAB's record definition didn't pass its checks, so nothing ran.",
  runs_failed: "None of PROTOLAB's runs finished.",
  no_scenarios: "No scenario held up when it ran, so there's nothing to compare.",
  model_auth:
    "INCEPTIQ's sign-in to its AI models has expired or was refused, so no model could answer. Whoever runs INCEPTIQ needs to renew it, then run it again.",
  provider_error: "A model didn't answer.",
  execution: "The sandbox couldn't run the code.",
  timeout: "It took too long and was stopped.",
};

/** The reason in words: a known kind, else the kind itself. */
export const reasonOf = (sim: Pick<CrSimulation, "error_kind" | "state">) => {
  const kind = sim.error_kind ?? sim.state;
  const known = REASONS[kind] ?? (kind.startsWith("frame:") ? REASONS.provider_error : undefined);
  return known ?? `It stopped with “${kind.replaceAll("_", " ")}”.`;
};

// -- a simulation that didn't hold: why, and each run in words ------------------

/** Text, with a technical word (a class or an object) in mono after it. */
interface MetaPart {
  text: string;
  code?: string;
}

export interface RunRow {
  status: "Ran" | "Didn't finish" | "Refused before it ran";
  sentence: string;
  meta: MetaPart[];
}

const COUNT_WORDS: Record<number, string> = { 2: "both", 3: "all three" };

const CLASS_WORDS: Record<string, string> = {
  KeyError: "it looked up a field the record doesn't have",
  TypeError: "it used a value of the wrong kind",
  ZeroDivisionError: "it divided by zero",
};

const HALF = { as_is: "Today's code", to_be: "The changed code" } as const;

type Run = CrSimulation["runs"][number];
type Failure = NonNullable<Run["failure"]>;

const ownScenarios = (sim: CrSimulation) =>
  sim.scenarios.filter((s) => s.by !== "inherited").length;

/** "on every record it was given", "on 3 of 8 records", or nothing when it isn't counted. */
function onRecords(f: Failure): string {
  if (f.records == null || f.of == null) return "";
  return f.records === f.of
    ? " on every record it was given"
    : ` on ${String(f.records)} of ${String(f.of)} records`;
}

function executionRow(f: Failure): RunRow {
  const who = f.half ? HALF[f.half] : "Its code";
  const cls = f.error_class ? (CLASS_WORDS[f.error_class] ?? `it raised ${f.error_class}`) : null;
  const sentence =
    f.check === "trace"
      ? `${f.words}.`
      : `${who} stopped with an error${onRecords(f)}${cls ? `: ${cls}` : ""}.`;
  const meta: MetaPart[] = [{ text: who }];
  if (f.records != null && f.of != null)
    meta.push({ text: `${String(f.records)} of ${String(f.of)} records` });
  if (f.error_class) meta.push({ text: "", code: f.error_class });
  return { status: "Didn't finish", sentence, meta };
}

function failedRow(f: Failure): RunRow {
  if (f.kind === "execution") return executionRow(f);
  if (f.check === "as_is_reads_proposed")
    return {
      status: "Refused before it ran",
      sentence: "Today's code read an object the change proposes, which doesn't exist today.",
      meta: [{ text: "Today's code" }, { text: "reads proposed", code: f.object ?? undefined }],
    };
  if (f.kind === "provider_error")
    return {
      status: "Didn't finish",
      sentence: "The model didn't answer, after its retry.",
      meta: [],
    };
  return { status: "Didn't finish", sentence: `${f.words}.`, meta: [] };
}

/** One run's row on the didn't-hold card: what happened, in words, and its meta line. */
export function runRow(sim: CrSimulation, index: number): RunRow {
  const run = sim.runs[index];
  if (!run) return { status: "Didn't finish", sentence: "", meta: [] };
  if (!run.ok)
    return run.failure
      ? failedRow(run.failure)
      : { status: "Didn't finish", sentence: "It failed a check, after its retry.", meta: [] };
  const n = ownScenarios(sim);
  const ran = `It ran on all ${String(n)} scenarios`;
  const first = sim.runs.findIndex((r) => r.ok);
  const other = sim.runs.findIndex((r, i) => r.ok && i !== index);
  if (sim.runs.length === 2 && other !== -1)
    return {
      status: "Ran",
      sentence: `${ran}, and Run ${String(other + 1)} read them differently. Nobody chose between them.`,
      meta: [],
    };
  if (sim.held?.reason !== "no_agreement")
    return {
      status: "Ran",
      sentence: `${ran}. With no second run to compare it with, its figures aren't shown.`,
      meta: [],
    };
  if (first === index)
    return { status: "Ran", sentence: `${ran}, and no other run agreed with it on any.`, meta: [] };
  return {
    status: "Ran",
    sentence: `${ran}, and gave another result from Run ${String(first + 1)} on each.`,
    meta: [],
  };
}

const NOTHING = "No result is shown, and nothing goes into the contract.";

/** Two-run rows (k = 2): nothing to show, by how many runs passed. */
function twoRunWords(sim: CrSimulation, ok: number): string {
  const systems = andList(sim.systems.map((s) => s.label));
  if (ok === 2)
    return `Both of PROTOLAB's runs passed for ${systems}, but they disagreed, and nobody chose between them, so there's nothing to show. ${NOTHING}`;
  if (ok === 1)
    return `Only one of PROTOLAB's two runs passed its checks for ${systems}, and its result was left out, so there's nothing to show. ${NOTHING}`;
  return `Neither of PROTOLAB's two runs passed its checks for ${systems}, so there's nothing to show. ${NOTHING}`;
}

/** Why it didn't hold, in one line, by the API's reason and how many runs passed. */
export function heldWords(sim: CrSimulation): string {
  const k = sim.runs.length;
  const ok = sim.runs.filter((r) => r.ok).length;
  if (k === 2) return twoRunWords(sim, ok);
  if (sim.held?.reason === "no_agreement") {
    const finished = ok === k ? `All ${String(k)}` : `${String(ok)} of ${String(k)}`;
    return `${finished} runs finished, but they agree on none of the ${String(ownScenarios(sim))} scenarios, so no reading can be trusted. ${NOTHING}`;
  }
  if (ok === 0)
    return `None of PROTOLAB's ${String(k)} runs passed every check, so there's nothing to show. ${NOTHING}`;
  return `Only ${String(ok)} of PROTOLAB's ${String(k)} runs finished, so its figures can't be checked against another run. ${NOTHING}`;
}

/** The decisions in force: the params a decision sets, counted once each. */
const decisionsInForce = (sim: CrSimulation) =>
  new Set(
    sim.params.flatMap((p) => (typeof p.source.decision === "string" ? [p.source.decision] : [])),
  ).size;

/** What Run again does, for whoever may run it; who may, for anyone else. */
export function nextWords(sim: CrSimulation, owner: string): string {
  const n = decisionsInForce(sim);
  const stay = n === 1 ? "decision stays as it is" : "decisions stay as they are";
  if (sim.can_rerun) {
    const runs = COUNT_WORDS[sim.runs.length] ?? "all its";
    const kept =
      n === 0
        ? ""
        : ` The ${String(n)} ${n === 1 ? "decision you've answered stays as it is" : "decisions you've answered stay as they are"}.`;
    return `Run again writes ${runs} runs afresh.${kept}`;
  }
  const kept = n === 0 ? "" : ` The ${String(n)} answered ${stay}.`;
  return `${owner}, who raised this request, or an admin can run it again.${kept}`;
}

/** What the checks said, for an admin: each failed run's checks, then the frame's refusals. */
export function checkLines(sim: CrSimulation): string[] {
  const runs = sim.runs.flatMap((r, i) => {
    if (r.ok) return [];
    const label = `Run ${String(i + 1)}`;
    const checks = (r.systems ?? []).flatMap((s) =>
      s.checks.filter((c) => !c.ok && c.detail).map((c) => `${label} · ${s.system}: ${c.detail}`),
    );
    return checks.length ? checks : r.failure ? [`${label} · ${r.failure.words}`] : [];
  });
  return [...runs, ...(sim.refusals ?? []).map((line) => `PROTOLAB's frame · ${line}`)];
}
