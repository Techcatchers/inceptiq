// The Contract page's pure logic: the URL, the words for signers, the run agreement and the
// systems-touched summary. Counts are counted from the API's rows; no figure is computed here.
import { andList } from "@/features/requests/question-words";
import { formatClock, formatExact, formatRelative } from "@/lib/dates";
import { formatOutput, type Figure } from "@/lib/numbers";
import type { Agreement } from "@/ui/agreement-mark";
import type { Provenance } from "@/ui/provenance-badge";
import type { Signer } from "@/ui/signature-line";
import type { TabItem } from "@/ui/tabs";
import type { SchemaRow } from "@/ui/schema-table";
import type {
  Contract,
  ContractSystem,
  CrSimulation,
  Draft,
  ProposedObject,
  Version,
} from "./schemas";

const TABS = [
  { id: "overview", label: "Overview" },
  { id: "decisions", label: "Decisions" },
  { id: "scenarios", label: "Scenarios" },
  { id: "conformance", label: "Conformance" },
  { id: "drafts", label: "Drafts" },
  { id: "history", label: "History" },
] as const;
export type ContractTab = (typeof TABS)[number]["id"];

/** The data tabs (the flow, the systems touched, a wide table, a diff) widen the page to the 80rem
 * shell; the reading tabs keep the 52rem measure. Both are centred, the header with them. */
const DATA_TABS = new Set<ContractTab>(["overview", "scenarios", "conformance", "drafts"]);
export const isDataTab = (tab: ContractTab) => DATA_TABS.has(tab);

export function tabFrom(value: string | null): ContractTab {
  return TABS.find((t) => t.id === value)?.id ?? "overview";
}

/** `/requests/contract/?cr=CR-1061&tab=conformance&cell=S5.ana`: runtime IDs in the query string. */
export function contractHref(
  id: string,
  tab: ContractTab = "overview",
  extra: Record<string, string> = {},
) {
  const params = new URLSearchParams({ cr: id, tab, ...extra });
  return `/requests/contract/?${params.toString()}`;
}

/** The query string with `patch` applied: a null value removes its key. */
export function withParams(params: URLSearchParams, patch: Record<string, string | null>): string {
  const merged = new URLSearchParams(params);
  for (const [key, value] of Object.entries(patch)) {
    if (value === null) merged.delete(key);
    else merged.set(key, value);
  }
  return merged.toString();
}

interface Named {
  id: string;
  display_name?: string | null;
  login: string;
}

const nameOf = (p: Named) => p.display_name ?? p.login;

/** A name for a person's ID, from the people list. */
export function personName(people: readonly Named[], id: string | null): string | null {
  const person = id ? people.find((p) => p.id === id) : undefined;
  return person ? nameOf(person) : null;
}

/** The signature line (ADR 0014 §4): each signer department signed (by whom, when) or waiting, then
 * each person the requester mentioned, who signs personally, or who left the project. */
export function signersOf(contract: Contract, people: readonly Named[]): Signer[] {
  return contract.signers.flatMap((s): Signer[] => {
    const d = s.department;
    const p = s.person;
    const sig = contract.signatures.find((x) =>
      d ? x.departments.includes(d.id) : x.as_person && x.person_id === p?.id,
    );
    const signed = sig && {
      state: "signed" as const,
      assigned: d ? sig.via[d.id] === "assignment" : false,
      name: personName(people, sig.person_id) ?? undefined,
      at: formatClock(sig.at),
      iso: sig.at,
    };
    const why = s.reason ?? undefined;
    if (d)
      return [
        { key: d.id, label: d.name, kind: "department", why, ...(signed ?? { state: "waiting" }) },
      ];
    if (!p) return [];
    const state = s.lapsed ? "lapsed" : "waiting";
    return [{ key: p.id, label: p.display_name, kind: "person", why, ...(signed ?? { state }) }];
  });
}

/** What a signature counts for, in words: "for Finance and Compensation", "for Finance and as
 * yourself", or "as yourself". */
export function signsFor(departments: readonly { name: string }[], asPerson: boolean): string {
  const names = departments.map((d) => d.name);
  const dept = names.length ? `for ${andList(names)}` : "";
  if (!asPerson) return dept;
  return dept ? `${dept} and as yourself` : "as yourself";
}

// -- the run agreement (from the pinned simulation) ----------------------------------------------

const RANK: Record<Agreement, number> = { agreed: 0, partial: 1, majority: 2, disagree: 3 };

/** Each scenario's mark: its worst cell across the systems, with the votes and how many ran. */
export function scenarioAgreement(
  sim: CrSimulation,
): Map<string, { agreement: Agreement; votes: number; ran: number }> {
  const out = new Map<string, { agreement: Agreement; votes: number; ran: number }>();
  const k = sim.runs.length;
  for (const cell of sim.cells) {
    const now = out.get(cell.scenario);
    const ran = cell.ran ?? k;
    const agreement: Agreement =
      cell.agreement === "agreed" && ran < k ? "partial" : cell.agreement;
    if (!now || RANK[agreement] > RANK[now.agreement])
      out.set(cell.scenario, { agreement, votes: cell.votes, ran });
  }
  return out;
}

/** The mark's words: "3/3 agree", "2/3 agree", "Runs disagree", "2 of 3 ran · agree". */
export function agreementLabel(
  mark: { agreement: Agreement; votes: number; ran: number },
  k: number,
) {
  if (mark.agreement === "disagree") return "Runs disagree";
  if (mark.agreement === "partial") return `${String(mark.ran)} of ${String(k)} ran · agree`;
  return `${String(mark.votes)}/${String(k)} agree`;
}

/** The scenarios by agreement: all agree, a majority, and the runs split (left out). */
export function tally(sim: CrSimulation) {
  const marks = [...scenarioAgreement(sim).entries()];
  const of = (a: Agreement[]) => marks.filter(([, m]) => a.includes(m.agreement)).map(([id]) => id);
  return {
    agreed: of(["agreed", "partial"]),
    majority: of(["majority"]),
    disagree: of(["disagree"]),
  };
}

/** A two-run contract's line: "SIM-0031 · each system from its picked run · code c91f3a0 · 9 of 11
 * results agree, 1 left out", from the pinned simulation's matrix (one run's cells left out of "of"). */
function twoRunLine(contract: Contract, sim: CrSimulation | undefined, code: string): string {
  const left = contract.excluded.length ? `, ${String(contract.excluded.length)} left out` : "";
  const m = sim?.matrix;
  const agree = m
    ? ` · ${String(m.agree)} of ${String(m.cells - m.single)} results agree${left}`
    : "";
  return `${contract.simulation_id} · each system from its picked run · ${code}${agree}`;
}

/** "SIM-0007 · the runs' majority; run 1 breaks ties · code c91f3a0 · 9 of 11 scenarios agree 3/3, 1
 * left out". Without the pinned simulation, its ID and code hash only. */
export function protolabLine(contract: Contract, sim: CrSimulation | undefined): string {
  const code = `code ${contract.code_hash.slice(0, 7)}`;
  if (contract.picks.length) return twoRunLine(contract, sim, code);
  if (!sim || sim.canonical === null) return `${contract.simulation_id} · ${code}`;
  const k = sim.runs.length;
  const t = tally(sim);
  const total = t.agreed.length + t.majority.length + t.disagree.length;
  const left = contract.excluded.length ? `, ${String(contract.excluded.length)} left out` : "";
  return `${contract.simulation_id} · the runs' majority; run ${String(sim.canonical + 1)} breaks ties · ${code} · ${String(t.agreed.length)} of ${String(total)} scenarios agree ${String(k)}/${String(k)}${left}`;
}

/** A scenario's record source as a badge: generated, a connection or a model (by its system's
 * label when known), or kept (by the name of who kept it). */
export function provenanceOf(
  scenario: { provenance: string; added_by?: string | null },
  systems: readonly { id: string; label: string }[],
): { kind: Provenance; from: string } {
  const [kind = "", id = "", version = ""] = scenario.provenance.split(":");
  // ADR 0015 §4: `contract:CR-1042:v2`, a signed scenario run again.
  if (kind === "contract") return { kind: "contract", from: `${id}'s contract ${version}` };
  const from = systems.find((s) => s.id === id)?.label ?? id;
  if (kind === "connection") return { kind: "connection", from };
  if (kind === "planning") return { kind: "planning", from };
  if (kind === "kept") return { kind: "kept", from: scenario.added_by ?? "" };
  return { kind: "generated", from: "" };
}

/** "6 from IQ Revenue Plan, 3 from uat-db and 2 generated", in the order the API lists sources. */
export function mixLine(sim: CrSimulation): string {
  const counts = new Map<string, number>();
  for (const s of sim.scenarios) {
    const p = provenanceOf(s, sim.systems);
    const words =
      p.kind === "generated" ? "generated" : p.kind === "kept" ? "kept" : `from ${p.from}`;
    counts.set(words, (counts.get(words) ?? 0) + 1);
  }
  const parts = [...counts].map(([words, n]) => `${String(n)} ${words}`);
  return parts.length <= 1
    ? parts.join("")
    : `${parts.slice(0, -1).join(", ")} and ${parts.at(-1) ?? ""}`;
}

/** The scenario's title and kind from the pinned simulation, or its ID alone. */
export function scenarioTitle(id: string, sim: CrSimulation | undefined): string {
  const s = sim?.scenarios.find((x) => x.id === id);
  return s ? `${id} · ${s.title}` : id;
}

type Units =
  | {
      outputs?:
        | readonly {
            name: string;
            unit?: string | null;
            currency?: string | null;
            rounding?: unknown;
          }[]
        | null;
    }
  | undefined;

/** One output from a call's or a scenario's outputs, with its unit from the first source that knows
 * it: the simulation, then the contract's own frozen `outputs` (so a page whose pinned simulation is
 * gone still shows its currency). Money in each record's own currency reads it from `outputs`;
 * `exact` when the shown figure is rounded (lib/numbers' formatOutput). */
export function outputFigure(
  name: string,
  outputs: Readonly<Record<string, boolean | number | string | null>> | null | undefined,
  ...sources: Units[]
): Figure {
  const specs = sources.flatMap((s) => s?.outputs ?? []).filter((o) => o.name === name);
  // The first source that knows it, with a rounding rule from whichever declares one.
  const spec = specs[0] && { ...specs[0], rounding: specs.find((o) => o.rounding)?.rounding };
  return formatOutput(name, outputs, spec);
}

/** One output's exact value, never rounded: what the business signs against (the Evidence card, the
 * conformance proof's expected figure). */
export const outputExact = (
  name: string,
  outputs: Readonly<Record<string, boolean | number | string | null>> | null | undefined,
  ...sources: Units[]
): string => {
  const f = outputFigure(name, outputs, ...sources);
  return f.exact ?? f.text;
};

/** The output names in the simulation's order, then any others the outcomes carry. */
export function outputNames(contract: Contract, sim: CrSimulation | undefined): string[] {
  const seen = contract.outcomes.flatMap((o) => Object.keys(o.outputs));
  const ordered = (sim?.outputs ?? []).map((o) => o.name).filter((n) => seen.includes(n));
  return [...new Set([...ordered, ...seen])];
}

/** "Net total" for net_total_cents: the unit's suffix dropped, the first letter capitalised. */
export const outputLabel = (name: string) => {
  const words = name.replace(/_cents$/, "").replaceAll("_", " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
};

// -- systems touched ------------------------------------------------------------------------------

export const changes = (s: ContractSystem) => s.roles.includes("change_target");

/** "Touches 3 systems · changes all 3 · not touched: HubSpot, Microsoft 365". */
export function touchSummary(contract: Contract): string {
  const n = contract.systems.length;
  const parts = [`Touches ${String(n)} ${n === 1 ? "system" : "systems"}`];
  const m = contract.systems.filter(changes).length;
  parts.push(m === n && n > 1 ? `changes all ${String(n)}` : `changes ${String(m)}`);
  const untouched = contract.untouched.map((u) => u.system);
  if (untouched.length) parts.push(`not touched: ${untouched.join(", ")}`);
  return parts.join(" · ");
}

const TOUCHED: Record<string, [string, string]> = {
  function: ["function changes", "functions change"],
  module: ["module", "modules"],
  table: ["table read", "tables read"],
  column: ["column read", "columns read"],
  line_item: ["line item", "line items"],
};

/** What's touched, from the counts by kind: "1 function changes · 3 columns read · new table
 * loyalty_tier". Never invented text: only the kinds and refs the API lists. */
export function touchedWords(touched: ContractSystem["touched"]): string | null {
  if (!touched.length) return null;
  const parts: string[] = [];
  for (const [kind, [one, many]] of Object.entries(TOUCHED)) {
    const n = touched.filter((t) => t.kind === kind).length;
    if (n) parts.push(`${String(n)} ${n === 1 ? one : many}`);
  }
  for (const t of touched.filter((x) => x.kind === "proposed")) parts.push(`new ${t.ref}`);
  return parts.join(" · ");
}

/** A planning model's revision is the time it last changed (Anaplan's lastModified), in ISO. */
const isTime = (commit: string) => /^\d{4}-\d{2}-\d{2}T/.test(commit);

/** A commit as shown: a git sha's first 7 characters; a revision time relative ("3 days ago"); any
 * other revision ("15:20") as it is. */
export const shortCommit = (commit: string, now?: Date) =>
  /^[0-9a-f]{8,}$/.test(commit)
    ? commit.slice(0, 7)
    : isTime(commit)
      ? formatRelative(commit, now)
      : commit;

/** A revision time's exact moment, for the hover ("14 Nov 2026, 10:23"); none for a sha. */
export const commitTitle = (commit: string) => (isTime(commit) ? formatExact(commit) : undefined);

/** In a sentence: "at a41c9e2", or a revision time's "as of 3 days ago". */
export const atCommit = (commit: string) =>
  `${isTime(commit) ? "as of" : "at"} ${shortCommit(commit)}`;

/** A label and its commit: "code @ a41c9e2", "formulas @ 15:20", "formulas as of 3 days ago". */
export const withCommit = (label: string, commit: string) =>
  isTime(commit) ? `${label} ${atCommit(commit)}` : `${label} @ ${shortCommit(commit)}`;

/** The source as a label: "code@a41c9e2" as "code @ a41c9e2", and so on (withCommit). */
export function sourceLabel(source: string): string {
  const [kind, commit] = source.split("@");
  return commit === undefined ? source : withCommit(kind ?? "", commit);
}

/** The source label's hover: the revision's exact moment, if it's a time. */
export const sourceTitle = (source: string) => commitTitle(source.split("@")[1] ?? "");

/** What made a version: "S12 was added", "D2 changed", or that it was built. */
export function reasonWords(v: Version | undefined): string {
  const r = v?.reason;
  if (!v) return "";
  if (r?.added.length)
    return `${r.added.join(", ")} ${r.added.length === 1 ? "was" : "were"} added`;
  if (r?.removed.length)
    return `${r.removed.join(", ")} ${r.removed.length === 1 ? "was" : "were"} removed`;
  const changed = r?.decisions.length ? r.decisions : v.changed;
  return changed.length ? `${changed.join(", ")} changed` : `v${String(v.version)} was built`;
}

/** "Reset at 14:59, when S12 was added": on a later version before anyone has signed it again. */
export function resetNote(contract: Contract): string | undefined {
  if (contract.version === 1 || contract.signatures.length > 0) return undefined;
  const now = contract.history.find((v) => v.version === contract.version);
  const before = contract.history.find((v) => v.version === contract.version - 1);
  const when = before?.superseded_at ?? contract.created_at;
  return `Reset at ${formatClock(when)}, when ${reasonWords(now)}`;
}

/** The tab bar: Overview counts what needs the person (their signature); the rest carry a quiet
 * figure, "3", "10 + 1 left out", "8/20", "4". */
export function tabItems(contract: Contract, conformance: string): TabItem[] {
  const left = contract.excluded.length ? ` + ${String(contract.excluded.length)} left out` : "";
  const meta: Partial<Record<ContractTab, string>> = {
    decisions: String(contract.decisions.length),
    scenarios: `${String(contract.outcomes.length)}${left}`,
    conformance,
    drafts: String(contract.drafts.length),
    history: String(contract.history.length),
  };
  return TABS.map((t) => {
    if (t.id === "overview" && contract.can_sign)
      return { ...t, count: 1, countLabel: "1 needs you" };
    const notRun = t.id === "conformance" && conformance === "–";
    return { ...t, meta: meta[t.id], ...(notRun && { metaLabel: "not run" }) };
  });
}

/** A run's line: "Claude · breaks ties · every check passed", or why it didn't finish. */
export function runWords(
  run: CrSimulation["runs"][number],
  index: number,
  canonical: number | null,
) {
  const parts = [run.model];
  if (index === canonical) parts.push("breaks ties");
  if (!run.ok)
    parts.push(
      run.failures.length
        ? `didn't finish: ${run.failures.join(", ").replaceAll("_", " ")}`
        : "didn't finish",
    );
  else if (index === canonical) parts.push("every check passed");
  return parts.join(" · ");
}

const KINDS: Record<Draft["kind"], string> = {
  code: "Code patch",
  planning_formula: "Formula change",
  planning_model: "Model change",
  db_schema: "Schema change",
};

/** A draft kind in words, generic: "Code patch", "Formula change", "Model change", "Schema change". */
export const kindLabel = (kind: Draft["kind"]) => KINDS[kind];

/** The proposed structure as the schema table's rows: a column is `table.name`, a line item
 * `module.name`, each with its shape and where it lives. */
export function schemaRows(objects: readonly ProposedObject[], where: string): SchemaRow[] {
  return objects.map((o) =>
    "table" in o
      ? {
          name: `${o.table}.${o.name}`,
          kind: "New column",
          shape: [
            o.type,
            o.nullable ? "nullable" : "not null",
            o.references ? `→ ${o.references.table}.${o.references.column}` : "",
          ]
            .filter(Boolean)
            .join(", "),
          where,
        }
      : {
          name: `${o.module}.${o.name}`,
          kind: "New line item",
          shape: o.dimensions?.length ? `${o.format}, by ${o.dimensions.join(", ")}` : o.format,
          where: `${where} · ${o.module}`,
        },
  );
}
