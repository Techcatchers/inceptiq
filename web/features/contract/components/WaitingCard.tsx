// Waiting on (ADR 0014 §4): for someone who has signed, or doesn't sign, while the
// version is in sign-off. Each signer department with no signature, with who may sign for it (its
// sign-off people and assignees, from the API's `people`); each person the requester mentioned who
// hasn't signed; and each stated rule a department still approves; and, while a contract that closed since the snapshot holds the close (ADR 0015 §3),
// the requester running PROTOLAB again, first. Names, never role slugs. No controls.
import { andList } from "@/features/requests/question-words";
import { Card, CardBody, CardFooter, CardHeader, CardTitle } from "@/ui/card";
import { CircleDashed } from "@/ui/icons";
import { useContractView } from "../context";
import { heldBy } from "../inherits";
import type { Contract } from "../schemas";
import { HeldRow } from "./HeldRow";
import { FOCUS_CARD } from "./layout";

interface Row {
  key: string;
  name: string;
  department: { id: string } | null;
  /** The version label ("v1") when it signs; rule labels ("D4") it approves. */
  labels: string[];
  /** Who may sign (from the "v1" row), else who was asked to approve a rule. */
  people: { display_name: string }[];
  signs: boolean;
}

/** One row per department or person waiting, its version and rule labels together. */
function rowsOf(contract: Contract): Row[] {
  const v = `v${String(contract.version)}`;
  const rows = new Map<string, Row>();
  for (const w of contract.waiting_on) {
    const who = w.department ?? w.person;
    if (!who) continue;
    const key = who.id;
    const name = w.department?.name ?? w.person?.display_name ?? "";
    const row = rows.get(key) ?? {
      key,
      name,
      department: w.department,
      labels: [],
      people: [],
      signs: false,
    };
    row.labels.push(w.label);
    if (w.label === v) {
      row.signs = true;
      row.people = w.people;
    } else if (!row.signs) row.people = [...row.people, ...w.people];
    rows.set(key, row);
  }
  return [...rows.values()];
}

export function WaitingCard() {
  const { contract } = useContractView();
  const v = `v${String(contract.version)}`;
  const list = rowsOf(contract);
  const runner = heldBy(contract);
  if (list.length === 0 && runner === null) return null;
  const names = [...(runner ? [runner] : []), ...list.map((r) => r.name)];
  return (
    <Card variant="focus">
      <CardHeader>
        <CardTitle id={FOCUS_CARD} tabIndex={-1}>
          Waiting on {andList(names)}
        </CardTitle>
      </CardHeader>
      <CardBody>
        <ul className="divide-hairline grid divide-y">
          {runner !== null && <HeldRow runner={runner} />}
          {list.map((r) => {
            const signs = r.signs;
            const rules = r.labels.filter((l) => l !== v);
            const what = [
              signs && (r.department ? `signs ${v}` : `signs ${v} personally`),
              rules.length > 0 && `approves ${rules.join(", ")}`,
            ].filter(Boolean);
            return (
              <li key={r.key} className="flex flex-wrap items-center gap-x-2 gap-y-0.5 py-2">
                <CircleDashed aria-hidden="true" className="text-ink-muted size-4 shrink-0" />
                <span className="font-semibold">{r.name}</span>{" "}
                <span className="text-ink-muted">
                  {[r.department ? whoWords(r) : "(mentioned)", ...what]
                    .filter(Boolean)
                    .join(" · ")}
                </span>
              </li>
            );
          })}
        </ul>
      </CardBody>
      <CardFooter>
        <span className="text-meta text-ink-muted">
          Each signature is pinned to {contract.fingerprint.slice(0, 7)}. One signature counts for a
          department. Conformance runs once every signature is in.
        </span>
      </CardFooter>
    </Card>
  );
}

/** "Priya Shah or Tomás Ferreira signs off" (one is enough), or that nobody may; for a rule only,
 * who was asked. */
function whoWords(r: Row): string {
  const names = [...new Set(r.people.map((p) => p.display_name))];
  if (!r.signs) return names.length ? `asked ${andList(names)}` : "";
  if (names.length === 0) return "nobody in this project signs off for it yet";
  const who =
    names.length > 1 ? `${names.slice(0, -1).join(", ")} or ${names.at(-1) ?? ""}` : names[0];
  return `${who ?? ""} signs off`;
}
