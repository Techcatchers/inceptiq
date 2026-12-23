// What a contract inherits from the signed versions it changes (ADR 0015 §5, §6; the approved
// change-this design, screens 16 to 21): the words for the header, the Sign card's why,
// the Overview's "Changes CR-1042's contract v2" card and a replaced system. The results, the
// signers' reasons and the replacements are the API's; this file only groups, counts and words them.
import { andList } from "@/features/requests/question-words";
import { contractName } from "@/features/simulate/inherited";
import type { Contract, Inherits } from "./schemas";

/** Each "Changes CR-1042's contract v2" card's anchor, which the Sign card's "See the scenario"
 * focuses. */
export const inheritsAnchor = (e: Pick<Inherits, "cr" | "version" | "system">) =>
  `inherits-${e.cr}-v${String(e.version)}-${e.system}`;

type Scenario = Inherits["scenarios"][number];

type Signer = Contract["signers"][number];

/** A signer brought in by this system of a parent version: a case it names (`changed`) is one of
 * the entry's (core/cr/contract_view.py `_why`). */
const brings = (signer: Signer, entry: Inherits) =>
  signer.changed.some((c) => entry.scenarios.some((s) => s.id === c.id));

/** The changed scenarios, the not explained first. */
export function changedOf(entry: Inherits): Scenario[] {
  const changed = entry.scenarios.filter((s) => s.result === "changed");
  return [
    ...changed.filter((s) => s.explained_by.length === 0),
    ...changed.filter((s) => s.explained_by.length > 0),
  ];
}

export const sameOf = (entry: Inherits) => entry.scenarios.filter((s) => s.result === "same");

/** One entry per parent version, its systems together (the header and the Sign card speak per CR). */
function parentsOf(contract: Contract) {
  const out = new Map<
    string,
    { cr: string; version: number; alone: boolean; entries: Inherits[] }
  >();
  for (const e of contract.inherits) {
    const key = `${e.cr}:${String(e.version)}`;
    const p = out.get(key) ?? { cr: e.cr, version: e.version, alone: false, entries: [] };
    p.alone ||= e.approved_alone;
    p.entries.push(e);
    out.set(key, p);
  }
  return [...out.values()];
}

/** The header's meta lines: a parent approved alone brings nobody in; one whose scenarios all stay
 * the same isn't signed for again. */
export function headerNotes(contract: Contract): string[] {
  return parentsOf(contract).flatMap((p) => {
    if (p.alone)
      return [`${p.cr} was approved by its requester alone, so nobody signs for it here.`];
    if (p.entries.every((e) => changedOf(e).length === 0))
      return [`${p.cr}'s signers don't sign this version: nothing they signed changes.`];
    return [];
  });
}

/** The signers the API brought in for this system of a parent version. */
function signersFor(contract: Contract, entry: Inherits): string[] {
  return contract.signers.flatMap((s) =>
    brings(s, entry) ? [s.department?.name ?? s.person?.display_name ?? ""] : [],
  );
}

/** The Overview card's signers line. */
export function signersLine(contract: Contract, entry: Inherits): string {
  const name = contractName(entry.cr, entry.version);
  if (entry.approved_alone)
    return `${entry.cr} was approved by its requester alone, so nobody signs for it here.`;
  if (changedOf(entry).length === 0)
    return `Nothing ${entry.cr} signed changes, so its signers don't sign this one.`;
  const who = signersFor(contract, entry);
  return who.length
    ? `${andList(who)} signed ${name}, and what they signed changes, so they sign this contract too.`
    : `What ${name} signed changes, so its signers sign this contract too.`;
}

/** The Overview card's first line: "Of the 9 scenarios CR-1042 signed for ERPNext, 3 change, 5 stay
 * the same and 1 is left out. This contract asserts all 8 from now on…". */
export function inheritsLine(entry: Inherits, signed: boolean): string {
  const total = entry.scenarios.length + entry.left_out.length;
  const changed = changedOf(entry).length;
  const same = sameOf(entry).length;
  const left = entry.left_out.length;
  const parts = [
    changed > 0 && `${String(changed)} ${changed === 1 ? "changes" : "change"}`,
    same > 0 && `${String(same)} ${same === 1 ? "stays" : "stay"} the same`,
    left > 0 && `${String(left)} ${left === 1 ? "is" : "are"} left out`,
  ].filter((x): x is string => Boolean(x));
  const asserted = entry.scenarios.length;
  const head = `Of the ${String(total)} scenarios ${entry.cr} signed for ${entry.label}, ${andList(parts)}.`;
  const what = `This contract asserts ${asserted === 1 ? "it" : `all ${String(asserted)}`} from now on`;
  const then = signed
    ? `: it replaced ${entry.label} in ${entry.cr}'s contract, and conformance checks ${entry.label} against this one only.`
    : `: once it's approved, it replaces ${entry.label} in ${entry.cr}'s contract, and conformance checks ${entry.label} against this one only.`;
  return `${head} ${what}${then}`;
}

/** Why a department signs, from the cases its signer was brought in for (`changed`): the parent
 * version, how many of its scenarios change here and on which systems, and which of them nothing
 * explains. Null for a signer of this request's own. */
export function signWhy(contract: Contract, department: string) {
  const signer = contract.signers.find((s) => s.department?.id === department);
  if (!signer?.changed.length) return null;
  const entries = contract.inherits.filter((e) => brings(signer, e));
  const [first] = entries;
  if (!first) return null;
  const ids = new Set(signer.changed.map((c) => c.id));
  const cases = entries.flatMap((e) => e.scenarios).filter((s) => ids.has(s.id));
  return {
    name: contractName(first.cr, first.version),
    anchor: inheritsAnchor(first),
    changed: ids.size,
    systems: andList([...new Set(entries.map((e) => e.label))]),
    unexplained: [...new Set(cases.filter((s) => !s.explained_by.length).map((s) => s.id))],
  };
}

/** The system's replacement, when a later close replaced it. */
export const replacedOf = (contract: Contract, system: string) =>
  contract.replaced_by.find((r) => r.system === system);

/** Who the sign-off hold waits on (its `waiting_on` item names no department or person, only who
 * runs PROTOLAB again); null when the close doesn't hold. */
export function heldBy(contract: Contract): string | null {
  const held = contract.waiting_on.filter((w) => !w.department && !w.person);
  return held.length ? andList(held.flatMap((w) => w.people.map((p) => p.display_name))) : null;
}

/** The hold card's words: the contracts that closed since, the newest, and whether every signer
 * signed (only the hold's own item is left waiting). */
export function holdWords(contract: Contract) {
  const crs = [...new Set(contract.stale_baselines.map((b) => b.cr))];
  return {
    names: andList(crs),
    one: crs.length === 1,
    last: contract.stale_baselines[0],
    v: `v${String(contract.version)}`,
    allIn: contract.waiting_on.every((w) => !w.department && !w.person),
  };
}
