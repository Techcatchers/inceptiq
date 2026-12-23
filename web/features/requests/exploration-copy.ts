// The exploration card's words, by view: the title, the header's status label,
// the body, each repo's row and LOGIQ's row. Every state is an icon plus words, never colour alone.
import type { StatusTone } from "@/ui/status-label";
import {
  andList,
  codeTerms,
  count,
  noWordsMatched,
  readCount,
  repoName,
  showsCode,
  showsPlanning,
  stageOf,
  type Stage,
} from "./impact";
import type { Impact, ImpactSystem } from "./impact-schemas";

interface Copy {
  title: string;
  label: { tone: StatusTone; text: string; at: boolean };
  body: string;
  /** LOGIQ's row: its state, and what it did. */
  logiq: { tone: StatusTone; status: string; detail: string };
}

/** Why LOGIQ's reading failed or was refused (ADR 0008 §4): the API sends a code, the words are ours. */
const REASON: Record<NonNullable<Impact["reading_reason"]>, string> = {
  provider_error: "the model provider returned an error",
  timeout: "the model call timed out",
  cancelled: "the run was cancelled",
  reply_invalid: "its reply didn't hold up against the functions it was given, twice",
  model_auth: "INCEPTIQ's sign-in to its AI models has expired or was refused",
};

const words = (kind: string | null) =>
  kind === "model_auth" ? `: ${REASON.model_auth}` : kind ? ` (${kind.replaceAll("_", " ")})` : "";

const short = (sha: string) => sha.slice(0, 7);

/** "erpnext has new commits since it was explored at a91f0c2." from `stale_repos`; or, for a reading
 * stored before the API said which repo moved, "A repo has moved on since this was explored." */
function staleLine(impact: Impact): string {
  const models = impact.planning.filter((m) => m.state !== "done").map((m) => m.label);
  if (impact.stale_repos.length === 0 && models.length > 0)
    return `${andList(models)} ${models.length === 1 ? "has" : "have"} changed since ${models.length === 1 ? "it was" : "they were"} explored.`;
  const [one, ...more] = impact.stale_repos;
  if (!one) return "A repo has moved on since this was explored.";
  if (more.length === 0)
    return `${repoName(one.object)} has new commits since it was explored at ${short(one.read_commit)}.`;
  const names = impact.stale_repos.map((r) => repoName(r.object));
  return `${names.slice(0, -1).join(", ")} and ${names.at(-1) ?? ""} have new commits since they were explored.`;
}

/** What every finished exploration says it does (ADR 0016). */
const HOW =
  "LOGIQ turns your words into the code's own words, the index ranks the code, and LOGIQ reads what ranks highest. Only paths and line numbers show here: INCEPTIQ never shows or stores the source.";

/** With a planning model chosen (ADR 0016 §7): the line items beside the functions. */
const PLAN_HOW =
  "LOGIQ turns your words into each system's own words, the index ranks the functions and line items, and LOGIQ reads what ranks highest. Only paths, line numbers and a formula's start show here: INCEPTIQ never shows the source or a model's cells.";

/** What was explored, in words: the code, the models, or both. */
export function explored(impact: Impact): { noun: string; things: string; title: string } {
  if (!showsPlanning(impact))
    return { noun: "the code", things: "functions", title: "Code explored" };
  if (!showsCode(impact))
    return { noun: "the models", things: "line items", title: "Models explored" };
  return {
    noun: "the code and the models",
    things: "functions and line items",
    title: "Code and models explored",
  };
}

/** The Linker's words for how it works; a snapshot from before the Linker keeps its own. */
/** Planning only: the models' words alone. */
const MODELS_HOW =
  "LOGIQ turns your words into each model's own words, the index ranks the line items, and LOGIQ reads what ranks highest. Only a formula's start shows here: INCEPTIQ never shows a model's cells.";

const how = (impact: Impact) =>
  !showsPlanning(impact) ? HOW : showsCode(impact) ? PLAN_HOW : MODELS_HOW;
const howOr = (impact: Impact, before: string) => (impact.link ? how(impact) : before);

const readingDetail = (impact: Impact) =>
  impact.areas.length > 0
    ? `Reading the ${explored(impact).things} in each area`
    : `Reading the chosen functions in ${count(impact.files.filter((f) => f.symbols.length > 0).length, "file")}`;

/** "Read 9 functions in 5 files", with the models' line items LOGIQ read beside them. */
function readWords(impact: Impact): string {
  const noted = impact.planning.filter((m) => m.items.some((i) => i.note));
  if (noted.length === 0) return readCount(impact);
  const items = noted.flatMap((m) => m.items.filter((i) => i.note)).length;
  const plan = `${count(items, "line item")} in ${count(noted.length, "model")}`;
  return impact.systems.length === 0 ? plan : `${readCount(impact)} and ${plan}`;
}

const LABEL: Record<Stage, Copy["label"]> = {
  not_started: { tone: "idle", text: "Not started", at: false },
  no_code: { tone: "idle", text: "Not mapped", at: false },
  syncing: { tone: "running", text: "Running", at: false },
  linking: { tone: "running", text: "Running", at: false },
  reading: { tone: "running", text: "Running", at: false },
  done: { tone: "ok", text: "Done", at: true },
  partial: { tone: "warn", text: "Partial", at: true },
  stale: { tone: "warn", text: "Stale", at: false },
  failed: { tone: "bad", text: "Failed", at: true },
  refused: { tone: "warn", text: "Finding", at: true },
};

export function explorationCopy(
  impact: Impact,
  ctx: { crId: string; errorKind: string | null; missing: string[] },
): Copy {
  const view = stageOf(impact);
  const read = readWords(impact);
  const missing = ctx.missing.join(", ");
  const explorer = impact.reading === "failed";
  const reason = impact.reading_reason && REASON[impact.reading_reason];
  const stopped = reason ? `: ${reason}` : words(ctx.errorKind);
  const by: Record<Stage, Omit<Copy, "label">> = {
    not_started: { title: "Not explored yet", body: "", logiq: idle("Not run") },
    no_code: { title: "No code system is connected", body: "", logiq: idle("Not run") },
    syncing: {
      title: `Exploring ${explored(impact).noun}`,
      body: `INCEPTIQ syncs each connected repo, then finds where ${ctx.crId} lands. A first index takes about a minute. This page updates by itself.`,
      logiq: idle("Waiting: reads once the syncs finish", "Waiting"),
    },
    linking: {
      title: `Exploring ${explored(impact).noun}`,
      body: how(impact),
      logiq: idle("Waiting: reads once the words are linked", "Waiting"),
    },
    reading: {
      title: `LOGIQ is reading ${explored(impact).noun}`,
      body: howOr(
        impact,
        "The map below is from the index. LOGIQ now reads the top functions against the request and its decisions.",
      ),
      logiq: {
        tone: "running",
        status: "Reading",
        detail: readingDetail(impact),
      },
    },
    done: {
      title: explored(impact).title,
      body: howOr(
        impact,
        "Found in the index by code, then read by LOGIQ. Only paths and line numbers show here: INCEPTIQ never shows or stores the source.",
      ),
      logiq: { tone: "ok", status: "Done", detail: `Read ${read}` },
    },
    partial: {
      title: `Explored without ${missing}`,
      body: `${missing} couldn't be read, so anything it does for ${ctx.crId} is missing. The rest is mapped and read.`,
      logiq: { tone: "ok", status: "Done", detail: `Read ${read}` },
    },
    stale: {
      title: "Explored, now stale",
      body:
        impact.stale_repos.length === 0 && impact.planning.some((m) => m.state !== "done")
          ? `${staleLine(impact)} The line items show as the model holds them now; LOGIQ's notes are from the version it explored. Explore again reads it as it is.`
          : `${staleLine(impact)} Owners and tests below are current; the functions and LOGIQ's notes are from the explored commit.`,
      logiq: { tone: "ok", status: "Done", detail: `Read ${read}` },
    },
    failed: {
      title: explorer ? "LOGIQ didn't finish reading" : "The exploration didn't finish",
      body: explorer
        ? `The run stopped${stopped}. The code map is kept, without LOGIQ's notes, and nothing was sent to anyone. Retry syncs and maps the code again, then LOGIQ reads it.`
        : `The run stopped${stopped}. Nothing was sent to anyone. Explore again runs it again.`,
      logiq: explorer
        ? { tone: "bad", status: "Failed", detail: `Didn't finish${stopped}` }
        : idle("Not run: the exploration stopped first"),
    },
    refused: {
      title: "LOGIQ couldn't read the code",
      body: `${capital(reason ?? REASON.reply_invalid)}, so none of it was kept. The request goes on with the code map. LOGIQ reads again when the code changes or the request reopens.`,
      logiq: {
        tone: "warn",
        status: "Finding",
        detail:
          !impact.reading_reason || impact.reading_reason === "reply_invalid"
            ? "Reply refused twice: recorded as a finding"
            : `Refused: ${reason ?? ""}`,
      },
    },
  };
  return { ...by[view], label: LABEL[view] };
}

const capital = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);

function idle(detail: string, status = "Not run"): Copy["logiq"] {
  return { tone: "idle", status, detail };
}

const SYSTEM: Record<
  ImpactSystem["state"],
  (s: ImpactSystem) => { tone: StatusTone; status: string; detail: string }
> = {
  queued: () => ({ tone: "waiting", status: "Queued", detail: "Queued" }),
  running: () => ({ tone: "running", status: "Syncing", detail: "Syncing" }),
  done: (s) => ({
    tone: "ok",
    status: "Explored",
    detail: s.commit ? `Explored at ${s.commit.slice(0, 7)}` : "Explored",
  }),
  failed: (s) => ({
    tone: "bad",
    status: "Sync failed",
    detail: `Sync failed${s.error ? `: ${s.error}` : ""}. Not explored.`,
  }),
  blocked_on_access: (s) => ({
    tone: "blocked",
    status: "No access",
    detail: `No access${s.error ? `: ${s.error}` : ""}. Not explored.`,
  }),
};

/** A repo's row: its state as an icon plus words; a repo that moved on says from where to where. */
export function systemRow(s: ImpactSystem, impact: Impact) {
  const moved = impact.stale_repos.find((r) => r.object === s.object);
  const row = SYSTEM[s.state](s);
  return {
    id: s.connection_id + s.object,
    ...row,
    ...(moved && {
      tone: "warn" as const,
      status: "Stale",
      detail: `Stale: explored at ${short(moved.read_commit)}; now at ${short(moved.latest_commit)}`,
    }),
  };
}

/** LOGIQ's row has a time once it has finished, failed or been refused. */
export const logiqAt = (impact: Impact, logiq: Copy["logiq"]) =>
  ["Done", "Failed", "Finding"].includes(logiq.status) ? impact.at : null;

/** The Linker's row (ADR 0016), between the repos and LOGIQ's read: what it linked and with which of
 * the code's words (`terms`, shown in ink after `lead`). Null on a snapshot from before the Linker. */
export function linkRow(
  impact: Impact,
): { tone: StatusTone; status: string; lead: string; terms: string[] } | null {
  const stage = stageOf(impact);
  const link = impact.link;
  const done = { tone: "ok" as const, status: "Done", terms: [] };
  if (!link) {
    if (stage === "syncing")
      return {
        tone: "idle",
        status: "Waiting",
        lead: "Waiting: links once the syncs finish",
        terms: [],
      };
    if (stage === "linking")
      return {
        tone: "running",
        status: "Running",
        lead: `Linking your words to ${explored(impact).noun}`,
        terms: [],
      };
    return null;
  }
  const areas = count(impact.areas.length, "area");
  if (link.state === "text_only")
    return {
      tone: "warn",
      status: "Finding",
      lead: "Couldn't link your words to the code, so it searched with them as written",
      terms: [],
    };
  if (link.state === "not_linked") {
    if (impact.areas.length === 0) return { ...done, lead: "No area of the code matched" };
    const it = impact.areas.length === 1 ? "it" : "them";
    const labels = andList(impact.areas.map((a) => a.label));
    return { ...done, lead: `Linked ${areas}: ${labels}. LOGIQ read ${it} as no change` };
  }
  const terms = codeTerms(impact);
  if (showsPlanning(impact)) {
    const all = [...new Set([...terms, ...link.models.flatMap((m) => m.terms)])];
    return {
      ...done,
      terms: all,
      lead: `Linked ${areas}, searching with your words and ${String(all.length)} of ${showsCode(impact) ? "the systems'" : "the models'"} own: `,
    };
  }
  return {
    ...done,
    terms,
    lead: noWordsMatched(impact)
      ? `Linked ${areas}. None of your words is in the code, so it searched with the code's own: `
      : `Linked ${areas}, searching with your words and ${String(terms.length)} of the code's: `,
  };
}
