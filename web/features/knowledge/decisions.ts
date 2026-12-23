// The Decisions tab and a decision's words (ADR 0017 §5): the toggle's states, a status in words,
// who decided, the engine rules as text, and the decisions that may supersede one.
import { formatCount } from "@/lib/numbers";
import { capital, possessive } from "./helpers";
import type { KbDecision, KbDecisionRow } from "./schemas";

/** The toggle's states and the statuses each lists (In force is confirmed and disputed). */
export const DECISION_STATES = [
  { id: "in_force", label: "In force", statuses: ["confirmed", "disputed"] },
  { id: "superseded", label: "Superseded", statuses: ["superseded"] },
  { id: "retired", label: "Retired", statuses: ["retired"] },
] as const;
export type DecisionState = (typeof DECISION_STATES)[number]["id"];

export const decisionStateFrom = (v: string | null): DecisionState =>
  DECISION_STATES.find((s) => s.id === v)?.id ?? "in_force";

/** The toggle's items, each with its count once it's known: "In force 43". */
export const stateItems = (counts: Partial<Record<DecisionState, number | undefined>>) =>
  DECISION_STATES.map((s) => {
    const n = counts[s.id];
    return { id: s.id, label: n === undefined ? s.label : `${s.label} ${formatCount(n)}` };
  });

/** "D-0142 retired" and friends: a decision's status in words. */
export function decisionStatusWord(status: string): string {
  if (status === "confirmed" || status === "disputed") return "In force";
  if (status === "stated") return "Stated";
  return capital(status);
}

/** Only a confirmed decision can be retired: a stated, disputed or superseded one is a 409. */
export const retirable = (status: string) => status === "confirmed";

/** "Priya Raman for Finance": who decided, for which department. */
export function byLine(row: Pick<KbDecisionRow, "by" | "department">): string | null {
  if (row.by && row.department) return `${row.by.display_name} for ${row.department.name}`;
  return row.by?.display_name ?? row.department?.name ?? null;
}

/** A stored value as text: a string as it is, anything else as JSON. */
export const scalarText = (v: unknown) => (typeof v === "string" ? v : JSON.stringify(v));

/** A decision's engine rules, one `name = value` a line; null when it has none. */
export function rulesText(rules: unknown): string | null {
  if (rules === null || rules === undefined) return null;
  if (typeof rules !== "object" || Array.isArray(rules)) return JSON.stringify(rules);
  const lines = Object.entries(rules).map(([k, v]) => `${k} = ${JSON.stringify(v)}`);
  return lines.length > 0 ? lines.join("\n") : null;
}

/** The later confirmed, unexpired decisions on a decision's key: the only ones that can supersede it. */
export const replacements = (decision: KbDecision, now: Date = new Date()) =>
  decision.on_key.filter(
    (o) =>
      o.id !== decision.decision.id &&
      o.status === "confirmed" &&
      o.at > decision.decision.at &&
      // An expired decision can't replace it (the API answers 422 "D-0184 has expired").
      (o.valid_until === null || new Date(o.valid_until) > now),
  );

/** The Decisions tab's polite line: "43 in force across Kestrel Components' projects · showing 50",
 * or "24 in force decided or reused on Comp plan FY27's requests". */
export function decisionsStatus({
  total,
  shown,
  state,
  where,
}: {
  total: number;
  shown: number;
  state: DecisionState;
  where: { project: string } | { org: string | undefined };
}): string {
  const word = DECISION_STATES.find((s) => s.id === state)?.label.toLowerCase() ?? "";
  const scope =
    "project" in where
      ? `decided or reused on ${possessive(where.project)} requests`
      : `across ${where.org ? possessive(where.org) : "the org's"} projects`;
  const line = `${formatCount(total)} ${word} ${scope}`;
  return total > shown ? `${line} · showing ${formatCount(shown)}` : line;
}
