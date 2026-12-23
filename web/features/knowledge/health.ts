// A source's health in words (ADR 0017 §3; DESIGN.md, Knowledge base): each resource's status from
// its stored read (never "Up to date": there's no live probe), the source's over them, its Index
// checks summed, and Purge's question. Every count is the API's.
import { formatCount } from "@/lib/numbers";
import type { StatusTone } from "@/ui/status-label";
import { plural } from "./helpers";
import type { KbResource, KbSource, KbStale } from "./schemas";

export interface Status {
  tone: StatusTone;
  label: string;
  /** A read with nothing wrong: CircleCheck in ink-muted, never a status colour. */
  quiet?: boolean;
}

/** Refusals: the source said no (ADR 0006 §4, ADR 0011): reading again won't help by itself. */
const REFUSALS = new Set([
  "model_not_open",
  "needs_workspace_admin",
  "no_modules_readable",
  "model_archived",
  "site_gone",
  "out_of_scope",
  "needs_reconnect",
]);

/** A resource with something to fix: failed, access removed, or a stored reason on a good read. */
export const hasProblem = (r: KbResource) =>
  r.missing || r.status === "failed" || (r.reason !== null && r.status !== "running");

export function resourceStatus(r: KbResource): Status {
  if (r.missing) return { tone: "blocked", label: "Access removed" };
  if (r.status === "running") return { tone: "running", label: "Reading…" };
  if (r.status === "queued") return { tone: "waiting", label: "Queued" };
  if (r.status === "failed")
    return r.reason && REFUSALS.has(r.reason)
      ? { tone: "blocked", label: "Refused" }
      : { tone: "bad", label: "Failed" };
  if (r.status === null && r.synced_at === null) return { tone: "waiting", label: "Not read yet" };
  if (r.reason) return { tone: "warn", label: "Needs reading again" };
  return { tone: "ok", label: "Read", quiet: true };
}

/** A source's health, over its resources: Healthy, "1 needs attention", or Not read yet. */
export function sourceStatus(source: KbSource): Status {
  const { connection: c, resources } = source;
  if (c.health === "needs_reconnect") return { tone: "warn", label: "Needs a reconnect" };
  if (resources.some((r) => r.status === "running" || r.status === "queued"))
    return { tone: "running", label: "Reading…" };
  const problems = resources.filter(hasProblem).length;
  if (problems > 0) return { tone: "warn", label: `${formatCount(problems)} needs attention` };
  if (resources.length > 0 && resources.every((r) => r.synced_at === null))
    return { tone: "waiting", label: "Not read yet" };
  return { tone: "ok", label: "Healthy" };
}

/** Polling: while any resource is queued or reading. */
export const busy = (sources: KbSource[] | undefined) =>
  (sources ?? []).some((s) =>
    s.resources.some((r) => r.status === "running" || r.status === "queued"),
  );

/** A resource list's problems first, then by name. */
export const problemsFirst = (resources: KbResource[]) =>
  [...resources].sort(
    (a, b) => Number(hasProblem(b)) - Number(hasProblem(a)) || a.name.localeCompare(b.name),
  );

/** The newest read across a source's resources, or null before the first. */
export const lastRead = (resources: KbResource[]) =>
  resources
    .map((r) => r.synced_at)
    .filter((t): t is string => t !== null)
    .sort()
    .pop() ?? null;

/** The words for a source's planning reference counts (ADR 0006 §4), in the stored order. */
const REF_WORDS: Record<string, string> = {
  matched: "resolved",
  tokenizer_only: "found only by our parser",
  api_only: "reported only by the system",
  unresolved: "unresolved",
};

export interface SourceChecks {
  nameOnly: number | null;
  crossLanguage: number | null;
  refs: string | null;
  embeddings: { embeddable: number; embedded: number } | null;
  indexers: string[];
}

/** The source's Index checks, summed across its resources (ADR 0017 §3): null where none applies. */
export function sourceChecks(resources: KbResource[]): SourceChecks {
  const add = (a: number | null, b: number | null) => (b === null ? a : (a ?? 0) + b);
  let nameOnly: number | null = null;
  let crossLanguage: number | null = null;
  const refs: Record<string, number> = {};
  let embeddable = 0;
  let embedded = 0;
  let embeds = false;
  for (const r of resources) {
    nameOnly = add(nameOnly, r.checks.name_only);
    crossLanguage = add(crossLanguage, r.checks.cross_language);
    for (const [k, n] of Object.entries(r.checks.refs ?? {})) refs[k] = (refs[k] ?? 0) + n;
    if (r.embeddings) {
      embeds = true;
      embeddable += r.embeddings.embeddable;
      embedded += r.embeddings.embedded;
    }
  }
  const embeddings = embeds ? { embeddable, embedded } : null;
  const words = Object.keys(REF_WORDS)
    .filter((k) => refs[k] !== undefined)
    .map((k) => `${formatCount(refs[k])} ${REF_WORDS[k] ?? k}`);
  const indexers = [
    ...new Set(resources.map((r) => r.checks.indexer).filter((i): i is string => i !== null)),
  ];
  return { nameOnly, crossLanguage, refs: words.join(" · ") || null, embeddings, indexers };
}

/** "Purge Q3 Forecast's 412 entries?", or for objects out of scope, "Purge 2 repos left out of the
 * scope: 3,104 entries?". */
export function purgeQuestion(stale: KbStale[], noun: { one: string; many: string }): string {
  const entries = stale.reduce((n, s) => n + s.nodes, 0);
  const only = stale.length === 1 ? stale[0] : undefined;
  if (only && only.why === "unreadable")
    return `Purge ${only.object}'s ${plural(entries, "entry", "entries")}?`;
  const what = stale.length === 1 ? noun.one : noun.many;
  const why = stale.every((s) => s.why === "out_of_scope") ? " left out of the scope" : "";
  return `Purge ${formatCount(stale.length)} ${what}${why}: ${plural(entries, "entry", "entries")}?`;
}
